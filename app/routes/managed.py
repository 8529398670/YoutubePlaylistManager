"""Managed playlists: which ones the app refreshes every day, their rules, a
preview of the next refresh, and the log of what was changed.

An API key can do all of this to a playlist that is managed already, except
approve a refresh that waits for a person. Only a browser session can hand a
playlist over in the first place, so no script or agent starts changing one
nobody meant it to.
"""
from __future__ import annotations

from typing import Annotated , Any , ClassVar , Literal

import msgspec
from msgspec import Meta
from starlette.requests import Request

from app.apidocs import PATH , SESSION_ONLY , Reply , route
from app.apidocs import Request as RequestType
from app.core.logs import KIND_ADMIN
from app.core.security import actor_from , scope_from
from app.library import owned
from app.library.catalog import Catalog
from app.models import to_iso , utc_now , youtube_accounts
from app.playlists import apply , rules , runs
from app.playlists.job import JOB_NAME , TOPIC
from app.routes.admin import OkReply
from app.routes.helpers import DateTime , Page , Paged , Refused , cut_page , get_store
from app.routes.logs import audit

TAG = "Managed playlists"

VideoID = Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" ) ]
PlaylistID = Annotated[ str , PATH , Meta( description="The playlist's id or slug, from GET /api/playlists (list_playlists over MCP)." ) ]
# A playlist that starts with a video this short (a blank one that holds the
# playlist's cover, say) keeps it on top when it is first managed.
PIN_SECONDS = 5


class RulesRow( msgspec.Struct ):
    """How a managed playlist is refreshed."""

    at: Annotated[ str , Meta( description="When the daily refresh runs, as 06:00." ) ]
    timezone: Annotated[ str , Meta( description="Whose clock that is, as America/New_York." ) ]
    subscriptions: Annotated[ bool , Meta( description="Add new uploads from subscriptions." ) ]
    adds: Annotated[ int , Meta( description="At most this many a day, 0-50." ) ]
    per_channel: Annotated[ int , Meta( description="At most this many a day from one channel, 1-50." ) ]
    picky: Annotated[ bool , Meta( description="Only from channels whose new videos you tend to play. Off fills the day's number with the next best." ) ]
    channels: Annotated[ list[ str ] , Meta( description="Only these channel ids. Empty is every subscription." ) ]
    shortest: Annotated[ int , Meta( description="At least this many seconds long. 0 is any length." ) ]
    longest: Annotated[ int , Meta( description="At most this many seconds long. 0 is any length." ) ]
    words: Annotated[ list[ str ] , Meta( description="Only titles with one of these words. Empty is any title." ) ]
    homepage: Annotated[ bool , Meta( description="Offer this playlist on the Today screen, for the videos suggested there." ) ]
    removals: Annotated[ bool , Meta( description="Remove watched videos. Off suits a collection." ) ]
    finished: Annotated[ int , Meta( description="Percent watched that counts as finished, 10-100." ) ]
    left_days: Annotated[ int , Meta( description="Also remove a video that was started and then left alone this many days. 0 keeps it." ) ]


class Reason( msgspec.Struct , omit_defaults=True ):
    """Why a video goes in or out: finished (percent), left (days, percent), channel (plays and finishes in 90 days), new (a channel not played in 90 days), homepage, or hand. trend is set when it resembles what you tend to add (more) or not to add (less)."""

    code: Literal[ "finished" , "left" , "channel" , "new" , "homepage" , "hand" ]
    percent: int = 0
    days: int = 0
    plays: int = 0
    finishes: int = 0
    trend: Literal[ "" , "more" , "less" ] = ""


class ManagedRow( Reply ):
    """A playlist the app looks after."""

    api_name: ClassVar[ str ] = "ManagedPlaylist"
    playlist_id: str
    title: str
    on: bool
    main: Annotated[ bool , Meta( description="Where a video you say yes to goes when no playlist is named." ) ]
    approved: Annotated[ bool , Meta( description="Its first refresh was approved. Until then nothing is changed." ) ]
    waiting: Annotated[ Literal[ "" , "first" , "many" ] , Meta( description="Why the next refresh waits for you to approve it: first is its first one, many would remove more than half." ) ]
    busy: Annotated[ bool , Meta( description="A refresh or an undo is about to run or is running." ) ]
    error: Annotated[ str , Meta( description="What stopped the last refresh. Empty when nothing did." ) ]
    history_fresh: Annotated[ bool , Meta( description="The browser extension sent your history in the last two days. While false, started videos are not removed for being left alone." ) ]
    sorted_by_youtube: Annotated[ bool , Meta( description="YouTube sorts this playlist itself, so new videos cannot be put on top." ) ]
    refreshed_at: DateTime | None
    refresh_at: DateTime | None
    pinned: Annotated[ list[ str ] , Meta( description="Video ids that never leave. New videos go below those at the top." ) ]
    rules: RulesRow


def managed_row( request: Request , found: rules.Managed , title: str ) -> ManagedRow:
    store = get_store( request )
    undoing = any( run.playlist_id == found.playlist_id and run.user_id == found.user_id for run in runs.wanting_undo( store ) )
    return ManagedRow(
        playlist_id=found.playlist_id , title=title , on=found.on , main=found.main , approved=found.approved , waiting=found.waiting , busy=found.wanted or undoing , error=found.error ,
        history_fresh=apply.is_fresh( store , found.user_id , utc_now() ) , sorted_by_youtube=found.sorted_by_youtube ,
        refreshed_at=to_iso( found.refreshed_at ) , refresh_at=to_iso( found.next_at() ) , pinned=found.pinned , rules=RulesRow( **found.rules.to_record() ) ,
    )


def _tell( request: Request ) -> None:
    request.app.state.changes.tell( scope_from( request ) or "" , TOPIC )


def start_job( request: Request ) -> None:
    """Now rather than at its next minute. Already running is fine: what was
    asked for stays asked for, and the next run takes it."""
    loop , registry = request.app.state.changes.loop , request.app.state.jobs

    def start() -> None:
        try:
            registry.run_now( JOB_NAME )
        except Exception:  # noqa: BLE001 -- running already, or the server is stopping
            pass

    if loop is not None:
        try:
            loop.call_soon_threadsafe( start )
        except RuntimeError:
            pass


def _playlist( request: Request , name: str ) -> owned.Playlist:
    match = owned.playlist_called( get_store( request ) , actor_from( request ).user.id , name )
    if match is None:
        raise Refused( 404 , "no such playlist" )
    return match[ 0 ]


def _managed( request: Request , name: str ) -> tuple[ owned.Playlist , rules.Managed ]:
    playlist = _playlist( request , name )
    found = rules.get( get_store( request ) , playlist.user_id , playlist.id )
    if found is None or not found.on:
        raise Refused( 404 , "that playlist is not managed" )
    return playlist , found


def _connected( request: Request ) -> None:
    account = youtube_accounts.get_account( get_store( request ) , actor_from( request ).user.id )
    if account is None or account.status != youtube_accounts.STATUS_OK:
        raise Refused( 409 , "connect YouTube on the Connections screen first" )


class ManagedReply( Reply ):
    playlists: list[ ManagedRow ]


@route(
    "GET /api/managed" , summary="List managed playlists" ,
    tag=TAG , description="The playlists the app refreshes every day, the main one first, each with its rules, its next refresh and whether it waits for you." ,
    mcp="list_managed" , read_only=True ,
)
def list_managed( request: Request ) -> ManagedReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    titles = { each.id: each.title for each in owned.playlists( store , user_id ) }
    return ManagedReply( playlists=[ managed_row( request , each , titles[ each.playlist_id ] ) for each in rules.of_person( store , user_id ) if each.playlist_id in titles ] )


class PlaylistPath( RequestType ):
    playlist_id: PlaylistID


class OneManagedReply( Reply ):
    managed: Annotated[ ManagedRow | None , Meta( description="Null when the playlist was never managed." ) ]


@route(
    "GET /api/playlists/{playlist_id}/managed" , summary="A playlist's rules" ,
    tag=TAG , errors=( 404 , ) , description="Whether the app looks after a playlist, its rules, and where its refreshing stands." ,
    mcp="get_managed" , read_only=True ,
)
def get_managed( request: Request , body: PlaylistPath ) -> OneManagedReply:
    playlist = _playlist( request , body.playlist_id )
    found = rules.get( get_store( request ) , playlist.user_id , playlist.id )
    return OneManagedReply( managed=managed_row( request , found , playlist.title ) if found else None )


class SwitchManaged( RequestType ):
    playlist_id: PlaylistID
    on: bool
    timezone: Annotated[ str , Meta( max_length=60 , description="Your clock, as America/New_York, for a playlist's first rules." ) ] = "UTC"


@route(
    "POST /api/playlists/{playlist_id}/managed" , summary="Manage a playlist, or stop" ,
    tag=TAG , access=SESSION_ONLY , errors=( 404 , 409 ) , description="Hands a playlist to the daily refresh, or takes it back. Nothing on YouTube changes until you have approved its first refresh. Needs a browser session." ,
)
def switch_managed( request: Request , body: SwitchManaged ) -> OneManagedReply:
    playlist , store = _playlist( request , body.playlist_id ) , get_store( request )
    if body.on:
        _connected( request )
    try:
        rules.checked( { "timezone": body.timezone } )
    except ValueError as error:
        raise Refused( 400 , str( error ) ) from None
    known = Catalog( store ).videos( item[ "video" ] for item in playlist.items[ :5 ] )
    pinned = []
    for item in playlist.items[ :5 ]:
        length = ( known.get( item[ "video" ] ) or {} ).get( "duration" )
        if not length or length > PIN_SECONDS:
            break
        pinned.append( item[ "video" ] )
    found = rules.switch( store , playlist.user_id , playlist.id , body.on , body.timezone , pinned )
    audit( request , KIND_ADMIN , "playlist managed" if body.on else "playlist no longer managed" )
    _tell( request )
    return OneManagedReply( managed=managed_row( request , found , playlist.title ) )


class SetRules( RequestType , kw_only=True ):
    playlist_id: PlaylistID
    main: Annotated[ bool , Meta( description="Make this the main playlist. The main one stays main until another is." ) ] = False
    at: str | None = None
    timezone: str | None = None
    subscriptions: bool | None = None
    adds: int | None = None
    per_channel: int | None = None
    picky: bool | None = None
    channels: list[ str ] | None = None
    shortest: int | None = None
    longest: int | None = None
    words: list[ str ] | None = None
    homepage: bool | None = None
    removals: bool | None = None
    finished: int | None = None
    left_days: int | None = None


@route(
    "POST /api/playlists/{playlist_id}/managed/rules" , summary="Change a playlist's rules" ,
    tag=TAG , errors=( 404 , ) , description="Changes the rules sent and leaves the others. What each one means is in GET /api/playlists/{playlist_id}/managed (get_managed over MCP). A changed time counts from the next day the playlist has not been refreshed." ,
    mcp="set_managed_rules" ,
)
def set_rules( request: Request , body: SetRules ) -> OneManagedReply:
    playlist , found = _managed( request , body.playlist_id )
    store = get_store( request )
    sent = { name: getattr( body , name ) for name in found.rules.to_record() if getattr( body , name ) is not None }
    try:
        rules.checked( { **found.rules.to_record() , **sent } )
    except ValueError as error:
        raise Refused( 400 , str( error ) ) from None
    changed = rules.update( store , playlist.user_id , playlist.id , lambda each: setattr( each , "rules" , rules.checked( { **each.rules.to_record() , **sent } ) ) )
    if body.main:
        rules.make_main( store , playlist.user_id , playlist.id )
        changed = rules.get( store , playlist.user_id , playlist.id )
    _tell( request )
    return OneManagedReply( managed=managed_row( request , changed , playlist.title ) if changed else None )


class PlannedVideo( Reply ):
    """A video a refresh would add or remove."""

    api_name: ClassVar[ str ] = "PlannedVideo"
    id: str
    title: str
    channel_title: str
    duration: int | None
    thumbnail: str
    reason: Reason


def planned( row: dict[ str , Any ] | None , video: str , reason: dict[ str , Any ] ) -> PlannedVideo:
    row = row or {}
    return PlannedVideo(
        id=video , title=row.get( "title" ) or video , channel_title=row.get( "channel_title" ) or "" , duration=row.get( "duration" ) ,
        thumbnail=f"https://i.ytimg.com/vi/{video}/mqdefault.jpg" , reason=Reason( **reason ) ,
    )


class PreviewReply( Reply ):
    remove: list[ PlannedVideo ]
    add: Annotated[ list[ PlannedVideo ] , Meta( description="In the order they would go in, the first on top." ) ]
    held: Annotated[ int , Meta( description="Videos left alone long enough to go, but kept while your history is out of date." ) ]
    count: Annotated[ int , Meta( description="How many videos the playlist has now." ) ]
    many: Annotated[ bool , Meta( description="It would remove more than half, so it waits for you to approve it." ) ]
    units: Annotated[ int , Meta( description="What it would cost of today's YouTube allowance." ) ]


@route(
    "GET /api/playlists/{playlist_id}/managed/preview" , summary="Preview a refresh" ,
    tag=TAG , errors=( 404 , ) , description="What a refresh would remove and add now, each with its reason, going by the last sync. Changes nothing." ,
    mcp="preview_refresh" , read_only=True ,
)
def preview( request: Request , body: PlaylistPath ) -> PreviewReply:
    playlist , found = _managed( request , body.playlist_id )
    store = get_store( request )
    looked = apply.look( store , found )
    if looked is None:
        raise Refused( 404 , "no such playlist" )
    made = looked.plan
    known = Catalog( store ).videos( [ *( each[ "video" ] for each in made.remove ) , *( pick.video for pick in made.add ) ] )
    return PreviewReply(
        remove=[ planned( known.get( each[ "video" ] ) , each[ "video" ] , each[ "reason" ] ) for each in made.remove ] ,
        add=[ planned( known.get( pick.video ) , pick.video , pick.reason ) for pick in made.add ] ,
        held=made.held , count=len( playlist.items ) , many=made.many , units=50 * ( len( made.remove ) + len( made.add ) ) ,
    )


class ApproveRefresh( RequestType ):
    playlist_id: PlaylistID
    remove: Annotated[ list[ VideoID ] , Meta( max_length=5000 , description="The videos that may be removed, from the preview. Any other stays, even if it has become due since." ) ]


@route(
    "POST /api/playlists/{playlist_id}/managed/approve" , summary="Approve a refresh" ,
    tag=TAG , access=SESSION_ONLY , errors=( 404 , 409 ) , description="Runs a refresh that waits for you: a playlist's first one, or one that would remove more than half. The daily refresh goes on from there. Needs a browser session." ,
)
def approve( request: Request , body: ApproveRefresh ) -> OkReply:
    playlist , _ = _managed( request , body.playlist_id )
    _connected( request )

    def change( found: rules.Managed ) -> None:
        found.approved , found.wanted , found.allowed , found.waiting = True , True , list( body.remove ) , ""

    rules.update( get_store( request ) , playlist.user_id , playlist.id , change )
    audit( request , KIND_ADMIN , "playlist refresh approved" )
    _tell( request )
    start_job( request )
    return OkReply( ok=True )


@route(
    "POST /api/playlists/{playlist_id}/managed/refresh" , summary="Refresh a playlist now" ,
    tag=TAG , errors=( 404 , 409 ) , description="Starts a refresh in the background instead of waiting for its time. It still keeps to the day's limits. What it changed is in GET /api/playlists/{playlist_id}/managed/log (managed_log over MCP)." ,
    mcp="refresh_managed" ,
)
def refresh_now( request: Request , body: PlaylistPath ) -> OkReply:
    playlist , found = _managed( request , body.playlist_id )
    _connected( request )
    if not found.approved or found.waiting:
        raise Refused( 409 , "this refresh waits for you to approve its preview" )
    rules.update( get_store( request ) , playlist.user_id , playlist.id , lambda each: setattr( each , "wanted" , True ) )
    _tell( request )
    start_job( request )
    return OkReply( ok=True )


class PinVideo( RequestType ):
    playlist_id: PlaylistID
    video_id: VideoID
    on: bool


@route(
    "POST /api/playlists/{playlist_id}/managed/pin" , summary="Pin a video" ,
    tag=TAG , errors=( 404 , ) , description="A pinned video never leaves the playlist, and new videos go below the pinned ones at the top. It does not move the video." ,
    mcp="pin_video" ,
)
def pin( request: Request , body: PinVideo ) -> OneManagedReply:
    playlist , _ = _managed( request , body.playlist_id )
    if body.on and not any( item[ "video" ] == body.video_id for item in playlist.items ):
        raise Refused( 404 , "that video is not in this playlist" )

    def change( found: rules.Managed ) -> None:
        found.pinned = [ each for each in found.pinned if each != body.video_id ] + ( [ body.video_id ] if body.on else [] )

    found = rules.update( get_store( request ) , playlist.user_id , playlist.id , change )
    _tell( request )
    return OneManagedReply( managed=managed_row( request , found , playlist.title ) if found else None )


class ChangeRow( msgspec.Struct ):
    do: Literal[ "add" , "remove" ]
    video_id: str
    title: str
    reason: Reason
    undone: bool
    lost: Annotated[ bool , Meta( description="An undo could not put it back: the video is no longer on YouTube." ) ]
    error: Annotated[ str , Meta( description="Why YouTube refused this change. Empty when it was made." ) ]


class RunRow( Reply ):
    """One refresh, or one video added by hand."""

    api_name: ClassVar[ str ] = "RefreshRun"
    id: str
    playlist_id: str
    playlist_title: str
    kind: Literal[ "refresh" , "hand" ]
    at: DateTime
    changes: list[ ChangeRow ]
    left: Annotated[ int , Meta( description="Changes left for another day, over the day's limits." ) ]
    undoing: bool
    undone_at: DateTime | None


def run_row( run: runs.Run , title: str ) -> RunRow:
    return RunRow(
        id=run.id , playlist_id=run.playlist_id , playlist_title=title , kind=run.kind , at=to_iso( run.at ) , left=run.left , undoing=run.undo_wanted , undone_at=to_iso( run.undone_at ) ,
        changes=[
            ChangeRow( do=each[ "do" ] , video_id=each[ "video" ] , title=each[ "title" ] or each[ "video" ] , reason=Reason( **each[ "reason" ] ) , undone=bool( each.get( "undone" ) ) , lost=bool( each.get( "lost" ) ) , error=each.get( "error" , "" ) )
            for each in [ *run.changes , *run.refused ]
        ] ,
    )


class LogQuery( Page , kw_only=True ):
    playlist_id: PlaylistID


class LogReply( Paged ):
    runs: list[ RunRow ]


@route(
    "GET /api/playlists/{playlist_id}/managed/log" , summary="What was changed" ,
    tag=TAG , errors=( 404 , ) , description="Every refresh of a playlist in the last 90 days that changed something, newest first, with each video and why." ,
    mcp="managed_log" , read_only=True ,
)
def managed_log( request: Request , body: LogQuery ) -> LogReply:
    playlist = _playlist( request , body.playlist_id )
    page = cut_page( [ run_row( run , playlist.title ) for run in runs.of_person( get_store( request ) , playlist.user_id , playlist.id ) if run.changes or run.refused ] , body )
    return LogReply( runs=page.pop( "rows" ) , **page )


class UndoRun( RequestType ):
    playlist_id: PlaylistID
    run_id: Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_-]{1,64}$" , description="From the log." ) ]


@route(
    "POST /api/playlists/{playlist_id}/managed/undo" , summary="Undo a refresh" ,
    tag=TAG , errors=( 404 , 409 ) , description="Puts back what a refresh removed, in its old place, and takes out what it added, in the background. A video taken out this way is not added again by itself." ,
    mcp="undo_refresh" ,
)
def undo( request: Request , body: UndoRun ) -> OkReply:
    playlist , _ = _managed( request , body.playlist_id )
    _connected( request )
    store = get_store( request )
    run = runs.get( store , playlist.user_id , playlist.id , body.run_id )
    if run is None:
        raise Refused( 404 , "no such refresh" )
    if run.undone_at is not None:
        raise Refused( 409 , "that was undone already" )
    runs.update( store , run.id , lambda found: setattr( found , "undo_wanted" , True ) )
    _tell( request )
    start_job( request )
    return OkReply( ok=True )

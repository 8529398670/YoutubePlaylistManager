"""Changing playlists on YouTube: every request becomes an edit in the queue
(app/edits), which a background job makes, logs, and can undo.

A request that touches many videos is shown first: sent with preview it only
answers its plan, and it is carried out when it is sent again with that plan's
name, so what happens is what was shown. Deleting a playlist needs a browser
session.
"""
from __future__ import annotations

from typing import Annotated , ClassVar , Literal , Sequence

import msgspec
from msgspec import Meta
from starlette.requests import Request

from app.apidocs import PATH , SESSION_ONLY , Reply , route
from app.apidocs import Request as RequestType
from app.core.db import Store
from app.core.logs import KIND_ADMIN
from app.core.security import actor_from , manager_from , scope_from
from app.edits import carry_out , plans , queue
from app.edits.job import JOB_NAME , TOPIC
from app.library import owned
from app.library.catalog import DETAIL_PARTS , Catalog
from app.models import to_iso , youtube_accounts
from app.playlists import rules
from app.playlists.job import of_person
from app.routes.admin import OkReply
from app.routes.helpers import DateTime , Page , Paged , Refused , cut_page , get_store
from app.routes.logs import audit
from app.youtube import oauth , quota , web
from app.youtube.client import ApiError , NotConnectedError

TAG = "Playlist editing"
# How many of an edit's steps an answer lists.
SHOWN = 200

TITLE_ERROR = "a playlist's title must be 1-150 characters, without < or >"
VideoID = Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" ) ]
EntryID = Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_=.-]{1,200}$" ) ]
PlaylistID = Annotated[ str , PATH , Meta( description="The playlist's id or slug, from GET /api/playlists (list_playlists over MCP)." ) ]
Title = Annotated[ str , Meta( min_length=1 , max_length=150 , pattern=r"^[^<>]*[^<>\s][^<>]*$" , extra={ "error": TITLE_ERROR } ) ]
NewTitle = Annotated[ str , Meta( max_length=150 , pattern=r"^[^<>]*$" , description="Make a new playlist with this title instead of naming one." , extra={ "error": TITLE_ERROR } ) ]
Description = Annotated[ str , Meta( max_length=5000 , pattern=r"^[^<>]*$" , extra={ "error": "a playlist's description must be at most 5000 characters, without < or >" } ) ]
Privacy = Literal[ "public" , "unlisted" , "private" ]
Entries = Annotated[ list[ EntryID ] , Meta( min_length=1 , max_length=5000 , description="Entry ids, from the entries of GET /api/playlists/{playlist_id} (get_playlist over MCP). One video can be in a playlist twice, so an entry has its own id." ) ]
Preview = Annotated[ bool , Meta( description="Only answer the plan. Changes nothing." ) ]
PlanName = Annotated[ str , Meta( max_length=64 , description="The plan's name from the preview. Without it, or once the plan would be another, nothing is done." ) ]


class Change( msgspec.Struct ):
    """One change on YouTube."""

    do: Literal[ "create" , "update" , "delete" , "add" , "remove" , "move" , "subscribe" , "unsubscribe" , "rate" ]
    state: Annotated[ Literal[ "" , "sent" , "made" , "same" , "refused" , "skipped" ] , Meta( description="Empty: still to do. same: nothing had to change. skipped: it was stopped, or an earlier change it depends on was not made." ) ]
    title: Annotated[ str , Meta( description="The video, playlist or channel it is about." ) ]
    video_id: str
    playlist: Annotated[ str , Meta( description="The title of the playlist it is in." ) ]
    why: Annotated[ str , Meta( description="For tidying: duplicates, gone, watched, shorts or old." ) ]
    error: Annotated[ str , Meta( description="Why it was refused or skipped." ) ]


class EditRow( Reply ):
    """Something you asked to change on YouTube."""

    api_name: ClassVar[ str ] = "Edit"
    id: str
    kind: Literal[ "create" , "edit" , "delete" , "add" , "remove" , "move" , "send" , "copy" , "tidy" , "sort" , "split" , "merge" , "subscribe" , "unsubscribe" , "rate" , "undo" , "sync" ]
    about: str
    at: DateTime
    state: Annotated[ Literal[ "waiting" , "done" , "stopped" ] , Meta( description="waiting: being made, or going on at retry_at." ) ]
    total: int
    left: int
    made: int
    refused: int
    error: Annotated[ str , Meta( description="What it waits for, or why it stopped." ) ]
    retry_at: DateTime | None
    stopping: bool
    undo_of: str
    undone_by: Annotated[ str , Meta( description="The edit that undoes this one. Empty when nobody asked for that." ) ]
    can_undo: bool
    changes: Annotated[ list[ Change ] , Meta( description="The first 200, in order." ) ]


class PlanRow( Reply ):
    """What a request would do."""

    api_name: ClassVar[ str ] = "EditPlan"
    name: Annotated[ str , Meta( description="Send this back as plan to carry it out." ) ]
    total: int
    units: Annotated[ int , Meta( description="What it costs of the daily YouTube allowance." ) ]
    units_left: Annotated[ int , Meta( description="What you can still spend today. What does not fit is made on the next days." ) ]
    changes: Annotated[ list[ Change ] , Meta( description="The first 200, in order." ) ]


class EditReply( Reply ):
    edit: Annotated[ EditRow | None , Meta( description="Null when nothing had to change, or for a preview." ) ]
    plan: Annotated[ PlanRow | None , Meta( description="For a preview." ) ] = None


def changes_of( store: Store , user_id: int , steps: Sequence[ queue.Step ] , why: dict[ str , str ] | None = None ) -> list[ Change ]:
    shown = steps[ :SHOWN ]
    videos = Catalog( store ).videos( { step[ "video" ] for step in shown if "video" in step } )
    titles = { each.id: each.title for each in owned.playlists( store , user_id ) }
    for step in steps:
        if step[ "do" ] == "delete" and "was" in step:
            titles[ step[ "playlist" ] ] = step[ "was" ][ "title" ]
        elif step[ "do" ] == "create" and "id" in step:
            titles.setdefault( step[ "id" ] , step[ "title" ] )

    def playlist_title( step: queue.Step ) -> str:
        where = step.get( "playlist" , "" )
        return steps[ where ][ "title" ] if isinstance( where , int ) else titles.get( where , "" )

    def title( step: queue.Step ) -> str:
        if "video" in step:
            return ( videos.get( step[ "video" ] ) or {} ).get( "title" ) or step.get( "title" ) or step[ "video" ]
        return ( step.get( "changes" ) or {} ).get( "title" ) or step.get( "title" ) or playlist_title( step )

    return [
        Change(
            do=step[ "do" ] , state=step.get( "state" , "" ) , title=title( step ) , video_id=step.get( "video" , "" ) , playlist=playlist_title( step ) ,
            why=( why or {} ).get( step.get( "item" , "" ) , "" ) , error=step.get( "error" , "" ) ,
        ) for step in shown
    ]


def edit_row( store: Store , edit: queue.Edit ) -> EditRow:
    states = [ step[ "state" ] for step in edit.steps ]
    return EditRow(
        id=edit.id , kind=edit.kind , about=edit.about , at=to_iso( edit.at ) , state=edit.state ,  # type: ignore[arg-type]
        total=len( states ) , left=edit.left() , made=states.count( queue.MADE ) , refused=states.count( queue.REFUSED ) ,
        error=edit.error , retry_at=to_iso( edit.retry_at ) , stopping=edit.stop_wanted and edit.state == queue.WAITING , undo_of=edit.undo_of , undone_by=edit.undone_by ,
        can_undo=edit.state != queue.WAITING and not edit.undone_by and queue.MADE in states , changes=changes_of( store , edit.user_id , edit.steps ) ,
    )


def me( request: Request ) -> int:
    return actor_from( request ).user.id


def connected( request: Request ) -> youtube_accounts.Account:
    account = youtube_accounts.get_account( get_store( request ) , me( request ) )
    if account is None or account.status != youtube_accounts.STATUS_OK:
        raise Refused( 409 , "connect YouTube on the Connections screen first" )
    return account


def tell( request: Request ) -> None:
    request.app.state.changes.tell( scope_from( request ) or "" , TOPIC )


def start_job( request: Request ) -> None:
    """Now rather than at its next minute."""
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


def submit( request: Request , kind: str , about: str , steps: list[ queue.Step ] , undo_of: str = "" ) -> EditReply:
    connected( request )
    if len( steps ) > queue.MAX_STEPS:
        raise Refused( 409 , f"that is {len( steps )} changes; at most {queue.MAX_STEPS} at once" )
    if not steps:
        return EditReply( edit=None )
    edit = queue.add( get_store( request ) , me( request ) , kind , about , steps , undo_of )
    tell( request )
    start_job( request )
    return EditReply( edit=edit_row( get_store( request ) , edit ) )


def shown_first( request: Request , kind: str , about: str , steps: list[ queue.Step ] , preview: bool , plan: str , why: dict[ str , str ] | None = None ) -> EditReply:
    """A request that needs its plan confirmed."""
    store , name = get_store( request ) , plans.token( steps )
    if preview:
        person = quota.person_key( store.scope , me( request ) )
        return EditReply( edit=None , plan=PlanRow(
            name=name , total=len( steps ) , units=quota.WRITE * len( steps ) , units_left=quota.left_for( manager_from( request ).control , person ) ,
            changes=changes_of( store , me( request ) , steps , why ) ,
        ) )
    if not plan:
        raise Refused( 409 , "ask for a preview first, then send its plan's name" )
    if plan != name:
        raise Refused( 409 , "the playlist has changed since the preview; look at it again" )
    return submit( request , kind , about , steps )


def learn( request: Request , videos: Sequence[ str ] ) -> None:
    """Asks YouTube about the videos the library knows nothing of yet, 1 unit
    for 50. Without an answer they stay unknown."""
    store = get_store( request )
    catalog = Catalog( store )
    known = catalog.videos( videos )
    wanted = [ video for video in dict.fromkeys( videos ) if not ( known.get( video ) or {} ).get( "fetched_at" ) ]
    if not wanted or youtube_accounts.get_account( store , me( request ) ) is None:
        return
    try:
        rows = list( of_person( manager_from( request ).control )( store , me( request ) ).by_id( "videos" , DETAIL_PARTS , wanted ) )
    except ( ApiError , NotConnectedError , oauth.SignInError , quota.QuotaError , web.WebError ):
        return
    named = { row[ "snippet" ][ "channelId" ]: row[ "snippet" ].get( "channelTitle" , "" ) for row in rows if ( row.get( "snippet" ) or {} ).get( "channelId" ) }
    held = catalog.channels( named )
    catalog.note_channels( [ ( channel , title , "" ) for channel , title in named.items() if channel not in held ] )
    # Only those answered for: one that is not YouTube's must not be kept.
    catalog.save_videos( [ row[ "id" ] for row in rows ] , rows )


def playlist_of( request: Request , name: str ) -> owned.Playlist:
    match = owned.playlist_called( get_store( request ) , me( request ) , name )
    if match is None:
        raise Refused( 404 , "no such playlist" )
    return match[ 0 ]


def target_of( request: Request , name: str , title: str ) -> owned.Playlist | None:
    """The playlist named, or None for a new one called title."""
    if bool( name ) == bool( title.strip() ):
        raise Refused( 400 , "name a playlist, or a title for a new one" )
    return playlist_of( request , name ) if name else None


def checked_entries( playlist: owned.Playlist , entries: Sequence[ str ] ) -> None:
    here = { item[ "item" ] for item in playlist.items }
    if any( entry not in here for entry in entries ):
        raise Refused( 409 , "the playlist has changed; load it again" )


# -- playlists ----------------------------------------------------------------


class CreatePlaylist( RequestType , kw_only=True ):
    title: Title
    description: Description = ""
    privacy: Privacy = "private"
    videos: Annotated[ list[ VideoID ] , Meta( max_length=1000 , description="Video ids to put in it, in order." ) ] = []


@route(
    "POST /api/playlists" , summary="Create a playlist" ,
    tag=TAG , errors=( 409 , ) , description="Makes a playlist on YouTube, with videos in it if you name some. Like every edit it is made in the background: GET /api/edits/{edit_id} (get_edit over MCP) says how far it is." ,
    mcp="create_playlist" ,
)
def create_playlist( request: Request , body: CreatePlaylist ) -> EditReply:
    title = body.title.strip()
    return submit( request , "create" , title , plans.create( title , body.description , body.privacy , body.videos ) )


class EditPlaylist( RequestType , kw_only=True ):
    playlist_id: PlaylistID
    title: Title | None = None
    description: Description | None = None
    privacy: Privacy | None = None


@route(
    "POST /api/playlists/{playlist_id}/edit" , summary="Edit a playlist's details" ,
    tag=TAG , errors=( 404 , 409 ) , description="Changes a playlist's title, description or privacy on YouTube. What is not sent stays." ,
    mcp="edit_playlist" ,
)
def edit_playlist( request: Request , body: EditPlaylist ) -> EditReply:
    playlist = playlist_of( request , body.playlist_id )
    sent = { "title": body.title.strip() if body.title else None , "description": body.description , "privacy": body.privacy }
    changes = { name: value for name , value in sent.items() if value is not None and value != getattr( playlist , name ) }
    return submit( request , "edit" , playlist.title , [ { "do": "update" , "playlist": playlist.id , "changes": changes } ] if changes else [] )


class PlaylistPath( RequestType ):
    playlist_id: PlaylistID


@route(
    "POST /api/playlists/{playlist_id}/delete" , summary="Delete a playlist" ,
    tag=TAG , access=SESSION_ONLY , errors=( 404 , 409 ) , description="Deletes a playlist on YouTube. The videos themselves stay. Undoing it makes a new playlist with the same videos, which has another address. Needs a browser session." ,
)
def delete_playlist( request: Request , body: PlaylistPath ) -> EditReply:
    playlist = playlist_of( request , body.playlist_id )
    reply = submit( request , "delete" , playlist.title , [ { "do": "delete" , "playlist": playlist.id } ] )
    audit( request , KIND_ADMIN , "playlist deleted" , { "playlist_id": playlist.id } )
    return reply


# -- the videos in a playlist -------------------------------------------------


class AddVideos( RequestType , kw_only=True ):
    playlist_id: PlaylistID
    videos: Annotated[ list[ VideoID ] , Meta( min_length=1 , max_length=1000 , description="Video ids. One that is in the playlist already is left out." ) ]
    top: Annotated[ bool , Meta( description="Put them at the top, below the pinned ones, rather than at the end." ) ] = False
    where: Annotated[ Literal[ "" , "usual" , "top" , "end" , "sorted" ] , Meta( description="usual: where the app itself puts new videos, at the top of a managed playlist below the pinned ones, or else the end. sorted: where it belongs in the order the playlist is in (GET /api/videos/{video_id}/playlists says which), or as usual when it is in none. Empty: as top says." ) ] = ""


@route(
    "POST /api/playlists/{playlist_id}/videos/add" , summary="Add videos to a playlist" ,
    tag=TAG , errors=( 404 , 409 ) , description="Adds videos to a playlist on YouTube, in the order given." ,
    mcp="add_to_playlist" ,
)
def add_videos( request: Request , body: AddVideos ) -> EditReply:
    playlist = playlist_of( request , body.playlist_id )
    store = get_store( request )
    top = { "": body.top , "top": True , "end": False }.get( body.where )
    if top is None:
        managed = rules.get( store , playlist.user_id , playlist.id )
        top = managed is not None and managed.on
    steps: list[ queue.Step ] = []
    videos = body.videos
    if body.where == "sorted":
        learn( request , videos )
        steps , videos = plans.in_order( store , playlist , videos )
    return submit( request , "add" , playlist.title , [ *steps , *( plans.add( store , playlist , videos , top ) if videos else [] ) ] )


class RemoveVideos( RequestType ):
    playlist_id: PlaylistID
    entries: Entries


@route(
    "POST /api/playlists/{playlist_id}/videos/remove" , summary="Remove videos from a playlist" ,
    tag=TAG , errors=( 404 , 409 ) , description="Takes entries out of a playlist on YouTube." ,
    mcp="remove_from_playlist" ,
)
def remove_videos( request: Request , body: RemoveVideos ) -> EditReply:
    playlist = playlist_of( request , body.playlist_id )
    checked_entries( playlist , body.entries )
    return submit( request , "remove" , playlist.title , plans.remove( playlist , body.entries ) )


class MoveVideos( RequestType ):
    playlist_id: PlaylistID
    entries: Entries
    after: Annotated[ str , Meta( max_length=200 , description="The entry they go below. Empty is the top." ) ]


@route(
    "POST /api/playlists/{playlist_id}/videos/move" , summary="Reorder a playlist's videos" ,
    tag=TAG , errors=( 404 , 409 ) , description="Moves entries, kept together in their order, to another place in the playlist. YouTube allows it only in a playlist whose order is set to manual there." ,
    mcp="move_in_playlist" ,
)
def move_videos( request: Request , body: MoveVideos ) -> EditReply:
    playlist = playlist_of( request , body.playlist_id )
    checked_entries( playlist , [ *body.entries , *( [ body.after ] if body.after else [] ) ] )
    if body.after in body.entries:
        raise Refused( 400 , "after cannot be one of the entries that move" )
    return submit( request , "move" , playlist.title , plans.move( playlist , body.entries , body.after ) )


class SendVideos( RequestType , kw_only=True ):
    playlist_id: PlaylistID
    entries: Entries
    to: Annotated[ str , Meta( max_length=200 , description="The other playlist's id or slug." ) ] = ""
    new_title: NewTitle = ""
    keep: Annotated[ bool , Meta( description="Copy them: they stay here too." ) ] = False


@route(
    "POST /api/playlists/{playlist_id}/videos/send" , summary="Move or copy videos to another playlist" ,
    tag=TAG , errors=( 404 , 409 ) , description="Puts entries in another playlist, or a new one. Each leaves this one only once it is in the other, and none does with keep." ,
    mcp="send_to_playlist" ,
)
def send_videos( request: Request , body: SendVideos ) -> EditReply:
    playlist = playlist_of( request , body.playlist_id )
    target , title = target_of( request , body.to , body.new_title ) , body.new_title.strip()
    checked_entries( playlist , body.entries )
    if target is not None and target.id == playlist.id:
        raise Refused( 400 , "that is the same playlist" )
    steps = plans.send( playlist , plans.picked( playlist , body.entries ) , target , title , body.keep )
    return submit( request , "copy" if body.keep else "send" , f"{playlist.title} → {target.title if target else title}" , steps )


# -- cleaning up --------------------------------------------------------------


class TidyPlaylist( RequestType , kw_only=True ):
    playlist_id: PlaylistID
    what: Annotated[ list[ Literal[ "duplicates" , "gone" , "watched" , "shorts" , "old" ] ] , Meta( min_length=1 , max_length=5 , description="duplicates: second copies. gone: deleted or private videos. watched: seen at least percent. shorts: Shorts. old: added more than days ago." ) ]
    percent: Annotated[ int , Meta( ge=10 , le=100 , description="What counts as watched." ) ] = 90
    days: Annotated[ int , Meta( ge=1 , le=10000 , description="What counts as old." ) ] = 365
    preview: Preview = False
    plan: PlanName = ""


@route(
    "POST /api/playlists/{playlist_id}/tidy" , summary="Clean up a playlist" ,
    tag=TAG , errors=( 404 , 409 ) , description="Takes out the kinds of videos you name. Pinned ones stay. Send it with preview first, then again with the plan's name." ,
    mcp="tidy_playlist" ,
)
def tidy_playlist( request: Request , body: TidyPlaylist ) -> EditReply:
    playlist = playlist_of( request , body.playlist_id )
    steps , why = plans.tidy( get_store( request ) , playlist , body.what , body.percent , body.days )
    return shown_first( request , "tidy" , playlist.title , steps , body.preview , body.plan , why )


class SortPlaylist( RequestType , kw_only=True ):
    playlist_id: PlaylistID
    by: Annotated[ Literal[ "title" , "channel" , "published" , "added" , "duration" , "views" , "watched" , "random" , "reverse" ] , Meta( description="random is a shuffle, reverse turns the order it has now around; neither uses dir." ) ]
    dir: Literal[ "asc" , "desc" ] = "asc"
    seed: Annotated[ int , Meta( ge=0 , le=2147483647 , description="Any number, for random: the same one gives the same order, so send the preview's again." ) ] = 0
    preview: Preview = False
    plan: PlanName = ""


@route(
    "POST /api/playlists/{playlist_id}/sort" , summary="Sort a playlist" ,
    tag=TAG , errors=( 404 , 409 ) , description="Puts a playlist's videos in order on YouTube, with as few moves as it takes. Pinned ones at the top stay there. YouTube allows it only in a playlist whose order is set to manual there. Send it with preview first, then again with the plan's name." ,
    mcp="sort_playlist" ,
)
def sort_playlist( request: Request , body: SortPlaylist ) -> EditReply:
    playlist = playlist_of( request , body.playlist_id )
    steps = plans.sort( get_store( request ) , playlist , body.by , body.dir == "desc" , body.seed )
    return shown_first( request , "sort" , playlist.title , steps , body.preview , body.plan )


class SplitPlaylist( RequestType , kw_only=True ):
    playlist_id: PlaylistID
    by: Annotated[ Literal[ "size" , "channel" ] , Meta( description="size: parts of size videos, in order. channel: one for each channel with at least size videos." ) ]
    size: Annotated[ int , Meta( ge=1 , le=5000 ) ]
    keep: Annotated[ bool , Meta( description="Copy the videos: the playlist stays whole. Otherwise they move, and by size the first part stays where it is." ) ] = True
    preview: Preview = False
    plan: PlanName = ""


@route(
    "POST /api/playlists/{playlist_id}/split" , summary="Split a playlist" ,
    tag=TAG , errors=( 404 , 409 ) , description="Divides a playlist's videos over new ones, which get its title with a number or the channel's name, and its privacy. Send it with preview first, then again with the plan's name." ,
    mcp="split_playlist" ,
)
def split_playlist( request: Request , body: SplitPlaylist ) -> EditReply:
    playlist = playlist_of( request , body.playlist_id )
    steps = plans.split( get_store( request ) , playlist , body.by , body.size , body.keep )
    return shown_first( request , "split" , playlist.title , steps , body.preview , body.plan )


class MergePlaylists( RequestType , kw_only=True ):
    playlists: Annotated[ list[ Annotated[ str , Meta( max_length=200 ) ] ] , Meta( min_length=1 , max_length=50 , description="Ids or slugs of the playlists to take videos from." ) ]
    to: Annotated[ str , Meta( max_length=200 , description="The id or slug of the playlist that gets them." ) ] = ""
    new_title: NewTitle = ""
    privacy: Annotated[ Privacy , Meta( description="For a new playlist." ) ] = "private"
    delete: Annotated[ bool , Meta( description="Delete the others once every video has arrived. Needs a browser session." ) ] = False
    preview: Preview = False
    plan: PlanName = ""


@route(
    "POST /api/playlists/merge" , summary="Merge playlists" ,
    tag=TAG , errors=( 403 , 404 , 409 ) , description="Puts every video of some playlists in one, each once. Send it with preview first, then again with the plan's name." ,
    mcp="merge_playlists" ,
)
def merge_playlists( request: Request , body: MergePlaylists ) -> EditReply:
    if body.delete and actor_from( request ).via_api_key:
        raise Refused( 403 , "deleting playlists needs a browser session" )
    target , title = target_of( request , body.to , body.new_title ) , body.new_title.strip()
    named = [ playlist_of( request , name ) for name in body.playlists ]
    sources = list( { each.id: each for each in named if target is None or each.id != target.id }.values() )
    if not sources:
        raise Refused( 400 , "name another playlist to merge" )
    steps = plans.merge( get_store( request ) , sources , target , title , body.privacy , body.delete )
    return shown_first( request , "merge" , target.title if target else title , steps , body.preview , body.plan )


# -- the log ------------------------------------------------------------------


class EditsReply( Paged ):
    edits: list[ EditRow ]


@route(
    "GET /api/edits" , summary="List your edits" ,
    tag=TAG , description="What you asked to change on YouTube in the last 90 days, newest first: what is waiting, what was made, and what was refused." ,
    mcp="list_edits" , read_only=True ,
)
def list_edits( request: Request , body: Page ) -> EditsReply:
    store = get_store( request )
    page = cut_page( queue.of_person( store , me( request ) ) , body )
    return EditsReply( edits=[ edit_row( store , edit ) for edit in page.pop( "rows" ) ] , **page )


class EditPath( RequestType ):
    edit_id: Annotated[ str , PATH , Meta( pattern=r"^[A-Za-z0-9_-]{1,64}$" , extra={ "error": "edit_id is invalid" } ) ]


def _edit( request: Request , edit_id: str ) -> queue.Edit:
    found = queue.get( get_store( request ) , me( request ) , edit_id )
    if found is None:
        raise Refused( 404 , "no such edit" )
    return found


@route(
    "GET /api/edits/{edit_id}" , summary="Show an edit" ,
    tag=TAG , errors=( 404 , ) , description="How far one edit is, and each of its changes." ,
    mcp="get_edit" , read_only=True ,
)
def get_edit( request: Request , body: EditPath ) -> EditReply:
    return EditReply( edit=edit_row( get_store( request ) , _edit( request , body.edit_id ) ) )


@route(
    "POST /api/edits/{edit_id}/stop" , summary="Stop an edit" ,
    tag=TAG , errors=( 404 , 409 ) , description="Leaves out what an edit has not done yet. What it did stays, and can be undone." ,
    mcp="stop_edit" ,
)
def stop_edit( request: Request , body: EditPath ) -> OkReply:
    if _edit( request , body.edit_id ).state != queue.WAITING:
        raise Refused( 409 , "that edit is finished" )
    queue.ask_stop( get_store( request ) , body.edit_id )
    tell( request )
    start_job( request )
    return OkReply( ok=True )


@route(
    "POST /api/edits/{edit_id}/undo" , summary="Undo an edit" ,
    tag=TAG , errors=( 403 , 404 , 409 ) , description="Puts back what an edit changed, as an edit of its own. A deleted playlist comes back as a new one with the same videos and another address. Undoing the making of a playlist deletes it, which needs a browser session." ,
    mcp="undo_edit" ,
)
def undo_edit( request: Request , body: EditPath ) -> EditReply:
    edit , store = _edit( request , body.edit_id ) , get_store( request )
    if edit.state == queue.WAITING:
        raise Refused( 409 , "stop that edit first" )
    if edit.undone_by:
        raise Refused( 409 , "that was undone already" )
    steps = carry_out.undoing( store , edit )
    if actor_from( request ).via_api_key and any( step[ "do" ] == "delete" for step in steps ):
        raise Refused( 403 , "deleting playlists needs a browser session" )
    return submit( request , "undo" , edit.about , steps , undo_of=edit.id )

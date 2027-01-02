"""The app's own playlists (app/lists/). Only one that is kept in sync changes
anything on YouTube; the playlists there are app/routes/library.py and
app/routes/editing.py."""
from __future__ import annotations

from typing import Annotated , Any , Callable , ClassVar , Literal

import msgspec
from msgspec import Meta
from starlette.requests import Request

from app.apidocs import PATH , QUERY , Reply , route
from app.apidocs import Request as RequestType
from app.core.db import Transaction
from app.core.security import actor_from , manager_from , scope_from
from app.library import history , owned , places , player , watched
from app.library.catalog import Catalog
from app.lists import keeping , linking , schedules , skips
from app.lists import store as lists
from app.lists import together
from app.models import to_iso , youtube_accounts
from app.playlists import apply
from app.playlists.job import of_person as youtube_of
from app.routes.admin import OkReply
from app.routes.editing import connected , learn , start_job
from app.routes.helpers import DateTime , Page , Paged , Refused , cut_page , get_store , run
from app.routes.library import Video , video_row , with_real_titles
from app.routes.places import PlayerChanges , PlayerSettings
from app.youtube import oauth , quota , web
from app.youtube.client import ApiError , NotConnectedError

TAG = "Own playlists"

Kind = Annotated[ Literal[ "daily" , "watch" , "keep" ] , Meta( description="daily: each day's videos leave when the next day's go in, keepers stay. watch: a video leaves once it is watched. keep: nothing leaves by itself." ) ]
Stays = Annotated[ Literal[ "" , "keep" , "watched" , "today" ] , Meta( description="How long this video stays: for good, until it is watched, or for today. Empty: as its playlist does." ) ]
Why = Annotated[ Literal[ "" , "not_now" , "mood" , "seen" , "long" , "dull" , "never" ] , Meta( description="not_now: another time. mood: does not fit here. seen: known already. long: too long. dull: lost interest. never: nothing like this again." ) ]
ListName = Annotated[ str , PATH , Meta( max_length=100 , description="The playlist's id or address, from GET /api/lists (list_own_playlists over MCP)." ) ]
Name = Annotated[ str , Meta( min_length=1 , max_length=150 , pattern=r"\S" , extra={ "error": "a playlist's name must be 1-150 characters" } ) ]
ItemID = Annotated[ str , Meta( pattern=r"^[0-9a-f]{12}$" ) ]
Items = Annotated[ list[ ItemID ] , Meta( min_length=1 , max_length=lists.MAX_ITEMS , description="Item ids, from the items of GET /api/lists/{name} (get_own_playlist over MCP). A video can be in a playlist twice, so each has its own." ) ]
Limit = Annotated[ int , Meta( ge=0 , le=86_400 , description="How many seconds it plays before the next video is on. It keeps its place, and goes on from there the next time. 0: to its end." ) ]
StartAt = Annotated[ int , Meta( ge=0 , le=1_000_000 , description="Where it begins the first time it plays, in seconds. After that it goes on from where it was left, unless end_at is set." ) ]
EndAt = Annotated[ int , Meta( ge=0 , le=1_000_000 , description="Where it stops, in seconds, and the next one plays. Only the part from start_at to here plays, every time, and it counts as watched once that part was. 0: to its end." ) ]
ClockTime = Annotated[ str , Meta( pattern=r"^(([01][0-9]|2[0-3]):[0-5][0-9])?$" , description="A time of day such as 21:00, or empty." ) ]
VideoID = Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" ) ]


def me( request: Request ) -> int:
    return actor_from( request ).user.id


def tell( request: Request ) -> None:
    request.app.state.changes.tell( scope_from( request ) or "" , keeping.TOPIC )


def change( request: Request , name: str , work: Callable[ [ Transaction , lists.OwnList ] , Any ] ) -> tuple[ lists.OwnList , Any ]:
    try:
        done = lists.change( get_store( request ) , me( request ) , name , work )
    except lists.ListError as error:
        raise Refused( 409 , str( error ) ) from None
    if done is None:
        raise Refused( 404 , "no such playlist" )
    tell( request )
    return done


Way = Annotated[ Literal[ "both" , "in" , "out" ] , Meta( description="both: what changes on either side is made on the other. in: what changes on YouTube is made here, and not the other way. out: what changes here is made on YouTube, and not the other way." ) ]


class ListLink( Reply ):
    """The YouTube playlist that one of the app's own is in sync with."""

    api_name: ClassVar[ str ] = "OwnPlaylistLink"
    playlist: Annotated[ str , Meta( description="The YouTube playlist's id." ) ]
    title: str
    way: Way
    paused: Annotated[ Literal[ "" , "missing" , "managed" , "mixed" , "many_here" , "many_there" , "sorted" , "stopped" , "refused" , "full" ] , Meta( description="Why nothing is synced now. missing: YouTube no longer lists it. managed: the app refreshes it every day. mixed: a mix fills this one. many_here, many_there: more than 20 videos and over half would be removed here or on YouTube; POST /api/lists/{name}/sync with anyway goes on. sorted: YouTube sorts it itself, so it has no order of its own. stopped: its edit was stopped. refused: YouTube refused a change. full: a playlist holds at most 5000 videos." ) ]
    removing: Annotated[ int , Meta( description="With many_here or many_there: how many would be removed." ) ]
    waiting: Annotated[ bool , Meta( description="Changes are on their way to YouTube; GET /api/edits has them." ) ]
    checked_at: Annotated[ DateTime | None , Meta( description="When the two were compared last." ) ]


class ListRow( Reply ):
    """One of the app's own playlists."""

    api_name: ClassVar[ str ] = "OwnPlaylist"
    id: str
    name: str
    slug: Annotated[ str , Meta( description="Its address: it plays at /play/{slug}." ) ]
    kind: Kind
    count: int
    seconds: Annotated[ int , Meta( description="How long it is, counting videos whose length is known." ) ]
    today: Annotated[ int , Meta( description="How many leave when the next day's videos go in." ) ]
    current: Annotated[ str , Meta( description="The item playing, or played last. Empty: the first." ) ]
    percent: Annotated[ int , Meta( description="How much has to be played to count as watched." ) ]
    clear_watched: Annotated[ bool , Meta( description="In a daily playlist: today's videos also leave once watched." ) ]
    lock: Annotated[ bool , Meta( description="The player locks once this playlist plays." ) ]
    player: Annotated[ PlayerSettings , Meta( description="The player's settings while it plays. Empty ones: as in GET /api/player (get_player_settings over MCP)." ) ]
    follow: Annotated[ str , Meta( description="The id of the YouTube playlist whose new videos go in here too." ) ]
    link: Annotated[ ListLink | None , Meta( description="What it is in sync with. Null for nothing." ) ]
    mix: Annotated[ bool , Meta( description="The app fills it by itself." ) ]
    updated_at: DateTime | None


def lengths( request: Request , found: list[ lists.OwnList ] ) -> dict[ str , int ]:
    return Catalog( get_store( request ) ).durations( { each[ "video" ] for one in found for each in one.items if not each[ "url" ] } )


def seconds_of( item: lists.Item , known: dict[ str , int ] ) -> int:
    """How long it plays: its part, when it has one."""
    whole = known.get( item[ "video" ] ) or item[ "duration" ]
    end = min( item[ "end_at" ] , whole or item[ "end_at" ] )
    return end - item[ "start_at" ] if end > item[ "start_at" ] else whole


def link_row( link: dict[ str , Any ] ) -> ListLink | None:
    if not link:
        return None
    return ListLink( playlist=link[ "playlist" ] , title=link[ "title" ] , way=link[ "way" ] , paused=link[ "paused" ] , removing=link[ "removing" ] , waiting=bool( link[ "since" ] or link[ "edit" ] ) , checked_at=link[ "checked_at" ] or None )


def list_row( found: lists.OwnList , known: dict[ str , int ] ) -> ListRow:
    return ListRow(
        id=found.id , name=found.name , slug=found.slug , kind=found.kind , count=len( found.items ) , seconds=sum( seconds_of( each , known ) for each in found.items ) ,
        today=sum( 1 for each in found.items if each[ "batch" ] and found.leaves( each ) == lists.STAYS_TODAY ) , current=found.current , percent=found.percent ,
        clear_watched=found.clear_watched , lock=found.lock , player=PlayerSettings( **player.clean( found.player ) ) , follow=found.follow , link=link_row( found.link ) , mix=bool( found.mix ) , updated_at=to_iso( found.updated_at ) ,
    )


class MixReason( Reply ):
    """Why the mix of a playlist chose a video."""

    api_name: ClassVar[ str ] = "MixReason"
    code: Annotated[ Literal[ "new" , "older" , "episode" , "unfinished" , "homepage" , "again" ] , Meta( description="new: a new upload. older: an older one of a channel you watch. episode: the next one of a show. unfinished: begun and left. homepage: from your YouTube homepage. again: watched before." ) ]
    kind: str
    plays: Annotated[ int , Meta( description="Videos of its channel played in the last 90 days." ) ] = 0
    finishes: int = 0
    trend: Annotated[ str , Meta( description="more or less: like videos you tend to add, or to leave out." ) ] = ""
    percent: int = 0
    season: int = 0
    episode: int = 0


class ListItem( Reply ):
    """A video in one of the app's own playlists."""

    api_name: ClassVar[ str ] = "OwnPlaylistItem"
    item: Annotated[ str , Meta( description="Its own id in the playlist." ) ]
    video: Video
    url: Annotated[ str , Meta( description="For a direct link to a sound or video file. Empty for YouTube." ) ]
    stays: Stays
    leaves: Annotated[ Literal[ "keep" , "watched" , "today" ] , Meta( description="What stays comes to, with the playlist's kind." ) ]
    added_at: DateTime
    limit: Limit
    start_at: StartAt
    end_at: EndAt
    from_time: Annotated[ ClockTime , Meta( description="The playlist passes over it before this time of day. Later than to_time: overnight." ) ]
    to_time: Annotated[ ClockTime , Meta( description="The playlist passes over it from this time of day on." ) ]
    queued: Annotated[ bool , Meta( description="Put in by hand to play soon." ) ]
    why: Annotated[ MixReason | None , Meta( description="Null when no mix put it in." ) ]


def reason_of( item: lists.Item ) -> MixReason | None:
    why = item[ "why" ]
    return MixReason( **{ name: value for name , value in why.items() if name in MixReason.__struct_fields__ } ) if why else None


def videos_of( request: Request , items: list[ dict[ str , Any ] ] , playlist: str = "" ) -> dict[ str , Video ]:
    """By video id, from the catalog or else what the item itself says, under
    its real title where it has one. playlist is the id of the one they are
    shown in."""
    store , user_id = get_store( request ) , me( request )
    ids = { each[ "video" ] for each in items }
    known , seen = Catalog( store ).videos( ids ) , watched.of_videos( store , user_id , ids )
    found: dict[ str , Video ] = {}
    for each in items:
        video = each[ "video" ]
        row = known.get( video ) or {
            "id": video , "title": each[ "title" ] , "channel_id": "" , "channel_title": each[ "channel" ] , "published_at": "" , "duration": each[ "duration" ] or None ,
            "kind": history.KIND_VIDEO , "language": "" , "views": None , "likes": None , "gone_at": None ,
        }
        made = video_row( row , seen.get( video ) )
        found[ video ] = msgspec.structs.replace( made , thumbnail="" ) if each[ "url" ] else made
    return with_real_titles( request , found.values() , playlist )


class ListsReply( Paged ):
    lists: list[ ListRow ]


@route(
    "GET /api/lists" , summary="List your own playlists" ,
    tag=TAG , description="The playlists that live in this app, by name. They change nothing on YouTube, but for one that is kept in sync (link); those on YouTube are in GET /api/playlists (list_playlists over MCP)." ,
    mcp="list_own_playlists" , read_only=True ,
)
def list_lists( request: Request , body: Page ) -> ListsReply:
    found = lists.of_person( get_store( request ) , me( request ) )
    known = lengths( request , found )
    page = cut_page( [ list_row( each , known ) for each in found ] , body )
    return ListsReply( lists=page.pop( "rows" ) , **page )


class ShowList( Page , kw_only=True ):
    name: ListName


class ListReply( Paged ):
    playlist: ListRow
    items: list[ ListItem ]


@route(
    "GET /api/lists/{name}" , summary="Show one of your own playlists" ,
    tag=TAG , errors=( 404 , ) , description="A playlist and its videos in order, a page at a time." ,
    mcp="get_own_playlist" , read_only=True ,
)
def get_list( request: Request , body: ShowList ) -> ListReply:
    found = lists.called( get_store( request ) , me( request ) , body.name )
    if found is None:
        raise Refused( 404 , "no such playlist" )
    page = cut_page( found.items , body )
    items = page.pop( "rows" )
    videos = videos_of( request , items , found.id )
    return ListReply( playlist=list_row( found , lengths( request , [ found ] ) ) , items=[
        ListItem( item=each[ "id" ] , video=videos[ each[ "video" ] ] , url=each[ "url" ] , stays=each[ "stays" ] , leaves=found.leaves( each ) , added_at=each[ "added_at" ] , queued=each[ "queued" ] , why=reason_of( each ) , **{ name: each[ name ] for name in lists.TIMING } ) for each in items
    ] , **page )


class OneList( Reply ):
    playlist: ListRow


def one( request: Request , found: lists.OwnList ) -> OneList:
    return OneList( playlist=list_row( found , lengths( request , [ found ] ) ) )


class CreateList( RequestType , kw_only=True ):
    name: Name
    kind: Kind = "keep"
    copy_of: Annotated[ str , Meta( max_length=200 , description="The id or slug of a YouTube playlist whose videos to put in it. In a daily playlist, what was added there in the last 2 days is today's, and the rest are keepers." ) ] = ""


@route(
    "POST /api/lists" , summary="Create a playlist of your own" ,
    tag=TAG , errors=( 404 , 409 ) , description="Makes a playlist in this app, empty or with the videos of one on YouTube. YouTube is not changed." ,
    mcp="create_own_playlist" ,
)
def create_list( request: Request , body: CreateList ) -> OneList:
    store , user_id , name = get_store( request ) , me( request ) , body.name.strip()
    try:
        if body.copy_of:
            match = owned.playlist_called( store , user_id , body.copy_of )
            if match is None:
                raise Refused( 404 , "no such playlist on YouTube" )
            made = keeping.copy_youtube( store , user_id , match[ 0 ] , name , body.kind )
        else:
            with store.transaction() as tx:
                made = lists.create_tx( tx , user_id , name , body.kind )
    except lists.ListError as error:
        raise Refused( 409 , str( error ) ) from None
    tell( request )
    return one( request , made )


class EditList( RequestType , kw_only=True ):
    name: ListName
    title: Annotated[ Name | None , Meta( description="Its new name. The address stays." ) ] = None
    slug: Annotated[ str , Meta( max_length=lists.MAX_SLUG , description="Its new address, like sleep-mix. An icon or bookmark of the old one stops working." ) ] = ""
    kind: Kind | None = None
    percent: Annotated[ int , Meta( ge=10 , le=100 , description="How much has to be played to count as watched." ) ] | None = None
    clear_watched: bool | None = None
    lock: Annotated[ bool | None , Meta( description="Whether the player locks once this playlist plays." ) ] = None
    player: Annotated[ PlayerChanges | None , Meta( description="The player's settings while it plays. An empty one goes back to your own settings." ) ] = None
    follow: Annotated[ str , Meta( max_length=200 , description="A YouTube playlist whose new videos go in here too, by id or slug. Empty stops it." ) ] | None = None


@route(
    "POST /api/lists/{name}/edit" , summary="Change a playlist of your own" ,
    tag=TAG , errors=( 404 , 409 ) , description="Changes its name, address, kind or settings. What is not sent stays." ,
    mcp="edit_own_playlist" ,
)
def edit_list( request: Request , body: EditList ) -> OneList:
    followed = None
    if body.follow:
        match = owned.playlist_called( get_store( request ) , me( request ) , body.follow )
        if match is None:
            raise Refused( 404 , "no such playlist on YouTube" )
        followed = match[ 0 ]

    def work( tx: Transaction , found: lists.OwnList ) -> None:
        if body.title is not None:
            found.name = body.title.strip()
        if body.slug and body.slug != found.slug:
            lists.set_slug_tx( tx , found , body.slug )
        for name in ( "kind" , "percent" , "clear_watched" , "lock" ):
            if getattr( body , name ) is not None:
                setattr( found , name , getattr( body , name ) )
        if body.player is not None:
            found.player = player.merged( found.player , { name: getattr( body.player , name ) for name in player.CHOICES } )
        if body.follow is not None and ( followed.id if followed else "" ) != found.follow:
            # Only what is added there from now on.
            if followed and found.link:
                raise lists.ListError( "this playlist is kept in sync with YouTube; end that first" )
            found.follow = followed.id if followed else ""
            found.followed = [ each[ "item" ] for each in followed.items ] if followed else []

    return one( request , change( request , body.name , work )[ 0 ] )


class ListPath( RequestType ):
    name: ListName


# -- in sync with YouTube -----------------------------------------------------


class LinkList( RequestType , kw_only=True ):
    name: ListName
    playlist: Annotated[ str , Meta( max_length=200 , description="A YouTube playlist, by id or slug. Empty ends it, and both playlists stay as they are." ) ]
    way: Way = "both"
    preview: Annotated[ bool , Meta( description="Only answer what it would do. Changes nothing." ) ] = False


class LinkReply( Reply ):
    playlist: ListRow
    here: Annotated[ int , Meta( description="With preview: videos that would come in here." ) ]
    there: Annotated[ int , Meta( description="With preview: videos that would be added on YouTube." ) ]
    moves: Annotated[ int , Meta( description="With preview: videos that would change places on YouTube." ) ]
    units: Annotated[ int , Meta( description="What that costs of the daily YouTube allowance." ) ]
    units_left: Annotated[ int , Meta( description="What you can still spend today. What does not fit is made on the next days." ) ]


@route(
    "POST /api/lists/{name}/link" , summary="Keep a playlist in sync with YouTube" ,
    tag=TAG , errors=( 404 , 409 ) , description="From then on, what is added, removed or moved is carried over, both ways or one way. It starts by adding what the other side does not have, and removes nothing. After that a video that leaves this playlist by itself, watched or with its day, also leaves YouTube with both and out. Direct links stay here. Changes on YouTube cost 50 units each and are in GET /api/edits, where they can be undone. Ask with preview first." ,
    mcp="link_own_playlist" ,
)
def link_list( request: Request , body: LinkList ) -> LinkReply:
    store , user_id = get_store( request ) , me( request )
    found = lists.called( store , user_id , body.name )
    if found is None:
        raise Refused( 404 , "no such playlist" )
    playlist = None
    if body.playlist:
        connected( request )
        match = owned.playlist_called( store , user_id , body.playlist )
        if match is None:
            raise Refused( 404 , "no such playlist on YouTube" )
        playlist = match[ 0 ]
        try:
            linking.check( store , found , playlist , body.way )
        except lists.ListError as error:
            raise Refused( 409 , str( error ) ) from None
    made = linking.preview( store , found , playlist , body.way ) if playlist else linking.Joined( 0 , 0 , [] )
    if not body.preview:
        def work( _: Transaction , now: lists.OwnList ) -> None:
            now.link = linking.new( playlist , body.way ) if playlist else {}
            if playlist:
                now.follow , now.followed = "" , []

        change( request , found.id , work )
        if playlist:
            send_on( request , linking.run( store , user_id , found.id , now=True ) )
        found = lists.called( store , user_id , found.id ) or found
    return LinkReply(
        playlist=list_row( found , lengths( request , [ found ] ) ) , here=made.here , there=sum( step[ "do" ] == "add" for step in made.steps ) , moves=made.moves ,
        units=quota.WRITE * len( made.steps ) , units_left=quota.left_for( manager_from( request ).control , quota.person_key( store.scope , user_id ) ) ,
    )


def send_on( request: Request , result: linking.Result ) -> None:
    if result.changed:
        tell( request )
    if result.edit is not None:
        start_job( request )


class SyncList( RequestType , kw_only=True ):
    name: ListName
    anyway: Annotated[ bool , Meta( description="Also when many videos would be removed." ) ] = False


@route(
    "POST /api/lists/{name}/sync" , summary="Sync a playlist with YouTube now" ,
    tag=TAG , errors=( 404 , 409 ) , description="Reads its YouTube playlist again and carries over what changed, without waiting for the hourly sync. One that paused goes on." ,
    mcp="sync_own_playlist" ,
)
def sync_list( request: Request , body: SyncList ) -> OneList:
    store , user_id = get_store( request ) , me( request )
    found = lists.called( store , user_id , body.name )
    if found is None:
        raise Refused( 404 , "no such playlist" )
    if not found.link:
        raise Refused( 409 , "this playlist is not in sync with one on YouTube" )
    connected( request )
    where = found.link[ "playlist" ]
    try:
        # What the app has just changed there is newer here than what YouTube
        # may answer.
        if not owned.recently( store , user_id , where ):
            with owned.changing( store , user_id ):
                apply.read_again( store , youtube_of( manager_from( request ).control )( store , user_id ) , user_id , where )
    except apply.ApplyError:
        pass
    except ( quota.QuotaError , oauth.SignInError , NotConnectedError , web.WebError , ApiError ) as error:
        raise Refused( 409 , f"YouTube could not be read, so nothing was changed: {error}" ) from None
    send_on( request , linking.run( store , user_id , found.id , anyway=body.anyway , now=True ) )
    return one( request , lists.called( store , user_id , found.id ) or found )


@route(
    "POST /api/lists/{name}/delete" , summary="Delete a playlist of your own" ,
    tag=TAG , errors=( 404 , ) , description="It can be brought back for 30 days. Its videos keep their history and places." ,
    mcp="delete_own_playlist" ,
)
def delete_list( request: Request , body: ListPath ) -> OkReply:
    if lists.delete( get_store( request ) , me( request ) , body.name ) is None:
        raise Refused( 404 , "no such playlist" )
    tell( request )
    return OkReply( ok=True )


@route(
    "POST /api/lists/{name}/undelete" , summary="Bring back a deleted playlist" ,
    tag=TAG , errors=( 404 , ) , description="By its id, within 30 days." ,
    mcp="undelete_own_playlist" ,
)
def undelete_list( request: Request , body: ListPath ) -> OneList:
    found = lists.undelete( get_store( request ) , me( request ) , body.name )
    if found is None:
        raise Refused( 404 , "no such playlist" )
    tell( request )
    return one( request , found )


# -- the videos in it ---------------------------------------------------------


class NewItem( msgspec.Struct ):
    """A video to add."""

    link: Annotated[ str , Meta( min_length=1 , max_length=2000 , description="A YouTube video's id or link, or a direct https link to a sound or video file." ) ]
    title: Annotated[ str , Meta( max_length=300 , description="For what is not in the library. Worked out when left out." ) ] = ""
    channel: Annotated[ str , Meta( max_length=300 ) ] = ""


class AddItems( RequestType , kw_only=True ):
    name: ListName
    videos: Annotated[ list[ NewItem ] , Meta( min_length=1 , max_length=1000 ) ]
    where: Annotated[ Literal[ "" , "top" , "next" , "queue" , "end" , "sorted" ] , Meta( description="next: right after the one playing. queue: after the one playing and what is queued behind it. sorted: where it belongs in the order the playlist is in (GET /api/videos/{video_id}/playlists says which), or as empty when it is in none. Empty: today's videos before the keepers in a daily playlist, or else the end." ) ] = ""
    stays: Stays = ""
    queued: Annotated[ bool , Meta( description="Only to be played soon, with where next or queue: in a daily playlist these do not count as the new day's videos." ) ] = False


class AddedReply( Reply ):
    playlist: ListRow
    added: Annotated[ list[ str ] , Meta( description="The new items' ids." ) ]
    left: Annotated[ list[ str ] , Meta( description="The items of an earlier day that made room for these. POST /api/lists/{name}/items/restore (restore_to_own_playlist over MCP) puts them back." ) ]


def titles( request: Request , ids: list[ str ] ) -> dict[ str , tuple[ str , str ] ]:
    """(title, channel) from YouTube for videos the library does not have. A
    video goes in without one when YouTube cannot be asked."""
    store , user_id = get_store( request ) , me( request )
    if not ids or youtube_accounts.get_account( store , user_id ) is None:
        return {}
    try:
        rows = list( youtube_of( manager_from( request ).control )( store , user_id ).by_id( "videos" , "snippet" , ids ) )
    except ( ApiError , NotConnectedError , oauth.SignInError , quota.QuotaError , web.WebError ):
        return {}
    return { row[ "id" ]: ( row[ "snippet" ].get( "title" , "" ) , row[ "snippet" ].get( "channelTitle" , "" ) ) for row in rows }


@route(
    "POST /api/lists/{name}/items/add" , summary="Add videos to a playlist of your own" ,
    tag=TAG , errors=( 404 , 409 ) , description="Adds YouTube videos and direct links, in the order given. In a daily playlist the first ones of a new day send the day before's away. The server never opens a direct link; the browser plays it." ,
    mcp="add_to_own_playlist" ,
)
def add_items( request: Request , body: AddItems ) -> AddedReply:
    try:
        read = [ ( each , *lists.read_link( each.link ) ) for each in body.videos ]
    except lists.ListError as error:
        raise Refused( 409 , str( error ) ) from None
    by_order = body.where == keeping.SORTED
    if by_order:
        learn( request , [ video for _ , video , url , _ in read if not url ] )
    known = Catalog( get_store( request ) ).videos( video for _ , video , _ , _ in read )
    asked = titles( request , [ video for each , video , url , _ in read if not url and not each.title and video not in known ] )
    items = []
    for each , video , url , guess in read:
        row , said = known.get( video ) , asked.get( video , ( "" , "" ) )
        items.append( lists.new_item( video , url , each.title or ( row[ "title" ] if row else "" ) or said[ 0 ] or guess , each.channel or ( ( row[ "channel_title" ] or "" ) if row else "" ) or said[ 1 ] , ( row[ "duration" ] or 0 ) if row else 0 , body.stays ) )
    for item in items:
        item[ "queued" ] = body.queued

    def work( tx: Transaction , one: lists.OwnList ) -> list[ lists.Item ]:
        if not by_order:
            return keeping.add_tx( tx , one , items , body.where )
        facts = Catalog( get_store( request ) ).videos( [ *known , *( each[ "video" ] for each in one.items ) ] )
        return keeping.add_sorted_tx( tx , one , items , facts )

    found , left = change( request , body.name , work )
    return AddedReply( playlist=list_row( found , lengths( request , [ found ] ) ) , added=[ each[ "id" ] for each in items ] , left=[ each[ "id" ] for each in left ] )


class SomeItems( RequestType ):
    name: ListName
    items: Items


@route(
    "POST /api/lists/{name}/items/remove" , summary="Remove videos from a playlist of your own" ,
    tag=TAG , errors=( 404 , ) , description="They keep their history and places, and can be put back with restore." ,
    mcp="remove_from_own_playlist" ,
)
def remove_items( request: Request , body: SomeItems ) -> OneList:
    return one( request , change( request , body.name , lambda _ , found: found.take_out( body.items , lists.GONE_HAND ) )[ 0 ] )


@route(
    "POST /api/lists/{name}/items/restore" , summary="Put videos back in a playlist of your own" ,
    tag=TAG , errors=( 404 , ) , description="Puts back what left the playlist, whether by hand or by itself, where it was. The last 300 are kept." ,
    mcp="restore_to_own_playlist" ,
)
def restore_items( request: Request , body: SomeItems ) -> OneList:
    return one( request , change( request , body.name , lambda _ , found: found.put_back( body.items ) )[ 0 ] )


class MoveItems( RequestType , kw_only=True ):
    name: ListName
    items: Items
    after: Annotated[ str , Meta( pattern=r"^([0-9a-f]{12})?$" , description="The item they go after. Empty is the top." ) ] = ""


@route(
    "POST /api/lists/{name}/items/move" , summary="Reorder a playlist of your own" ,
    tag=TAG , errors=( 404 , ) , description="Moves items together, in the order they have." ,
    mcp="move_in_own_playlist" ,
)
def move_items( request: Request , body: MoveItems ) -> OneList:
    return one( request , change( request , body.name , lambda _ , found: found.move( body.items , body.after ) )[ 0 ] )


class MarkItems( RequestType ):
    name: ListName
    items: Items
    stays: Stays


@route(
    "POST /api/lists/{name}/items/stays" , summary="Say how long videos stay" ,
    tag=TAG , errors=( 404 , ) , description="For single videos, whatever the playlist's kind." ,
    mcp="set_own_playlist_stays" ,
)
def mark_items( request: Request , body: MarkItems ) -> OneList:
    def work( tx: Transaction , found: lists.OwnList ) -> None:
        today , wanted = lists.today_tx( tx , found.user_id ) , set( body.items )
        for each in found.items:
            if each[ "id" ] in wanted:
                each[ "stays" ] = body.stays
                if body.stays == lists.STAYS_TODAY:
                    each[ "day" ] = today

    return one( request , change( request , body.name , work )[ 0 ] )


class TimeItems( RequestType , kw_only=True ):
    name: ListName
    items: Items
    limit: Limit = 0
    start_at: StartAt = 0
    end_at: EndAt = 0
    from_time: ClockTime = ""
    to_time: ClockTime = ""


@route(
    "POST /api/lists/{name}/items/timing" , summary="Say how long and when videos play" ,
    tag=TAG , errors=( 404 , ) , description="For single videos in a playlist: a time limit after which the next one plays, where to begin the first time, the part of it to play, and the hours of the day it plays in. What is not sent is cleared." ,
    mcp="set_own_playlist_timing" ,
)
def time_items( request: Request , body: TimeItems ) -> OneList:
    if 0 < body.end_at <= body.start_at:
        raise Refused( 400 , "the end has to come after the start" , field="end_at" )

    def work( _: Transaction , found: lists.OwnList ) -> None:
        wanted = set( body.items )
        for each in found.items:
            if each[ "id" ] in wanted:
                each.update( { name: getattr( body , name ) for name in lists.TIMING } )

    return one( request , change( request , body.name , work )[ 0 ] )


class RenameItem( RequestType ):
    name: ListName
    item: ItemID
    title: Annotated[ str , Meta( min_length=1 , max_length=300 , pattern=r"\S" ) ]


@route(
    "POST /api/lists/{name}/items/rename" , summary="Name a direct link" ,
    tag=TAG , errors=( 404 , 409 ) , description="Changes the title of a direct link in a playlist. A YouTube video keeps the title YouTube gives it." ,
    mcp="rename_own_playlist_item" ,
)
def rename_item( request: Request , body: RenameItem ) -> OneList:
    def work( _: Transaction , found: lists.OwnList ) -> None:
        at = found.index( body.item )
        if at < 0:
            raise Refused( 404 , "no such video in the playlist" )
        if not found.items[ at ][ "url" ]:
            raise Refused( 409 , "only a direct link can be renamed" )
        found.items[ at ][ "title" ] = body.title.strip()

    return one( request , change( request , body.name , work )[ 0 ] )


# -- playing ------------------------------------------------------------------


class PlayingItem( RequestType ):
    name: ListName
    item: Annotated[ str , Meta( pattern=r"^([0-9a-f]{12})?$" , description="Empty: the playlist is over, and begins at its top the next time." ) ]


@route(
    "POST /api/lists/{name}/playing" , summary="Say which video is playing" ,
    tag=TAG , errors=( 404 , ) , description="So the playlist goes on from it on every device." ,
    mcp_http="The player calls this as it goes from one video to the next." ,
)
def playing_item( request: Request , body: PlayingItem ) -> OkReply:
    def work( _: Transaction , found: lists.OwnList ) -> None:
        if not body.item or found.index( body.item ) >= 0:
            found.current = body.item

    # Nobody else's screen has to be drawn again for this.
    if lists.change( get_store( request ) , me( request ) , body.name , work ) is None:
        raise Refused( 404 , "no such playlist" )
    return OkReply( ok=True )


# -- playing on several devices -----------------------------------------------

DeviceID = Annotated[ str , Meta( pattern=r"^[A-Za-z0-9-]{8,64}$" , description="A random name for this open player." ) ]
Label = Annotated[ str , Meta( max_length=40 , description="The kind of device, such as iPad." ) ]


class TogetherReply( Reply ):
    """What your devices that have this playlist open play now."""

    api_name: ClassVar[ str ] = "Together"
    mark: Annotated[ str , Meta( description="Send it with the next wait, which is answered once this is no longer true." ) ]
    version: Annotated[ int , Meta( description="Goes up each time a device does something." ) ]
    item: Annotated[ str , Meta( description="The item that is on. Empty: nothing has played yet." ) ]
    place: Annotated[ float , Meta( description="Where it is at this moment, in seconds." ) ]
    playing: bool
    rate: float
    played: Annotated[ float , Meta( description="How much of its time limit is used up, in seconds." ) ]
    lead: Annotated[ bool , Meta( description="Whether this device is the one the others follow." ) ]
    others: Annotated[ list[ str ] , Meta( description="The other devices." ) ]


def together_reply( room: together.Room , device: str ) -> TogetherReply:
    state = room.now() or together.State( "" , 0 , False , 1 , 0 )
    return TogetherReply(
        mark=room.mark() , version=room.version , item=state.item , place=state.place , playing=state.playing , rate=state.rate , played=state.played ,
        lead=room.leader() == device , others=[ each.label for name , each in room.devices.items() if name != device ] ,
    )


async def room_key( request: Request , name: str ) -> together.Key:
    found = await run( schedules.base_called , get_store( request ) , me( request ) , name )
    if found is None:
        raise Refused( 404 , "no such playlist" )
    return scope_from( request ) or "" , me( request ) , found.id


class WaitTogether( RequestType , kw_only=True ):
    name: ListName
    device: Annotated[ DeviceID , QUERY ] = ""
    label: Annotated[ Label , QUERY ] = ""
    mark: Annotated[ str , QUERY , Meta( max_length=120 , description="From the last answer. Empty: answer at once." ) ] = ""


@route(
    "GET /api/lists/{name}/together" , summary="Hear what your other devices play" ,
    tag=TAG , errors=( 400 , 404 ) , description="Held until another of your devices with this playlist or schedule open does something, for 25 seconds at most." ,
    mcp_http="The player holds this open to stay in step with your other devices." ,
)
async def wait_together( request: Request , body: WaitTogether ) -> TogetherReply:
    if not body.device:
        raise Refused( 400 , "device is missing" )
    key = await room_key( request , body.name )
    room = await request.app.state.together.wait( key , body.device , body.label , body.mark , request.is_disconnected )
    return together_reply( room , body.device )


class SayTogether( RequestType , kw_only=True ):
    name: ListName
    device: DeviceID
    label: Label = ""
    item: ItemID
    place: Annotated[ float , Meta( ge=0 , le=1_000_000 ) ]
    playing: bool
    rate: Annotated[ float , Meta( ge=0.1 , le=16 ) ] = 1
    played: Annotated[ float , Meta( ge=0 , le=1_000_000 ) ] = 0
    slip: Annotated[ bool , Meta( description="It only fell behind, and nobody asked for it. Heard from the leading device alone." ) ] = False


@route(
    "POST /api/lists/{name}/together" , summary="Tell your other devices what this one plays" ,
    tag=TAG , errors=( 404 , ) , description="Your other devices with this playlist open do the same." ,
    mcp_http="Sent by the player when you play, pause, jump or change the video." ,
)
async def say_together( request: Request , body: SayTogether ) -> TogetherReply:
    key = await room_key( request , body.name )
    state = together.State( body.item , body.place , body.playing , body.rate , body.played )
    return together_reply( request.app.state.together.say( key , body.device , body.label , state , body.slip ) , body.device )


class LeaveTogether( RequestType ):
    name: ListName
    device: DeviceID


@route(
    "POST /api/lists/{name}/together/leave" , summary="Stop following your other devices" ,
    tag=TAG , errors=( 404 , ) , description="They go on without this one." ,
    mcp_http="Sent by the player when it is closed." ,
)
async def leave_together( request: Request , body: LeaveTogether ) -> OkReply:
    request.app.state.together.leave( await room_key( request , body.name ) , body.device )
    return OkReply( ok=True )


# -- skipping -----------------------------------------------------------------


class SkipItem( RequestType , kw_only=True ):
    name: ListName
    item: ItemID
    at: Annotated[ float , Meta( ge=0 , le=1_000_000 , description="How far in it was, in seconds." ) ] = 0
    why: Why = ""


@route(
    "POST /api/lists/{name}/skip" , summary="Skip a video" ,
    tag=TAG , errors=( 404 , ) , description="Collects it with the skipped videos (GET /api/skipped, list_skipped over MCP). It leaves a daily or watch playlist, and stays in one that keeps its videos." ,
    mcp="skip_video" ,
)
def skip_item( request: Request , body: SkipItem ) -> OneList:
    def work( _: Transaction , found: lists.OwnList ) -> tuple[ dict[ str , Any ] , bool ]:
        at = found.index( body.item )
        if at < 0:
            raise Refused( 404 , "no such video in the playlist" )
        item = found.items[ at ]
        leaves = found.leaves( item ) != lists.STAYS_KEEP
        if leaves:
            found.take_out( [ body.item ] , lists.GONE_SKIPPED )
        return item , leaves

    found , ( item , left ) = change( request , body.name , work )
    skips.add( get_store( request ) , me( request ) , item , found.id , found.name , body.at , body.why , left )
    return one( request , found )


class Skipped( Reply ):
    """A video you skipped."""

    api_name: ClassVar[ str ] = "Skipped"
    video: Video
    url: str
    why: Why
    times: Annotated[ int , Meta( description="How often you skipped it." ) ]
    place: Annotated[ float , Meta( description="How far in you were, in seconds." ) ]
    list_id: str
    list_name: str
    left: Annotated[ bool , Meta( description="Whether it went out of that playlist." ) ]
    at: DateTime


class SkippedReply( Paged ):
    skipped: list[ Skipped ]


@route(
    "GET /api/skipped" , summary="List skipped videos" ,
    tag=TAG , description="Every video you skipped, newest first." ,
    mcp="list_skipped" , read_only=True ,
)
def list_skipped( request: Request , body: Page ) -> SkippedReply:
    page = cut_page( skips.of_person( get_store( request ) , me( request ) ) , body )
    rows = page.pop( "rows" )
    videos = videos_of( request , rows )
    return SkippedReply( skipped=[
        Skipped( video=videos[ each[ "video" ] ] , **{ name: each[ name ] for name in ( "url" , "why" , "times" , "place" , "list_id" , "list_name" , "left" , "at" ) } ) for each in rows
    ] , **page )


class ExplainSkip( RequestType ):
    video_id: Annotated[ str , PATH , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" ) ]
    why: Why


@route(
    "POST /api/skipped/{video_id}/why" , summary="Say why you skipped a video" ,
    tag=TAG , errors=( 404 , ) , description="The mixes learn from it." ,
    mcp="explain_skip" ,
)
def explain_skip( request: Request , body: ExplainSkip ) -> OkReply:
    if not skips.explain( get_store( request ) , me( request ) , body.video_id , body.why ):
        raise Refused( 404 , "that video was not skipped" )
    tell( request )
    return OkReply( ok=True )


class Unskip( RequestType , kw_only=True ):
    video_id: Annotated[ str , PATH , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" ) ]
    put_back: Annotated[ bool , Meta( description="Also put it back in the playlist it left." ) ] = True


@route(
    "POST /api/skipped/{video_id}/undo" , summary="Take back a skip" ,
    tag=TAG , errors=( 404 , ) , description="The video is no longer counted as skipped, and goes back where it was." ,
    mcp="undo_skip" ,
)
def undo_skip( request: Request , body: Unskip ) -> OkReply:
    store , user_id = get_store( request ) , me( request )
    record = skips.get( store , user_id , body.video_id )
    if record is None:
        raise Refused( 404 , "that video was not skipped" )
    if body.put_back and record[ "left" ]:
        # The playlist may be gone, and the skip can still be taken back.
        lists.change( store , user_id , record[ "list_id" ] , lambda _ , found: found.put_back( [ record[ "item" ] ] ) )
    skips.forget( store , user_id , body.video_id )
    tell( request )
    return OkReply( ok=True )


# -- continue watching --------------------------------------------------------

# A video left sooner than this was only looked at.
STARTED_SECONDS = 30


class Unfinished( Reply ):
    """A video you began here and did not finish."""

    api_name: ClassVar[ str ] = "Unfinished"
    video: Video
    url: str
    spot: Annotated[ float , Meta( description="Where it goes on, in seconds." ) ]
    last_at: DateTime


class UnfinishedReply( Paged ):
    unfinished: list[ Unfinished ]


@route(
    "GET /api/unfinished" , summary="List videos to go on with" ,
    tag=TAG , description="Videos you began in this app's player and did not finish, the last played first, also those that left their playlist. Skipped ones are left out." ,
    mcp="list_unfinished" , read_only=True ,
)
def list_unfinished( request: Request , body: Page ) -> UnfinishedReply:
    store , user_id = get_store( request ) , me( request )
    skipped = { each[ "video" ] for each in skips.of_person( store , user_id ) }
    # Whoever wanted only a part of it is done at the end of that part.
    ends = { item[ "video" ]: item[ "end_at" ] for found in lists.of_person( store , user_id ) for item in [ *( each[ "item" ] for each in found.gone ) , *found.items ] if item[ "end_at" ] }
    page = cut_page( [ each for each in places.everything( store , user_id ) if not each.finished and each.spot >= STARTED_SECONDS and each.video_id not in skipped and each.spot < ends.get( each.video_id , float( "inf" ) ) - places.END_SECONDS ] , body )
    rows = page.pop( "rows" )
    # Its name: from a playlist it is or was in, or else from the history.
    named: dict[ str , dict[ str , Any ] ] = {}
    wanted = { each.video_id for each in rows }
    if wanted:
        for _ , entry in history.entries( store , user_id ):
            if entry[ "video" ] in wanted:
                named.setdefault( entry[ "video" ] , { "video": entry[ "video" ] , "url": "" , "title": entry[ "title" ] , "channel": entry[ "channel" ] , "duration": entry[ "duration" ] } )
        for found in lists.of_person( store , user_id ):
            for item in [ *( each[ "item" ] for each in found.gone ) , *found.items ]:
                if item[ "video" ] in wanted and ( item[ "url" ] or item[ "video" ] not in named ):
                    named[ item[ "video" ] ] = item
    # A link no playlist remembers has no address to play it from.
    playable = [ each for each in rows if not lists.is_link( each.video_id ) or named.get( each.video_id , {} ).get( "url" ) ]
    videos = videos_of( request , [ named.get( each.video_id ) or { "video": each.video_id , "url": "" , "title": "" , "channel": "" , "duration": round( each.duration ) } for each in playable ] )
    return UnfinishedReply( unfinished=[
        Unfinished( video=videos[ each.video_id ] , url=named.get( each.video_id , {} ).get( "url" , "" ) , spot=each.spot , last_at=to_iso( each.last_at ) ) for each in playable
    ] , **page )

"""Reading the library: videos, subscriptions and playlists. Everyone sees only
what their own channel is subscribed to or holds in its playlists."""
from __future__ import annotations

from typing import Annotated , Any , ClassVar , Literal

from msgspec import Meta
from starlette.requests import Request

from app.apidocs import PATH , QUERY , Reply , route
from app.apidocs import Request as RequestType
from app.core.security import actor_from
from app.library import history , owned , watched
from app.library.catalog import Catalog , Filter
from app.models import to_iso
from app.routes.helpers import DateTime , Dir , Limit , Offset , Page , Paged , Refused , cut_page , get_store , match_rows , sorted_page

TAG = "Library"


class Watched( Reply ):
    """How much of a video you have watched, from the browser extension."""

    api_name: ClassVar[ str ] = "Watched"
    seconds: Annotated[ int , Meta( description="Seconds of the video played, counting a part again each time it is played again." ) ]
    percent: Annotated[ int | None , Meta( description="How much of the video has been played at least once, 0 to 100. Null for a live stream, or when there is only an estimate." ) ]
    estimate: Annotated[ int | None , Meta( description="How far into the video you were when you stopped, 0 to 100, from your YouTube history page. Null when it was not there." ) ]
    last_at: DateTime


class Video( Reply ):
    """A video, as YouTube describes it."""

    api_name: ClassVar[ str ] = "Video"
    id: str
    title: str
    channel_id: str
    channel_title: str
    published_at: str
    duration: Annotated[ int | None , Meta( description="Seconds, or null until the details are in." ) ]
    kind: Literal[ "video" , "short" , "live" , "upcoming" ]
    language: str
    views: int | None
    likes: int | None
    thumbnail: str
    gone: Annotated[ bool , Meta( description="It went private or was deleted." ) ]
    watched: Annotated[ Watched | None , Meta( description="Null until the browser extension has seen you play it." ) ]


def video_row( row: dict[ str , Any ] , progress: watched.Progress | None ) -> Video:
    return Video(
        id=row[ "id" ] , title=row[ "title" ] , channel_id=row[ "channel_id" ] , channel_title=row[ "channel_title" ] or "" , published_at=row[ "published_at" ] ,
        duration=row[ "duration" ] , kind=row[ "kind" ] , language=row[ "language" ] , views=row[ "views" ] , likes=row[ "likes" ] ,
        thumbnail=f"https://i.ytimg.com/vi/{row['id']}/mqdefault.jpg" , gone=row[ "gone_at" ] is not None ,
        watched=None if progress is None else Watched( seconds=round( progress.seconds ) , percent=progress.percent if progress.seconds > 0 else None , estimate=progress.estimate , last_at=to_iso( progress.last_at ) ) ,
    )


class ListVideos( RequestType ):
    q: Annotated[ str , QUERY , Meta( max_length=200 , description="Words in the title or description." ) ] = ""
    channel_id: Annotated[ str , QUERY , Meta( description="Only this channel." ) ] = ""
    kind: Annotated[ Literal[ "" , "video" , "short" , "live" , "upcoming" ] , QUERY , Meta( description="Only this kind. Empty is everything but Shorts." ) ] = ""
    min_seconds: Annotated[ int , QUERY , Meta( ge=0 , description="At least this long. 0 is any length." ) ] = 0
    max_seconds: Annotated[ int , QUERY , Meta( ge=0 , description="At most this long. 0 is any length." ) ] = 0
    since: Annotated[ str , QUERY , Meta( pattern=r"^(\d{4}-\d{2}-\d{2})?$" , description="Published on or after this date, as 2026-12-31." , extra={ "error": "since must be a date like 2026-12-31" } ) ] = ""
    sort: Annotated[ Literal[ "published_at" , "duration" , "title" , "views" ] , QUERY ] = "published_at"
    dir: Annotated[ Literal[ "asc" , "desc" ] , QUERY , Meta( description="Default desc." , extra={ "error": "dir must be asc or desc" } ) ] = "desc"
    limit: Limit = 50
    offset: Offset = 0


class VideosReply( Paged ):
    videos: list[ Video ]


@route(
    "GET /api/library/videos" , summary="List videos" ,
    tag=TAG , description="Videos from every channel you subscribe to, newest first, a page at a time. Search covers titles and descriptions." ,
    mcp="list_videos" , read_only=True ,
)
def list_videos( request: Request , body: ListVideos ) -> VideosReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    rows , total = Catalog( store ).search( Filter(
        text=body.q , channels=list( owned.subscriptions( store , user_id ) ) , channel=body.channel_id ,
        kinds=( body.kind , ) if body.kind else ( "video" , "live" , "upcoming" ) ,
        shortest=body.min_seconds or None , longest=body.max_seconds or None , since=body.since ,
        sort=body.sort , descending=body.dir == "desc" , limit=body.limit , offset=body.offset ,
    ) )
    end = body.offset + len( rows )
    seen = watched.of_videos( store , user_id , [ row[ "id" ] for row in rows ] )
    return VideosReply( videos=[ video_row( row , seen.get( row[ "id" ] ) ) for row in rows ] , next=end if end < total else None , total=total )


class Subscription( Reply ):
    """A channel you subscribe to."""

    api_name: ClassVar[ str ] = "Subscription"
    channel_id: str
    title: str
    handle: str
    thumbnail: str
    since: str
    subscribers: int | None
    video_count: int | None
    known: Annotated[ int , Meta( description="How many of its videos are in the library so far." ) ]
    newest: Annotated[ str , Meta( description="When its newest video came out." ) ]


class ListSubscriptions( Page ):
    q: Annotated[ str , QUERY , Meta( description="Keep channels whose name contains this, in any case." ) ] = ""
    sort: Annotated[ Literal[ "title" , "since" , "known" , "newest" ] , QUERY , Meta( description="Field to sort the whole list by. Rows without it go last." ) ] = "title"
    dir: Dir = ""  # type: ignore[assignment]


class SubscriptionsReply( Paged ):
    subscriptions: list[ Subscription ]


@route(
    "GET /api/subscriptions" , summary="List subscriptions" ,
    tag=TAG , description="Every channel you subscribe to, a page at a time, with its newest upload and how many of its videos are in the library." ,
    mcp="list_subscriptions" , read_only=True ,
)
def list_subscriptions( request: Request , body: ListSubscriptions ) -> SubscriptionsReply:
    store = get_store( request )
    subscribed = owned.subscriptions( store , actor_from( request ).user.id )
    rows = [
        Subscription(
            channel_id=channel , title=row[ "title" ] , handle=row[ "handle" ] , thumbnail=row[ "thumbnail" ] , since=subscribed[ channel ][ "since" ] ,
            subscribers=row[ "subscribers" ] , video_count=row[ "video_count" ] , known=row[ "known" ] , newest=row[ "newest" ] or "" ,
        ) for channel , row in Catalog( store ).channels( subscribed ).items()
    ]
    page = sorted_page( match_rows( rows , body.q , "title" ) , body.sort , body.dir , body )
    return SubscriptionsReply( subscriptions=page.pop( "rows" ) , **page )


class PlaylistRow( Reply ):
    """One of your YouTube playlists."""

    api_name: ClassVar[ str ] = "Playlist"
    id: str
    slug: Annotated[ str , Meta( description="Its name in a web address: its page is /playlists/{slug}. Made from the title, so renaming the playlist changes it." ) ]
    title: str
    description: str
    privacy: str
    thumbnail: str
    count: int
    synced_at: DateTime | None


class PlaylistsReply( Paged ):
    playlists: list[ PlaylistRow ]


def playlist_row( found: owned.Playlist , slug: str ) -> PlaylistRow:
    return PlaylistRow(
        id=found.id , slug=slug , title=found.title , description=found.description , privacy=found.privacy , thumbnail=found.thumbnail ,
        count=len( found.items ) , synced_at=to_iso( found.synced_at ) ,
    )


@route(
    "GET /api/playlists" , summary="List playlists" ,
    tag=TAG , description="Your YouTube playlists, a page at a time, as of the last sync. YouTube keeps Watch Later and History out of its API, so they are not here; your history, from Google Takeout and the browser extension, is in GET /api/history (list_history over MCP)." ,
    mcp="list_playlists" , read_only=True ,
)
def list_playlists( request: Request , body: Page ) -> PlaylistsReply:
    found = owned.playlists( get_store( request ) , actor_from( request ).user.id )
    slugs = owned.slugs( found )
    page = cut_page( [ playlist_row( each , slugs[ each.id ] ) for each in found ] , body )
    return PlaylistsReply( playlists=page.pop( "rows" ) , **page )


class PlaylistVideos( Page , kw_only=True ):
    playlist_id: Annotated[ str , PATH , Meta( description="The playlist's id or slug, from GET /api/playlists (list_playlists over MCP)." ) ]


class PlaylistReply( Paged ):
    playlist: PlaylistRow
    seconds: Annotated[ int , Meta( description="How long the whole playlist is, counting videos whose length is known." ) ]
    watched_seconds: Annotated[ int , Meta( description="How much of that you have watched at least once. A video with only an estimate counts by its estimate." ) ]
    watched_estimated: Annotated[ bool , Meta( description="Whether watched_seconds has any estimate in it." ) ]
    videos: list[ Video ]


@route(
    "GET /api/playlists/{playlist_id}" , summary="Show a playlist" ,
    tag=TAG , errors=( 404 , ) , description="A playlist and its videos in order, a page at a time." ,
    mcp="get_playlist" , read_only=True ,
)
def get_playlist( request: Request , body: PlaylistVideos ) -> PlaylistReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    match = owned.playlist_called( store , user_id , body.playlist_id )
    if match is None:
        raise Refused( 404 , "no such playlist" )
    found , slug = match
    known = Catalog( store ).videos( item[ "video" ] for item in found.items )
    seen = watched.of_videos( store , user_id , known )
    rows = [ video_row( known[ item[ "video" ] ] , seen.get( item[ "video" ] ) ) for item in found.items if item[ "video" ] in known ]
    page = cut_page( rows , body )
    measured = sum( seen[ row.id ].covered for row in rows if row.id in seen )
    guessed = sum( ( row.duration or 0 ) * ( seen[ row.id ].estimate or 0 ) / 100 for row in rows if row.id in seen and seen[ row.id ].seconds == 0 )
    return PlaylistReply( playlist=playlist_row( found , slug ) , seconds=sum( row.duration or 0 for row in rows ) , watched_seconds=round( measured + guessed ) , watched_estimated=guessed > 0 , videos=page.pop( "rows" ) , **page )


class ListHistory( RequestType ):
    q: Annotated[ str , QUERY , Meta( max_length=200 , description="Keep videos whose title or channel contains this, in any case." ) ] = ""
    kind: Annotated[ Literal[ "" , "video" , "short" ] , QUERY , Meta( description="Only this kind. Empty is everything." ) ] = ""
    since: Annotated[ str , QUERY , Meta( pattern=r"^(\d{4}-\d{2}-\d{2})?$" , description="Watched on or after this day, as 2026-12-31." , extra={ "error": "since must be a date like 2026-12-31" } ) ] = ""
    until: Annotated[ str , QUERY , Meta( pattern=r"^(\d{4}-\d{2}-\d{2})?$" , description="Watched on or before this day, as 2026-12-31." , extra={ "error": "until must be a date like 2026-12-31" } ) ] = ""
    limit: Limit = 50
    offset: Offset = 0


class HistoryEntry( Reply ):
    """A video on a day you watched it."""

    api_name: ClassVar[ str ] = "HistoryEntry"
    day: Annotated[ str , Meta( description="As 2026-12-31, where you were." ) ]
    plays: Annotated[ list[ DateTime ] , Meta( description="Each time you started it that day, earliest first. Empty when only the day is known: the times come from a Google Takeout file, or from playing it in a browser with the extension." ) ]
    video: Video


class HistoryReply( Paged ):
    entries: list[ HistoryEntry ]


def history_video( entry: history.Entry , known: dict[ str , Any ] | None , progress: watched.Progress | None ) -> Video:
    """From the catalog where it has the video, or else what the history page
    said about it."""
    row = known or {
        "id": entry[ "video" ] , "title": "" , "channel_id": "" , "channel_title": "" , "published_at": "" , "duration": None ,
        "kind": "" , "language": "" , "views": None , "likes": None , "gone_at": None ,
    }
    return video_row( {
        **row , "title": row[ "title" ] or entry[ "title" ] , "channel_id": row[ "channel_id" ] or entry[ "channel_id" ] , "channel_title": row[ "channel_title" ] or entry[ "channel" ] ,
        "duration": row[ "duration" ] or entry[ "duration" ] or None , "kind": history.KIND_SHORT if entry[ "kind" ] == history.KIND_SHORT else row[ "kind" ] or history.KIND_VIDEO ,
    } , progress )


@route(
    "GET /api/history" , summary="List the watch history" ,
    tag=TAG , description="What you watched on YouTube, newest first, a page at a time, from your Google Takeout file and from the browser extension, which reads your YouTube history page and sees what you play. A video is there once for each day you watched it, with the time of each playing that is known. Its watched field says how far you got, over all days." ,
    mcp="list_history" , read_only=True ,
)
def list_history( request: Request , body: ListHistory ) -> HistoryReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    catalog , wanted = Catalog( store ) , body.q.strip().lower()
    found = history.entries( store , user_id , body.since , body.until )
    if wanted or body.kind:
        known = catalog.videos( { entry[ "video" ] for _ , entry in found } )

        def matches( entry: history.Entry ) -> bool:
            video = history_video( entry , known.get( entry[ "video" ] ) , None )
            return ( not body.kind or ( video.kind == history.KIND_SHORT ) == ( body.kind == history.KIND_SHORT ) ) and ( wanted in video.title.lower() or wanted in video.channel_title.lower() )

        found = [ each for each in found if matches( each[ 1 ] ) ]
    total , end = len( found ) , body.offset + body.limit
    found = found[ body.offset:end ]
    videos = { entry[ "video" ] for _ , entry in found }
    known , seen = catalog.videos( videos ) , watched.of_videos( store , user_id , videos )
    return HistoryReply(
        entries=[ HistoryEntry( day=day , plays=entry[ "plays" ] , video=history_video( entry , known.get( entry[ "video" ] ) , seen.get( entry[ "video" ] ) ) ) for day , entry in found ] ,
        next=end if end < total else None , total=total ,
    )

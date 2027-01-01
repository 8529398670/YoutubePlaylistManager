"""Reading the library: videos, subscriptions and playlists. Everyone sees only
what their own channel is subscribed to or holds in its playlists."""
from __future__ import annotations

from collections import Counter
from datetime import UTC , datetime , timedelta
from typing import Annotated , Any , ClassVar , Iterable , Literal
from urllib.parse import quote , urlencode

import msgspec
from msgspec import Meta
from starlette.requests import Request

from app.apidocs import PATH , QUERY , Reply , route
from app.apidocs import Request as RequestType
from app.core.security import actor_from , manager_from
from app.library import history , insights , owned , watched
from app.library.catalog import Catalog , Filter
from app.lists import store as lists
from app.models import to_iso
from app.playlists import rules
from app.titles import setup
from app.titles import store as titles
from app.routes.helpers import DateTime , Dir , Limit , Offset , Page , Paged , Refused , cut_page , get_store , match_rows , sorted_page

TAG = "Library"


class Watched( Reply ):
    """How much of a video you have watched, from the browser extension."""

    api_name: ClassVar[ str ] = "Watched"
    seconds: Annotated[ int , Meta( description="Seconds of the video played, counting a part again each time it is played again." ) ]
    percent: Annotated[ int | None , Meta( description="How much of the video has been played at least once, 0 to 100. Null for a live stream, or when there is only an estimate." ) ]
    estimate: Annotated[ int | None , Meta( description="How far into the video you were when you stopped, 0 to 100, from your YouTube history page. Null when it was not there." ) ]
    last_at: DateTime


class RealTitle( Reply ):
    """What a film or TV episode is really called, and where to read about
    it."""

    api_name: ClassVar[ str ] = "RealTitle"
    name: Annotated[ str , Meta( description="The film's or the show's name." ) ]
    year: Annotated[ int , Meta( description="0 when it is not known." ) ]
    kind: Annotated[ str , Meta( description="movie, show or episode. Empty for a title typed by hand that no database has." ) ]
    season: int
    number: int
    episode_name: str
    youtube_title: Annotated[ str , Meta( description="What the uploader called the video." ) ]
    by: Annotated[ Literal[ "text" , "comments" , "ai" , "you" ] , Meta( description="text: from the video's own title and description. comments: from its comments. ai: an AI named it and a database agreed. you: you typed it." ) ]
    imdb: Annotated[ str , Meta( description="Its IMDb page, or empty." ) ]
    parents_guide: Annotated[ str , Meta( description="Its parents guide on IMDb, or empty." ) ]
    apple_tv: Annotated[ str , Meta( description="Its page on Apple TV, or empty when it is not known to be there." ) ]
    wikipedia: Annotated[ str , Meta( description="Its Wikipedia page, or a search for it." ) ]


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
    url: Annotated[ str , Meta( description="In your history, the address of a direct link. Empty for a video on YouTube, and for a link that no playlist remembers." ) ] = ""
    real: Annotated[ RealTitle | None , Meta( description="Set when title is the real title of a film or TV episode, and not what the uploader called it." ) ] = None


def video_row( row: dict[ str , Any ] , progress: watched.Progress | None ) -> Video:
    return Video(
        id=row[ "id" ] , title=row[ "title" ] , channel_id=row[ "channel_id" ] , channel_title=row[ "channel_title" ] or "" , published_at=row[ "published_at" ] ,
        duration=row[ "duration" ] , kind=row[ "kind" ] , language=row[ "language" ] , views=row[ "views" ] , likes=row[ "likes" ] ,
        thumbnail=f"https://i.ytimg.com/vi/{row['id']}/mqdefault.jpg" , gone=row[ "gone_at" ] is not None ,
        watched=None if progress is None else Watched( seconds=round( progress.seconds ) , percent=progress.percent if progress.seconds > 0 else None , estimate=progress.estimate , last_at=to_iso( progress.last_at ) ) ,
    )


def real_title( record: dict[ str , Any ] , youtube_title: str ) -> RealTitle:
    name , ident = record[ "name" ] , record.get( "imdb_id" ) or ""
    imdb = f"https://www.imdb.com/title/{ident}/" if ident else ""
    if record.get( "wiki" ):
        wikipedia = "https://en.wikipedia.org/wiki/" + quote( record[ "wiki" ] )
    else:
        wikipedia = "https://en.wikipedia.org/w/index.php?" + urlencode( { "search": f"{name} {record.get( 'year' ) or ''} {'TV series' if record.get( 'kind' ) == 'show' else 'film'}".replace( "  " , " " ) } )
    return RealTitle(
        name=name , year=record.get( "year" ) or 0 , kind=record.get( "kind" ) or "" , season=record.get( "season" ) or 0 , number=record.get( "number" ) or 0 , episode_name=record.get( "episode_name" ) or "" ,
        youtube_title=youtube_title , by=record[ "by" ] , imdb=imdb , parents_guide=imdb + "parentalguide" if imdb else "" ,
        apple_tv=f"https://tv.apple.com/us/{record[ 'apple' ]}" if record.get( "apple" ) else "" , wikipedia=wikipedia ,
    )


def with_real_titles[ Row: Any ]( request: Request , videos: Iterable[ Row ] , playlist: str = "" ) -> dict[ str , Row ]:
    """By id, each video (a reply with id, title and real) under its real
    title where it has one. playlist is the id of the one they are shown in,
    which can have them off."""
    held = { video.id: video for video in videos }
    found = titles.shown_for( get_store( request ) , actor_from( request ).user.id , held , playlist )
    if found:
        style = setup.of_person( manager_from( request ).control , get_store( request ) , actor_from( request ).user.id ).value( "format" )
        for video , record in found.items():
            held[ video ] = msgspec.structs.replace( held[ video ] , title=titles.text_of( record , style ) , real=real_title( record , held[ video ].title ) )
    return held


class ListVideos( RequestType ):
    q: Annotated[ str , QUERY , Meta( max_length=200 , description="Words in the title or description." ) ] = ""
    channel_id: Annotated[ str , QUERY , Meta( description="Only this channel." ) ] = ""
    kind: Annotated[ Literal[ "" , "video" , "short" , "live" , "upcoming" ] , QUERY , Meta( description="Only this kind. Empty is everything but Shorts." ) ] = ""
    min_seconds: Annotated[ int , QUERY , Meta( ge=0 , description="At least this long. 0 is any length." ) ] = 0
    max_seconds: Annotated[ int , QUERY , Meta( ge=0 , description="At most this long. 0 is any length." ) ] = 0
    since: Annotated[ str , QUERY , Meta( pattern=r"^(\d{4}-\d{2}-\d{2})?$" , description="Published on or after this date, as 2026-12-31." , extra={ "error": "since must be a date like 2026-12-31" } ) ] = ""
    until: Annotated[ str , QUERY , Meta( pattern=r"^(\d{4}-\d{2}-\d{2})?$" , description="Published on or before this date, as 2026-12-31." , extra={ "error": "until must be a date like 2026-12-31" } ) ] = ""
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
        shortest=body.min_seconds or None , longest=body.max_seconds or None , since=body.since , until=body.until ,
        sort=body.sort , descending=body.dir == "desc" , limit=body.limit , offset=body.offset ,
    ) )
    end = body.offset + len( rows )
    seen = watched.of_videos( store , user_id , [ row[ "id" ] for row in rows ] )
    videos = with_real_titles( request , [ video_row( row , seen.get( row[ "id" ] ) ) for row in rows ] )
    return VideosReply( videos=[ videos[ row[ "id" ] ] for row in rows ] , next=end if end < total else None , total=total )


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
    plays: Annotated[ int , Meta( description="How many of its videos your watch history has in the last 90 days, each day once." ) ]
    last_played: Annotated[ str , Meta( description="The last day you watched one, as 2026-12-31. Empty when your history has none." ) ]


class ListSubscriptions( Page ):
    q: Annotated[ str , QUERY , Meta( description="Keep channels whose name contains this, in any case." ) ] = ""
    sort: Annotated[ Literal[ "title" , "since" , "known" , "newest" , "plays" , "last_played" ] , QUERY , Meta( description="Field to sort the whole list by. Rows without it go last." ) ] = "title"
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
    user_id = actor_from( request ).user.id
    subscribed , played = owned.subscriptions( store , user_id ) , insights.per_channel( store , user_id )
    rows = [
        Subscription(
            channel_id=channel , title=row[ "title" ] , handle=row[ "handle" ] , thumbnail=row[ "thumbnail" ] , since=subscribed[ channel ][ "since" ] ,
            subscribers=row[ "subscribers" ] , video_count=row[ "video_count" ] , known=row[ "known" ] , newest=row[ "newest" ] or "" ,
            plays=played.get( channel , ( 0 , "" ) )[ 0 ] , last_played=played.get( channel , ( 0 , "" ) )[ 1 ] ,
        ) for channel , row in Catalog( store ).channels( subscribed ).items()
    ]
    page = sorted_page( match_rows( rows , body.q , "title" ) , body.sort , body.dir , body )
    return SubscriptionsReply( subscriptions=page.pop( "rows" ) , **page )


class PlaylistRow( Reply ):
    """One of your YouTube playlists."""

    api_name: ClassVar[ str ] = "Playlist"
    id: str
    slug: Annotated[ str , Meta( description="Its name in a web address: its page is /youtube-playlists/{slug}. Made from the title, so renaming the playlist changes it." ) ]
    title: str
    description: str
    privacy: str
    thumbnail: str
    count: int
    synced_at: DateTime | None
    managed: Annotated[ bool , Meta( description="Whether the app refreshes it every day: see GET /api/managed (list_managed over MCP)." ) ]
    refresh_at: Annotated[ DateTime | None , Meta( description="When it is next refreshed. Null when it is not managed, or waits for you to approve something." ) ]


class PlaylistsReply( Paged ):
    playlists: list[ PlaylistRow ]


def playlist_row( found: owned.Playlist , slug: str , managed: rules.Managed | None = None ) -> PlaylistRow:
    return PlaylistRow(
        id=found.id , slug=slug , title=found.title , description=found.description , privacy=found.privacy , thumbnail=found.thumbnail ,
        count=len( found.items ) , synced_at=to_iso( found.synced_at ) ,
        managed=managed is not None , refresh_at=to_iso( managed.next_at() ) if managed is not None else None ,
    )


@route(
    "GET /api/playlists" , summary="List playlists" ,
    tag=TAG , description="Your YouTube playlists, a page at a time, as of the last sync. YouTube keeps Watch Later and History out of its API, so they are not here; your history, from Google Takeout and the browser extension, is in GET /api/history (list_history over MCP)." ,
    mcp="list_playlists" , read_only=True ,
)
def list_playlists( request: Request , body: Page ) -> PlaylistsReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    found = owned.playlists( store , user_id )
    managed = { each.playlist_id: each for each in rules.of_person( store , user_id ) }
    slugs = owned.slugs( found )
    page = cut_page( [ playlist_row( each , slugs[ each.id ] , managed.get( each.id ) ) for each in found ] , body )
    return PlaylistsReply( playlists=page.pop( "rows" ) , **page )


class PlaylistVideos( Page , kw_only=True ):
    playlist_id: Annotated[ str , PATH , Meta( description="The playlist's id or slug, from GET /api/playlists (list_playlists over MCP)." ) ]


class PlaylistReply( Paged ):
    playlist: PlaylistRow
    seconds: Annotated[ int , Meta( description="How long the whole playlist is, counting videos whose length is known." ) ]
    watched_seconds: Annotated[ int , Meta( description="How much of that you have watched at least once. A video with only an estimate counts by its estimate." ) ]
    watched_estimated: Annotated[ bool , Meta( description="Whether watched_seconds has any estimate in it." ) ]
    videos: list[ Video ]
    entries: Annotated[ list[ str ] , Meta( description="The id of each video's entry in the playlist, in the order of videos: what the editing routes take." ) ]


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
    entries = cut_page( [ item[ "item" ] for item in found.items if item[ "video" ] in known ] , body )[ "rows" ]
    shown = page.pop( "rows" )
    real = with_real_titles( request , shown , found.id )
    videos = [ real[ each.id ] for each in shown ]
    return PlaylistReply( entries=entries , playlist=playlist_row( found , slug , next( ( each for each in rules.of_person( store , user_id ) if each.playlist_id == found.id ) , None ) ) , seconds=sum( row.duration or 0 for row in rows ) , watched_seconds=round( measured + guessed ) , watched_estimated=guessed > 0 , videos=videos , **page )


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


def history_video( entry: history.Entry , known: dict[ str , Any ] | None , progress: watched.Progress | None , links: dict[ str , str ] ) -> Video:
    """From the catalog where it has the video, or else what the history page
    said about it."""
    row = known or {
        "id": entry[ "video" ] , "title": "" , "channel_id": "" , "channel_title": "" , "published_at": "" , "duration": None ,
        "kind": "" , "language": "" , "views": None , "likes": None , "gone_at": None ,
    }
    video = video_row( {
        **row , "title": row[ "title" ] or entry[ "title" ] , "channel_id": row[ "channel_id" ] or entry[ "channel_id" ] , "channel_title": row[ "channel_title" ] or entry[ "channel" ] ,
        "duration": row[ "duration" ] or entry[ "duration" ] or None , "kind": history.KIND_SHORT if entry[ "kind" ] == history.KIND_SHORT else row[ "kind" ] or history.KIND_VIDEO ,
    } , progress )
    return msgspec.structs.replace( video , thumbnail="" , url=links.get( video.id , "" ) ) if lists.is_link( video.id ) else video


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
            video = history_video( entry , known.get( entry[ "video" ] ) , None , {} )
            return ( not body.kind or ( video.kind == history.KIND_SHORT ) == ( body.kind == history.KIND_SHORT ) ) and ( wanted in video.title.lower() or wanted in video.channel_title.lower() )

        found = [ each for each in found if matches( each[ 1 ] ) ]
    total , end = len( found ) , body.offset + body.limit
    found = found[ body.offset:end ]
    videos = { entry[ "video" ] for _ , entry in found }
    known , seen , links = catalog.videos( videos ) , watched.of_videos( store , user_id , videos ) , lists.links( store , user_id , videos )
    rows = [ history_video( entry , known.get( entry[ "video" ] ) , seen.get( entry[ "video" ] ) , links ) for _ , entry in found ]
    real = with_real_titles( request , rows )
    return HistoryReply(
        entries=[ HistoryEntry( day=day , plays=entry[ "plays" ] , video=real[ row.id ] ) for ( day , entry ) , row in zip( found , rows , strict=True ) ] ,
        next=end if end < total else None , total=total ,
    )

def _history_found( request: Request , since: str , until: str ) -> tuple[ Any , int , list[ tuple[ str , history.Entry ] ] , dict[ str , Any ] , dict[ str , watched.Progress ] ]:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    found = history.entries( store , user_id , since , until )
    videos = { entry[ "video" ] for _ , entry in found }
    return store , user_id , found , Catalog( store ).videos( videos ) , watched.of_videos( store , user_id , videos )


def _filtered( found: list[ tuple[ str , history.Entry ] ] , known: dict[ str , Any ] , progress: dict[ str , watched.Progress ] , q: str , kind: str ) -> tuple[ list[ tuple[ str , history.Entry ] ] , dict[ str , insights.VideoStats ] ]:
    videos = insights.per_video( found , known , progress )
    wanted = q.strip().lower()
    if wanted or kind:
        videos = { key: stats for key , stats in videos.items() if insights.matches( stats , wanted , kind ) }
        found = [ each for each in found if each[ 1 ][ "video" ] in videos ]
    return found , videos


class ListHistoryVideos( RequestType ):
    q: Annotated[ str , QUERY , Meta( max_length=200 , description="Keep videos whose title or channel contains this, in any case." ) ] = ""
    kind: Annotated[ Literal[ "" , "video" , "short" ] , QUERY , Meta( description="Only this kind. Empty is everything." ) ] = ""
    since: Annotated[ str , QUERY , Meta( pattern=r"^(\d{4}-\d{2}-\d{2})?$" , description="Count playings on or after this day, as 2026-12-31." , extra={ "error": "since must be a date like 2026-12-31" } ) ] = ""
    until: Annotated[ str , QUERY , Meta( pattern=r"^(\d{4}-\d{2}-\d{2})?$" , description="Count playings on or before this day, as 2026-12-31." , extra={ "error": "until must be a date like 2026-12-31" } ) ] = ""
    sort: Annotated[ Literal[ "plays" , "last" , "first" , "days" , "watch_time" , "title" ] , QUERY , Meta( description="plays (the default), last or first watched, days watched on, watch_time, or title." ) ] = "plays"
    dir: Annotated[ Literal[ "" , "asc" , "desc" ] , QUERY , Meta( description="Default desc, and asc for title." , extra={ "error": "dir must be asc or desc" } ) ] = ""
    limit: Limit = 50
    offset: Offset = 0


class HistoryVideo( Reply ):
    """A video over every day you watched it."""

    api_name: ClassVar[ str ] = "HistoryVideo"
    video: Video
    plays: Annotated[ int , Meta( description="How many times you played it. A day with no known times counts once." ) ]
    days: Annotated[ int , Meta( description="How many days you watched it on." ) ]
    first: Annotated[ str , Meta( description="When you first played it: a time, or a day as 2026-12-31 when only the day is known." ) ]
    last: Annotated[ str , Meta( description="When you last played it, the same way." ) ]
    watch_seconds: Annotated[ int , Meta( description="Time spent on it over all playings: measured by the browser extension when measured is true, otherwise each playing counted to its estimate, or whole." ) ]
    measured: bool


class HistoryVideosReply( Paged ):
    videos: list[ HistoryVideo ]


def history_video_row( stats: insights.VideoStats , entry: history.Entry , known: dict[ str , Any ] | None , progress: watched.Progress | None , links: dict[ str , str ] ) -> HistoryVideo:
    return HistoryVideo(
        video=history_video( entry , known , progress , links ) , plays=stats.plays , days=len( stats.days ) , first=stats.first , last=stats.last ,
        watch_seconds=round( stats.watch_seconds ) , measured=stats.measured ,
    )


def with_real_history( request: Request , rows: list[ HistoryVideo ] ) -> list[ HistoryVideo ]:
    real = with_real_titles( request , [ row.video for row in rows ] )
    return [ msgspec.structs.replace( row , video=real[ row.video.id ] ) for row in rows ]


@route(
    "GET /api/history/videos" , summary="List watched videos with their counts" ,
    tag=TAG , description="Each video in your watch history once, with how many times and on how many days you watched it, when first and last, and the time spent on it. Sorted by plays, most first, unless sort says otherwise. since and until count only the playings in those days." ,
    mcp="list_history_videos" , read_only=True ,
)
def list_history_videos( request: Request , body: ListHistoryVideos ) -> HistoryVideosReply:
    store , user_id , found , known , progress = _history_found( request , body.since , body.until )
    found , videos = _filtered( found , known , progress , body.q , body.kind )
    links = lists.links( store , user_id , videos )
    descending = body.dir == "desc" or ( not body.dir and body.sort != "title" )
    rows = insights.sort( videos.values() , body.sort , descending )
    total , end = len( rows ) , body.offset + body.limit
    latest = {}
    for _ , entry in found:
        latest.setdefault( entry[ "video" ] , entry )
    return HistoryVideosReply(
        videos=with_real_history( request , [ history_video_row( stats , latest[ stats.video ] , known.get( stats.video ) , progress.get( stats.video ) , links ) for stats in rows[ body.offset:end ] ] ) ,
        next=end if end < total else None , total=total ,
    )


class HistoryVideoPath( RequestType ):
    video_id: Annotated[ str , PATH , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" , description="The video's id." , extra={ "error": "video_id is not a video id" } ) ]


class Playing( Reply ):
    api_name: ClassVar[ str ] = "Playing"
    day: str
    at: Annotated[ DateTime | None , Meta( description="When it started; null when only the day is known." ) ]


class MonthCount( Reply ):
    api_name: ClassVar[ str ] = "MonthCount"
    month: Annotated[ str , Meta( description="As 2026-12." ) ]
    plays: int
    seconds: Annotated[ int , Meta( description="Estimated time spent, as watch_seconds counts it." ) ] = 0


class HistoryVideoReply( HistoryVideo ):
    api_name: ClassVar[ str ] = "HistoryVideoDetail"
    playings: Annotated[ list[ Playing ] , Meta( description="Every playing in the history, newest first." ) ]
    months: Annotated[ list[ MonthCount ] , Meta( description="Playings per month, every month from the first to the last." ) ]


@route(
    "GET /api/history/videos/{video_id}" , summary="Show a watched video's history" ,
    tag=TAG , errors=( 404 , ) , description="Every time you watched one video: each playing, how many there were and on how many days, how far you got, the time spent, and the playings per month." ,
    mcp="get_history_video" , read_only=True ,
)
def get_history_video( request: Request , body: HistoryVideoPath ) -> HistoryVideoReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    found = [ each for each in history.entries( store , user_id ) if each[ 1 ][ "video" ] == body.video_id ]
    if not found:
        raise Refused( 404 , "that video is not in your history" )
    known , progress = Catalog( store ).videos( [ body.video_id ] ) , watched.of_videos( store , user_id , [ body.video_id ] )
    stats = insights.per_video( found , known , progress )[ body.video_id ]
    counts = Counter( day[ :7 ] for day , _ in stats.playings )
    months = insights._months( min( counts ) , max( counts ) )
    row = history_video_row( stats , found[ 0 ][ 1 ] , known.get( body.video_id ) , progress.get( body.video_id ) , lists.links( store , user_id , [ body.video_id ] ) )
    row = with_real_history( request , [ row ] )[ 0 ]
    return HistoryVideoReply(
        **{ name: getattr( row , name ) for name in row.__struct_fields__ } ,
        playings=[ Playing( day=day , at=at or None ) for day , at in stats.playings ] ,
        months=[ MonthCount( month=month , plays=counts[ month ] ) for month in months ] ,
    )


class HistoryInsightsQuery( RequestType ):
    kind: Annotated[ Literal[ "" , "video" , "short" ] , QUERY , Meta( description="Only this kind. Empty is everything." ) ] = ""
    since: Annotated[ str , QUERY , Meta( pattern=r"^(\d{4}-\d{2}-\d{2})?$" , description="From this day, as 2026-12-31." , extra={ "error": "since must be a date like 2026-12-31" } ) ] = ""
    until: Annotated[ str , QUERY , Meta( pattern=r"^(\d{4}-\d{2}-\d{2})?$" , description="To this day, as 2026-12-31." , extra={ "error": "until must be a date like 2026-12-31" } ) ] = ""
    tz_offset: Annotated[ int , QUERY , Meta( ge=-900 , le=900 , description="Minutes your clock is ahead of UTC, for the hours of the day: 60 in Paris in winter, -300 in New York." , extra={ "error": "tz_offset must be minutes, -900 to 900" } ) ] = 0


class ChannelCount( Reply ):
    api_name: ClassVar[ str ] = "ChannelCount"
    channel: str
    channel_id: str
    plays: int
    videos: int
    seconds: int


class Streak( Reply ):
    api_name: ClassVar[ str ] = "Streak"
    days: int
    start: str
    end: str


class HistoryInsightsReply( Reply ):
    plays: Annotated[ int , Meta( description="Playings in all. A day with no known times counts each video once." ) ]
    videos: Annotated[ int , Meta( description="Different videos." ) ]
    rewatched: Annotated[ int , Meta( description="Videos played more than once." ) ]
    channels: int
    short_plays: Annotated[ int , Meta( description="How many of the playings were Shorts." ) ]
    watch_seconds: Annotated[ int , Meta( description="Estimated time spent: measured by the browser extension where it was, else each playing to its estimate, or whole." ) ]
    measured_seconds: Annotated[ int , Meta( description="How much of watch_seconds was measured." ) ]
    active_days: Annotated[ int , Meta( description="Days with anything watched." ) ]
    first_day: str
    last_day: str
    busiest_day: str
    busiest_day_plays: int
    longest_streak: Annotated[ Streak , Meta( description="The most days in a row with something watched." ) ]
    current_streak: Annotated[ int , Meta( description="Days in a row up to today or yesterday." ) ]
    timed_plays: Annotated[ int , Meta( description="Playings whose time is known: what hours counts." ) ]
    hours: Annotated[ list[ list[ int ] ] , Meta( description="Playings by weekday (Monday first) and hour of the day, in your time." ) ]
    months: list[ MonthCount ]
    top_videos: list[ HistoryVideo ]
    top_channels: list[ ChannelCount ]


@route(
    "GET /api/history/insights" , summary="Sum up the watch history" ,
    tag=TAG , description="What your watch history adds up to: playings, videos, rewatches, channels and time spent, the busiest day and streaks, playings per month and by hour of the week, and the most watched videos and channels." ,
    mcp="history_insights" , read_only=True ,
)
def history_insights( request: Request , body: HistoryInsightsQuery ) -> HistoryInsightsReply:
    store , user_id , found , known , progress = _history_found( request , body.since , body.until )
    found , videos = _filtered( found , known , progress , "" , body.kind )
    links = lists.links( store , user_id , videos )
    today = ( datetime.now( UTC ) + timedelta( minutes=body.tz_offset ) ).date()
    result = insights.summarize( found , videos , body.tz_offset , today )
    latest: dict[ str , history.Entry ] = {}
    for _ , entry in found:
        latest.setdefault( entry[ "video" ] , entry )
    return HistoryInsightsReply(
        plays=result.plays , videos=result.videos , rewatched=result.rewatched , channels=result.channels , short_plays=result.short_plays ,
        watch_seconds=round( result.watch_seconds ) , measured_seconds=round( result.measured_seconds ) , active_days=result.active_days ,
        first_day=result.first_day , last_day=result.last_day , busiest_day=result.busiest_day[ 0 ] , busiest_day_plays=result.busiest_day[ 1 ] ,
        longest_streak=Streak( days=result.longest_streak[ 0 ] , start=result.longest_streak[ 1 ] , end=result.longest_streak[ 2 ] ) ,
        current_streak=result.current_streak , timed_plays=result.timed_plays , hours=result.hours ,
        months=[ MonthCount( month=month , plays=plays , seconds=round( seconds ) ) for month , plays , seconds in result.months ] ,
        top_videos=with_real_history( request , [ history_video_row( stats , latest[ stats.video ] , known.get( stats.video ) , progress.get( stats.video ) , links ) for stats in result.top_videos ] ) ,
        top_channels=[ ChannelCount( channel=name , channel_id=channel_id , plays=plays , videos=count , seconds=round( seconds ) ) for name , channel_id , plays , count , seconds in result.top_channels ] ,
    )

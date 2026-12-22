"""Finding things on YouTube itself (search, liked videos) and acting on them:
likes and subscriptions. The reads go to YouTube at once and cost units; the
changes are edits in the queue, like a playlist's (app/routes/editing.py)."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated , Any , ClassVar , Literal

from msgspec import Meta
from starlette.requests import Request

from app.apidocs import QUERY , Reply , route
from app.apidocs import Request as RequestType
from app.core.security import manager_from
from app.library import owned
from app.library.catalog import Catalog , seconds_of , thumbnail_of
from app.playlists.job import of_person
from app.routes.editing import EditReply , VideoID , connected , me , submit
from app.routes.helpers import Refused , get_store
from app.youtube import oauth , quota , web
from app.youtube.client import ApiError , NotConnectedError , YouTube

TAG = "Find on YouTube"

ChannelID = Annotated[ str , Meta( pattern=r"^UC[A-Za-z0-9_-]{10,40}$" ) ]
PageToken = Annotated[ str , QUERY , Meta( max_length=500 , pattern=r"^[A-Za-z0-9_=-]*$" , description="The next of the previous page." ) ]


def youtube( request: Request ) -> YouTube:
    connected( request )
    return of_person( manager_from( request ).control )( get_store( request ) , me( request ) )


@contextmanager
def youtube_refusals() -> Iterator[ None ]:
    """YouTube's no, or no answer, as the 409 every such route gives."""
    try:
        yield
    except ( ApiError , NotConnectedError , oauth.SignInError , quota.QuotaError , web.WebError ) as error:
        raise Refused( 409 , str( error ) ) from None


class Found( Reply ):
    """Something on YouTube: a video, a channel or someone's playlist."""

    api_name: ClassVar[ str ] = "Found"
    kind: Literal[ "video" , "channel" , "playlist" ]
    id: str
    title: str
    channel_id: str
    channel_title: str
    thumbnail: str
    published_at: str
    duration: Annotated[ int | None , Meta( description="Seconds, for a video." ) ] = None
    views: int | None = None
    live: Annotated[ bool , Meta( description="On now, or still to start." ) ] = False
    subscribed: Annotated[ bool , Meta( description="Whether you subscribe to the channel it is, or is from." ) ] = False


def found_videos( api: YouTube , ids: list[ str ] , subscribed: dict[ str , Any ] ) -> list[ Found ]:
    """In the order asked, without those YouTube does not answer for."""
    rows = { row[ "id" ]: row for row in api.by_id( "videos" , "snippet,contentDetails,statistics" , ids ) } if ids else {}
    result = []
    for video in ids:
        if video not in rows:
            continue
        snippet , views = rows[ video ][ "snippet" ] , ( rows[ video ].get( "statistics" ) or {} ).get( "viewCount" )
        result.append( Found(
            kind="video" , id=video , title=snippet.get( "title" , "" ) , channel_id=snippet.get( "channelId" , "" ) , channel_title=snippet.get( "channelTitle" , "" ) ,
            thumbnail=thumbnail_of( snippet ) , published_at=snippet.get( "publishedAt" , "" ) , duration=seconds_of( ( rows[ video ].get( "contentDetails" ) or {} ).get( "duration" , "" ) ) ,
            views=int( views ) if views is not None else None , live=snippet.get( "liveBroadcastContent" , "none" ) != "none" , subscribed=snippet.get( "channelId" ) in subscribed ,
        ) )
    return result


class SearchYouTube( RequestType , kw_only=True ):
    q: Annotated[ str , QUERY , Meta( max_length=200 , description="What to look for." ) ] = ""
    kind: Annotated[ Literal[ "video" , "channel" , "playlist" ] , QUERY ] = "video"
    order: Annotated[ Literal[ "relevance" , "date" , "viewCount" , "rating" ] , QUERY ] = "relevance"
    length: Annotated[ Literal[ "any" , "short" , "medium" , "long" ] , QUERY , Meta( description="For videos: short is under 4 minutes, long over 20." ) ] = "any"
    page: PageToken = ""


class FoundReply( Reply ):
    found: list[ Found ]
    next: Annotated[ str | None , Meta( description="Send as page for more, or null." ) ]


@route(
    "GET /api/youtube/search" , summary="Search YouTube" ,
    tag=TAG , errors=( 400 , 409 ) , description="Searches all of YouTube, 25 results a page. Everyone using the app shares 100 searches a day, and each page is one. For videos from your subscriptions use GET /api/library/videos (list_videos over MCP), which is free." ,
    mcp="search_youtube" , read_only=True ,
)
def search_youtube( request: Request , body: SearchYouTube ) -> FoundReply:
    if not body.q.strip():
        raise Refused( 400 , "say what to look for" )
    api , subscribed = youtube( request ) , owned.subscriptions( get_store( request ) , me( request ) )
    query: dict[ str , Any ] = { "part": "snippet" , "q": body.q.strip() , "type": body.kind , "order": body.order , "maxResults": 25 }
    if body.kind == "video" and body.length != "any":
        query[ "videoDuration" ] = body.length
    if body.page:
        query[ "pageToken" ] = body.page
    with youtube_refusals():
        page = api.call( "GET" , "search" , query )
        rows = page.get( "items" , [] )
        if body.kind == "video":
            found = found_videos( api , [ row[ "id" ][ "videoId" ] for row in rows if row[ "id" ].get( "videoId" ) ] , subscribed )
        else:
            # A search answers titles with their HTML escapes; a list does not.
            path = body.kind + "s"
            ids = [ row[ "id" ][ body.kind + "Id" ] for row in rows if row[ "id" ].get( body.kind + "Id" ) ]
            details = { row[ "id" ]: row[ "snippet" ] for row in api.by_id( path , "snippet" , ids ) } if ids else {}
            found = [
                Found(
                    kind=body.kind , id=each , title=details[ each ].get( "title" , "" ) , channel_id=each if body.kind == "channel" else details[ each ].get( "channelId" , "" ) ,
                    channel_title=details[ each ].get( "channelTitle" , "" ) , thumbnail=thumbnail_of( details[ each ] ) , published_at=details[ each ].get( "publishedAt" , "" ) ,
                    subscribed=( each if body.kind == "channel" else details[ each ].get( "channelId" ) ) in subscribed ,
                ) for each in ids if each in details
            ]
    return FoundReply( found=found , next=page.get( "nextPageToken" ) )


class ListLiked( RequestType , kw_only=True ):
    page: PageToken = ""


@route(
    "GET /api/youtube/liked" , summary="List liked videos" ,
    tag=TAG , errors=( 409 , ) , description="Videos you liked on YouTube, newest like first, 50 a page, read from YouTube now." ,
    mcp="list_liked" , read_only=True ,
)
def list_liked( request: Request , body: ListLiked ) -> FoundReply:
    api , subscribed = youtube( request ) , owned.subscriptions( get_store( request ) , me( request ) )
    with youtube_refusals():
        page = api.call( "GET" , "playlistItems" , { "part": "contentDetails" , "playlistId": "LL" , "maxResults": 50 , **( { "pageToken": body.page } if body.page else {} ) } )
        found = found_videos( api , [ row[ "contentDetails" ][ "videoId" ] for row in page.get( "items" , [] ) ] , subscribed )
    return FoundReply( found=found , next=page.get( "nextPageToken" ) )


class RateVideos( RequestType , kw_only=True ):
    videos: Annotated[ list[ VideoID ] , Meta( min_length=1 , max_length=200 ) ]
    rating: Annotated[ Literal[ "like" , "dislike" , "none" ] , Meta( description="none takes a like or dislike back." ) ]
    title: Annotated[ str , Meta( max_length=200 , description="The video's title, to show in your list of edits when the app does not know the video." ) ] = ""


@route(
    "POST /api/youtube/rate" , summary="Like or dislike videos" ,
    tag=TAG , errors=( 409 , ) , description="Likes or dislikes videos on YouTube as you, or takes that back." ,
    mcp="rate_videos" ,
)
def rate_videos( request: Request , body: RateVideos ) -> EditReply:
    videos = list( dict.fromkeys( body.videos ) )
    known = Catalog( get_store( request ) ).videos( videos )
    about = ( known.get( videos[ 0 ] ) or {} ).get( "title" ) or body.title or videos[ 0 ] if len( videos ) == 1 else ""
    return submit( request , "rate" , about , [ { "do": "rate" , "video": video , "rating": body.rating , "title": body.title } for video in videos ] )


class Subscribe( RequestType ):
    channel_ids: Annotated[ list[ ChannelID ] , Meta( min_length=1 , max_length=50 ) ]


@route(
    "POST /api/subscriptions/add" , summary="Subscribe to channels" ,
    tag=TAG , errors=( 404 , 409 ) , description="Subscribes you to channels on YouTube. Their videos come into the library with the next sync." ,
    mcp="subscribe" ,
)
def subscribe( request: Request , body: Subscribe ) -> EditReply:
    ids , subscribed = list( dict.fromkeys( body.channel_ids ) ) , owned.subscriptions( get_store( request ) , me( request ) )
    ids = [ channel for channel in ids if channel not in subscribed ]
    if not ids:
        return EditReply( edit=None )
    api = youtube( request )
    with youtube_refusals():
        rows = { row[ "id" ]: row[ "snippet" ] for row in api.by_id( "channels" , "snippet" , ids ) }
    if any( channel not in rows for channel in ids ):
        raise Refused( 404 , "no such channel" )
    steps = [ { "do": "subscribe" , "channel": channel , "title": rows[ channel ].get( "title" , "" ) , "thumbnail": thumbnail_of( rows[ channel ] ) } for channel in ids ]
    return submit( request , "subscribe" , steps[ 0 ][ "title" ] if len( steps ) == 1 else "" , steps )


class Unsubscribe( RequestType ):
    channel_ids: Annotated[ list[ ChannelID ] , Meta( min_length=1 , max_length=1000 ) ]


@route(
    "POST /api/subscriptions/remove" , summary="Unsubscribe from channels" ,
    tag=TAG , errors=( 404 , 409 ) , description="Ends subscriptions on YouTube. Undoing it subscribes again, from that day." ,
    mcp="unsubscribe" ,
)
def unsubscribe( request: Request , body: Unsubscribe ) -> EditReply:
    store = get_store( request )
    ids , subscribed = list( dict.fromkeys( body.channel_ids ) ) , owned.subscriptions( store , me( request ) )
    if any( channel not in subscribed for channel in ids ):
        raise Refused( 404 , "you do not subscribe to that channel" )
    known = Catalog( store ).channels( ids )
    steps = [ { "do": "unsubscribe" , "channel": channel , "title": ( known.get( channel ) or {} ).get( "title" , channel ) , "thumbnail": ( known.get( channel ) or {} ).get( "thumbnail" , "" ) } for channel in ids ]
    return submit( request , "unsubscribe" , steps[ 0 ][ "title" ] if len( steps ) == 1 else "" , steps )

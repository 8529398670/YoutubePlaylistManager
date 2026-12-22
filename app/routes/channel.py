"""The person's own channel: their uploads, playlist covers and comments. These
go to YouTube at once and are not in the undo log, so every change needs a
browser session: nothing here lets a script publish under someone's name.

A new video goes from the browser straight to Google: the server only opens
the upload, and never holds the file.
"""
from __future__ import annotations

import base64
import binascii
from typing import Annotated , Any , ClassVar , Literal
from urllib.parse import urlsplit

from msgspec import Meta
from starlette.requests import Request

from app.apidocs import PATH , QUERY , SESSION_ONLY , Reply , route
from app.apidocs import Request as RequestType
from app.core.logs import KIND_ADMIN
from app.library.catalog import seconds_of , thumbnail_of
from app.routes.admin import OkReply
from app.routes.discover import PageToken , youtube , youtube_refusals
from app.routes.editing import PlaylistID , connected , playlist_of
from app.routes.helpers import Refused , get_config
from app.routes.logs import audit
from app.youtube import quota
from app.youtube.client import ApiError , YouTube

TAG = "Your channel"

VideoPath = Annotated[ str , PATH , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" , extra={ "error": "video_id is invalid" } ) ]
CommentID = Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_.-]{1,200}$" ) ]
VideoTitle = Annotated[ str , Meta( min_length=1 , max_length=100 , pattern=r"^[^<>]*[^<>\s][^<>]*$" , extra={ "error": "a video's title must be 1-100 characters, without < or >" } ) ]
VideoDescription = Annotated[ str , Meta( max_length=5000 , pattern=r"^[^<>]*$" , extra={ "error": "a video's description must be at most 5000 characters, without < or >" } ) ]
Tags = Annotated[ list[ Annotated[ str , Meta( min_length=1 , max_length=100 ) ] ] , Meta( max_length=100 ) ]
Privacy = Literal[ "public" , "unlisted" , "private" ]
# As text, so that it fits in server.body_limit_bytes with room to spare.
Image = Annotated[ str , Meta( min_length=8 , max_length=1_000_000 , description="A JPEG or PNG file in base64." , extra={ "error": "the picture is too large" } ) ]

# What videos.update puts back to its default when a change leaves it out.
SNIPPET_KEPT = ( "title" , "description" , "tags" , "categoryId" , "defaultLanguage" , "defaultAudioLanguage" )
STATUS_KEPT = ( "privacyStatus" , "publishAt" , "license" , "embeddable" , "publicStatsViewable" , "selfDeclaredMadeForKids" , "containsSyntheticMedia" )


def picture( image: str ) -> tuple[ str , bytes ]:
    """(its type, its bytes)."""
    try:
        data = base64.b64decode( image , validate=True )
    except ( binascii.Error , ValueError ):
        raise Refused( 400 , "the picture could not be read" ) from None
    if data.startswith( b"\xff\xd8\xff" ):
        return "image/jpeg" , data
    if data.startswith( b"\x89PNG\r\n\x1a\n" ):
        return "image/png" , data
    raise Refused( 400 , "the picture must be a JPEG or PNG" )


class Upload( Reply ):
    """A video on your own channel."""

    api_name: ClassVar[ str ] = "Upload"
    id: str
    title: str
    description: str
    tags: list[ str ]
    privacy: str
    publish_at: Annotated[ str , Meta( description="When a private video goes public by itself. Empty when it does not." ) ]
    published_at: str
    thumbnail: str
    duration: int | None
    views: int | None
    likes: int | None
    comments: int | None


class ListUploads( RequestType , kw_only=True ):
    page: PageToken = ""


class UploadsReply( Reply ):
    uploads: list[ Upload ]
    next: Annotated[ str | None , Meta( description="Send as page for more, or null." ) ]


def _number( value: Any ) -> int | None:
    return int( value ) if value is not None else None


@route(
    "GET /api/channel/uploads" , summary="List your uploads" ,
    tag=TAG , errors=( 409 , ) , description="The videos on your own channel, newest first, 50 a page, read from YouTube now." ,
    mcp="list_uploads" , read_only=True ,
)
def list_uploads( request: Request , body: ListUploads ) -> UploadsReply:
    account , api = connected( request ) , youtube( request )
    with youtube_refusals():
        try:
            page = api.call( "GET" , "playlistItems" , { "part": "contentDetails" , "playlistId": "UU" + account.channel_id[ 2: ] , "maxResults": 50 , **( { "pageToken": body.page } if body.page else {} ) } )
        except ApiError as error:
            # A channel that never uploaded anything has no such playlist.
            if error.status != 404:
                raise
            page = {}
        ids = [ row[ "contentDetails" ][ "videoId" ] for row in page.get( "items" , [] ) ]
        rows = { row[ "id" ]: row for row in api.by_id( "videos" , "snippet,status,contentDetails,statistics" , ids ) }
    uploads = []
    for video in ids:
        if video not in rows:
            continue
        snippet , status , counts = rows[ video ][ "snippet" ] , rows[ video ].get( "status" ) or {} , rows[ video ].get( "statistics" ) or {}
        uploads.append( Upload(
            id=video , title=snippet.get( "title" , "" ) , description=snippet.get( "description" , "" ) , tags=snippet.get( "tags" , [] ) , privacy=status.get( "privacyStatus" , "" ) ,
            publish_at=status.get( "publishAt" , "" ) , published_at=snippet.get( "publishedAt" , "" ) , thumbnail=thumbnail_of( snippet ) ,
            duration=seconds_of( ( rows[ video ].get( "contentDetails" ) or {} ).get( "duration" , "" ) ) ,
            views=_number( counts.get( "viewCount" ) ) , likes=_number( counts.get( "likeCount" ) ) , comments=_number( counts.get( "commentCount" ) ) ,
        ) )
    return UploadsReply( uploads=uploads , next=page.get( "nextPageToken" ) )


class EditUpload( RequestType , kw_only=True ):
    video_id: VideoPath
    title: VideoTitle | None = None
    description: VideoDescription | None = None
    tags: Tags | None = None
    privacy: Privacy | None = None


def _own( api: YouTube , channel_id: str , video_id: str , part: str ) -> dict[ str , Any ]:
    rows = list( api.by_id( "videos" , part , [ video_id ] ) )
    if not rows or rows[ 0 ][ "snippet" ].get( "channelId" ) != channel_id:
        raise Refused( 404 , "no such video on your channel" )
    return rows[ 0 ]


@route(
    "POST /api/channel/uploads/{video_id}/edit" , summary="Edit an upload" ,
    tag=TAG , access=SESSION_ONLY , errors=( 404 , 409 ) , description="Changes the title, description, tags or privacy of a video on your channel. What is not sent stays. Needs a browser session." ,
)
def edit_upload( request: Request , body: EditUpload ) -> OkReply:
    account , api = connected( request ) , youtube( request )
    with youtube_refusals():
        row = _own( api , account.channel_id , body.video_id , "snippet,status" )
        snippet = { name: row[ "snippet" ][ name ] for name in SNIPPET_KEPT if name in row[ "snippet" ] }
        parts = [ "snippet" ]
        for name , value in ( ( "title" , body.title.strip() if body.title else None ) , ( "description" , body.description ) , ( "tags" , body.tags ) ):
            if value is not None:
                snippet[ name ] = value
        sent: dict[ str , Any ] = { "id": body.video_id , "snippet": snippet }
        if body.privacy is not None and body.privacy != ( row.get( "status" ) or {} ).get( "privacyStatus" ):
            status = { name: row[ "status" ][ name ] for name in STATUS_KEPT if name in row.get( "status" , {} ) }
            # Only a private video can have a time to go public.
            status.pop( "publishAt" , None )
            sent[ "status" ] = { **status , "privacyStatus": body.privacy }
            parts.append( "status" )
        api.call( "PUT" , "videos" , { "part": ",".join( parts ) } , sent , quota.WRITE )
    audit( request , KIND_ADMIN , "youtube video edited" , { "video_id": body.video_id } )
    return OkReply( ok=True )


class SetThumbnail( RequestType ):
    video_id: VideoPath
    image: Image


@route(
    "POST /api/channel/uploads/{video_id}/thumbnail" , summary="Set an upload's thumbnail" ,
    tag=TAG , access=SESSION_ONLY , errors=( 404 , 409 ) , description="Sets the picture of a video on your channel. YouTube allows it once the channel's phone number is verified. Needs a browser session." ,
)
def set_thumbnail( request: Request , body: SetThumbnail ) -> OkReply:
    kind , data = picture( body.image )
    account , api = connected( request ) , youtube( request )
    with youtube_refusals():
        _own( api , account.channel_id , body.video_id , "snippet" )
        api.upload( "POST" , "thumbnails/set" , { "videoId": body.video_id , "uploadType": "media" } , kind , data )
    audit( request , KIND_ADMIN , "youtube thumbnail set" , { "video_id": body.video_id } )
    return OkReply( ok=True )


class StartUpload( RequestType , kw_only=True ):
    title: VideoTitle
    description: VideoDescription = ""
    tags: Tags = []
    privacy: Privacy = "private"
    made_for_kids: Annotated[ bool , Meta( description="Whether it is made for children, which YouTube needs to know." ) ]
    notify: Annotated[ bool , Meta( description="Tell your subscribers, for a public video." ) ] = False
    size: Annotated[ int , Meta( ge=1 , le=274877906944 , description="The file's size in bytes." ) ]
    type: Annotated[ str , Meta( max_length=100 , pattern=r"^(video/[A-Za-z0-9.+-]+|application/octet-stream)$" , extra={ "error": "that is not a video file" } ) ]


class StartUploadReply( Reply ):
    url: Annotated[ str , Meta( description="Google's address for this one upload. PUT the file there, with its content type." ) ]


@route(
    "POST /api/channel/uploads" , summary="Start uploading a video" ,
    tag=TAG , access=SESSION_ONLY , errors=( 409 , ) , description="Opens an upload to your channel. The file goes from the browser straight to Google. Needs a browser session." ,
)
def start_upload( request: Request , body: StartUpload ) -> StartUploadReply:
    parts = urlsplit( get_config( request ).url )
    api = youtube( request )
    with youtube_refusals():
        url = api.start_video_upload(
            { "snippet": { "title": body.title.strip() , "description": body.description , "tags": body.tags , "categoryId": "22" } , "status": { "privacyStatus": body.privacy , "selfDeclaredMadeForKids": body.made_for_kids } } ,
            body.notify , body.size , body.type , f"{parts.scheme}://{parts.netloc}" ,
        )
    if not url.startswith( "https://www.googleapis.com/" ):
        raise Refused( 409 , "YouTube did not open the upload; try again" )
    audit( request , KIND_ADMIN , "youtube upload started" )
    return StartUploadReply( url=url )


class SetCover( RequestType ):
    playlist_id: PlaylistID
    image: Image


@route(
    "POST /api/playlists/{playlist_id}/cover" , summary="Set a playlist's cover" ,
    tag=TAG , access=SESSION_ONLY , errors=( 404 , 409 ) , description="Sets a playlist's own picture on YouTube, a square one. Needs a browser session." ,
)
def set_cover( request: Request , body: SetCover ) -> OkReply:
    kind , data = picture( body.image )
    playlist , api = playlist_of( request , body.playlist_id ) , youtube( request )
    with youtube_refusals():
        there = api.call( "GET" , "playlistImages" , { "part": "snippet" , "parent": playlist.id } ).get( "items" , [] )
        api.send_cover( playlist.id , there[ 0 ][ "id" ] if there else "" , kind , data )
    return OkReply( ok=True )


# -- comments -----------------------------------------------------------------


def _with_comments( request: Request ) -> YouTube:
    if not connected( request ).comments:
        raise Refused( 409 , "allow comments on the My channel screen first" )
    return youtube( request )


class Comment( Reply ):
    """A comment on your channel, or a reply to one."""

    api_name: ClassVar[ str ] = "Comment"
    id: str
    author: str
    picture: str
    mine: bool
    text: str
    likes: int
    at: str


class Thread( Reply ):
    """A comment and the replies to it."""

    api_name: ClassVar[ str ] = "CommentThread"
    video_id: str
    comment: Comment
    replies: Annotated[ list[ Comment ] , Meta( description="Some of them, oldest first: YouTube sends only the first few." ) ]
    reply_count: int
    can_reply: bool


def _comment( row: dict[ str , Any ] , own: str ) -> Comment:
    snippet = row[ "snippet" ]
    return Comment(
        id=row[ "id" ] , author=snippet.get( "authorDisplayName" , "" ) , picture=snippet.get( "authorProfileImageUrl" , "" ) , mine=( snippet.get( "authorChannelId" ) or {} ).get( "value" ) == own ,
        text=snippet.get( "textDisplay" , "" ) , likes=int( snippet.get( "likeCount" , 0 ) ) , at=snippet.get( "publishedAt" , "" ) ,
    )


class ListComments( RequestType , kw_only=True ):
    held: Annotated[ bool , QUERY , Meta( description="Only those held for you to look at." ) ] = False
    q: Annotated[ str , QUERY , Meta( max_length=200 , description="Only those with these words." ) ] = ""
    page: PageToken = ""


class CommentsReply( Reply ):
    threads: list[ Thread ]
    next: Annotated[ str | None , Meta( description="Send as page for more, or null." ) ]


@route(
    "GET /api/channel/comments" , summary="List comments on your channel" ,
    tag=TAG , errors=( 409 , ) , description="Comments on all your videos, newest first, 50 a page, read from YouTube now. You have to have allowed comments when connecting." ,
    mcp="list_comments" , read_only=True ,
)
def list_comments( request: Request , body: ListComments ) -> CommentsReply:
    account , api = connected( request ) , _with_comments( request )
    query: dict[ str , Any ] = {
        "part": "snippet,replies" , "allThreadsRelatedToChannelId": account.channel_id , "maxResults": 50 , "textFormat": "plainText" , "moderationStatus": "heldForReview" if body.held else "published" ,
        **( { "searchTerms": body.q.strip() } if body.q.strip() else {} ) , **( { "pageToken": body.page } if body.page else {} ) ,
    }
    with youtube_refusals():
        page = api.call( "GET" , "commentThreads" , query )
    return CommentsReply( next=page.get( "nextPageToken" ) , threads=[
        Thread(
            video_id=row[ "snippet" ].get( "videoId" , "" ) , comment=_comment( row[ "snippet" ][ "topLevelComment" ] , account.channel_id ) ,
            replies=sorted( ( _comment( each , account.channel_id ) for each in ( row.get( "replies" ) or {} ).get( "comments" , [] ) ) , key=lambda each: each.at ) ,
            reply_count=int( row[ "snippet" ].get( "totalReplyCount" , 0 ) ) , can_reply=bool( row[ "snippet" ].get( "canReply" , True ) ) ,
        ) for row in page.get( "items" , [] )
    ] )


class ReplyToComment( RequestType ):
    comment_id: CommentID
    text: Annotated[ str , Meta( min_length=1 , max_length=10000 , extra={ "error": "write a reply first" } ) ]


@route(
    "POST /api/channel/comments/reply" , summary="Reply to a comment" ,
    tag=TAG , access=SESSION_ONLY , errors=( 409 , ) , description="Answers a comment on YouTube, in public, as your channel. Needs a browser session." ,
)
def reply_to_comment( request: Request , body: ReplyToComment ) -> OkReply:
    api = _with_comments( request )
    with youtube_refusals():
        api.call( "POST" , "comments" , { "part": "snippet" } , { "snippet": { "parentId": body.comment_id , "textOriginal": body.text } } , quota.WRITE )
    return OkReply( ok=True )


class ModerateComment( RequestType ):
    comment_id: CommentID
    do: Annotated[ Literal[ "publish" , "reject" , "delete" ] , Meta( description="publish one that was held; reject hides one for good, with its replies; delete one of your own." ) ]


@route(
    "POST /api/channel/comments/moderate" , summary="Publish, reject or delete a comment" ,
    tag=TAG , access=SESSION_ONLY , errors=( 409 , ) , description="Lets a held comment through, hides one, or deletes one you wrote. YouTube cannot take back a reject or a delete. Needs a browser session." ,
)
def moderate_comment( request: Request , body: ModerateComment ) -> OkReply:
    api = _with_comments( request )
    with youtube_refusals():
        if body.do == "delete":
            api.call( "DELETE" , "comments" , { "id": body.comment_id } , units=quota.WRITE )
        else:
            api.call( "POST" , "comments/setModerationStatus" , { "id": body.comment_id , "moderationStatus": "published" if body.do == "publish" else "rejected" } , units=quota.WRITE )
    return OkReply( ok=True )

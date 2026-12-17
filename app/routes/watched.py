"""Watch progress and history: what the browser extension (extension/) sends while a video
plays on youtube.com, and the extension itself as a download. The library's
own routes answer each video's progress, and the history (app/routes/library.py)."""
from __future__ import annotations

import io
import zipfile
from datetime import UTC , date , datetime
from functools import cache
from typing import Annotated , Literal

import msgspec
from msgspec import Meta
from starlette.requests import Request
from starlette.responses import Response

from app.apidocs import Reply , route
from app.apidocs import Request as RequestType
from app.core.assets import CODE_ROOT
from app.core.logs import KIND_ADMIN
from app.core.security import actor_from , scope_from
from app.library import history , watched
from app.library.sync import TOPIC
from app.models import to_iso
from app.routes.admin import OkReply
from app.routes.helpers import DateTime , Refused , get_store
from app.routes.logs import audit

TAG = "Watch progress"

EXTENSION_DIR = CODE_ROOT / "extension"
EXTENSION_NAME = "youtube-watch-tracker"

Seconds = Annotated[ float , Meta( ge=0 , le=10_000_000 ) ]
Day = Annotated[ str , Meta( pattern=r"^(\d{4}-\d{2}-\d{2})?$" , description="The day it was watched, where the person was, as 2026-12-31." ) ]


def check_days( days: set[ str ] ) -> None:
    for day in days:
        try:
            date.fromisoformat( day )
        except ValueError:
            raise Refused( 400 , "day must be a date like 2026-12-31" ) from None


class WatchReport( msgspec.Struct ):
    """One playing of a video, from its start until now."""

    video_id: Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" ) ]
    run: Annotated[ str , Meta( pattern=r"^[A-Za-z0-9-]{8,64}$" , description="A random name for this playing. Sending the same one again replaces what it said before." ) ]
    duration: Annotated[ Seconds , Meta( description="The video's length. 0 for a live stream." ) ]
    seconds: Annotated[ Seconds , Meta( description="Seconds of the video played in this playing, repeats included." ) ]
    parts: Annotated[ list[ tuple[ Seconds , Seconds ] ] , Meta( max_length=watched.MAX_PARTS , description="The parts played, as [start, end] in seconds." ) ]
    day: Day = ""
    at: Annotated[ int , Meta( ge=0 , le=100_000_000_000 , description="When the playing began, in Unix seconds. With day, it puts the playing in the history." ) ] = 0
    title: Annotated[ str , Meta( max_length=300 ) ] = ""


class SendWatched( RequestType ):
    reports: Annotated[ list[ WatchReport ] , Meta( min_length=1 , max_length=50 , description="At most 50." ) ]


@route(
    "POST /api/watched" , summary="Report what was watched" ,
    tag=TAG , description="What the browser extension sends while a video plays. Each report holds its whole playing so far, so sending one twice counts once." ,
    mcp_http="Sent by the browser extension while a video plays." ,
)
def send_watched( request: Request , body: SendWatched ) -> OkReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    dated = [ each for each in body.reports if each.day and each.at ]
    check_days( { each.day for each in dated } )
    watched.add( store , user_id , [
        watched.Report( video_id=each.video_id , run=each.run , duration=each.duration , seconds=each.seconds , parts=each.parts ) for each in body.reports
    ] )
    history.played( store , user_id , [
        ( each.day , { "video": each.video_id , "title": each.title , "duration": round( each.duration ) , "plays": [ to_iso( datetime.fromtimestamp( each.at , UTC ) ) ] } ) for each in dated
    ] )
    request.app.state.changes.tell( scope_from( request ) or "" , TOPIC )
    return OkReply( ok=True )


class HistoryVideo( msgspec.Struct ):
    """One video on the YouTube history page."""

    video_id: Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" ) ]
    percent: Annotated[ int , Meta( ge=0 , le=100 , description="How far into the video they were when they stopped. 0 when the page does not say." ) ] = 0
    day: Day = ""
    title: Annotated[ str , Meta( max_length=300 ) ] = ""
    channel: Annotated[ str , Meta( max_length=300 , description="The channel's name." ) ] = ""
    channel_id: Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_-]{0,64}$" ) ] = ""
    duration: Annotated[ int , Meta( ge=0 , le=10_000_000 , description="Seconds. 0 when the page does not say." ) ] = 0
    kind: Literal[ "" , "video" , "short" ] = ""


class SendHistory( RequestType ):
    videos: Annotated[ list[ HistoryVideo ] , Meta( min_length=1 , max_length=500 , description="At most 500, in the order of the page: newest first. One without a day only counts as progress." ) ]


class SendHistoryReply( Reply ):
    ok: bool
    changed: Annotated[ int , Meta( description="How many videos got further than was known." ) ]
    days: Annotated[ int , Meta( description="How many days of the history changed." ) ]


@route(
    "POST /api/watched/history" , summary="Report the YouTube history page" ,
    tag=TAG , description="What the browser extension read from your YouTube history page. Each day is joined with what is known of it, and nothing is removed. How far each video got is kept as an estimate, beside what was measured and never instead of it." ,
    mcp_http="Sent by the browser extension, from a page only it can read." ,
)
def send_history( request: Request , body: SendHistory ) -> SendHistoryReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    furthest: dict[ str , int ] = {}
    days: dict[ str , list[ history.Entry ] ] = {}
    for each in body.videos:
        furthest[ each.video_id ] = max( each.percent , furthest.get( each.video_id , 0 ) )
        if each.day:
            days.setdefault( each.day , [] ).append( {
                "video": each.video_id , "title": each.title , "channel": each.channel , "channel_id": each.channel_id , "duration": each.duration , "kind": each.kind ,
            } )
    check_days( set( days ) )
    changed = watched.estimate( store , user_id , furthest )
    changed_days = history.read_page( store , user_id , days )
    if changed or changed_days:
        request.app.state.changes.tell( scope_from( request ) or "" , TOPIC )
    return SendHistoryReply( ok=True , changed=changed , days=changed_days )


class WatchedReply( Reply ):
    videos: Annotated[ int , Meta( description="How many videos the extension has seen you play." ) ]
    estimated: Annotated[ int , Meta( description="How many more are known only from your YouTube history page." ) ]
    seconds: Annotated[ int , Meta( description="Seconds of video played in all, repeats included." ) ]
    last_at: Annotated[ DateTime | None , Meta( description="When the extension last reported." ) ]


@route(
    "GET /api/watched" , summary="Watch time in all" ,
    tag=TAG , description="How many videos you have watched some of and for how long, since the browser extension was connected. Each video's own progress is in list_videos and get_playlist." ,
    mcp="watch_time" , read_only=True ,
)
def get_watched( request: Request ) -> WatchedReply:
    found = watched.everything( get_store( request ) , actor_from( request ).user.id )
    played = sum( each.seconds > 0 for each in found )
    return WatchedReply(
        videos=played , estimated=len( found ) - played , seconds=round( sum( each.seconds for each in found ) ) , last_at=to_iso( max( ( each.last_at for each in found ) , default=None ) ) ,
    )


@route(
    "POST /api/watched/clear" , summary="Delete the watch history and progress" ,
    tag=TAG , description="Deletes your whole history in this app and the progress of every video you have watched. It cannot be undone. Nothing on YouTube changes, so a connected browser extension brings back what is still on your YouTube history page." ,
    mcp="clear_watch_time" , destructive=True ,
)
def clear_watched( request: Request ) -> OkReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    count , days = watched.clear( store , user_id ) , history.clear( store , user_id )
    audit( request , KIND_ADMIN , "watch history and progress deleted" , { "videos": count , "days": days } )
    request.app.state.changes.tell( scope_from( request ) or "" , TOPIC )
    return OkReply( ok=True )


@cache
def extension_zip() -> bytes:
    """The extension in one folder. Every file has the same fixed date, so the
    same files make the same zip."""
    out = io.BytesIO()
    with zipfile.ZipFile( out , "w" , zipfile.ZIP_DEFLATED ) as archive:
        for path in sorted( EXTENSION_DIR.iterdir() ):
            if path.is_file() and not path.name.startswith( "." ):
                entry = zipfile.ZipInfo( f"{EXTENSION_NAME}/{path.name}" )
                entry.compress_type = zipfile.ZIP_DEFLATED
                entry.external_attr = 0o644 << 16
                archive.writestr( entry , path.read_bytes() )
    return out.getvalue()


@route(
    "GET /api/extension.zip" , summary="The browser extension" ,
    tag=TAG , errors=( 404 , ) , reply_type="application/zip" ,
    description="The extension that records watch progress, for Chrome, Edge and other Chromium browsers." ,
    mcp_http="A browser extension, for a person to install." ,
)
def get_extension( request: Request ) -> Response:
    if not EXTENSION_DIR.is_dir():
        raise Refused( 404 , "the extension is not in this build" )
    return Response( extension_zip() , media_type="application/zip" , headers={ "content-disposition": f'attachment; filename="{EXTENSION_NAME}.zip"' } )

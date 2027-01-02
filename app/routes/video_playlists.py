"""Which of a person's playlists, on YouTube and in the app, a video is in, and
what order each is in: what the browser extension's menu on youtube.com shows."""
from __future__ import annotations

from typing import Annotated , ClassVar , Literal

from msgspec import Meta
from starlette.requests import Request

from app.apidocs import PATH , Reply , route
from app.apidocs import Request as RequestType
from app.library import owned
from app.library.catalog import Catalog
from app.lists import keeping
from app.lists import store as lists
from app.models import youtube_accounts
from app.playlists import order
from app.routes.editing import me
from app.routes.helpers import get_store


class SortedBy( Reply ):
    """The order a playlist is in."""

    api_name: ClassVar[ str ] = "SortedBy"
    by: Literal[ "published" , "title" , "duration" , "channel" , "added" ]
    dir: Literal[ "asc" , "desc" ]


class PlaceForVideo( Reply ):
    """A playlist a video is in or could go in."""

    api_name: ClassVar[ str ] = "PlaceForVideo"
    on: Annotated[ Literal[ "app" , "youtube" ] , Meta( description="app: one of the app's own playlists, for the routes under /api/lists. youtube: one on YouTube, for those under /api/playlists." ) ]
    id: str
    title: str
    count: int
    entries: Annotated[ list[ str ] , Meta( description="The video's entries in it, as the routes that move and remove take them. Empty: it is not in it." ) ]
    last: Annotated[ str , Meta( description="The entry at its end, to move others below. Empty when it holds nothing." ) ]
    sorted_by: Annotated[ SortedBy | None , Meta( description="Worked out from its videos, at least 5 of them, nine in ten of which have to be in order. Null: in no order." ) ]


class VideoPlaylistsReply( Reply ):
    youtube: Annotated[ bool , Meta( description="Whether YouTube is connected, which changing a playlist there needs." ) ]
    playlists: Annotated[ list[ PlaceForVideo ] , Meta( description="The app's own first, each kind by name." ) ]


class VideoPlaylists( RequestType ):
    video_id: Annotated[ str , PATH , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" , extra={ "error": "video_id is invalid" } ) ]


def _sorted_by( entries: list[ order.Entry ] ) -> SortedBy | None:
    found = order.find( entries )
    return None if found is None else SortedBy( by=found.by , dir="desc" if found.descending else "asc" )  # type: ignore[arg-type]


@route(
    "GET /api/videos/{video_id}/playlists" , summary="Show which playlists a video is in" ,
    tag="Library" , description="Every playlist of yours, on YouTube and in the app, with where the video is in it and the order the playlist is in. The video can be any on YouTube, a Short too." ,
    mcp="list_video_playlists" , read_only=True ,
)
def video_playlists( request: Request , body: VideoPlaylists ) -> VideoPlaylistsReply:
    store , user_id = get_store( request ) , me( request )
    own , there = lists.of_person( store , user_id ) , owned.playlists( store , user_id )
    known = Catalog( store ).videos( { item[ "video" ] for each in ( *own , *there ) for item in each.items } )
    account = youtube_accounts.get_account( store , user_id )
    return VideoPlaylistsReply(
        youtube=account is not None and account.status == youtube_accounts.STATUS_OK ,
        playlists=[
            *( PlaceForVideo(
                on="app" , id=each.id , title=each.name , count=len( each.items ) , entries=[ item[ "id" ] for item in each.items if item[ "video" ] == body.video_id ] ,
                last=each.items[ -1 ][ "id" ] if each.items else "" , sorted_by=_sorted_by( [ keeping.entry_of( item , known ) for item in each.items ] ) ,
            ) for each in own ) ,
            *( PlaceForVideo(
                on="youtube" , id=each.id , title=each.title , count=len( each.items ) , entries=[ item[ "item" ] for item in each.items if item[ "video" ] == body.video_id ] ,
                last=each.items[ -1 ][ "item" ] if each.items else "" , sorted_by=_sorted_by( [ ( item , known.get( item[ "video" ] ) or {} ) for item in each.items ] ) ,
            ) for each in there ) ,
        ] ,
    )

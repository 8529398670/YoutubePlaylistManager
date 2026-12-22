"""Connecting YouTube, and the daily allowance.

The Google client and the daily count are the whole server's, kept in control.db
and set by the owner (app/routes/owner_youtube.py). Each person connects their
own channel, from a browser session only: an API key must not be able to
attach a YouTube account, or let go of one. Neither secret is ever answered.
"""
from __future__ import annotations

from typing import Annotated , ClassVar , Literal

from msgspec import Meta
from starlette.requests import Request

from app.apidocs import SESSION_ONLY , Reply , route
from app.apidocs import Request as RequestType
from app.core.logs import KIND_ADMIN
from app.core.db import Store
from app.core.security import actor_from , manager_from , scope_from
from app.library import owned
from app.library.catalog import Catalog
from app.library.sync import JOB_NAME , TOPIC
from app.models import to_iso , youtube_accounts
from app.routes.admin import OkReply
from app.routes.helpers import DateTime , Refused , get_config , get_store
from app.routes.logs import audit
from app.youtube import oauth , quota , web
from app.youtube.client import ApiError , YouTube , forget_token , remember_token

TAG = "YouTube"


def _me( request: Request ) -> int:
    return actor_from( request ).user.id


def _control( request: Request ) -> Store:
    return manager_from( request ).control


def _tell( request: Request ) -> None:
    request.app.state.changes.tell( scope_from( request ) or "" , TOPIC )


def _sync_soon( request: Request ) -> None:
    """Start the sync job now rather than at its next minute. Already running
    is fine: sync_wanted stays set, and the next run takes it."""
    loop = request.app.state.changes.loop
    registry = request.app.state.jobs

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


class Channel( Reply ):
    """The YouTube channel someone connected."""

    api_name: ClassVar[ str ] = "ConnectedChannel"
    channel_id: str
    title: str
    thumbnail: str
    status: Annotated[ Literal[ "ok" , "revoked" ] , Meta( description="revoked: Google stopped accepting the sign-in, so it has to be connected again." ) ]
    connected_at: DateTime | None
    synced_at: DateTime | None
    syncing: bool
    sync_error: str
    comments: Annotated[ bool , Meta( description="Whether you let the app read and answer comments on your channel." ) ]


class YouTubeStatus( Reply ):
    google_ready: Annotated[ bool , Meta( description="The owner has set the Google client, so people can connect." ) ]
    channel: Channel | None
    subscriptions: int
    playlists: int
    videos: int
    waiting: Annotated[ int , Meta( description="Videos whose length and details are still to be fetched." ) ]


@route(
    "GET /api/youtube" , summary="YouTube connection" ,
    tag=TAG , description="Which YouTube channel is connected, when it was last synced, and how much is in the library." ,
    mcp="youtube_status" , read_only=True ,
)
def youtube_status( request: Request ) -> YouTubeStatus:
    store , user_id = get_store( request ) , _me( request )
    account = youtube_accounts.get_account( store , user_id )
    subscribed = owned.subscriptions( store , user_id )
    counts = Catalog( store ).counts( list( subscribed ) )
    return YouTubeStatus(
        google_ready=bool( youtube_accounts.client_id( _control( request ) ) ) ,
        channel=None if account is None else Channel(
            channel_id=account.channel_id , title=account.title , thumbnail=account.thumbnail , status=account.status ,  # type: ignore[arg-type]
            connected_at=to_iso( account.connected_at ) , synced_at=to_iso( account.synced_at ) , syncing=account.sync_wanted , sync_error=account.sync_error , comments=account.comments ,
        ) ,
        subscriptions=len( subscribed ) , playlists=len( owned.playlists( store , user_id ) ) , videos=counts[ "videos" ] , waiting=counts[ "waiting" ] ,
    )


class Connect( RequestType , kw_only=True ):
    comments: Annotated[ bool , Meta( description="Ask Google for comments on your channel as well." ) ] = False


class ConnectReply( Reply ):
    url: Annotated[ str , Meta( description="Google's page, to send the browser to." ) ]


@route(
    "POST /api/youtube/connect" , summary="Start connecting YouTube" ,
    tag=TAG , access=SESSION_ONLY , errors=( 409 , ) ,
    description="Answers Google's sign-in page. Google sends the browser back to the Connections screen, which finishes it." ,
)
def connect( request: Request , body: Connect ) -> ConnectReply:
    store = get_store( request )
    client_id = youtube_accounts.client_id( _control( request ) )
    if not client_id:
        raise Refused( 409 , "the owner has to set the Google client first" )
    verifier = oauth.new_verifier()
    state = youtube_accounts.start_state( store , _me( request ) , verifier )
    return ConnectReply( url=oauth.consent_url( client_id , get_config( request ).url , state , verifier , body.comments ) )


class FinishConnect( RequestType ):
    code: Annotated[ str , Meta( min_length=1 , max_length=2000 , extra={ "error": "Google sent no code" } ) ]
    state: Annotated[ str , Meta( min_length=1 , max_length=200 , extra={ "error": "Google sent no state" } ) ]


@route(
    "POST /api/youtube/connect/finish" , summary="Finish connecting YouTube" ,
    tag=TAG , access=SESSION_ONLY , errors=( 400 , 409 , ) ,
    description="Takes the code and state Google sent back. Only the account that started the sign-in can finish it, once, within 15 minutes." ,
)
def finish_connect( request: Request , body: FinishConnect ) -> OkReply:
    store , user_id = get_store( request ) , _me( request )
    client = youtube_accounts.get_client( _control( request ) )
    verifier = youtube_accounts.take_state( store , user_id , body.state )
    if client is None or verifier is None:
        raise Refused( 400 , "this sign-in has expired; start again" )
    try:
        refresh_token , token , seconds , comments = oauth.exchange( client , get_config( request ).url , body.code , verifier )
        remember_token( store.scope , user_id , token , seconds )
        channel = YouTube( _control( request ) , store , user_id ).me()
    except ( oauth.SignInError , ApiError , web.WebError , quota.QuotaError ) as error:
        forget_token( store.scope , user_id )
        raise Refused( 409 , str( error ) ) from None
    if channel is None:
        forget_token( store.scope , user_id )
        oauth.revoke( refresh_token )
        raise Refused( 409 , "that Google account has no YouTube channel" )
    before = youtube_accounts.get_account( store , user_id )
    if before is not None and before.channel_id != channel[ "id" ]:
        # Another channel: nothing read from the old one may stay.
        youtube_accounts.disconnect( store , user_id )
    from app.library.catalog import thumbnail_of

    youtube_accounts.connect( store , user_id , channel[ "id" ] , channel[ "snippet" ].get( "title" , "" ) , thumbnail_of( channel[ "snippet" ] ) , refresh_token , comments )
    audit( request , KIND_ADMIN , "youtube connected" , { "channel_id": channel[ "id" ] } )
    _sync_soon( request )
    _tell( request )
    return OkReply( ok=True )


@route(
    "POST /api/youtube/disconnect" , summary="Disconnect YouTube" ,
    tag=TAG , access=SESSION_ONLY ,
    description="Ends the app's access at Google and deletes your subscriptions and playlists from the app. Nothing on YouTube changes." ,
)
def disconnect( request: Request ) -> OkReply:
    store , user_id = get_store( request ) , _me( request )
    account = youtube_accounts.get_account( store , user_id )
    if account is not None:
        try:
            oauth.revoke( youtube_accounts.refresh_token( store , account ) )
        except web.WebError:
            pass  # Forgotten here either way; Google's own page lists it too.
        youtube_accounts.disconnect( store , user_id )
        forget_token( store.scope , user_id )
        audit( request , KIND_ADMIN , "youtube disconnected" , { "channel_id": account.channel_id } )
        _tell( request )
    return OkReply( ok=True )


@route(
    "POST /api/youtube/sync" , summary="Sync now" ,
    tag=TAG , errors=( 409 , ) ,
    description="Read your subscriptions, playlists and new uploads from YouTube now. It happens every hour by itself." ,
    mcp="youtube_sync" ,
)
def sync_now( request: Request ) -> OkReply:
    if not youtube_accounts.want_sync( get_store( request ) , _me( request ) ):
        raise Refused( 409 , "connect YouTube on the Connections screen first" )
    _sync_soon( request )
    return OkReply( ok=True )


class Allowance( Reply ):
    """Units spent today. A read costs 1 and a playlist change 50."""

    used: int
    limit: Annotated[ int | None , Meta( description="Your daily limit, or null for no limit of ours. Google's still applies." ) ]
    google_used: int
    google_limit: int
    searches_used: int
    searches_limit: int
    resets_at: DateTime


@route(
    "GET /api/youtube/allowance" , summary="Today's YouTube allowance" ,
    tag=TAG , description="How many YouTube units you and the whole app have used today, and when the count starts again." ,
    mcp="youtube_allowance" , read_only=True ,
)
def allowance( request: Request ) -> Allowance:
    control , person = _control( request ) , quota.person_key( get_store( request ).scope , _me( request ) )
    day = quota.today( control )
    return Allowance(
        used=day.by_user.get( person , 0 ) , limit=quota.limits( control ).for_person( person , quota.people( control ) ) ,
        google_used=quota.DAILY_UNITS if day.exhausted else day.units , google_limit=quota.DAILY_UNITS ,
        searches_used=day.searches , searches_limit=quota.DAILY_SEARCHES , resets_at=to_iso( quota.resets_at() ) ,
    )

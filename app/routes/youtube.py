"""Connecting YouTube, and the daily allowance.

The Google client is the instance's, set by an admin. Each person connects
their own channel, from a browser session only: an API key must not be able to
attach a YouTube account, or let go of one. Neither secret is ever answered.
"""
from __future__ import annotations

from typing import Annotated , ClassVar , Literal

from msgspec import Meta
from starlette.requests import Request

from app.apidocs import ADMIN , PATH , SESSION_ONLY , Reply , route
from app.apidocs import Request as RequestType
from app.core.logs import KIND_ADMIN
from app.core.security import actor_from , scope_from
from app.library import owned
from app.library.catalog import Catalog
from app.library.sync import JOB_NAME , TOPIC
from app.models import to_iso , users , youtube_accounts
from app.routes.admin import OkReply
from app.routes.helpers import DateTime , Refused , get_config , get_store
from app.routes.logs import audit
from app.youtube import oauth , quota , web
from app.youtube.client import ApiError , YouTube , forget_token , remember_token

TAG = "YouTube"


def _me( request: Request ) -> int:
    return actor_from( request ).user.id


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


class YouTubeStatus( Reply ):
    google_ready: Annotated[ bool , Meta( description="An admin has set the Google client, so people can connect." ) ]
    client_id: str
    redirect_uri: Annotated[ str , Meta( description="The address to allow in Google Cloud." ) ]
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
        google_ready=bool( youtube_accounts.client_id( store ) ) ,
        client_id=youtube_accounts.client_id( store ) ,
        redirect_uri=oauth.redirect_uri( get_config( request ).url ) ,
        channel=None if account is None else Channel(
            channel_id=account.channel_id , title=account.title , thumbnail=account.thumbnail , status=account.status ,  # type: ignore[arg-type]
            connected_at=to_iso( account.connected_at ) , synced_at=to_iso( account.synced_at ) , syncing=account.sync_wanted , sync_error=account.sync_error ,
        ) ,
        subscriptions=len( subscribed ) , playlists=len( owned.playlists( store , user_id ) ) , videos=counts[ "videos" ] , waiting=counts[ "waiting" ] ,
    )


class SetClient( RequestType ):
    client_id: Annotated[ str , Meta( pattern=r"^[0-9a-zA-Z._-]{10,200}\.apps\.googleusercontent\.com$" , extra={ "error": "that is not a Google client ID: it ends in .apps.googleusercontent.com" } ) ]
    client_secret: Annotated[ str , Meta( min_length=10 , max_length=200 , extra={ "error": "enter the client secret Google showed" } ) ]


@route(
    "POST /api/admin/youtube/client" , summary="Set the Google client" ,
    tag=TAG , role=ADMIN , access=SESSION_ONLY ,
    description="The Google Cloud OAuth client everyone connects YouTube with. The secret is stored encrypted and never shown again." ,
)
def set_client( request: Request , body: SetClient ) -> OkReply:
    youtube_accounts.set_client( get_store( request ) , body.client_id.strip() , body.client_secret.strip() )
    audit( request , KIND_ADMIN , "google client set" , { "client_id": body.client_id } )
    return OkReply( ok=True )


class ConnectReply( Reply ):
    url: Annotated[ str , Meta( description="Google's page, to send the browser to." ) ]


@route(
    "POST /api/youtube/connect" , summary="Start connecting YouTube" ,
    tag=TAG , access=SESSION_ONLY , errors=( 409 , ) ,
    description="Answers Google's sign-in page. Google sends the browser back to the Connections screen, which finishes it." ,
)
def connect( request: Request ) -> ConnectReply:
    store = get_store( request )
    client_id = youtube_accounts.client_id( store )
    if not client_id:
        raise Refused( 409 , "an admin has to set the Google client first" )
    verifier = oauth.new_verifier()
    state = youtube_accounts.start_state( store , _me( request ) , verifier )
    return ConnectReply( url=oauth.consent_url( client_id , get_config( request ).url , state , verifier ) )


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
    client = youtube_accounts.get_client( store )
    verifier = youtube_accounts.take_state( store , user_id , body.state )
    if client is None or verifier is None:
        raise Refused( 400 , "this sign-in has expired; start again" )
    try:
        refresh_token , token , seconds = oauth.exchange( client , get_config( request ).url , body.code , verifier )
        remember_token( store.scope , user_id , token , seconds )
        channel = YouTube( store , user_id ).me()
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

    youtube_accounts.connect( store , user_id , channel[ "id" ] , channel[ "snippet" ].get( "title" , "" ) , thumbnail_of( channel[ "snippet" ] ) , refresh_token )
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
    store , user_id = get_store( request ) , _me( request )
    day = quota.today( store )
    return Allowance(
        used=day.by_user.get( str( user_id ) , 0 ) , limit=quota.limits( store ).for_user( user_id , quota.people( store ) ) ,
        google_used=quota.DAILY_UNITS if day.exhausted else day.units , google_limit=quota.DAILY_UNITS ,
        searches_used=day.searches , searches_limit=quota.DAILY_SEARCHES , resets_at=to_iso( quota.resets_at() ) ,
    )


class PersonAllowance( Reply ):
    user_id: int
    display_name: str
    channel: str
    used: int
    own: Annotated[ bool , Meta( description="Has a limit of their own rather than the default." ) ]
    limit: int | None


class AllowancesReply( Reply ):
    mode: Literal[ "unlimited" , "split" , "fixed" ]
    units: int
    people: list[ PersonAllowance ]


@route(
    "GET /api/admin/youtube/allowances" , summary="Everyone's YouTube allowance" ,
    tag=TAG , role=ADMIN , description="The default daily limit, and each connected person's own limit and what they used today." ,
    mcp="admin_youtube_allowances" , read_only=True ,
)
def allowances( request: Request ) -> AllowancesReply:
    store = get_store( request )
    found , day = quota.limits( store ) , quota.today( store )
    names = { user.id: user.display_name for user in users.list_users( store ) }
    connected = youtube_accounts.list_accounts( store )
    return AllowancesReply( mode=found.mode , units=found.units , people=[  # type: ignore[arg-type]
        PersonAllowance(
            user_id=account.user_id , display_name=names.get( account.user_id , "" ) , channel=account.title , used=day.by_user.get( str( account.user_id ) , 0 ) ,
            own=str( account.user_id ) in found.own , limit=found.for_user( account.user_id , len( connected ) ) ,
        ) for account in connected
    ] )


Units = Annotated[ int , Meta( ge=0 , le=quota.DAILY_UNITS , extra={ "error": "units must be 0-10000" } ) ]


class SetDefaultAllowance( RequestType ):
    mode: Annotated[ Literal[ "unlimited" , "split" , "fixed" ] , Meta( description="unlimited: no limit of ours. split: Google's daily units shared evenly. fixed: units each." ) ]
    units: Units = 0


@route(
    "POST /api/admin/youtube/allowances/default" , summary="Set the default allowance" ,
    tag=TAG , role=ADMIN , description="The daily limit for everyone without one of their own." ,
    mcp="admin_set_default_allowance" ,
)
def set_default_allowance( request: Request , body: SetDefaultAllowance ) -> OkReply:
    quota.set_default( get_store( request ) , body.mode , body.units )
    audit( request , KIND_ADMIN , "youtube default allowance set" , { "mode": body.mode , "units": body.units } )
    _tell( request )
    return OkReply( ok=True )


class SetPersonAllowance( RequestType , kw_only=True ):
    user_id: Annotated[ int , PATH ]
    mode: Annotated[ Literal[ "default" , "unlimited" , "fixed" ] , Meta( description="default: the same as everyone. unlimited: no limit of ours. fixed: units." ) ]
    units: Units = 0


@route(
    "POST /api/admin/youtube/allowances/{user_id}" , summary="Set one person's allowance" ,
    tag=TAG , role=ADMIN , errors=( 404 , ) , description="Give one person a daily limit of their own, no limit, or the default again." ,
    mcp="admin_set_person_allowance" ,
)
def set_person_allowance( request: Request , body: SetPersonAllowance ) -> OkReply:
    store = get_store( request )
    if users.get_user( store , body.user_id ) is None:
        raise Refused( 404 , "no such user" )
    quota.set_own( store , body.user_id , None if body.mode == "unlimited" else body.units , clear=body.mode == "default" )
    audit( request , KIND_ADMIN , "youtube allowance set" , { "user_id": body.user_id , "mode": body.mode , "units": body.units } )
    _tell( request )
    return OkReply( ok=True )

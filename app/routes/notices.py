"""Notifications on a person's phone when a playlist starts, stops or
finishes: what they want to be told, and the keys it takes. The owner's app
tokens, for everyone, are set in the control session."""
from __future__ import annotations

from typing import Annotated , Any , ClassVar , Literal

from msgspec import Meta
from starlette.requests import Request

from app.apidocs import OWNER , PATH , SESSION_ONLY , Reply , route
from app.apidocs import Request as RequestType
from app.core import webhooks
from app.core.logs import KIND_ADMIN
from app.core.security import RequireControl , actor_from , manager_from
from app.models import notices
from app.routes.admin import OkReply
from app.routes.helpers import Refused , get_config , get_store
from app.routes.logs import audit

TAG = "Notifications"

Service = Literal[ "pushover" , "ipb" ]
ServicePath = Annotated[ Service , PATH , Meta( description="pushover, or ipb for an iPB server." ) ]
KeyText = Annotated[ str , Meta( pattern=r"^([A-Za-z0-9_-]{8,200})?$" , extra={ "error": "a key is 8-200 letters, digits, - or _" } ) ]
Address = Annotated[ str , Meta( max_length=500 , description="iPB's address, such as https://ipb.example.com. Not for Pushover." ) ]


class NoticeService( Reply ):
    api_name: ClassVar[ str ] = "NoticeService"
    service: Service
    ready: Annotated[ bool , Meta( description="Whether everything is there to send." ) ]
    user_set: Annotated[ bool , Meta( description="Whether your user key is set. It is never shown." ) ]
    token_set: Annotated[ bool , Meta( description="Whether an app token of your own is set." ) ]
    shared: Annotated[ bool , Meta( description="Whether the owner has set an app token for everyone, so your user key is enough." ) ]
    url: Annotated[ str , Meta( description="An iPB address of your own. Empty: the owner's." ) ]
    error: Annotated[ str , Meta( description="Why the last one did not arrive. Empty: it did." ) ]


class NoticesReply( Reply ):
    started: bool
    stopped: bool
    finished: bool
    wait: Annotated[ int , Meta( description="How many minutes nothing has to play before a playlist counts as stopped." ) ]
    services: list[ NoticeService ]


def _show( request: Request ) -> NoticesReply:
    mine , owners = notices.of_person( get_store( request ) , actor_from( request ).user.id ) , notices.of_owner( manager_from( request ).control )
    return NoticesReply(
        started=mine[ "started" ] , stopped=mine[ "stopped" ] , finished=mine[ "finished" ] , wait=mine[ "wait" ] ,
        services=[ NoticeService(
            service=service , ready=notices.is_ready( mine , owners , service ) , user_set=bool( mine[ service + "_user" ] ) , token_set=bool( mine[ service + "_token" ] ) ,  # type: ignore[arg-type]
            shared=bool( owners[ service + "_token" ] ) and ( service == notices.PUSHOVER or bool( owners[ "ipb_url" ] ) ) , url=mine[ "ipb_url" ] if service == notices.IPB else "" , error=( mine[ "failed" ] or {} ).get( service , "" ) ,
        ) for service in notices.SERVICES ] ,
    )


@route(
    "GET /api/notices" , summary="Your notifications" ,
    tag=TAG , description="What you are told on your phone when one of your playlists starts, stops or finishes, and which services are set up for it. One playlist is switched on or off in its player settings (notices)." ,
    mcp="get_notifications" , read_only=True ,
)
def get_notices( request: Request ) -> NoticesReply:
    return _show( request )


class SetNotices( RequestType , kw_only=True ):
    started: Annotated[ bool | None , Meta( description="Told once a playlist has played for 10 seconds." ) ] = None
    stopped: Annotated[ bool | None , Meta( description="Told when nothing has played on any device for the wait. A shorter pause is not told." ) ] = None
    finished: Annotated[ bool | None , Meta( description="Told when the last video ended." ) ] = None
    wait: Annotated[ int , Meta( ge=notices.SHORTEST_WAIT , le=notices.LONGEST_WAIT , description="In minutes." , extra={ "error": "wait 1-120 minutes" } ) ] | None = None


@route(
    "POST /api/notices" , summary="Choose what you are told" ,
    tag=TAG , description="What is left out stays as it was." ,
    mcp="set_notifications" ,
)
def set_notices( request: Request , body: SetNotices ) -> NoticesReply:
    notices.set_choices( get_store( request ) , actor_from( request ).user.id , body.started , body.stopped , body.finished , body.wait )
    return _show( request )


def _address( request: Request , service: str , url: str | None ) -> str | None:
    if url is None or service != notices.IPB:
        return None
    url = url.strip().rstrip( "/" )
    refused = webhooks.check_url( url , get_config( request ).webhooks.allow_private_targets ) if url else ""
    if refused:
        raise Refused( 400 , refused )
    return url


class SetNoticeKeys( RequestType , kw_only=True ):
    service: ServicePath
    user: Annotated[ KeyText | None , Meta( description="Your user key." ) ] = None
    token: Annotated[ KeyText | None , Meta( description="An app token of your own. Empty: the owner's." ) ] = None
    url: Address | None = None


@route(
    "POST /api/notices/keys/{service}" , summary="Set your keys for a service" ,
    tag=TAG , errors=( 400 , ) , description="They are stored encrypted and never shown again. What is left out stays, and an empty text forgets it. An iPB address of your own needs an app token of your own: the owner's is only ever sent to the owner's address." ,
    mcp_http="Keys are entered in the app, by the person they belong to." ,
)
def set_notice_keys( request: Request , body: SetNoticeKeys ) -> NoticesReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    url = _address( request , body.service , body.url )
    if url and not ( body.token or body.token is None and notices.of_person( store , user_id )[ "ipb_token" ] ):
        raise Refused( 400 , "an address of your own needs its app token too" )
    notices.set_keys( store , user_id , body.service , body.user , body.token , url )
    return _show( request )


class NoticeTried( Reply ):
    api_name: ClassVar[ str ] = "NoticeTried"
    service: Service
    error: Annotated[ str , Meta( description="Empty when it was taken." ) ]


class TestReply( Reply ):
    sent: Annotated[ list[ NoticeTried ] , Meta( description="One for each service that is set up." ) ]


class SendTest( RequestType ):
    pass


@route(
    "POST /api/notices/test" , summary="Send a test notification" ,
    tag=TAG , description="Sends one to your own phone now, by each service that is set up." ,
    mcp="send_test_notification" ,
)
def test_notices( request: Request , body: SendTest ) -> TestReply:
    sender: Any = request.app.state.notices
    return TestReply( sent=[ NoticeTried( service=service , error=error ) for service , error in sender.test( get_store( request ) , actor_from( request ).user.id ) ] )


# -- the owner's ----------------------------------------------------------------


class OwnerNoticesReply( Reply ):
    pushover_set: Annotated[ bool , Meta( description="Whether a Pushover app token is set for everyone. It is never shown." ) ]
    ipb_set: bool
    ipb_url: str


def _owners( request: Request ) -> OwnerNoticesReply:
    found = notices.of_owner( manager_from( request ).control )
    return OwnerNoticesReply( pushover_set=bool( found[ "pushover_token" ] ) , ipb_set=bool( found[ "ipb_token" ] ) , ipb_url=found[ "ipb_url" ] )


@route(
    "GET /api/owner/notices" , summary="App tokens for notifications" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] ,
    description="Which app tokens everyone, in every instance, can use for their notifications." ,
)
def get_owner_notices( request: Request ) -> OwnerNoticesReply:
    return _owners( request )


class SetOwnerNotices( RequestType , kw_only=True ):
    service: ServicePath
    token: Annotated[ KeyText | None , Meta( description="The app token." ) ] = None
    url: Address | None = None


@route(
    "POST /api/owner/notices/{service}" , summary="Set an app token for notifications" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] , errors=( 400 , ) ,
    description="With it, a person only enters their user key. It is stored encrypted and never shown again. What is left out stays, and an empty text forgets it. An iPB token works only on the server that made it, so iPB needs its address too." ,
)
def set_owner_notices( request: Request , body: SetOwnerNotices ) -> OwnerNoticesReply:
    control = manager_from( request ).control
    url = _address( request , body.service , body.url )
    if body.service == notices.IPB and url and not body.token and url != notices.of_owner( control )[ "ipb_url" ]:
        raise Refused( 400 , "another address needs its app token too" )
    notices.set_owner( control , body.service , body.token , url )
    audit( request , KIND_ADMIN , "notification app token set" , { "service": body.service } )
    return _owners( request )

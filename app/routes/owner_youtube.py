"""The owner's YouTube setup: the Google client and the daily allowance, for
every instance at once.

Google counts units per Google Cloud project, and there is one project for the
whole server, so both belong to the owner's control session and live in
control.db. Nothing inside an instance can read or change them.
"""
from __future__ import annotations

from typing import Annotated , Literal

from msgspec import Meta
from starlette.requests import Request

from app.apidocs import OWNER , PATH , SESSION_ONLY , Reply , route
from app.apidocs import Request as RequestType
from app.core.db import Store
from app.core.logs import KIND_ADMIN
from app.core.security import RequireControl , manager_from
from app.core.instances import Instance
from app.library.sync import TOPIC
from app.models import to_iso , users , youtube_accounts
from app.routes.admin import OkReply
from app.routes.helpers import DateTime , Refused , get_config
from app.routes.logs import audit
from app.routes.owner_instances import IID_PATTERN , acquire_instance
from app.youtube import oauth , quota

TAG = "YouTube"


def _tell_every_instance( request: Request ) -> None:
    for instance in manager_from( request ).active():
        request.app.state.changes.tell( instance.iid , TOPIC )


class ConnectedPerson( Reply ):
    iid: str
    instance: Annotated[ str , Meta( description="The name of the instance they are in." ) ]
    user_id: int
    display_name: str
    channel: str
    used: int
    own: Annotated[ bool , Meta( description="Has a limit of their own rather than the default." ) ]
    limit: int | None


class YouTubeSetup( Reply ):
    client_id: Annotated[ str , Meta( description="The Google client in use, or empty." ) ]
    redirect_uri: Annotated[ str , Meta( description="The address to allow in Google Cloud." ) ]
    google_used: int
    google_limit: int
    resets_at: DateTime
    mode: Literal[ "unlimited" , "split" , "fixed" ]
    units: int
    people: list[ ConnectedPerson ]


@route(
    "GET /api/owner/youtube" , summary="YouTube setup" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] ,
    description="The Google client every instance uses, today's units, the default daily limit, and everyone who connected YouTube." ,
)
def youtube_setup( request: Request ) -> YouTubeSetup:
    manager = manager_from( request )
    control = manager.control
    limits , day = quota.limits( control ) , quota.today( control )
    found: list[ tuple[ Instance , youtube_accounts.Account , str ] ] = []

    def visit( instance: Instance , store: Store ) -> None:
        accounts = youtube_accounts.list_accounts( store )
        names = { user.id: user.display_name for user in users.list_users( store ) } if accounts else {}
        found.extend( ( instance , account , names.get( account.user_id , "" ) ) for account in accounts )

    manager.each( visit )
    people = []
    for instance , account , name in found:
        person = quota.person_key( instance.iid , account.user_id )
        people.append( ConnectedPerson(
            iid=instance.iid , instance=instance.name , user_id=account.user_id , display_name=name , channel=account.title ,
            used=day.by_user.get( person , 0 ) , own=person in limits.own , limit=limits.for_person( person , len( found ) ) ,
        ) )
    return YouTubeSetup(
        client_id=youtube_accounts.client_id( control ) , redirect_uri=oauth.redirect_uri( get_config( request ).url ) ,
        google_used=quota.DAILY_UNITS if day.exhausted else day.units , google_limit=quota.DAILY_UNITS , resets_at=to_iso( quota.resets_at() ) ,
        mode=limits.mode , units=limits.units , people=people ,  # type: ignore[arg-type]
    )


class SetClient( RequestType ):
    client_id: Annotated[ str , Meta( pattern=r"^[0-9a-zA-Z._-]{10,200}\.apps\.googleusercontent\.com$" , extra={ "error": "that is not a Google client ID: it ends in .apps.googleusercontent.com" } ) ]
    client_secret: Annotated[ str , Meta( min_length=10 , max_length=200 , extra={ "error": "enter the client secret Google showed" } ) ]


@route(
    "POST /api/owner/youtube/client" , summary="Set the Google client" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] ,
    description="The Google Cloud OAuth client everyone, in every instance, connects YouTube with. The secret is stored encrypted and never shown again." ,
)
def set_client( request: Request , body: SetClient ) -> OkReply:
    youtube_accounts.set_client( manager_from( request ).control , body.client_id.strip() , body.client_secret.strip() )
    audit( request , KIND_ADMIN , "google client set" , { "client_id": body.client_id } )
    _tell_every_instance( request )
    return OkReply( ok=True )


Units = Annotated[ int , Meta( ge=0 , le=quota.DAILY_UNITS , extra={ "error": "units must be 0-10000" } ) ]


class SetDefaultAllowance( RequestType ):
    mode: Annotated[ Literal[ "unlimited" , "split" , "fixed" ] , Meta( description="unlimited: no limit of ours. split: Google's daily units shared evenly. fixed: units each." ) ]
    units: Units = 0


@route(
    "POST /api/owner/youtube/allowances/default" , summary="Set the default allowance" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] ,
    description="The daily limit for everyone, in every instance, without one of their own." ,
)
def set_default_allowance( request: Request , body: SetDefaultAllowance ) -> OkReply:
    quota.set_default( manager_from( request ).control , body.mode , body.units )
    audit( request , KIND_ADMIN , "youtube default allowance set" , { "mode": body.mode , "units": body.units } )
    _tell_every_instance( request )
    return OkReply( ok=True )


class SetPersonAllowance( RequestType , kw_only=True ):
    iid: Annotated[ str , PATH , Meta( pattern=IID_PATTERN , extra={ "error": "no such instance" } ) ]
    user_id: Annotated[ int , PATH ]
    mode: Annotated[ Literal[ "default" , "unlimited" , "fixed" ] , Meta( description="default: the same as everyone. unlimited: no limit of ours. fixed: units." ) ]
    units: Units = 0


@route(
    "POST /api/owner/youtube/allowances/{iid}/{user_id}" , summary="Set one person's allowance" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] , errors=( 404 , 410 , 503 ) ,
    description="Give one person a daily limit of their own, no limit, or the default again." ,
)
def set_person_allowance( request: Request , body: SetPersonAllowance ) -> OkReply:
    store , release = acquire_instance( request , body.iid )
    try:
        if users.get_user( store , body.user_id ) is None:
            raise Refused( 404 , "no such user" )
    finally:
        release()
    person = quota.person_key( body.iid , body.user_id )
    quota.set_own( manager_from( request ).control , person , None if body.mode == "unlimited" else body.units , clear=body.mode == "default" )
    audit( request , KIND_ADMIN , "youtube allowance set" , { "instance": body.iid , "user_id": body.user_id , "mode": body.mode , "units": body.units } )
    request.app.state.changes.tell( body.iid , TOPIC )
    return OkReply( ok=True )

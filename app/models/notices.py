"""Who is told on their phone when a playlist starts, stops or finishes, by
Pushover (https://pushover.net/api) or iPB, which takes the same fields. What
happens is found out in app/lists/sessions.py; app/core/notices.py sends it.

The owner can set an app token for each service, and iPB's address, for
everyone: that is kept in control.db. A person enters their user key, and may
use an app token, and an iPB address, of their own. The owner's token goes only
to the owner's address, never to one a person typed.

Keys and tokens are sealed with their own subkey on top of the record's
encryption (sealed.SEALED_FIELDS), and no route ever answers one.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime , timedelta
from typing import Any , Mapping

from app.core import encryption
from app.core.db import BUCKET_NOTICE_OUTBOX , BUCKET_NOTICES , Record , Store , Transaction
from app.library import player
from app.lists import store as lists
from app.models import from_iso , to_iso , utc_now

PUSHOVER = "pushover"
IPB = "ipb"
SERVICES = ( PUSHOVER , IPB )
PUSHOVER_URL = "https://api.pushover.net/1/messages.json"
IPB_PATH = "/api/v1/messages"

STARTED , STOPPED , FINISHED = "started" , "stopped" , "finished"
KINDS = ( STARTED , STOPPED , FINISHED )
# How long nothing has to play before a playlist counts as stopped, in minutes.
WAIT , SHORTEST_WAIT , LONGEST_WAIT = 10 , 1 , 120

OWNER = "owner"
# The most both services take, in characters.
LONGEST_TITLE , LONGEST_TEXT = 250 , 1024
# After each failure, and how long it is tried at all.
BACKOFF = ( timedelta( minutes=1 ) , timedelta( minutes=2 ) , timedelta( minutes=5 ) , timedelta( minutes=10 ) , timedelta( minutes=20 ) )
GIVE_UP = timedelta( hours=1 )


@dataclass( frozen=True )
class Target:
    """Where one person's notifications go, by one service."""

    service: str
    url: str
    token: str
    user: str


def _seal( store: Store , value: str ) -> str:
    return encryption.xchacha_encrypt_string( encryption.subkey( store.root , encryption.PURPOSE_NOTICES ) , value ) if value else ""


def _open( store: Store , sealed: str ) -> str:
    return encryption.xchacha_decrypt_string( encryption.subkey( store.root , encryption.PURPOSE_NOTICES ) , sealed ) if sealed else ""


def empty( user_id: int ) -> Record:
    return {
        "user_id": user_id , STARTED: True , STOPPED: True , FINISHED: True , "wait": WAIT ,
        "pushover_user": "" , "pushover_token": "" , "ipb_user": "" , "ipb_token": "" , "ipb_url": "" , "failed": {} ,
    }


def of_person( store: Store , user_id: int ) -> Record:
    return { **empty( user_id ) , **( store.get( BUCKET_NOTICES , user_id ) or {} ) }


def of_person_tx( tx: Transaction , user_id: int ) -> Record:
    return { **empty( user_id ) , **( tx.get( BUCKET_NOTICES , user_id ) or {} ) }


def of_owner( control: Store ) -> Record:
    return { "pushover_token": "" , "ipb_token": "" , "ipb_url": "" , **( control.get( BUCKET_NOTICES , OWNER ) or {} ) }


def is_ready( mine: Mapping[ str , Any ] , owners: Mapping[ str , Any ] , service: str ) -> bool:
    """Whether there is all it takes to send."""
    if not mine[ service + "_user" ]:
        return False
    if service == IPB and mine[ "ipb_url" ]:
        return bool( mine[ "ipb_token" ] )
    return bool( mine[ service + "_token" ] or owners[ service + "_token" ] ) and ( service == PUSHOVER or bool( owners[ "ipb_url" ] ) )


def ready( control: Store , store: Store , user_id: int ) -> list[ str ]:
    record = store.get( BUCKET_NOTICES , user_id )
    if record is None:
        return []
    mine , owners = { **empty( user_id ) , **record } , of_owner( control )
    return [ service for service in SERVICES if is_ready( mine , owners , service ) ]


def target( control: Store , store: Store , user_id: int , service: str ) -> Target | None:
    mine , owners = of_person( store , user_id ) , of_owner( control )
    if not is_ready( mine , owners , service ):
        return None
    own = mine[ service + "_token" ]
    token = _open( store , own ) if own else _open( control , owners[ service + "_token" ] )
    url = PUSHOVER_URL if service == PUSHOVER else ( mine[ "ipb_url" ] or owners[ "ipb_url" ] ).rstrip( "/" ) + IPB_PATH
    return Target( service , url , token , _open( store , mine[ service + "_user" ] ) )


def _set( store: Store , key: Any , usual: Record , sealed: Mapping[ str , str | None ] , plain: Mapping[ str , Any ] ) -> None:
    """None leaves a value as it is, and "" forgets it."""
    with store.transaction() as tx:
        record = { **usual , **( tx.get( BUCKET_NOTICES , key ) or {} ) }
        record.update( { name: _seal( store , value ) for name , value in sealed.items() if value is not None } )
        record.update( { name: value for name , value in plain.items() if value is not None } )
        tx.put( BUCKET_NOTICES , key , record )


def set_choices( store: Store , user_id: int , started: bool | None , stopped: bool | None , finished: bool | None , wait: int | None ) -> None:
    _set( store , user_id , empty( user_id ) , {} , { STARTED: started , STOPPED: stopped , FINISHED: finished , "wait": wait } )


def set_keys( store: Store , user_id: int , service: str , user: str | None , token: str | None , url: str | None ) -> None:
    _set( store , user_id , empty( user_id ) , { service + "_user": user , service + "_token": token } , { "ipb_url": url if service == IPB else None } )
    note_failure( store , user_id , service , "" )


def set_owner( control: Store , service: str , token: str | None , url: str | None ) -> None:
    _set( control , OWNER , {} , { service + "_token": token } , { "ipb_url": url if service == IPB else None } )


def note_failure( store: Store , user_id: int , service: str , error: str ) -> None:
    """Why the last one did not arrive, for the person to see. "": it did."""
    record = store.get( BUCKET_NOTICES , user_id )
    if record is None or ( record.get( "failed" ) or {} ).get( service , "" ) == error:
        return
    store.update_value( BUCKET_NOTICES , user_id , lambda found: found.update( failed={ **( found.get( "failed" ) or {} ) , service: error } ) )


def wants( tx: Transaction , user_id: int , kind: str , found: lists.OwnList | None ) -> bool:
    """Whether the person is to be told of this. A playlist can say on or off
    for itself (player.CHOICES); found is None for a schedule or one of
    YouTube's, which do as the person's settings say."""
    if not of_person_tx( tx , user_id )[ kind ]:
        return False
    said = player.clean( found.player ).get( "notices" , "" ) if found is not None else ""
    return ( said or player.of_person_tx( tx , user_id ).get( "notices" , "on" ) ) != "off"


# -- on their way -------------------------------------------------------------


def _cut( text: str , most: int ) -> str:
    return text if len( text ) <= most else text[ :most - 1 ] + "\u2026"


def queue( tx: Transaction , user_id: int , services: list[ str ] , title: str , text: str ) -> None:
    now = to_iso( utc_now() )
    for service in services:
        key = encryption.url_token( 12 )
        tx.put( BUCKET_NOTICE_OUTBOX , key , { "id": key , "user_id": user_id , "service": service , "title": _cut( title , LONGEST_TITLE ) , "text": _cut( text , LONGEST_TEXT ) , "at": now , "next_at": now , "tries": 0 } )


def due( store: Store , now: datetime , most: int ) -> list[ Record ]:
    found = [ record for _ , record in store.all( BUCKET_NOTICE_OUTBOX ) if ( from_iso( record[ "next_at" ] ) or now ) <= now ]
    return sorted( found , key=lambda record: record[ "at" ] )[ :most ]


def settle( store: Store , record: Record , again: bool , now: datetime ) -> None:
    """After an attempt. again: it failed in a way that waiting may fix."""
    tries = record[ "tries" ]
    at = now + BACKOFF[ min( tries , len( BACKOFF ) - 1 ) ]
    if not again or at - ( from_iso( record[ "at" ] ) or now ) > GIVE_UP:
        store.delete( BUCKET_NOTICE_OUTBOX , record[ "id" ] )
        return
    store.put( BUCKET_NOTICE_OUTBOX , record[ "id" ] , { **record , "tries": tries + 1 , "next_at": to_iso( at ) } )


def forget_tx( tx: Transaction , user_id: int ) -> None:
    tx.delete( BUCKET_NOTICES , user_id )
    tx.delete_where( BUCKET_NOTICE_OUTBOX , lambda _ , record: record[ "user_id" ] == user_id )

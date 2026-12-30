"""How loud each video plays, as a person set it: a percentage of whatever
their device is set to, since no page can read or set the device's own volume.
Beside it, which of YouTube's two sound settings the video gets: Stable volume
or Voice boost. YouTube allows one at a time. And whether its captions show.

One record per person, with only what differs from the usual: 100, and
the setting YouTube chose."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.db import BUCKET_USERS , BUCKET_VOLUMES , Store

# What open pages watch, to follow a change made on another device.
TOPIC = "volumes"

FULL = 100
# "" is as YouTube has it, "off" is neither.
EFFECTS = ( "" , "stable" , "voice" , "off" )
CAPTIONS = ( "" , "on" , "off" )


@dataclass( frozen=True )
class Sound:
    volume: int = FULL
    effect: str = ""
    captions: str = ""


def empty( user_id: int ) -> dict[ str , Any ]:
    return { "user_id": user_id , "volume": {} , "effect": {} , "captions": {} }


def of_video( store: Store , user_id: int , video: str ) -> Sound:
    record = store.get( BUCKET_VOLUMES , user_id ) or empty( user_id )
    return Sound( record[ "volume" ].get( video , FULL ) , record[ "effect" ].get( video , "" ) , record[ "captions" ].get( video , "" ) )


def put( store: Store , user_id: int , video: str , volume: int | None = None , effect: str | None = None , captions: str | None = None ) -> None:
    """None leaves that part as it is."""
    with store.transaction() as tx:
        record = tx.get( BUCKET_VOLUMES , user_id ) or empty( user_id )
        for part , value , usual in ( ( "volume" , volume , FULL ) , ( "effect" , effect , "" ) , ( "captions" , captions , "" ) ):
            if value == usual:
                record[ part ].pop( video , None )
            elif value is not None:
                record[ part ][ video ] = value
        tx.put( BUCKET_VOLUMES , user_id , record )


def sweep( store: Store ) -> int:
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    if all( key in people for key , _ in store.all( BUCKET_VOLUMES ) ):
        return 0
    return store.delete_where( BUCKET_VOLUMES , lambda key , _: key not in people )

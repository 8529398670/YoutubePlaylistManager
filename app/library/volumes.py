"""How loud each video plays, as a person set it: a percentage of whatever
their device is set to, since no page can read or set the device's own volume.
Beside it, which of YouTube's two sound settings the video gets: Stable volume
or Voice boost. YouTube allows one at a time. And whether its captions show.

One record per person, with only what was set for a video. The rest is as
usual: as the playlist that plays says, or else the person's player settings
(app/library/player.py), or else as loud as the device and as YouTube has it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.db import BUCKET_USERS , BUCKET_VOLUMES , Store

# What open pages watch, to follow a change made on another device.
TOPIC = "volumes"

FULL = 100
# As a volume to set: back to the usual. As one that is set: None.
USUAL = -1
# "" is as YouTube has it, "off" is neither.
EFFECTS = ( "" , "stable" , "voice" , "off" )
CAPTIONS = ( "" , "on" , "off" )


@dataclass( frozen=True )
class Sound:
    volume: int | None = None
    effect: str = ""
    captions: str = ""


@dataclass( frozen=True )
class Change:
    """None leaves that part as it is."""

    volume: int | None = None
    effect: str | None = None
    captions: str | None = None


def empty( user_id: int ) -> dict[ str , Any ]:
    return { "user_id": user_id , "volume": {} , "effect": {} , "captions": {} }


def _of( record: dict[ str , Any ] , video: str ) -> Sound:
    return Sound( record[ "volume" ].get( video ) , record[ "effect" ].get( video , "" ) , record[ "captions" ].get( video , "" ) )


def of_video( store: Store , user_id: int , video: str ) -> Sound:
    record = store.get( BUCKET_VOLUMES , user_id ) or empty( user_id )
    return _of( record , video )


def put( store: Store , user_id: int , video: str , volume: int | None = None , effect: str | None = None , captions: str | None = None ) -> None:
    put_many( store , user_id , { video: Change( volume , effect , captions ) } )


def put_many( store: Store , user_id: int , wanted: dict[ str , Change ] ) -> dict[ str , Sound ]:
    """All at once, or none. Answers what each video was set to before."""
    with store.transaction() as tx:
        record = tx.get( BUCKET_VOLUMES , user_id ) or empty( user_id )
        before = { video: _of( record , video ) for video in wanted }
        for video , change in wanted.items():
            for part , usual in ( ( "volume" , USUAL ) , ( "effect" , "" ) , ( "captions" , "" ) ):
                value = getattr( change , part )
                if value == usual:
                    record[ part ].pop( video , None )
                elif value is not None:
                    record[ part ][ video ] = value
        tx.put( BUCKET_VOLUMES , user_id , record )
    return before


def sweep( store: Store ) -> int:
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    if all( key in people for key , _ in store.all( BUCKET_VOLUMES ) ):
        return 0
    return store.delete_where( BUCKET_VOLUMES , lambda key , _: key not in people )

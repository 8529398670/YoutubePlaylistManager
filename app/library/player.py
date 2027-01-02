"""How the app's own player behaves (static/js/player.js): a person's own
settings, and those of one of their playlists, which come first. A video's own
volume, captions and sound (app/library/volumes.py) come before both.

A setting that is not kept is "": a playlist then does as the person's settings
say, and those do as the player usually does.

A person's settings are in the same record as their volumes."""
from __future__ import annotations

from typing import Any

from app.core.db import BUCKET_VOLUMES , Store , Transaction
from app.library import volumes

# volume: a percentage of the device's own, as text, so that "" is not set.
# captions: off is kept off, also where YouTube turns them on by itself.
# buttons: over the video and gone after a moment, under it and folded away, or
# always under it. design: how they look over the video. fullscreen: whether playing goes there. history: whether
# YouTube may add what plays to its own watch history; this app keeps its own.
# together: whether devices on the same playlist play in step. Each device can
# choose for itself, which it remembers and which comes before both.
# censor: whether bad words are censored (app/censor/rules.py).
# notices: whether the person is told on their phone when a playlist starts,
# stops or finishes (app/models/notices.py).
CHOICES: dict[ str , tuple[ str , ... ] ] = {
    "volume": ( "" , *map( str , range( volumes.FULL + 1 ) ) ) ,
    "captions": volumes.CAPTIONS ,
    "effect": volumes.EFFECTS ,
    "buttons": ( "" , "over" , "fold" , "always" ) ,
    "design": ( "" , "calm" , "bar" , "big" ) ,
    "fullscreen": ( "" , "on" , "off" ) ,
    "history": ( "" , "on" , "off" ) ,
    "together": ( "" , "on" , "off" ) ,
    "notices": ( "" , "on" , "off" ) ,
    "censor": ( "" , "on" , "off" ) ,
}


def clean( values: Any ) -> dict[ str , str ]:
    """Only what is a setting, and set."""
    found = values if isinstance( values , dict ) else {}
    return { name: found[ name ] for name , allowed in CHOICES.items() if isinstance( found.get( name ) , str ) and found[ name ] and found[ name ] in allowed }


def merged( old: dict[ str , str ] , changes: dict[ str , str | None ] ) -> dict[ str , str ]:
    """None leaves a setting as it is."""
    return clean( { **old , **{ name: value for name , value in changes.items() if value is not None } } )


def of_person( store: Store , user_id: int ) -> dict[ str , str ]:
    return clean( ( store.get( BUCKET_VOLUMES , user_id ) or {} ).get( "player" ) )


def of_person_tx( tx: Transaction , user_id: int ) -> dict[ str , str ]:
    return clean( ( tx.get( BUCKET_VOLUMES , user_id ) or {} ).get( "player" ) )


def put( store: Store , user_id: int , changes: dict[ str , str | None ] ) -> dict[ str , str ]:
    with store.transaction() as tx:
        record = tx.get( BUCKET_VOLUMES , user_id ) or volumes.empty( user_id )
        record[ "player" ] = merged( clean( record.get( "player" ) ) , changes )
        tx.put( BUCKET_VOLUMES , user_id , record )
    return dict( record[ "player" ] )

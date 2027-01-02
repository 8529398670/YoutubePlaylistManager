"""Whose Modal token a scan uses: the person's own, or else the owner's where
that is shared and there is time left today, or else none, and then it is done
on this server."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.censor import store
from app.core.db import Store
from app.library.catalog import Catalog

# For a video whose length is not known yet.
USUAL_SECONDS = 900


@dataclass( frozen=True )
class Paid:
    token: tuple[ str , str ]
    # Whose token it is, 0 for the owner's, and the database that is in.
    who: int
    place: Store
    # Whose minutes they are.
    user: str

    def heard( self , milliseconds: int ) -> None:
        store.add_seconds( self.place , self.user , round( milliseconds / 1000 ) )


def user_of( db: Store , who: int ) -> str:
    """A person of any instance, in the owner's count."""
    return f"{db.scope}:{who}"


def for_scan( control: Store , db: Store , record: Mapping[ str , Any ] ) -> Paid | None:
    """With the owner's token, only what fits in the rest of the day's limit."""
    who = record[ "who" ]
    mine = store.person( db , who ) if who else store.empty( 0 )
    if mine[ "modal" ] == "off":
        return None
    own = store.token_of( db , mine ) if who else None
    if own is not None:
        return Paid( own , who , db , str( who ) )
    owners = store.settings( control )
    token = store.token_of( control , owners ) if owners[ "share" ] else None
    user = user_of( db , who )
    if token is None or store.seconds_today( control , user ) + _seconds_left( db , record ) > owners[ "minutes" ] * 60:
        return None
    return Paid( token , 0 , control , user )


def _seconds_left( db: Store , record: Mapping[ str , Any ] ) -> int:
    """What is still to be listened to."""
    length = record[ "seconds" ] or Catalog( db ).durations( [ record[ "video" ] ] ).get( record[ "video" ] ) or USUAL_SECONDS
    return max( int( length - sum( end - start for start , end in record[ "pieces" ] ) / 1000 ) , 0 )

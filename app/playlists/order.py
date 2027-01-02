"""Which order a playlist is in, worked out from its videos, and where another
video belongs in it. YouTube tells no app how a playlist is sorted, and one
kept by hand is often only nearly in order."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from typing import Any , Callable , Mapping , Sequence

Row = Mapping[ str , Any ]
# An entry ("added" is when it went in) and its video, as the catalog has it.
Entry = tuple[ Row , Row ]

KEYS: dict[ str , Callable[ [ Row , Row ] , Any ] ] = {
    "title": lambda _ , row: ( row.get( "title" ) or "" ).casefold() or None ,
    "channel": lambda _ , row: ( row.get( "channel_title" ) or "" ).casefold() or None ,
    "published": lambda _ , row: row.get( "published_at" ) or None ,
    "added": lambda item , _: item.get( "added" ) or None ,
    "duration": lambda _ , row: row.get( "duration" ) ,
    "views": lambda _ , row: row.get( "views" ) ,
}
# What a playlist can be found to be sorted by. When videos were added comes
# last: a playlist that grows at one end is always in that order, whatever
# else it is sorted by. Views are left out, since they change by themselves.
FOUND = ( "published" , "title" , "duration" , "channel" , "added" )
# Fewer videos are too often in some order by chance.
LEAST = 5
# How much of the playlist has to be in order.
SHARE = 0.9


@dataclass( frozen=True )
class Order:
    by: str
    descending: bool = False


def _in_order( values: Sequence[ Any ] ) -> int:
    """How many are in the longest run that never goes down."""
    tails: list[ Any ] = []
    for value in values:
        at = bisect_right( tails , value )
        tails[ at:at + 1 ] = [ value ]
    return len( tails )


def find( entries: Sequence[ Entry ] ) -> Order | None:
    for by in FOUND:
        values = [ value for item , row in entries if ( value := KEYS[ by ]( item , row ) ) is not None ]
        # One channel's videos are not sorted by channel.
        if len( values ) < max( LEAST , SHARE * len( entries ) ) or len( set( values ) ) < 3:
            continue
        up , down = _in_order( values ) , _in_order( values[ ::-1 ] )
        if max( up , down ) >= SHARE * len( values ):
            return Order( by , down > up )
    return None


def place( entries: Sequence[ Entry ] , order: Order , new: Entry ) -> int | None:
    """How many of the entries go before the new one: as few as possible end
    up on its wrong side, and equal ones go before it. None when what the
    order goes by is not known of it."""
    key = KEYS[ order.by ]
    mine = key( *new )
    if mine is None:
        return None

    def sides( entry: Entry ) -> tuple[ int , int ]:
        """What it costs before the new one, and after it."""
        value = key( *entry )
        if value is None:
            return 0 , 0
        if value == mine:
            return 0 , 1
        return ( 0 , 2 ) if ( value > mine if order.descending else value < mine ) else ( 2 , 0 )

    costs = [ sides( entry ) for entry in entries ]
    cost = least = sum( after for _ , after in costs )
    best = 0
    for n , ( before , after ) in enumerate( costs , 1 ):
        cost += before - after
        if cost < least:
            least , best = cost , n
    return best

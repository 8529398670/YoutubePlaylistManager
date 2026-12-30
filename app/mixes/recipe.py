"""How a playlist is filled: its recipe. The recipe is part of the playlist's
own record (OwnList.mix) and holds only what is fixed:

    { style , steps , size , hour , keepers , made_day , tried_at }

A step is { kinds , count , channel }. A count or a size of 0, and a channel
of "", are left to what was learned (app/mixes/learn.py); set by hand, they
stay as they were set.
"""
from __future__ import annotations

from typing import Any

from app.lists import store as lists
from app.mixes import kinds

# How the chosen videos are put in order.
# mixed: step by step, kinds taking turns. calm: the longest last. spread: no
# channel twice in a row. shows: what was begun first, then episodes, then films.
MIXED = "mixed"
CALM = "calm"
SPREAD = "spread"
SHOWS = "shows"
STYLES = ( MIXED , CALM , SPREAD , SHOWS )

MAX_STEPS = 8
MAX_COUNT = 20
MIN_SIZE , MAX_SIZE = 1 , 50
MAX_KEEPERS = 10
# Not at midnight: what plays then is still yesterday's.
HOUR = 5

Recipe = dict[ str , Any ]


def step( *names: str , count: int = 0 , channel: str = "" ) -> dict[ str , Any ]:
    return { "kinds": list( names ) , "count": count , "channel": channel }


def recipe( style: str , steps: list[ dict[ str , Any ] ] , size: int = 0 , keepers: int = 0 ) -> Recipe:
    return { "style": style , "steps": steps , "size": size , "hour": HOUR , "keepers": keepers , "made_day": "" , "tried_at": 0.0 }


def now_playing() -> Recipe:
    """A song first, then vlogs, then the rest in turns."""
    return recipe( MIXED , [ step( kinds.MUSIC , count=1 ) , step( kinds.VLOG ) , step( kinds.LEARNING , kinds.ASMR , kinds.TV , kinds.PODCAST ) ] , keepers=2 )


# (name, address, kind, recipe) of the playlists every person starts with
# besides Now Playing.
MODES = (
    ( "Sleep / ASMR" , "sleep" , lists.KIND_DAILY , lambda: recipe( CALM , [ step( kinds.ASMR ) ] , size=8 ) ),
    ( "Podcasts" , "podcasts" , lists.KIND_WATCH , lambda: recipe( SHOWS , [ step( kinds.PODCAST ) ] , size=10 ) ),
    ( "Music" , "music" , lists.KIND_DAILY , lambda: recipe( SPREAD , [ step( kinds.MUSIC ) ] , size=25 ) ),
    ( "TV & movies" , "tv-movies" , lists.KIND_WATCH , lambda: recipe( SHOWS , [ step( kinds.TV ) , step( kinds.MOVIE ) ] , size=12 ) ),
)


def clean( value: Any ) -> Recipe:
    """A recipe from outside (an export), or {} when it is none."""
    if not isinstance( value , dict ) or value.get( "style" ) not in STYLES or not isinstance( value.get( "steps" ) , list ):
        return {}

    def number( found: Any , least: int , most: int ) -> int:
        return max( least , min( most , found ) ) if isinstance( found , int ) and not isinstance( found , bool ) else least

    steps = [
        step( *dict.fromkeys( name for name in each[ "kinds" ] if isinstance( name , str ) and name in kinds.KINDS ) , count=number( each.get( "count" ) , 0 , MAX_COUNT ) , channel=str( each.get( "channel" ) or "" )[ :60 ] )
        for each in value[ "steps" ][ :MAX_STEPS ] if isinstance( each , dict ) and isinstance( each.get( "kinds" ) , list )
    ]
    steps = [ each for each in steps if each[ "kinds" ] ]
    if not steps:
        return {}
    made = recipe( value[ "style" ] , steps , size=number( value.get( "size" ) , 0 , MAX_SIZE ) , keepers=number( value.get( "keepers" ) , 0 , MAX_KEEPERS ) )
    made[ "hour" ] = number( value.get( "hour" , HOUR ) , 0 , 23 )
    return made

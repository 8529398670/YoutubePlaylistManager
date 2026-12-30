"""What a person's watching says about how a mix should be made: how much of
each kind, in what part of the day's watching, which kind follows which, which
kinds they watch again, and how many videos make a day.

Worked out each time from what is stored already, like the ranking
(app/playlists/scoring.py), so there is nothing to get out of step. Every
number starts from a usual one that counts as much as some weeks of watching,
so a single evening moves nothing far.
"""
from __future__ import annotations

from collections import Counter , defaultdict
from dataclasses import dataclass , field
from datetime import date
from statistics import median
from typing import Any , Iterable , Mapping , Sequence

from app.mixes import kinds
from app.playlists import scoring

DAYS = 60
HALF_LIFE = 21.0
# Below this much of it, a video was only looked at.
BEGUN = 20

# What is usual before anything was learned: the share of a day, how far into
# the day's watching it comes (0 is first, 1 last), and how often one is
# watched again on another day.
SHARE = { kinds.MUSIC: 0.08 , kinds.VLOG: 0.2 , kinds.PODCAST: 0.16 , kinds.ASMR: 0.16 , kinds.TV: 0.14 , kinds.MOVIE: 0.08 , kinds.LEARNING: 0.12 , kinds.OTHER: 0.06 }
PLACE = { kinds.MUSIC: 0.1 , kinds.VLOG: 0.3 , kinds.PODCAST: 0.55 , kinds.ASMR: 0.85 , kinds.TV: 0.6 , kinds.MOVIE: 0.75 , kinds.LEARNING: 0.45 , kinds.OTHER: 0.5 }
AGAIN = 0.05
SIZE = 12
LEAST_SIZE , MOST_SIZE = 6 , 20
FEWEST_DAYS = 7

# How many videos' worth the usual numbers count for.
DOUBT_SHARE = 30.0
DOUBT_PLACE = 10.0
DOUBT_FOLLOW = 5.0
DOUBT_AGAIN = 20.0

# What a skip takes from its video's channel and from its kind's share, by the
# reason given. "not_now" and "seen" say nothing about either.
SKIP_CHANNEL = { "": 0.15 , "mood": 0.1 , "long": 0.1 , "dull": 0.4 , "never": 1.0 }
SKIP_KIND = { "": 0.3 , "mood": 1.0 , "dull": 0.5 }
MOST_AGAINST = 1.2


@dataclass
class Learned:
    share: dict[ str , float ] = field( default_factory=lambda: dict( SHARE ) )
    place: dict[ str , float ] = field( default_factory=lambda: dict( PLACE ) )
    again: dict[ str , float ] = field( default_factory=lambda: { kind: AGAIN for kind in kinds.KINDS } )
    # (kind before, kind after): above 1 when it follows more than its share.
    follow: dict[ tuple[ str , str ] , float ] = field( default_factory=dict )
    size: int = SIZE
    # Plain counts, for showing.
    plays: dict[ str , int ] = field( default_factory=dict )
    finishes: dict[ str , int ] = field( default_factory=dict )
    # The channels of each kind, the most watched first: (id, name, plays).
    channels: dict[ str , list[ tuple[ str , str , int ] ] ] = field( default_factory=dict )
    # What speaks against a channel, 0 to MOST_AGAINST.
    against: dict[ str , float ] = field( default_factory=dict )
    # Lengths skipped for being too long, by kind.
    too_long: dict[ str , list[ int ] ] = field( default_factory=dict )

    def count( self , names: Sequence[ str ] , among: Iterable[ str ] , size: int ) -> int:
        """How many of size are of these kinds, where all are among some."""
        return max( 1 , round( size * sum( self.share[ name ] for name in names ) / sum( self.share[ name ] for name in { *names , *among } ) ) )

    def length_cost( self , kind: str , duration: int ) -> float:
        return min( 0.4 , 0.2 * sum( duration >= 0.9 * each for each in self.too_long.get( kind , () ) ) )


@dataclass( frozen=True )
class Seen:
    """One video on one day, as the history has it."""

    day: str
    video: str
    kind: str
    channel: str
    channel_title: str
    percent: int


def _age( today: date , day: str ) -> float:
    return max( 0.0 , ( today - date.fromisoformat( day[ :10 ] ) ).days )


def _fade( age: float , half: float = HALF_LIFE ) -> float:
    return 0.5 ** ( age / half )


def learn( seen: Iterable[ Seen ] , skips: Iterable[ Mapping[ str , Any ] ] , kind_of: Mapping[ str , str ] , channel_of: Mapping[ str , str ] , today: date ) -> Learned:
    """seen is newest first, as the history is. skips are app/lists/skips.py's
    records; kind_of and channel_of know their videos."""
    made = Learned()
    days: dict[ str , list[ Seen ] ] = defaultdict( list )
    for each in seen:
        days[ each.day ].append( each )

    weight: Counter[ str ] = Counter()
    places: Counter[ str ] = Counter()
    placed: Counter[ str ] = Counter()
    pairs: Counter[ tuple[ str , str ] ] = Counter()
    before: Counter[ str ] = Counter()
    on_days: dict[ str , set[ str ] ] = defaultdict( set )
    kind_by_video: dict[ str , str ] = {}
    names: dict[ str , str ] = {}
    channels: dict[ str , Counter[ str ] ] = defaultdict( Counter )
    plays: Counter[ str ] = Counter()
    finishes: Counter[ str ] = Counter()
    for day , newest_first in days.items():
        fade = _fade( _age( today , day ) )
        ordered = newest_first[ ::-1 ]
        for at , each in enumerate( ordered ):
            begun = each.percent == 0 or each.percent >= BEGUN
            weight[ each.kind ] += fade * ( 1.0 if begun else 0.3 )
            if len( ordered ) >= 4:
                places[ each.kind ] += fade * at / ( len( ordered ) - 1 )
                placed[ each.kind ] += fade
            if at:
                pairs[ ( ordered[ at - 1 ].kind , each.kind ) ] += fade
                before[ ordered[ at - 1 ].kind ] += fade
            on_days[ each.video ].add( day )
            kind_by_video[ each.video ] = each.kind
            plays[ each.kind ] += 1
            finishes[ each.kind ] += each.percent >= scoring.FINISHED
            if each.channel:
                channels[ each.kind ][ each.channel ] += 1
                names.setdefault( each.channel , each.channel_title )

    against: Counter[ str ] = Counter()
    for record in skips:
        kind , channel = kind_of.get( record[ "video" ] , "" ) , channel_of.get( record[ "video" ] , "" )
        fade = _fade( _age( today , record[ "at" ] ) , 60.0 )
        if channel:
            against[ channel ] += fade * SKIP_CHANNEL.get( record[ "why" ] , 0.0 )
        if kind:
            weight[ kind ] -= fade * SKIP_KIND.get( record[ "why" ] , 0.0 )
        if kind and record[ "why" ] == "long" and record[ "duration" ]:
            made.too_long.setdefault( kind , [] ).append( record[ "duration" ] )
    made.against = { channel: min( MOST_AGAINST , value ) for channel , value in against.items() }

    total = sum( max( 0.0 , value ) for value in weight.values() )
    made.share = { kind: ( max( 0.0 , weight[ kind ] ) + DOUBT_SHARE * SHARE[ kind ] ) / ( total + DOUBT_SHARE ) for kind in kinds.KINDS }
    made.place = { kind: ( places[ kind ] + DOUBT_PLACE * PLACE[ kind ] ) / ( placed[ kind ] + DOUBT_PLACE ) for kind in kinds.KINDS }
    for first in kinds.KINDS:
        for then in kinds.KINDS:
            usual = made.share[ then ]
            rate = ( pairs[ ( first , then ) ] + DOUBT_FOLLOW * usual ) / ( before[ first ] + DOUBT_FOLLOW )
            made.follow[ ( first , then ) ] = max( 0.5 , min( 2.0 , rate / usual ) )
    for kind in kinds.KINDS:
        videos = [ len( on_days[ video ] ) > 1 for video , its in kind_by_video.items() if its == kind ]
        made.again[ kind ] = ( sum( videos ) + DOUBT_AGAIN * AGAIN ) / ( len( videos ) + DOUBT_AGAIN )
    if len( days ) >= FEWEST_DAYS:
        made.size = max( LEAST_SIZE , min( MOST_SIZE , round( median( len( { each.video for each in found } ) for found in days.values() ) ) ) )
    made.plays , made.finishes = dict( plays ) , dict( finishes )
    made.channels = { kind: [ ( channel , names[ channel ] , count ) for channel , count in found.most_common( 12 ) ] for kind , found in channels.items() }
    return made


def arrange( wanted: Mapping[ str , int ] , learned: Learned , before: str = "" , offset: int = 0 , size: int = 0 ) -> list[ str ]:
    """An order for so many videos of each kind, never the same kind twice in
    a row while another is left. offset is how many come before these in the
    day, and size how many there are in all."""
    left = { kind: count for kind , count in wanted.items() if count > 0 }
    size = max( size , offset + sum( left.values() ) )
    out: list[ str ] = []
    while left:
        at = ( offset + len( out ) ) / max( 1 , size - 1 )
        choices = [ kind for kind in left if kind != before ] or list( left )
        # Whatever is most of what is left must not be left till last, or it
        # would have to follow itself.
        most = max( left , key=lambda kind: left[ kind ] )
        if most in choices and left[ most ] > sum( left.values() ) - left[ most ]:
            choices = [ most ]
        before = max( choices , key=lambda kind: ( left[ kind ] ** 0.5 * learned.follow.get( ( before , kind ) , 1.0 ) * ( 1.4 - abs( at - learned.place[ kind ] ) ) , kind ) )
        out.append( before )
        left[ before ] -= 1
        if not left[ before ]:
            del left[ before ]
    return out

"""What the videos a person put in their managed playlists have in common, set
against those they did not: by channel, words in the title, and length.

These are leanings, not rules. They move a video up or down the ranking by at
most NUDGE, fade with age, and never keep one out or put one in: the rules of
the playlist, and how often a channel is played (scoring.LIKELY), decide that.

Worked out each time from what is stored already:

    added      a yes, or a video put in by hand
    not added  a no; one a refresh added that was taken out unwatched; and,
               counting for less, one passed over to answer another below it

A video a refresh added by itself says nothing until the person acts on it, so
the ranking does not learn from its own choices.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass , field
from datetime import datetime , timedelta
from typing import Any , Container , Iterable , Mapping , Sequence

from app.core.db import Record , Store
from app.library import owned , suggestions
from app.library.catalog import Catalog
from app.models import from_iso
from app.playlists import runs
from app.playlists.rules import Managed

# The most a leaning adds to a score or takes from it.
NUDGE = 0.3
# What was done this many days ago counts half as much.
HALF_LIFE = 60.0
PASSED = 0.25
# One passed over is still being decided on for this long.
SETTLED = timedelta( days=1 )
# As far back as the log of changes goes, less a day: with no log, a video a
# refresh added cannot be told from one put in by hand.
SINCE = runs.KEEP - timedelta( days=1 )
# Worth of evidence for "no leaning" that every trait starts with, and how many
# videos a trait needs before it counts at all.
DOUBT = 4.0
FEWEST = 3
# Reasons in the log for a video the person asked for.
ASKED = frozenset( { "homepage" , "hand" } )
# A reason mentions the leaning only when it moves the score by this much.
NOTABLE = 0.05

CHANNEL = "channel"
WORD = "word"
LENGTH = "length"

LENGTHS = ( ( 300 , "under_5" ) , ( 1200 , "5_to_20" ) , ( 3600 , "20_to_60" ) )
LONGEST = "over_60"

COMMON = frozenset( (
    "about after all and are because been before but can did does ever every first for from full get got had has have here his her how into its just last like "
    "made make more most much new not now off official one only our out over part she some than that the their them then there these they this time top two "
    "using very video want was way were what when where which who why will with you your episode"
).split() )


@dataclass( frozen=True )
class Seen:
    """One video, and what the person did about it."""

    video: str
    title: str
    channel: str
    channel_title: str
    duration: int
    took: bool
    at: datetime
    strength: float = 1.0
    # A yes or a no, which the channel's own score counts already.
    said: bool = False


@dataclass
class Tally:
    took: float = 0.0
    total: float = 0.0
    # The part of both that was a yes or a no.
    said_took: float = 0.0
    said_total: float = 0.0
    # Plain counts, for showing.
    added: int = 0
    not_added: int = 0
    channels: set[ str ] = field( default_factory=set )

    def count( self , seen: Seen , weight: float ) -> None:
        self.took += weight * seen.took
        self.total += weight
        if seen.said:
            self.said_took += weight * seen.took
            self.said_total += weight
        self.added += seen.took
        self.not_added += not seen.took
        self.channels.add( seen.channel )


def words_of( title: str , channel_title: str = "" ) -> set[ str ]:
    """The words that may say what a video is about. The channel's own name in
    a title says only whose it is."""
    split = lambda text: { word.strip( "_" ) for word in re.findall( r"\w+" , text.casefold() ) }
    return { word for word in split( title ) - split( channel_title ) if len( word ) > 2 and not word.isdigit() and word not in COMMON }


def length_of( duration: int ) -> str:
    return next( ( name for most , name in LENGTHS if duration < most ) , LONGEST ) if duration > 0 else ""


@dataclass
class Trends:
    base: float = 0.5
    added: int = 0
    not_added: int = 0
    tallies: dict[ tuple[ str , str ] , Tally ] = field( default_factory=dict )
    names: dict[ str , str ] = field( default_factory=dict )

    def lean( self , kind: str , value: str , said: bool = True ) -> float:
        """-1 to 1: how much more, or less, often than usual videos with this
        trait are added. 0 until there is enough to go by."""
        found = self.tallies.get( ( kind , value ) )
        # Words of a single channel are that channel's trait, not their own.
        if found is None or found.added + found.not_added < FEWEST or ( kind == WORD and len( found.channels ) < 2 ):
            return 0.0
        took , total = ( found.took , found.total ) if said else ( found.took - found.said_took , found.total - found.said_total )
        return ( took + DOUBT * self.base ) / ( total + DOUBT ) - self.base

    def nudge( self , channel: str , duration: int , title: str , channel_title: str = "" ) -> float:
        """What the leanings add to a video's score: -NUDGE to NUDGE."""
        words = sorted( ( self.lean( WORD , word ) for word in words_of( title , channel_title ) ) , key=abs , reverse=True )[ :2 ]
        both = self.lean( CHANNEL , channel , said=False ) + 0.5 * self.lean( LENGTH , length_of( duration ) ) + sum( words ) / 2
        return NUDGE * max( -1.0 , min( 1.0 , both ) )

    def strongest( self , most: int ) -> list[ tuple[ str , str , float , Tally ] ]:
        """(kind, value, lean, tally), the clearest first."""
        found = [ ( kind , value , self.lean( kind , value ) , tally ) for ( kind , value ) , tally in self.tallies.items() ]
        return sorted( ( each for each in found if abs( each[ 2 ] ) >= NOTABLE ) , key=lambda each: ( -abs( each[ 2 ] ) , each[ 0 ] , each[ 1 ] ) )[ :most ]


def learn( evidence: Iterable[ Seen ] , now: datetime ) -> Trends:
    made = Trends()
    tallies: dict[ tuple[ str , str ] , Tally ] = defaultdict( Tally )
    took = total = 0.0
    for seen in evidence:
        weight = seen.strength * 0.5 ** ( max( 0.0 , ( now - seen.at ).total_seconds() / 86400 ) / HALF_LIFE )
        took , total = took + weight * seen.took , total + weight
        made.added += seen.took
        made.not_added += not seen.took
        traits = [ ( WORD , word ) for word in words_of( seen.title , seen.channel_title ) ]
        if seen.channel:
            traits.append( ( CHANNEL , seen.channel ) )
            made.names[ seen.channel ] = seen.channel_title or made.names.get( seen.channel , "" )
        if seen.duration > 0:
            traits.append( ( LENGTH , length_of( seen.duration ) ) )
        for trait in traits:
            tallies[ trait ].count( seen , weight )
    made.base = ( took + 1 ) / ( total + 2 )
    made.tallies = dict( tallies )
    return made


def _moment( text: Any ) -> datetime | None:
    try:
        return from_iso( str( text ).replace( "Z" , "+00:00" ) ) if text else None
    except ValueError:
        return None


def evidence( store: Store , user_id: int , managed: Sequence[ Managed ] , offers: Sequence[ Record ] , played: Container[ str ] , now: datetime ) -> list[ Seen ]:
    """What the person did about each video, once per video. A yes or no comes
    first, then what is in the playlists now, then what was in them."""
    since = now - SINCE
    # video -> ( took , when , strength , said )
    found: dict[ str , tuple[ bool , datetime , float , bool ] ] = {}
    titles: dict[ str , str ] = {}

    def note( video: str , took: bool , at: datetime | None , strength: float = 1.0 , said: bool = False ) -> None:
        if at is not None and video not in found:
            found[ video ] = ( took , at , strength , said )

    for record in offers:
        if record[ "answer" ]:
            note( record[ "video" ] , record[ "answer" ] == suggestions.YES , _moment( record[ "answered_at" ] ) , suggestions.ELSEWHERE if record.get( "scoped" ) else 1.0 , said=True )

    ids = { each.playlist_id for each in managed }
    changes = [ ( run.at , change ) for run in runs.of_person( store , user_id ) if run.playlist_id in ids for change in run.changes ]
    by_refresh: dict[ str , datetime ] = {}
    put_back: set[ str ] = set()
    for at , change in changes:
        titles.setdefault( change[ "video" ] , change[ "title" ] )
        if change[ "do" ] == "remove" and change.get( "undone" ):
            put_back.add( change[ "video" ] )
        elif change[ "do" ] == "add" and change[ "reason" ][ "code" ] not in ASKED:
            by_refresh.setdefault( change[ "video" ] , at )
    # Undoing a whole refresh is not about each video in it.
    undone = { change[ "video" ] for _ , change in changes if change[ "do" ] == "add" and change.get( "undone" ) }
    pinned = { video for each in managed for video in each.pinned }

    here: set[ str ] = set()
    for each in managed:
        playlist = owned.playlist( store , user_id , each.playlist_id )
        for item in playlist.items if playlist else ():
            here.add( item[ "video" ] )
            at = _moment( item.get( "added" ) )
            if at is not None and at >= since and item[ "video" ] not in by_refresh and item[ "video" ] not in put_back | pinned:
                note( item[ "video" ] , True , at )
    for at , change in changes:
        if change[ "do" ] == "remove" and not change.get( "undone" ) and change[ "video" ] not in by_refresh:
            note( change[ "video" ] , True , at )
    gone = { video for each in managed for video in ( *each.dropped , *each.left_with ) } - here
    for video in gone:
        if video in by_refresh and video not in undone and video not in played:
            note( video , False , by_refresh[ video ] )
    for record in offers:
        at = _moment( record.get( "passed_at" ) )
        if at is not None and since <= at < now - SETTLED and record[ "video" ] not in here and record[ "video" ] not in played and record[ "video" ] not in by_refresh:
            note( record[ "video" ] , False , at , PASSED )

    known = Catalog( store ).traits( found )
    offered: Mapping[ str , Record ] = { record[ "video" ]: record for record in offers }
    out = []
    for video , ( took , at , strength , said ) in found.items():
        row , offer = known.get( video ) or {} , offered.get( video ) or {}
        out.append( Seen(
            video , row.get( "title" ) or offer.get( "title" ) or titles.get( video , "" ) , row.get( "channel_id" ) or offer.get( "channel_id" , "" ) ,
            row.get( "channel_title" ) or offer.get( "channel" , "" ) , int( row.get( "duration" ) or offer.get( "duration" ) or 0 ) , took , at , strength , said ,
        ) )
    return out

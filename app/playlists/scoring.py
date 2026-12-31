"""Which videos a person is most likely to want, from what they played and
finished in the last 90 days, how they answered suggestions, and a small nudge
from what they tend to add (trends.py). Plain sums, no AI: a pick can always
say why it was made."""
from __future__ import annotations

from bisect import bisect_left , bisect_right
from collections import defaultdict
from dataclasses import dataclass , field
from datetime import date , datetime , timedelta
from typing import Any , Iterable , Mapping

from app.core.db import Store
from app.library import history , watched
from app.library.suggestions import ELSEWHERE , IN_PLAYLIST , SAME_KIND
from app.library.catalog import Catalog
from app.models import utc_now
from app.playlists.planner import Played
from app.playlists.trends import NOTABLE , Trends

DAYS = 90
# A play counts half as much for every this many days gone by.
HALF_LIFE = 30.0
FINISHED = 90
# Below this rate a channel's new videos are only offered, not added. Tried on
# two weeks of real history: against always adding 20 a day, 9 a day were
# added and 29 of the 30 that were later watched were still among them.
LIKELY = 0.05


def _weight( age_days: float ) -> float:
    return 0.5 ** ( max( 0.0 , age_days ) / HALF_LIFE )


@dataclass( frozen=True )
class Answer:
    """What was said in the menu of one of a channel's videos."""

    yes: bool
    lists: frozenset[ str ]
    kind: str

    def weight( self , place: str , kind: str ) -> float:
        if place and place in self.lists:
            return IN_PLAYLIST
        return SAME_KIND if kind and kind == self.kind else ELSEWHERE


@dataclass
class ChannelTaste:
    # Weighted by age: videos played, and new uploads there were to play.
    played: float = 0.0
    offered: float = 0.0
    # Plain counts, for the reason shown.
    plays: int = 0
    finishes: int = 0
    # Answers that count everywhere, and those that count where they were said.
    yes: int = 0
    no: int = 0
    said: list[ Answer ] = field( default_factory=list )

    def answers( self , place: str = "" , kind: str = "" ) -> float:
        """-1 to 1: what the answers say of a video of this kind, in this
        playlist."""
        yes = self.yes + sum( each.weight( place , kind ) for each in self.said if each.yes )
        no = self.no + sum( each.weight( place , kind ) for each in self.said if not each.yes )
        return ( yes - no ) / ( yes + no + 2 )


@dataclass
class Taste:
    channels: dict[ str , ChannelTaste ] = field( default_factory=lambda: defaultdict( ChannelTaste ) )
    # Lengths of the videos finished, in order.
    lengths: list[ int ] = field( default_factory=list )
    trends: Trends = field( default_factory=Trends )

    def rate( self , channel: str ) -> float:
        """How much of what the channel puts out gets played."""
        found = self.channels.get( channel ) or ChannelTaste()
        return min( 1.0 , ( found.played + 0.1 ) / ( found.offered + 2.0 ) )

    def score( self , channel: str , duration: int , title: str = "" , channel_title: str = "" , place: str = "" , kind: str = "" ) -> float:
        """Mostly how much of the channel's output gets played, then how often
        that is finished, how usual the length is, past answers, and what they
        tend to add. place is the playlist it is for, kind the video's."""
        found = self.channels.get( channel ) or ChannelTaste()
        finish = ( found.finishes + 1 ) / ( found.plays + 2 )
        return self.rate( channel ) + 0.25 * finish + 0.25 * self.length_fit( duration ) + 0.4 * found.answers( place , kind ) + self.trends.nudge( channel , duration , title , channel_title )

    def length_fit( self , duration: int ) -> float:
        """The share of finished videos between two thirds and one and a half
        times as long."""
        if not self.lengths or duration <= 0:
            return 0.0
        return ( bisect_right( self.lengths , duration * 1.5 ) - bisect_left( self.lengths , duration / 1.5 ) ) / len( self.lengths )

    def reason( self , channel: str , duration: int = 0 , title: str = "" , channel_title: str = "" ) -> dict[ str , Any ]:
        found = self.channels.get( channel ) or ChannelTaste()
        nudge = self.trends.nudge( channel , duration , title , channel_title )
        leaning = { "trend": "more" if nudge > 0 else "less" } if abs( nudge ) >= NOTABLE else {}
        return { "code": "channel" if found.plays else "new" , "plays": found.plays , "finishes": found.finishes , **leaning }


@dataclass
class Watching:
    """Everything the history says that a refresh needs, read once."""

    played: dict[ str , Played ]
    percents: dict[ str , int ]
    taste: Taste


def percent_of( progress: watched.Progress | None ) -> int:
    return max( progress.percent or 0 , progress.estimate or 0 ) if progress is not None else 0


def read( store: Store , user_id: int , subscribed: Iterable[ str ] , answers: Iterable[ Mapping[ str , Any ] ] = () , now: datetime | None = None ) -> Watching:
    now = now or utc_now()
    today = now.date()
    entries = history.entries( store , user_id )
    played: dict[ str , Played ] = {}
    for day , entry in entries:
        # Newest first, so the first one seen is the last time.
        played.setdefault( entry[ "video" ] , Played( day , entry[ "plays" ][ -1 ] if entry.get( "plays" ) else "" ) )
    since = ( today - timedelta( days=DAYS ) ).isoformat()
    recent = [ ( day , entry ) for day , entry in entries if day >= since and entry.get( "kind" ) != history.KIND_SHORT ]
    catalog = Catalog( store )
    known = catalog.traits( { entry[ "video" ] for _ , entry in recent } )
    percents = { video: percent_of( progress ) for video , progress in watched.of_videos( store , user_id , played ).items() }

    taste = Taste()
    seen: set[ str ] = set()
    for day , entry in recent:
        video , row = entry[ "video" ] , known.get( entry[ "video" ] ) or {}
        channel = entry.get( "channel_id" ) or row.get( "channel_id" ) or ""
        if row.get( "kind" ) == history.KIND_SHORT or video in seen:
            continue
        seen.add( video )
        finished = percents.get( video , 0 ) >= FINISHED
        length = row.get( "duration" ) or entry.get( "duration" ) or 0
        if finished and length:
            taste.lengths.append( length )
        if channel:
            found = taste.channels[ channel ]
            found.played += _weight( ( today - date.fromisoformat( day ) ).days )
            found.plays += 1
            found.finishes += finished
    taste.lengths.sort()
    for channel , published in catalog.uploads_since( subscribed , since ):
        taste.channels[ channel ].offered += _weight( ( today - date.fromisoformat( published[ :10 ] ) ).days )
    for answer in answers:
        if answer.get( "channel_id" ):
            found = taste.channels[ answer[ "channel_id" ] ]
            if answer.get( "scoped" ):
                found.said.append( Answer( answer[ "answer" ] == "yes" , frozenset( answer[ "lists" ] ) , answer[ "kind" ] ) )
                continue
            found.yes += answer[ "answer" ] == "yes"
            found.no += answer[ "answer" ] == "no"
    return Watching( played , percents , taste )

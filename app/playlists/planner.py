"""What a refresh would change. It only decides: a preview and the real thing
both ask here, so they agree, and nothing in this file writes anything."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass , field
from datetime import date , datetime
from typing import Any , Mapping , Sequence

from app.playlists.rules import Rules

# A refresh that removes more than half of a playlist asks first, unless it is
# this few videos.
FEW = 3


@dataclass( frozen=True )
class Played:
    """The last time a video was played: the day, and the moment if known."""

    day: str
    at: str = ""


@dataclass( frozen=True )
class Pick:
    """A video that could go in, with why. Best first in a list of them."""

    video: str
    channel: str
    title: str
    duration: int
    reason: dict[ str , Any ]
    score: float = 0.0
    # From a channel whose new videos the person tends to play.
    likely: bool = True


@dataclass
class Plan:
    # { item , video , position , reason }
    remove: list[ dict[ str , Any ] ] = field( default_factory=list )
    add: list[ Pick ] = field( default_factory=list )
    # Not taken: over the day's limit, or not likely enough.
    over: list[ Pick ] = field( default_factory=list )
    # Started and left alone, but kept, since the history may be out of date.
    held: int = 0
    # Where the first new one goes.
    position: int = 0
    many: bool = False


def _day_added( item: Mapping[ str , Any ] , rules: Rules ) -> str:
    try:
        return rules.now( datetime.fromisoformat( item[ "added" ].replace( "Z" , "+00:00" ) ) ).strftime( "%Y-%m-%d" )
    except ( KeyError , ValueError ):
        return ""


def played_since_added( item: Mapping[ str , Any ] , played: Played | None , rules: Rules ) -> bool:
    """One watched before it was added was put back on purpose. On the day
    itself the time decides, and without one it was played after."""
    if played is None:
        return False
    added = _day_added( item , rules )
    if played.day != added or not played.at:
        return played.day >= added
    return datetime.fromisoformat( played.at ) >= datetime.fromisoformat( item[ "added" ].replace( "Z" , "+00:00" ) )


def why_remove( item: Mapping[ str , Any ] , played: Played | None , percent: int , rules: Rules , today: str ) -> dict[ str , Any ] | None:
    if not played_since_added( item , played , rules ) or played is None:
        return None
    if percent >= rules.finished:
        return { "code": "finished" , "percent": percent }
    days = ( date.fromisoformat( today ) - date.fromisoformat( played.day ) ).days
    if rules.left_days and days >= rules.left_days:
        return { "code": "left" , "days": days , "percent": percent }
    return None


def top( items: Sequence[ Mapping[ str , Any ] ] , pinned: set[ str ] ) -> int:
    """The place below the pinned videos the playlist starts with."""
    place = 0
    while place < len( items ) and items[ place ][ "video" ] in pinned:
        place += 1
    return place


def plan(
    items: Sequence[ Mapping[ str , Any ] ] , rules: Rules , pinned: set[ str ] , played: Mapping[ str , Played ] , percents: Mapping[ str , int ] ,
    picks: Sequence[ Pick ] , today: str , fresh: bool = True , room: int | None = None ,
    restored: Mapping[ str , str ] | None = None ,
) -> Plan:
    """fresh is whether the history is up to date; room is how many may still
    be added today; restored is the day an undo put each video back."""
    made = Plan()
    if rules.removals:
        for position , item in enumerate( items ):
            if item[ "video" ] in pinned:
                continue
            last = played.get( item[ "video" ] )
            if last is not None and last.day <= ( restored or {} ).get( item[ "video" ] , "" ):
                continue
            reason = why_remove( item , last , percents.get( item[ "video" ] , 0 ) , rules , today )
            if reason is None:
                continue
            if reason[ "code" ] == "left" and not fresh:
                made.held += 1
                continue
            made.remove.append( { "item": item[ "item" ] , "video": item[ "video" ] , "position": position , "reason": reason } )
    made.many = len( made.remove ) > FEW and 2 * len( made.remove ) > len( items )
    made.position = top( items , pinned )
    if rules.subscriptions:
        room = rules.adds if room is None else room
        here = { item[ "video" ] for item in items }
        channels: Counter[ str ] = Counter()
        for pick in picks:
            if pick.video in here:
                continue
            if ( pick.likely or not rules.picky ) and len( made.add ) < room and channels[ pick.channel ] < rules.per_channel:
                channels[ pick.channel ] += 1
                made.add.append( pick )
            else:
                made.over.append( pick )
    return made

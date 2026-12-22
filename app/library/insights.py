"""What a person's watch history adds up to: each video over all the days it
was watched (the History screen's "by video" list and a video's own page),
and the totals, tops, months, hours and streaks of the Insights screen.

Worked out from the history (history.py) each time it is asked: nothing here
is stored. A day's entry counts as many playings as it has times, and as one
when only the day is known. Watch time is what the browser extension measured
where it did; elsewhere each playing counts as watched to the estimate from
YouTube's history page, or whole when there is none, so it is an estimate.
"""
from __future__ import annotations

from collections import Counter , defaultdict
from dataclasses import dataclass , field
from datetime import date , datetime , timedelta , timezone
from typing import Any , Iterable , Sequence

from app.core.db import Store
from app.library import history , watched
from app.library.catalog import Catalog
from app.models import utc_now

TOP = 10


@dataclass
class VideoStats:
    """One video over every day in the history it was watched."""

    video: str
    title: str = ""
    channel: str = ""
    channel_id: str = ""
    kind: str = ""
    duration: int = 0
    plays: int = 0
    days: list[ str ] = field( default_factory=list )
    # (day, time or ""), newest first.
    playings: list[ tuple[ str , str ] ] = field( default_factory=list )
    watch_seconds: float = 0.0
    measured: bool = False

    @property
    def first( self ) -> str:
        return self.playings[ -1 ][ 1 ] or self.playings[ -1 ][ 0 ] if self.playings else ""

    @property
    def last( self ) -> str:
        return self.playings[ 0 ][ 1 ] or self.playings[ 0 ][ 0 ] if self.playings else ""


def plays_of( entry: history.Entry ) -> int:
    return max( 1 , len( entry[ "plays" ] ) )


def describe( entry: history.Entry , known: dict[ str , Any ] | None ) -> tuple[ str , str , str , str , int ]:
    """title, channel, channel_id, kind ("short" or "video") and duration, the
    catalog's where it has them."""
    row = known or {}
    kind = history.KIND_SHORT if entry[ "kind" ] == history.KIND_SHORT or row.get( "kind" ) == history.KIND_SHORT else history.KIND_VIDEO
    return (
        row.get( "title" ) or entry[ "title" ] , row.get( "channel_title" ) or entry[ "channel" ] , row.get( "channel_id" ) or entry[ "channel_id" ] ,
        kind , int( row.get( "duration" ) or entry[ "duration" ] or 0 ) ,
    )


def matches( stats: VideoStats , wanted: str , kind: str ) -> bool:
    if kind and ( stats.kind == history.KIND_SHORT ) != ( kind == history.KIND_SHORT ):
        return False
    return not wanted or wanted in stats.title.lower() or wanted in stats.channel.lower()


def per_video(
    found: Sequence[ tuple[ str , history.Entry ] ] , known: dict[ str , dict[ str , Any ] ] , progress: dict[ str , watched.Progress ] ,
) -> dict[ str , VideoStats ]:
    """found is history.entries' answer, newest first; the answer keeps that
    order by each video's latest day."""
    videos: dict[ str , VideoStats ] = {}
    for day , entry in found:
        stats = videos.get( entry[ "video" ] )
        if stats is None:
            title , channel , channel_id , kind , duration = describe( entry , known.get( entry[ "video" ] ) )
            stats = videos[ entry[ "video" ] ] = VideoStats( entry[ "video" ] , title , channel , channel_id , kind , duration )
        stats.plays += plays_of( entry )
        stats.days.append( day )
        stats.playings += [ ( day , at ) for at in reversed( entry[ "plays" ] ) ] or [ ( day , "" ) ]
        if not stats.duration and entry[ "duration" ]:
            stats.duration = int( entry[ "duration" ] )
    for stats in videos.values():
        seen = progress.get( stats.video )
        if seen is not None and seen.seconds > 0:
            stats.watch_seconds , stats.measured = seen.seconds , True
        else:
            share = ( seen.estimate / 100 ) if seen is not None and seen.estimate else 1.0
            stats.watch_seconds = stats.plays * stats.duration * share
    return videos


SORTS = {
    "plays": lambda stats: ( stats.plays , stats.last ) ,
    "last": lambda stats: stats.last ,
    "first": lambda stats: stats.first ,
    "days": lambda stats: ( len( stats.days ) , stats.last ) ,
    "watch_time": lambda stats: ( stats.watch_seconds , stats.plays ) ,
    "title": lambda stats: stats.title.lower() ,
}


def sort( videos: Iterable[ VideoStats ] , by: str , descending: bool ) -> list[ VideoStats ]:
    return sorted( videos , key=SORTS[ by ] , reverse=descending )


def _local( at: str , offset: timedelta ) -> datetime:
    return datetime.fromisoformat( at ).astimezone( timezone( offset ) )


def streaks( days: Iterable[ str ] , today: date ) -> tuple[ tuple[ int , str , str ] , int ]:
    """The longest run of days in a row with something watched, as (length,
    from, to), and the run that reaches today or yesterday."""
    ordered = sorted( { date.fromisoformat( day ) for day in days } )
    longest , run_start , previous = ( 0 , "" , "" ) , None , None
    for each in ordered:
        if previous is None or each - previous != timedelta( days=1 ):
            run_start = each
        length = ( each - run_start ).days + 1
        if length > longest[ 0 ]:
            longest = ( length , run_start.isoformat() , each.isoformat() )
        previous = each
    current = 0
    if previous is not None and ( today - previous ).days <= 1:
        current = ( previous - run_start ).days + 1
    return longest , current


@dataclass
class Insights:
    plays: int = 0
    videos: int = 0
    rewatched: int = 0
    channels: int = 0
    short_plays: int = 0
    watch_seconds: float = 0.0
    measured_seconds: float = 0.0
    active_days: int = 0
    first_day: str = ""
    last_day: str = ""
    busiest_day: tuple[ str , int ] = ( "" , 0 )
    longest_streak: tuple[ int , str , str ] = ( 0 , "" , "" )
    current_streak: int = 0
    timed_plays: int = 0
    top_videos: list[ VideoStats ] = field( default_factory=list )
    # (channel, channel_id, plays, videos, seconds)
    top_channels: list[ tuple[ str , str , int , int , float ] ] = field( default_factory=list )
    # (month, plays, seconds), oldest first, every month from the first to the last.
    months: list[ tuple[ str , int , float ] ] = field( default_factory=list )
    # [weekday Monday=0][hour], counted from the playings whose time is known.
    hours: list[ list[ int ] ] = field( default_factory=lambda: [ [ 0 ] * 24 for _ in range( 7 ) ] )


def _months( first: str , last: str ) -> list[ str ]:
    year , month = int( first[ :4 ] ) , int( first[ 5:7 ] )
    found = []
    while f"{year:04d}-{month:02d}" <= last:
        found.append( f"{year:04d}-{month:02d}" )
        year , month = ( year + 1 , 1 ) if month == 12 else ( year , month + 1 )
    return found


def summarize(
    found: Sequence[ tuple[ str , history.Entry ] ] , videos: dict[ str , VideoStats ] , offset_minutes: int , today: date ,
) -> Insights:
    """found and videos for the same days and filter: history.entries' answer
    and per_video's of it."""
    result = Insights()
    if not found:
        return result
    offset = timedelta( minutes=offset_minutes )
    by_day: Counter[ str ] = Counter()
    month_plays: Counter[ str ] = Counter()
    month_seconds: defaultdict[ str , float ] = defaultdict( float )
    for day , entry in found:
        stats = videos[ entry[ "video" ] ]
        count = plays_of( entry )
        by_day[ day ] += count
        month_plays[ day[ :7 ] ] += count
        # A video's watch time is spread over its playings.
        month_seconds[ day[ :7 ] ] += stats.watch_seconds * count / stats.plays
        if stats.kind == history.KIND_SHORT:
            result.short_plays += count
        for at in entry[ "plays" ]:
            local = _local( at , offset )
            result.hours[ local.weekday() ][ local.hour ] += 1
            result.timed_plays += 1
    result.plays = sum( by_day.values() )
    result.videos = len( videos )
    result.rewatched = sum( stats.plays > 1 for stats in videos.values() )
    result.watch_seconds = sum( stats.watch_seconds for stats in videos.values() )
    result.measured_seconds = sum( stats.watch_seconds for stats in videos.values() if stats.measured )
    result.active_days = len( by_day )
    result.first_day , result.last_day = min( by_day ) , max( by_day )
    busiest = max( by_day.items() , key=lambda item: ( item[ 1 ] , item[ 0 ] ) )
    result.busiest_day = busiest
    result.longest_streak , result.current_streak = streaks( by_day , today )
    result.top_videos = sort( videos.values() , "plays" , True )[ :TOP ]
    channels: dict[ str , list[ Any ] ] = {}
    for stats in videos.values():
        name = stats.channel or "?"
        row = channels.setdefault( stats.channel_id or name , [ name , stats.channel_id , 0 , 0 , 0.0 ] )
        row[ 2 ] += stats.plays
        row[ 3 ] += 1
        row[ 4 ] += stats.watch_seconds
    result.channels = len( channels )
    result.top_channels = [ tuple( row ) for row in sorted( channels.values() , key=lambda row: ( row[ 2 ] , row[ 4 ] ) , reverse=True )[ :TOP ] ]  # type: ignore[misc]
    result.months = [ ( month , month_plays[ month ] , month_seconds[ month ] ) for month in _months( result.first_day[ :7 ] , result.last_day[ :7 ] ) ]
    return result


def per_channel( store: Store , user_id: int , days: int = 90 ) -> dict[ str , tuple[ int , str ] ]:
    """By channel id: how many videos were watched in the last days, each day
    once, and the last day one was."""
    entries = history.entries( store , user_id )
    known = Catalog( store ).videos( { entry[ "video" ] for _ , entry in entries if not entry.get( "channel_id" ) } )
    since = ( utc_now().date() - timedelta( days=days ) ).isoformat()
    found: dict[ str , tuple[ int , str ] ] = {}
    for day , entry in entries:
        channel = entry.get( "channel_id" ) or ( known.get( entry[ "video" ] ) or {} ).get( "channel_id" ) or ""
        if channel:
            count , last = found.get( channel , ( 0 , day ) )
            found[ channel ] = ( count + ( day >= since ) , last )
    return found

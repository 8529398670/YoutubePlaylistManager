"""Where each person is in each video they play in this app, one encrypted
record per person and video.

What is stored is every stretch that was played: from, to, when and on which
device. Nothing else is, so an accidental scrub can lose nothing: it only
begins another stretch, and the end of the one before is a place to go back
to. The spot to open a video at is worked out from the stretches.

The spot follows a stretch that goes on from it, one the person asked for with
a button, or one that has played for SETTLE_SECONDS. So after a slip of the
finger the spot stays where it was.

The player (static/js/player.js) sends a whole playing so far each time, with
its stretches numbered, so a report sent twice or late changes nothing.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC , datetime
from typing import Any , Iterable , Sequence

from app.core.db import BUCKET_PLACES , BUCKET_USERS , Record , Store , Transaction
from app.library import watched
from app.models import to_iso , utc_now

# A jump has to play this long before the spot moves to it.
SETTLE_SECONDS = 20
# Stretches this close go on from one another.
JOIN_SECONDS = 3
# Stopping this close to the end is the end: the video opens at its start.
END_SECONDS = 5
# A stretch shorter than this is not listed as a place to go back to.
LEAST_SECONDS = 1
MAX_STRETCHES = 200
MAX_TRAIL = 50

# { run , n , start , end , at , until , device , meant }: at and until are
# when it began and last played, in Unix seconds.
Stretch = dict[ str , Any ]


@dataclass( frozen=True )
class Report:
    """One playing of a video so far. run names the playing."""

    video_id: str
    run: str
    device: str
    duration: float
    stretches: Sequence[ Stretch ]


@dataclass( frozen=True )
class Place:
    video_id: str
    # Where to open the video: 0 once it is finished.
    spot: float
    duration: float
    finished: bool
    last_at: datetime
    # The places it was left at, newest first, one entry for each.
    trail: list[ Stretch ]


@dataclass( frozen=True )
class Share:
    """How much of a video was played since some moment."""

    percent: float
    # Whether the person is at its end now.
    finished: bool


def _key( user_id: int , video_id: str ) -> str:
    return f"{user_id}:{video_id}"


def settled( stretches: Iterable[ Stretch ] ) -> float:
    """Where the person is, given everything they played, on any device."""
    spot: float | None = None
    for each in sorted( stretches , key=lambda one: ( one[ "until" ] , one[ "at" ] ) ):
        if each[ "end" ] <= each[ "start" ] and not each[ "meant" ]:
            continue
        follows = spot is None or abs( each[ "start" ] - spot ) <= JOIN_SECONDS
        if follows or each[ "meant" ] or each[ "end" ] - each[ "start" ] >= SETTLE_SECONDS:
            spot = each[ "end" ]
    return spot or 0.0


def trail( stretches: Iterable[ Stretch ] ) -> list[ Stretch ]:
    """Every place that was left, newest first. One that a later stretch played
    past is only on the way to that one's end, and is left out."""
    places: list[ Stretch ] = []
    ordered = sorted( stretches , key=lambda one: ( one[ "until" ] , one[ "at" ] ) )
    for index , each in enumerate( ordered ):
        if each[ "end" ] - each[ "start" ] < LEAST_SECONDS:
            continue
        if any( later[ "start" ] <= each[ "end" ] + JOIN_SECONDS and later[ "end" ] >= each[ "end" ] + LEAST_SECONDS for later in ordered[ index + 1 : ] ):
            continue
        places.append( each )
    return places[ ::-1 ][ :MAX_TRAIL ]


def _trimmed( stretches: list[ Stretch ] ) -> list[ Stretch ]:
    """At most MAX_STRETCHES: the shortest go first, but never the newest."""
    if len( stretches ) <= MAX_STRETCHES:
        return stretches
    ordered = sorted( stretches , key=lambda one: one[ "until" ] )
    old , newest = ordered[ :-MAX_TRAIL ] , ordered[ -MAX_TRAIL: ]
    old.sort( key=lambda one: one[ "end" ] - one[ "start" ] , reverse=True )
    # Whatever is dropped, the spot may not move: keep the stretch that set it.
    spot = settled( stretches )
    kept = old[ : MAX_STRETCHES - MAX_TRAIL - 1 ] + newest
    if settled( kept ) != spot:
        kept.append( next( each for each in reversed( ordered ) if each[ "end" ] == spot ) )
    return kept


def _place( record: Record ) -> Place:
    spot , duration = settled( record[ "stretches" ] ) , record[ "duration" ]
    finished = duration > 0 and spot >= duration - END_SECONDS
    return Place(
        video_id=record[ "video_id" ] , spot=0.0 if finished else spot , duration=duration , finished=finished ,
        last_at=datetime.fromtimestamp( max( ( each[ "until" ] for each in record[ "stretches" ] ) , default=0 ) , UTC ) , trail=trail( record[ "stretches" ] ) ,
    )


def join_tx( tx: Transaction , user_id: int , video_id: str , duration: float , stretches: Iterable[ Stretch ] ) -> bool:
    """Add what is not known yet. The same stretch again keeps its furthest
    end. Answers whether anything changed."""
    key = _key( user_id , video_id )
    old = tx.get( BUCKET_PLACES , key )
    known = { ( each[ "run" ] , each[ "n" ] ): each for each in old[ "stretches" ] } if old else {}
    for each in stretches:
        name = ( each[ "run" ] , each[ "n" ] )
        if name not in known or each[ "end" ] > known[ name ][ "end" ] or each[ "until" ] > known[ name ][ "until" ]:
            before = known.get( name , each )
            known[ name ] = { **each , "end": max( before[ "end" ] , each[ "end" ] ) , "until": max( before[ "until" ] , each[ "until" ] ) }
    record = { "user_id": user_id , "video_id": video_id , "duration": duration or ( old[ "duration" ] if old else 0.0 ) , "stretches": _trimmed( list( known.values() ) ) }
    if record == old:
        return False
    tx.put( BUCKET_PLACES , key , record )
    return True


def add( store: Store , user_id: int , reports: Iterable[ Report ] ) -> None:
    # A device whose clock is ahead would otherwise win over every other.
    now = utc_now().timestamp()
    with store.transaction() as tx:
        for report in reports:
            join_tx( tx , user_id , report.video_id , report.duration , [
                { **each , "run": report.run , "device": report.device , "at": min( each[ "at" ] , now ) , "until": min( each[ "until" ] , now ) } for each in report.stretches
            ] )


def of_video( store: Store , user_id: int , video_id: str ) -> Place | None:
    record = store.get( BUCKET_PLACES , _key( user_id , video_id ) )
    return None if record is None else _place( record )


def of_videos( store: Store , user_id: int , video_ids: Iterable[ str ] ) -> dict[ str , Place ]:
    with store.reading() as tx:
        found = { video: tx.get( BUCKET_PLACES , _key( user_id , video ) ) for video in video_ids }
    return { video: _place( record ) for video , record in found.items() if record is not None }


def share_since( store: Store , user_id: int , video_id: str , since: float , start: float = 0 , end: float = 0 ) -> Share | None:
    """What was played after since (Unix seconds). None when nothing was. With
    an end, only the part from start to end counts."""
    record = store.get( BUCKET_PLACES , _key( user_id , video_id ) )
    if record is None:
        return None
    later = [ each for each in record[ "stretches" ] if each[ "until" ] >= since and each[ "end" ] > each[ "start" ] ]
    if not later or record[ "duration" ] <= 0:
        return None
    place = _place( record )
    last = min( end or record[ "duration" ] , record[ "duration" ] )
    first = start if end and start < last else 0
    covered = sum( max( 0 , min( until , last ) - max( begun , first ) ) for begun , until in watched.join( ( each[ "start" ] , each[ "end" ] ) for each in later ) )
    return Share( percent=100 * covered / ( last - first ) , finished=place.finished or place.spot >= last - END_SECONDS )


def everything( store: Store , user_id: int ) -> list[ Place ]:
    """Every video with a place, the last played first."""
    return sorted( ( _place( record ) for _ , record in store.all( BUCKET_PLACES ) if record[ "user_id" ] == user_id ) , key=lambda each: each.last_at , reverse=True )


def when( stretch: Stretch ) -> str:
    return to_iso( datetime.fromtimestamp( stretch[ "until" ] , UTC ) ) or ""


def clear( store: Store , user_id: int ) -> int:
    return store.delete_where( BUCKET_PLACES , lambda _ , record: record[ "user_id" ] == user_id )


def sweep( store: Store ) -> int:
    """Drop what belongs to accounts that no longer exist."""
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    if all( record[ "user_id" ] in people for _ , record in store.all( BUCKET_PLACES ) ):
        return 0
    return store.delete_where( BUCKET_PLACES , lambda _ , record: record[ "user_id" ] not in people )

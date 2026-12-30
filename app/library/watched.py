"""How much of each video a person has watched, one encrypted record per person
and video. YouTube tells no app this; the browser extension (extension/) works
it out while a video plays and sends it to POST /api/watched.

A record can also hold an estimate, from the progress bars on the person's own
YouTube history page (POST /api/watched/history): how far into the video they
were when they stopped, on any device. It is kept apart from what was measured.

The extension sends what it has for a playing so far, not what is new, so a
report that is sent again after a lost answer changes nothing.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any , Iterable , Sequence

from app.core.db import BUCKET_USERS , BUCKET_WATCHED , Record , Store
from app.models import from_iso , to_iso , utc_now

# Two parts this close are one: a player reports its place a few times a
# second, so a pause or a small skip leaves a hole nobody missed anything in.
JOIN_SECONDS = 1.5
# How many separate parts of a video are kept, and how many playings of it are
# remembered to tell a repeated report from a new one.
MAX_PARTS = 200
MAX_RUNS = 20

Parts = list[ list[ float ] ]


@dataclass( frozen=True )
class Report:
    """One playing of a video so far. run names the playing."""

    video_id: str
    run: str
    duration: float
    seconds: float
    parts: Sequence[ Sequence[ float ] ]


@dataclass( frozen=True )
class Progress:
    seconds: float
    covered: float
    duration: float
    first_at: datetime
    last_at: datetime
    estimate: int | None

    @property
    def percent( self ) -> int | None:
        return min( 100 , int( 100 * self.covered / self.duration + 0.5 ) ) if self.duration > 0 else None


def join( parts: Iterable[ Sequence[ float ] ] ) -> Parts:
    """The parts in order, with those that touch made one."""
    joined: Parts = []
    for start , end in sorted( parts ):
        if joined and start - joined[ -1 ][ 1 ] <= JOIN_SECONDS:
            joined[ -1 ][ 1 ] = max( joined[ -1 ][ 1 ] , end )
        else:
            joined.append( [ start , end ] )
    while len( joined ) > MAX_PARTS:
        # Too many: close the smallest gap.
        at = min( range( 1 , len( joined ) ) , key=lambda n: joined[ n ][ 0 ] - joined[ n - 1 ][ 1 ] )
        joined[ at - 1 ][ 1 ] = joined.pop( at )[ 1 ]
    return joined


def _key( user_id: int , video_id: str ) -> str:
    return f"{user_id}:{video_id}"


def _progress( record: Record ) -> Progress:
    return Progress(
        seconds=record[ "seconds" ] , covered=sum( end - start for start , end in record[ "parts" ] ) ,
        duration=record[ "duration" ] , first_at=from_iso( record[ "first_at" ] ) , last_at=from_iso( record[ "last_at" ] ) ,
        estimate=record.get( "estimate" ) ,
    )


def _new( user_id: int , video_id: str , now: str ) -> Record:
    return { "user_id": user_id , "video_id": video_id , "seconds": 0.0 , "duration": 0.0 , "parts": [] , "runs": [] , "first_at": now , "last_at": now }


def add( store: Store , user_id: int , reports: Iterable[ Report ] ) -> None:
    now = to_iso( utc_now() )
    with store.transaction() as tx:
        for report in reports:
            key = _key( user_id , report.video_id )
            record: dict[ str , Any ] = tx.get( BUCKET_WATCHED , key ) or _new( user_id , report.video_id , now )
            runs = dict( record[ "runs" ] )
            before = runs.pop( report.run , 0.0 )
            runs[ report.run ] = max( before , report.seconds )
            duration = report.duration or record[ "duration" ]
            parts = [ ( max( 0.0 , start ) , min( duration , end ) ) for start , end in [ *record[ "parts" ] , *report.parts ] ]
            record.update(
                seconds=record[ "seconds" ] + runs[ report.run ] - before , duration=duration , last_at=now ,
                parts=join( part for part in parts if part[ 1 ] > part[ 0 ] ) , runs=[ list( run ) for run in runs.items() ][ -MAX_RUNS: ] ,
            )
            tx.put( BUCKET_WATCHED , key , record )


def estimate( store: Store , user_id: int , percents: dict[ str , int ] ) -> int:
    """Keep the furthest each video got, and answer how many changed. The same
    page is read every day, so most do not."""
    now = to_iso( utc_now() )
    changed = 0
    with store.transaction() as tx:
        for video_id , percent in percents.items():
            key = _key( user_id , video_id )
            record = tx.get( BUCKET_WATCHED , key ) or _new( user_id , video_id , now )
            if percent > ( record.get( "estimate" ) or 0 ):
                tx.put( BUCKET_WATCHED , key , { **record , "estimate": percent , "last_at": now } )
                changed += 1
    return changed


def of_videos( store: Store , user_id: int , video_ids: Iterable[ str ] ) -> dict[ str , Progress ]:
    with store.reading() as tx:
        found = { video: tx.get( BUCKET_WATCHED , _key( user_id , video ) ) for video in video_ids }
    return { video: _progress( record ) for video , record in found.items() if record is not None }


def everything( store: Store , user_id: int ) -> list[ Progress ]:
    return [ _progress( record ) for _ , record in store.all( BUCKET_WATCHED ) if record[ "user_id" ] == user_id ]


def clear( store: Store , user_id: int ) -> int:
    return store.delete_where( BUCKET_WATCHED , lambda _ , record: record[ "user_id" ] == user_id )


def sweep( store: Store ) -> int:
    """Drop what belongs to accounts that no longer exist."""
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    if all( record[ "user_id" ] in people for _ , record in store.all( BUCKET_WATCHED ) ):
        return 0
    return store.delete_where( BUCKET_WATCHED , lambda _ , record: record[ "user_id" ] not in people )

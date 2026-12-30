"""What each person watched, day by day, in the order YouTube's own history
page lists it. YouTube gives no app this; the browser extension (extension/)
reads the page and sends it to POST /api/watched/history, and names each
playing it sees itself in POST /api/watched, with the time. Everything older
comes from the person's Google Takeout file, which has the time of each
playing on any device: static/js/takeout.js reads it and sends it to
POST /api/watched/takeout.

One encrypted record per person and day. A video is in it once a day, as on
YouTube, with the time of each playing that is known, and again on every other
day it was watched. Titles and channels are kept here and not in the catalog,
which would otherwise tell everyone using the app that someone watched them.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any , Iterable , Sequence

from app.core.db import BUCKET_HISTORY , BUCKET_HISTORY_COMPLETE , BUCKET_HISTORY_HEARD , BUCKET_USERS , Store , Transaction
from app.models import from_iso , to_iso , utc_now

KIND_VIDEO = "video"
KIND_SHORT = "short"

# How many playings of one video are kept for a day, the latest ones.
MAX_PLAYS = 100
# Takeout and the extension time one playing by different clocks. Times this
# close, one from each, are the same playing.
SAME_PLAY_SECONDS = 120

# { video , title , channel , channel_id , duration , kind , plays }: what is
# not known is empty or 0. plays is when each known playing that day
# began, in ISO, earliest first.
Entry = dict[ str , Any ]
EMPTY: Entry = { "title": "" , "channel": "" , "channel_id": "" , "duration": 0 , "kind": "" , "plays": [] }


def merge( old: Sequence[ Entry ] , new: Sequence[ Entry ] ) -> list[ Entry ]:
    """One day as it was stored and as it was read now, newest first. new can
    be the whole day, its first part or a later part. Its order counts; what
    only old has stays, beside the neighbours it had."""
    before = { each[ "video" ]: each for each in old }
    read: dict[ str , Entry ] = {}
    for each in new:
        kept = before.get( each[ "video" ] ) or EMPTY
        read.setdefault( each[ "video" ] , { **EMPTY , **kept , **{ name: value for name , value in each.items() if value } } )
    shared = [ at for at , each in enumerate( old ) if each[ "video" ] in read ]
    if not shared:
        return [ *old , *read.values() ]
    ahead: dict[ str , list[ Entry ] ] = {}
    waiting: list[ Entry ] = []
    for each in old[ : shared[ -1 ] + 1 ]:
        if each[ "video" ] in read:
            ahead[ each[ "video" ] ] , waiting = waiting , []
        else:
            waiting.append( each )
    merged: list[ Entry ] = []
    for video , each in read.items():
        merged += [ *ahead.get( video , [] ) , each ]
        if video == old[ shared[ -1 ] ][ "video" ]:
            merged += old[ shared[ -1 ] + 1 : ]
    return merged


def _entries( tx: Transaction , user_id: int , day: str ) -> list[ Entry ]:
    record = tx.get( BUCKET_HISTORY , f"{user_id}:{day}" )
    return record[ "entries" ] if record else []


def _save( tx: Transaction , user_id: int , day: str , entries: list[ Entry ] ) -> None:
    tx.put( BUCKET_HISTORY , f"{user_id}:{day}" , { "user_id": user_id , "day": day , "entries": entries } )


def read_page( store: Store , user_id: int , days: dict[ str , list[ Entry ] ] ) -> int:
    """Keep what the history page says, and answer how many days changed. The
    same page is read again and again, so most do not."""
    changed = 0
    with store.transaction() as tx:
        for day , new in days.items():
            old = _entries( tx , user_id , day )
            merged = merge( old , new )
            if merged != old:
                _save( tx , user_id , day , merged )
                changed += 1
    return changed


def played( store: Store , user_id: int , playings: Iterable[ tuple[ str , Entry ] ] ) -> None:
    """(day, entry) for each playing the extension saw, sent again and again
    while it goes on. Its time is added, and the entry goes on top if the day does not have the video yet; the history page
    puts it in its place when it is next read."""
    with store.transaction() as tx:
        for day , new in playings:
            old = _entries( tx , user_id , day )
            known = next( ( each for each in old if each[ "video" ] == new[ "video" ] ) , None )
            if known is None:
                _save( tx , user_id , day , [ { **EMPTY , **new } , *old ] )
                continue
            # What the page said about it is better.
            updated = { **known , **{ name: value for name , value in new.items() if not known[ name ] } , "plays": sorted( { *known[ "plays" ] , *new[ "plays" ] } )[ -MAX_PLAYS: ] }
            if updated != known:
                _save( tx , user_id , day , [ updated if each is known else each for each in old ] )


def join_plays( old: Sequence[ str ] , new: Iterable[ str ] ) -> list[ str ]:
    """old, and each of new that is not a playing old already has."""
    new = set( new )
    added = sorted( new - set( old ) )
    # Those new has too are spoken for, and the others can each be one of added.
    free = [ datetime.fromisoformat( each ) for each in old if each not in new ]
    plays = list( old )
    for each in added:
        at = datetime.fromisoformat( each )
        same = next( ( other for other in free if abs( ( other - at ).total_seconds() ) <= SAME_PLAY_SECONDS ) , None )
        if same is None:
            plays.append( each )
        else:
            free.remove( same )
    return sorted( plays )[ -MAX_PLAYS: ]


def read_takeout( store: Store , user_id: int , days: dict[ str , list[ Entry ] ] ) -> int:
    """Keep what a Takeout file says, one entry for each playing, and answer
    how many days changed. The same file can be read again."""
    changed = 0
    with store.transaction() as tx:
        for day , playings in days.items():
            old = _entries( tx , user_id , day )
            before = { each[ "video" ]: each for each in old }
            new: dict[ str , Entry ] = {}
            for each in playings:
                found = new.setdefault( each[ "video" ] , { **each , "plays": [] } )
                found[ "plays" ] = [ *found[ "plays" ] , *each[ "plays" ] ]
            for video , each in new.items():
                # What the page said about it is newer.
                known = before.get( video ) or EMPTY
                new[ video ] = { **each , **{ name: value for name , value in known.items() if value } , "plays": join_plays( known[ "plays" ] , each[ "plays" ] ) }
            merged = merge( old , sorted( new.values() , key=lambda each: each[ "plays" ][ -1 ] , reverse=True ) )
            if merged != old:
                _save( tx , user_id , day , merged )
                changed += 1
    return changed


def join_day( tx: Transaction , user_id: int , day: str , entries: Sequence[ Entry ] ) -> bool:
    """Whole entries of one day, newest first, as an export of this app
    holds them, joined with what the day has, as read_takeout joins. Answers
    whether the day changed."""
    old = _entries( tx , user_id , day )
    before = { each[ "video" ]: each for each in old }
    new: list[ Entry ] = []
    for each in entries:
        known = before.get( each[ "video" ] ) or EMPTY
        new.append( { **each , **{ name: value for name , value in known.items() if value } , "plays": join_plays( known[ "plays" ] , each[ "plays" ] ) } )
    merged = merge( old , new )
    if all( each[ "plays" ] for each in merged ):
        # Every time is known: the latest playing first, as YouTube lists them.
        merged.sort( key=lambda each: each[ "plays" ][ -1 ] , reverse=True )
    if merged == old:
        return False
    _save( tx , user_id , day , merged )
    return True


def complete_to( store: Store , user_id: int ) -> str:
    """Every day before this one has been read whole. Empty when not known."""
    record = store.get( BUCKET_HISTORY_COMPLETE , user_id )
    return record[ "day" ] if record else ""


def set_complete( store: Store , user_id: int , day: str ) -> None:
    """Never moves back: an older Takeout file takes nothing away."""
    with store.transaction() as tx:
        record = tx.get( BUCKET_HISTORY_COMPLETE , user_id )
        if not record or record[ "day" ] < day:
            tx.put( BUCKET_HISTORY_COMPLETE , user_id , { "user_id": user_id , "day": day } )


def mark_heard( store: Store , user_id: int ) -> None:
    """The extension sent the history page, whether or not it said anything new."""
    store.put( BUCKET_HISTORY_HEARD , user_id , { "user_id": user_id , "at": to_iso( utc_now() ) } )


def heard_at( store: Store , user_id: int ) -> datetime | None:
    return from_iso( ( store.get( BUCKET_HISTORY_HEARD , user_id ) or {} ).get( "at" ) )


def count_days( store: Store , user_id: int ) -> int:
    return sum( record[ "user_id" ] == user_id for _ , record in store.all( BUCKET_HISTORY ) )


def entries( store: Store , user_id: int , since: str = "" , until: str = "" ) -> list[ tuple[ str , Entry ] ]:
    """(day, entry), newest first."""
    days = [
        record for _ , record in store.all( BUCKET_HISTORY )
        if record[ "user_id" ] == user_id and record[ "day" ] >= since and ( not until or record[ "day" ] <= until )
    ]
    days.sort( key=lambda record: record[ "day" ] , reverse=True )
    return [ ( record[ "day" ] , each ) for record in days for each in record[ "entries" ] ]


def duration_of( store: Store , user_id: int , video_id: str ) -> int:
    """A video's length as the history knows it, 0 when it does not."""
    return max( ( each[ "duration" ] for _ , each in entries( store , user_id ) if each[ "video" ] == video_id ) , default=0 )


def clear( store: Store , user_id: int ) -> int:
    store.delete( BUCKET_HISTORY_COMPLETE , user_id )
    return store.delete_where( BUCKET_HISTORY , lambda _ , record: record[ "user_id" ] == user_id )


def sweep( store: Store ) -> int:
    """Drop what belongs to accounts that no longer exist."""
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    for key , _ in store.all( BUCKET_HISTORY_COMPLETE ):
        if key not in people:
            store.delete( BUCKET_HISTORY_COMPLETE , key )
    for key , _ in store.all( BUCKET_HISTORY_HEARD ):
        if key not in people:
            store.delete( BUCKET_HISTORY_HEARD , key )
    if all( record[ "user_id" ] in people for _ , record in store.all( BUCKET_HISTORY ) ):
        return 0
    return store.delete_where( BUCKET_HISTORY , lambda _ , record: record[ "user_id" ] not in people )

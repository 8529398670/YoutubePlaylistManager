"""What each person watched, day by day, in the order YouTube's own history
page lists it. YouTube gives no app this; the browser extension (extension/)
reads the page and sends it to POST /api/watched/history, and names each
playing it sees itself in POST /api/watched, with the time.

One encrypted record per person and day. A video is in it once a day, as on
YouTube, with the time of each playing the extension saw, and again on every
other day it was watched. Titles and channels are
kept here and not in the catalog, which would otherwise tell everyone using
the app that someone watched them.
"""
from __future__ import annotations

from typing import Any , Iterable , Sequence

from app.core.db import BUCKET_HISTORY , BUCKET_USERS , Store , Transaction

KIND_VIDEO = "video"
KIND_SHORT = "short"

# How many playings of one video are kept for a day, the latest ones.
MAX_PLAYS = 100

# { video , title , channel , channel_id , duration , kind , plays }: what is
# not known is empty or 0. plays is when each playing the extension saw that
# day began, in ISO, earliest first.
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


def entries( store: Store , user_id: int , since: str = "" , until: str = "" ) -> list[ tuple[ str , Entry ] ]:
    """(day, entry), newest first."""
    days = [
        record for _ , record in store.all( BUCKET_HISTORY )
        if record[ "user_id" ] == user_id and record[ "day" ] >= since and ( not until or record[ "day" ] <= until )
    ]
    days.sort( key=lambda record: record[ "day" ] , reverse=True )
    return [ ( record[ "day" ] , each ) for record in days for each in record[ "entries" ] ]


def clear( store: Store , user_id: int ) -> int:
    return store.delete_where( BUCKET_HISTORY , lambda _ , record: record[ "user_id" ] == user_id )


def sweep( store: Store ) -> int:
    """Drop what belongs to accounts that no longer exist."""
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    if all( record[ "user_id" ] in people for _ , record in store.all( BUCKET_HISTORY ) ):
        return 0
    return store.delete_where( BUCKET_HISTORY , lambda _ , record: record[ "user_id" ] not in people )

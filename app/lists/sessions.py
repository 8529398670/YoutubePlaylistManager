"""When a playlist started, stopped or finished playing, worked out from what
the player reports (POST /api/places), over all of a person's devices.

One record per person and playlist, which may be a schedule or a playlist on
YouTube. It is open from the first report until nothing was heard for as long
as the person's wait, or the player says the playlist is over:

    started    it has played for LEAST_SECONDS
    paused     nothing is said; playing on within the wait goes on with it
    stopped    nothing played on any device for the wait
    finished   the last video ended

A report counts all of its playing so far, so what each playing had reached
when the last session ended is kept (base): the same playing going on after
that is counted from there. A device that was offline sends its reports late;
those never begin anything.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any , Callable , Iterable

from app.core.db import BUCKET_PLAYING , BUCKET_USERS , Record , Store , Transaction
from app.library import owned
from app.lists import schedules
from app.lists import store as lists
from app.models import notices

LEAST_SECONDS = 10
# A report older than this is one that was sent late.
LATE_SECONDS = 120
# How many playings are told apart, and for how long after the end.
MOST_RUNS = 20
KEEP_SECONDS = 2 * 86400
# Found so long after the wait was over, as after the server was off, it is no
# news any more.
STALE_SECONDS = 3600


@dataclass( frozen=True )
class Heard:
    """One report of the player."""

    playlist: str
    run: str
    seconds: float
    # When it last played, in Unix seconds.
    until: float
    title: str = ""
    device: str = ""
    over: bool = False


@dataclass( frozen=True )
class Event:
    kind: str
    name: str
    title: str
    device: str
    seconds: float


Tell = Callable[ [ Transaction , int , Event ] , None ]


def _key( user_id: int , playlist: str ) -> str:
    return f"{user_id}:{playlist}"


def _named( store: Store , user_id: int , wanted: Iterable[ str ] ) -> dict[ str , tuple[ str , str ] ]:
    """{ as reported: (id, name) } of those that are this person's."""
    out = {}
    for each in set( wanted ):
        # Reports come every few seconds: while it plays, its record knows.
        playing = store.get( BUCKET_PLAYING , _key( user_id , each ) )
        if playing is not None and playing[ "open" ]:
            out[ each ] = ( each , playing[ "name" ] )
            continue
        own = next( ( one for one in ( *lists.of_person( store , user_id ) , *schedules.of_person( store , user_id ) ) if one.id == each ) , None )
        if own is not None:
            out[ each ] = ( own.id , own.name )
        elif found := owned.playlist_called( store , user_id , each ):
            out[ each ] = ( found[ 0 ].id , found[ 0 ].title )
    return out


def _played( record: Record ) -> float:
    return record[ "folded" ] + sum( max( 0.0 , seconds - record[ "base" ].get( run , 0.0 ) ) for run , seconds in record[ "runs" ].items() )


def _close( record: Record ) -> None:
    reached = { **record[ "base" ] , **record[ "runs" ] }
    record.update( open=False , told=False , runs={} , folded=0.0 , base=dict( list( reached.items() )[ -MOST_RUNS: ] ) )


def _event( kind: str , record: Record ) -> Event:
    return Event( kind , record[ "name" ] , record[ "title" ] , record[ "device" ] , _played( record ) )


def _take( record: Record , report: Heard , now: float ) -> list[ Event ]:
    until = min( report.until , now )
    late = now - until > LATE_SECONDS
    if not record[ "open" ]:
        base = record[ "base" ]
        if late or report.seconds <= base.get( report.run , 0.0 ):
            base[ report.run ] = max( report.seconds , base.pop( report.run , 0.0 ) )
            return []
        record.update( open=True , told=False , opened=until , last=until , runs={} , folded=0.0 )
    runs = record[ "runs" ]
    # Last, as the newest.
    runs[ report.run ] = max( report.seconds , runs.pop( report.run , 0.0 ) )
    while len( runs ) > MOST_RUNS:
        run = next( iter( runs ) )
        record[ "folded" ] += max( 0.0 , runs.pop( run ) - record[ "base" ].get( run , 0.0 ) )
    if until >= record[ "last" ]:
        record.update( last=until , title=report.title or record[ "title" ] , device=report.device or record[ "device" ] )
    out = []
    if not record[ "told" ] and _played( record ) >= LEAST_SECONDS:
        record[ "told" ] = True
        out.append( _event( notices.STARTED , record ) )
    if report.over and until >= record[ "opened" ]:
        if record[ "told" ]:
            out.append( _event( notices.FINISHED , record ) )
        _close( record )
    return out


def heard( store: Store , user_id: int , reports: Iterable[ Heard ] , now: datetime , tell: Tell ) -> int:
    """Takes in what the player reported, and answers how many events came of
    it. tell is called for each, in the same transaction."""
    found = sorted( ( each for each in reports if each.playlist ) , key=lambda each: each.until )
    if not found:
        return 0
    named = _named( store , user_id , { each.playlist for each in found } )
    count = 0
    with store.transaction() as tx:
        for report in found:
            if report.playlist not in named:
                continue
            playlist , name = named[ report.playlist ]
            key = _key( user_id , playlist )
            record = tx.get( BUCKET_PLAYING , key ) or { "user_id": user_id , "list": playlist , "open": False , "told": False , "opened": 0.0 , "last": 0.0 , "base": {} , "runs": {} , "folded": 0.0 , "title": "" , "device": "" }
            record[ "name" ] = name
            events = _take( record , report , now.timestamp() )
            tx.put( BUCKET_PLAYING , key , record )
            count += _tell( tx , user_id , record , events , tell )
    return count


def _tell( tx: Transaction , user_id: int , record: Record , events: list[ Event ] , tell: Tell ) -> int:
    own = next( ( each for each in lists.mine_tx( tx , user_id ) if each.id == record[ "list" ] ) , None ) if events else None
    wanted = [ each for each in events if notices.wants( tx , user_id , each.kind , own ) ]
    for each in wanted:
        tell( tx , user_id , each )
    return len( wanted )


def look( store: Store , now: datetime , tell: Tell ) -> int:
    """Ends what nothing was heard of for as long as the person's wait."""
    at = now.timestamp()
    records: list[ tuple[ Any , Record ] ] = list( store.all( BUCKET_PLAYING ) )
    if not records:
        return 0
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    waits = { user: 60 * notices.of_person( store , user )[ "wait" ] for user in { record[ "user_id" ] for _ , record in records } }
    count = 0
    for key , seen in records:
        user = seen[ "user_id" ]
        quiet = at - seen[ "last" ]
        gone = user not in people or not seen[ "open" ] and quiet > KEEP_SECONDS
        if not gone and not ( seen[ "open" ] and quiet >= waits[ user ] ):
            continue
        with store.transaction() as tx:
            record = tx.get( BUCKET_PLAYING , key )
            # Something was heard since.
            if record is None or record[ "last" ] != seen[ "last" ]:
                continue
            if gone:
                tx.delete( BUCKET_PLAYING , key )
                continue
            events = [ _event( notices.STOPPED , record ) ] if record[ "told" ] and quiet < waits[ user ] + STALE_SECONDS else []
            _close( record )
            tx.put( BUCKET_PLAYING , key , record )
            count += _tell( tx , user , record , events , tell )
    return count


def forget_tx( tx: Transaction , user_id: int ) -> None:
    tx.delete_where( BUCKET_PLAYING , lambda _ , record: record[ "user_id" ] == user_id )

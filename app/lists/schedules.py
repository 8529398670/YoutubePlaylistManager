"""What plays after what: playlists queued behind another one, and schedules.

A base is what an address opens: a playlist, or a schedule. While it plays,
another playlist may be on in its place, and the base is come back to:

- A schedule is an ordered list of blocks, each a playlist with a length, a
  time of day it begins at, both or neither. A length counts what was really
  played. A block without one plays until its playlist runs out.
- Playlists can wait behind any base (waiting). Each plays to its end, once
  the video that is on is over, and then the base goes on.

Every start has an id of its own (run). Devices in step may all say that a
part is over; the first one moves it on, and the others hear where it is.
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass , field , fields
from datetime import datetime , timedelta
from typing import Any , Callable , Iterable , Mapping , Sequence
from zoneinfo import ZoneInfo

from app.core.db import BUCKET_SCHEDULES , BUCKET_USERS , Record , Store , Transaction
from app.lists import store as lists
from app.models import from_iso , to_iso , utc_now

MAX_BLOCKS = 24
MAX_SECONDS = 86_400
MAX_WAITING = 50
# Not played for this long, a schedule begins anew and a queued playlist is
# let go of.
STALE = timedelta( hours=6 )

NEXT = "next"
OVER = "over"
BACK = "back"
START = "start"
# How far a device's clock may be ahead of this one.
CLOCK_SLACK = timedelta( minutes=1 )

# { id , list , seconds , at }: seconds 0 is no length, at "" no time of day.
Block = dict[ str , Any ]
Known = Mapping[ str , lists.OwnList ]


@dataclass
class Schedule:
    id: str
    user_id: int
    name: str
    slug: str
    blocks: list[ Block ] = field( default_factory=list )
    # Whether the next block cuts a video off, instead of waiting for its end.
    cut: bool = False
    # Whether it begins again after its last block.
    repeat: bool = False
    # The block that is on: { block , run , began , played , touched }, or {}.
    now: dict[ str , Any ] = field( default_factory=dict )
    # As a playlist has them. See app/lists/store.py.
    waiting: list[ dict[ str , str ] ] = field( default_factory=list )
    away: dict[ str , Any ] = field( default_factory=dict )
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def to_record( self ) -> Record:
        return { **{ each.name: getattr( self , each.name ) for each in fields( self ) } , **{ name: to_iso( getattr( self , name ) ) for name in lists.TIMES } }

    @classmethod
    def from_record( cls , record: Record ) -> "Schedule":
        known = { each.name for each in fields( cls ) }
        return cls( **{ **{ name: value for name , value in record.items() if name in known } , **{ name: from_iso( record.get( name ) ) for name in lists.TIMES } } )

    def at( self ) -> int:
        """Which block is on, -1 for none."""
        return next( ( n for n , each in enumerate( self.blocks ) if each[ "id" ] == self.now.get( "block" ) ) , -1 )

    def block( self ) -> Block | None:
        return self.blocks[ self.at() ] if self.at() >= 0 else None

    def after( self , at: int , known: Known ) -> int:
        """The next block with something in it, -1 when there is none."""
        for n in range( at + 1 , at + 1 + len( self.blocks ) ):
            if n >= len( self.blocks ) and not self.repeat:
                return -1
            if has_videos( known , self.blocks[ n % len( self.blocks ) ][ "list" ] ):
                return n % len( self.blocks )
        return -1

    def length( self , known: Known ) -> int:
        """How long the block that is on plays, 0 for no limit. One before a
        block with a time of its own plays on until then."""
        block , after = self.block() , self.after( self.at() , known )
        if block is None or ( after >= 0 and self.blocks[ after ][ "at" ] ):
            return 0
        return int( block[ "seconds" ] )

    def begin( self , at: int , now: datetime ) -> None:
        moment = to_iso( now )
        self.now = { "block": self.blocks[ at ][ "id" ] , "run": secrets.token_hex( 6 ) , "began": moment , "played": 0 , "touched": moment } if at >= 0 else {}

    def on_the_clock( self , known: Known , now: datetime , zone: ZoneInfo ) -> list[ tuple[ datetime , int ] ]:
        """When each block with a time of day last began, the latest first."""
        found = [ ( clock( each[ "at" ] , now , zone )[ 0 ] , n ) for n , each in enumerate( self.blocks ) if each[ "at" ] and has_videos( known , each[ "list" ] ) ]
        return sorted( found , reverse=True )

    def due( self , known: Known , now: datetime , zone: ZoneInfo ) -> int:
        """The block whose time of day came since the present one began, -1
        for none."""
        began = from_iso( self.now.get( "began" ) )
        return next( ( n for moment , n in self.on_the_clock( known , now , zone ) if began and moment > began and n != self.at() ) , -1 )

    def first( self , known: Known , now: datetime , zone: ZoneInfo ) -> int:
        """Where it begins when it is opened now."""
        timed = self.on_the_clock( known , now , zone )
        today = now.astimezone( zone ).date()
        if timed and timed[ 0 ][ 0 ].astimezone( zone ).date() == today:
            return timed[ 0 ][ 1 ]
        at = self.after( -1 , known )
        # A day of times only: last night's still goes on.
        return timed[ 0 ][ 1 ] if timed and at >= 0 and self.blocks[ at ][ "at" ] else at

    def ends_at( self , known: Known , now: datetime , zone: ZoneInfo ) -> datetime | None:
        """When the next block with a time of day begins."""
        return min( ( clock( each[ "at" ] , now , zone )[ 1 ] for n , each in enumerate( self.blocks ) if each[ "at" ] and n != self.at() and has_videos( known , each[ "list" ] ) ) , default=None )


Base = lists.OwnList | Schedule


def has_videos( known: Known , list_id: str ) -> bool:
    return list_id in known and bool( known[ list_id ].items )


def clock( at: str , now: datetime , zone: ZoneInfo ) -> tuple[ datetime , datetime ]:
    """When this time of day last was, and when it is next."""
    local = now.astimezone( zone )
    today = local.replace( hour=int( at[ :2 ] ) , minute=int( at[ 3: ] ) , second=0 , microsecond=0 , fold=0 )
    day = timedelta( days=1 )
    # Days are added on the wall clock, so a change of the clocks moves nothing.
    # Compared as moments: two times of one zone compare by the wall clock.
    return ( today , today + day ) if today.timestamp() <= now.timestamp() else ( today - day , today )


# ---------------------------------------------------------------------------
# What is on
# ---------------------------------------------------------------------------


def run_of( base: Base ) -> str:
    """The start that is on. "" for a playlist that plays as itself."""
    return str( base.away.get( "id" ) or ( base.now.get( "run" , "" ) if isinstance( base , Schedule ) else "" ) )


def playing( base: Base , known: Known ) -> lists.OwnList | None:
    """The playlist that is on."""
    if base.away:
        return known.get( base.away[ "list" ] )
    if isinstance( base , lists.OwnList ):
        return known.get( base.id )
    block = base.block()
    return known.get( block[ "list" ] ) if block else None


def old( touched: str | None , now: datetime ) -> bool:
    moment = from_iso( touched )
    return moment is None or now - moment > STALE


def settle( base: Base , known: Known , now: datetime , zone: ZoneInfo ) -> None:
    """Brings it to where it should be at this moment, as it is opened."""
    if base.away and ( old( base.away.get( "touched" ) , now ) or not has_videos( known , base.away[ "list" ] ) ):
        base.away = {}
    base.waiting = [ each for each in base.waiting if each[ "list" ] in known ]
    if isinstance( base , lists.OwnList ) or base.away:
        return
    block = base.block()
    if block is None or old( base.now.get( "touched" ) , now ):
        base.begin( base.first( known , now , zone ) , now )
        return
    due = base.due( known , now , zone )
    if due >= 0:
        base.begin( due , now )
    elif not has_videos( known , block[ "list" ] ):
        base.begin( base.after( base.at() , known ) , now )
    if base.now:
        base.now[ "touched" ] = to_iso( now )


def called_in( base: Base , known: Known , now: datetime , last: bool ) -> bool:
    """Puts the playlist waiting longest on. last: the base has nothing left
    to come back to."""
    while base.waiting:
        first , base.waiting = base.waiting[ 0 ] , base.waiting[ 1: ]
        if has_videos( known , first[ "list" ] ):
            base.away = { "id": first[ "id" ] , "list": first[ "list" ] , "touched": to_iso( now ) , "last": last }
            return True
    return False


def go_on( base: Base , known: Known , run: str , how: str , now: datetime , zone: ZoneInfo ) -> bool:
    """Leaves what is on. how: NEXT, with more in it, OVER, when it ran out,
    BACK, to the base itself, or START, to its beginning. False when nothing
    is left to play."""
    if how in ( BACK , START ):
        base.away = {}
        if how == START and isinstance( base , Schedule ):
            base.begin( base.first( known , now , zone ) , now )
        return True
    # Another device was first.
    if run != run_of( base ):
        return True
    last = how == OVER
    if base.away:
        last = bool( base.away.get( "last" ) )
        base.away = {}
    if called_in( base , known , now , last ):
        return True
    if isinstance( base , lists.OwnList ):
        return not last
    due = base.due( known , now + CLOCK_SLACK , zone )
    length = base.length( known )
    # Come back from the queue, the block goes on where it was.
    if due < 0 and run != base.now.get( "run" ) and not last and not ( length and base.now.get( "played" , 0 ) >= length ):
        return True
    base.begin( due if due >= 0 else base.after( base.at() , known ) , now )
    return bool( base.now )


def heard( base: Base , run: str , played: float , now: datetime ) -> None:
    """How much of what is on was played so far."""
    if not run or run != run_of( base ):
        return
    if base.away:
        base.away[ "touched" ] = to_iso( now )
    elif isinstance( base , Schedule ):
        base.now = { **base.now , "played": max( base.now.get( "played" , 0 ) , played ) , "touched": to_iso( now ) }


def next_name( base: Base , known: Known , now: datetime , zone: ZoneInfo ) -> str:
    """What plays once the present playlist is over, "" for nothing."""
    waiting = next( ( known[ each[ "list" ] ].name for each in base.waiting if has_videos( known , each[ "list" ] ) ) , "" )
    if waiting:
        return waiting
    if base.away and not base.away.get( "last" ):
        return base.name
    if isinstance( base , lists.OwnList ):
        return ""
    after = base.after( base.at() , known )
    return known[ base.blocks[ after ][ "list" ] ].name if after >= 0 else ""


def queue( base: Base , wanted: Sequence[ lists.OwnList ] , first: bool ) -> list[ str ]:
    """Puts playlists behind it, and answers what each is called there."""
    if len( base.waiting ) + len( wanted ) > MAX_WAITING:
        raise lists.ListError( f"at most {MAX_WAITING} playlists can wait" )
    if any( each.id == base.id for each in wanted ):
        raise lists.ListError( "that playlist is the one playing" )
    new = [ { "id": secrets.token_hex( 6 ) , "list": each.id } for each in wanted ]
    base.waiting = [ *new , *base.waiting ] if first else [ *base.waiting , *new ]
    return [ each[ "id" ] for each in new ]


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------


def _key( user_id: int , schedule_id: str ) -> str:
    return f"{user_id}:{schedule_id}"


def _mine( rows: Iterable[ tuple[ Any , Record ] ] , user_id: int ) -> list[ Schedule ]:
    return [ Schedule.from_record( record ) for _ , record in rows if record[ "user_id" ] == user_id and not record.get( "deleted_at" ) ]


def _pick( found: Sequence[ Any ] , name: str ) -> Any:
    return next( ( each for each in found if each.id == name ) , None ) or next( ( each for each in found if each.slug == name ) , None )


def of_person( store: Store , user_id: int ) -> list[ Schedule ]:
    return sorted( _mine( store.all( BUCKET_SCHEDULES ) , user_id ) , key=lambda each: each.name.lower() )


def known_tx( tx: Transaction , user_id: int ) -> dict[ str , lists.OwnList ]:
    return { each.id: each for each in lists.mine_tx( tx , user_id ) }


def save_tx( tx: Transaction , found: Schedule ) -> None:
    found.updated_at = utc_now()
    tx.put( BUCKET_SCHEDULES , _key( found.user_id , found.id ) , found.to_record() )


def base_called( store: Store , user_id: int , name: str ) -> Base | None:
    """The playlist or schedule with this id or address."""
    found: Base | None = lists.called( store , user_id , name )
    return found or _pick( _mine( store.all( BUCKET_SCHEDULES ) , user_id ) , name )


def at_base( store: Store , user_id: int , name: str , work: Callable[ [ Base , Known , datetime , ZoneInfo ] , Any ] ) -> tuple[ Base , Known , Any ] | None:
    """Runs work on a playlist or schedule in one transaction, and saves it
    when that changed it. None when there is none of that name."""
    with store.transaction() as tx:
        known = known_tx( tx , user_id )
        base: Base | None = _pick( list( known.values() ) , name ) or _pick( _mine( tx.all( BUCKET_SCHEDULES ) , user_id ) , name )
        if base is None:
            return None
        before = ( list( base.waiting ) , dict( base.away ) , dict( base.now ) if isinstance( base , Schedule ) else None )
        answer = work( base , known , utc_now() , ZoneInfo( lists.state_tx( tx , user_id ).timezone ) )
        if before != ( base.waiting , base.away , base.now if isinstance( base , Schedule ) else None ):
            if isinstance( base , Schedule ):
                save_tx( tx , base )
            else:
                lists.save_tx( tx , base )
        return base , known , answer


def set_blocks_tx( tx: Transaction , found: Schedule , blocks: Sequence[ Block ] ) -> None:
    """blocks: { list , seconds , at }, list an id or address. One that stays
    as it was keeps its id, so what is on goes on."""
    if not blocks:
        raise lists.ListError( "a schedule needs a playlist" )
    if len( blocks ) > MAX_BLOCKS:
        raise lists.ListError( f"at most {MAX_BLOCKS} parts" )
    known = list( known_tx( tx , found.user_id ).values() )
    before = list( found.blocks )
    made = []
    for each in blocks:
        chosen = _pick( known , each[ "list" ] )
        # One whose playlist was deleted may stay: that can be brought back.
        list_id = chosen.id if chosen else each[ "list" ]
        same = next( ( one for one in before if one[ "list" ] == list_id ) , None )
        if chosen is None and same is None:
            raise lists.ListError( "no such playlist" )
        if same is not None:
            before.remove( same )
        made.append( { "id": same[ "id" ] if same else secrets.token_hex( 6 ) , "list": list_id , "seconds": each[ "seconds" ] , "at": each[ "at" ] } )
    found.blocks = made
    if found.block() is None:
        found.now = {}


def set_slug_tx( tx: Transaction , found: Schedule , slug: str ) -> None:
    lists.check_slug( slug , lists.slugs_tx( tx , found.user_id , but=found.id ) )
    found.slug = slug


def create_tx( tx: Transaction , user_id: int , name: str , blocks: Sequence[ Block ] , slug: str = "" , **more: Any ) -> Schedule:
    if len( _mine( tx.all( BUCKET_SCHEDULES ) , user_id ) ) >= lists.MAX_SCHEDULES:
        raise lists.ListError( f"at most {lists.MAX_SCHEDULES} schedules" )
    made = Schedule( id=secrets.token_hex( 6 ) , user_id=user_id , name=name , slug=lists.free_slug( lists.slugs_tx( tx , user_id ) , name ) , created_at=utc_now() , **more )
    if slug:
        set_slug_tx( tx , made , slug )
    set_blocks_tx( tx , made , blocks )
    save_tx( tx , made )
    return made


def change( store: Store , user_id: int , name: str , work: Callable[ [ Transaction , Schedule ] , Any ] ) -> Schedule | None:
    with store.transaction() as tx:
        found = _pick( _mine( tx.all( BUCKET_SCHEDULES ) , user_id ) , name )
        if found is None:
            return None
        work( tx , found )
        save_tx( tx , found )
        return found


def undelete( store: Store , user_id: int , schedule_id: str ) -> Schedule | None:
    with store.transaction() as tx:
        record = tx.get( BUCKET_SCHEDULES , _key( user_id , schedule_id ) )
        if record is None:
            return None
        found = Schedule.from_record( record )
        found.deleted_at = None
        # Its address may have been given to another one meanwhile.
        taken = lists.slugs_tx( tx , user_id , but=schedule_id )
        if found.slug in taken:
            found.slug = lists.free_slug( taken , found.slug )
        save_tx( tx , found )
        return found


def sweep( store: Store ) -> int:
    """As app/lists/store.py's."""
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    before = to_iso( utc_now() - lists.KEEP_DELETED ) or ""

    def over( record: Record ) -> bool:
        return record[ "user_id" ] not in people or bool( record.get( "deleted_at" ) and record[ "deleted_at" ] < before )

    if not any( over( record ) for _ , record in store.all( BUCKET_SCHEDULES ) ):
        return 0
    return store.delete_where( BUCKET_SCHEDULES , lambda _ , record: over( record ) )

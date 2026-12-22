"""The playlists the app looks after, one record per person and playlist: the
rules someone set, and where its refreshing stands. A playlist without a
record, or with it switched off, is never written to."""
from __future__ import annotations

import re
from dataclasses import asdict , dataclass , field , fields
from datetime import UTC , date , datetime , timedelta
from typing import Any , Callable
from zoneinfo import ZoneInfo , available_timezones

from app.core.db import BUCKET_YT_MANAGED , Record , Store , Transaction
from app.models import from_iso , to_iso , utc_now

# Why a refresh waits for a person.
WAIT_FIRST = "first"
WAIT_MANY = "many"


@dataclass( frozen=True )
class Rules:
    # When the daily refresh runs, on the person's own clock.
    at: str = "06:00"
    timezone: str = "UTC"
    # New uploads from subscriptions: how many a day, and from one channel.
    subscriptions: bool = True
    adds: int = 20
    per_channel: int = 2
    # Only from channels whose new videos the person tends to play. Off fills
    # the day's number with the next best.
    picky: bool = True
    # Only these channels; none is all of them.
    channels: tuple[ str , ...] = ()
    # Seconds; 0 is any length.
    shortest: int = 0
    longest: int = 0
    # Only titles with one of these words.
    words: tuple[ str , ...] = ()
    # Offer this playlist on the Today screen.
    homepage: bool = True
    removals: bool = True
    # Percent watched that counts as finished.
    finished: int = 90
    # Days a started video may be left alone; 0 keeps it.
    left_days: int = 7

    @classmethod
    def from_record( cls , record: Record | None ) -> "Rules":
        known = { each.name for each in fields( cls ) }
        return cls( **{ name: tuple( value ) if isinstance( value , list ) else value for name , value in ( record or {} ).items() if name in known } )

    def to_record( self ) -> Record:
        return { name: list( value ) if isinstance( value , tuple ) else value for name , value in asdict( self ).items() }

    def now( self , moment: datetime | None = None ) -> datetime:
        return ( moment or utc_now() ).astimezone( ZoneInfo( self.timezone ) )


MAX_LIST = 200


def checked( record: Any ) -> Rules:
    """Rules from outside, or a ValueError that says what is wrong."""
    if not isinstance( record , dict ):
        raise ValueError( "rules is not an object" )
    found = Rules.from_record( record )
    for name , low , high in ( ( "adds" , 0 , 50 ) , ( "per_channel" , 1 , 50 ) , ( "shortest" , 0 , 1_000_000 ) , ( "longest" , 0 , 1_000_000 ) , ( "finished" , 10 , 100 ) , ( "left_days" , 0 , 365 ) ):
        value = getattr( found , name )
        if not isinstance( value , int ) or isinstance( value , bool ) or not low <= value <= high:
            raise ValueError( f"{name} must be {low} to {high}" )
    for name in ( "subscriptions" , "picky" , "homepage" , "removals" ):
        if not isinstance( getattr( found , name ) , bool ):
            raise ValueError( f"{name} must be true or false" )
    if not isinstance( found.at , str ) or not re.fullmatch( r"([01]\d|2[0-3]):[0-5]\d" , found.at ):
        raise ValueError( "at must be a time like 06:00" )
    if found.timezone not in available_timezones():
        raise ValueError( "timezone must be one like America/New_York" )
    if found.longest and found.longest < found.shortest:
        raise ValueError( "longest must not be less than shortest" )
    for name in ( "channels" , "words" ):
        value = getattr( found , name )
        if not isinstance( value , tuple ) or len( value ) > MAX_LIST or not all( isinstance( each , str ) and 0 < len( each ) <= 100 for each in value ):
            raise ValueError( f"{name} must be a list of at most {MAX_LIST}" )
    return found


@dataclass
class Managed:
    user_id: int
    playlist_id: str
    on: bool = False
    # Where a video someone says yes to goes when they name no playlist.
    main: bool = False
    # Its first refresh was seen and approved.
    approved: bool = False
    rules: Rules = field( default_factory=Rules )
    # Videos that never leave; new ones go below those at the top.
    pinned: list[ str ] = field( default_factory=list )
    # What it held after the last refresh. One that is gone since was taken
    # out by hand, and goes to dropped, so it is not added again.
    left_with: list[ str ] = field( default_factory=list )
    dropped: list[ str ] = field( default_factory=list )
    # What an undo put back, and the local day: it stays until played later.
    restored: dict[ str , str ] = field( default_factory=dict )
    # A refresh someone asked for, and the removals they approved with it.
    wanted: bool = False
    allowed: list[ str ] | None = None
    waiting: str = ""
    error: str = ""
    # YouTube sorts this playlist itself, so new videos go where it puts them.
    sorted_by_youtube: bool = False
    refreshed_at: datetime | None = None
    retry_at: datetime | None = None
    # The local day whose refresh was last made (see slot), and what was
    # changed on day `counted`.
    day: str = ""
    counted: str = ""
    adds: int = 0
    changes: int = 0

    def to_record( self ) -> Record:
        return { **{ each.name: getattr( self , each.name ) for each in fields( self ) } , "rules": self.rules.to_record() , "refreshed_at": to_iso( self.refreshed_at ) , "retry_at": to_iso( self.retry_at ) }

    @classmethod
    def from_record( cls , record: Record ) -> "Managed":
        known = { each.name for each in fields( cls ) }
        return cls( **{
            **{ name: value for name , value in record.items() if name in known } , "rules": Rules.from_record( record.get( "rules" ) ) ,
            "refreshed_at": from_iso( record.get( "refreshed_at" ) ) , "retry_at": from_iso( record.get( "retry_at" ) ) ,
        } )

    def count( self , today: str , adds: int = 0 , changes: int = 0 ) -> None:
        if self.counted != today:
            self.counted , self.adds , self.changes = today , 0 , 0
        self.adds += adds
        self.changes += changes

    def due( self , now: datetime ) -> bool:
        if not self.on or not self.approved:
            return False
        if self.wanted:
            return True
        if self.waiting or ( self.retry_at is not None and now < self.retry_at ):
            return False
        return self.day < self.slot( now )

    def slot( self , now: datetime ) -> str:
        """The day of the latest refresh that should have been made by now.
        Before the day's time that is the day before's, so a refresh late in
        the evening still happens when the server was off until midnight."""
        local = self.rules.now( now )
        return ( local.date() - timedelta( days=local.strftime( "%H:%M" ) < self.rules.at ) ).isoformat()

    def next_at( self , moment: datetime | None = None ) -> datetime | None:
        """When the next refresh starts. None when it waits for a person."""
        if not self.on or not self.approved or self.waiting:
            return None
        now = moment or utc_now()
        if self.wanted:
            return now
        if self.day < self.slot( now ):
            return max( now , self.retry_at or now )
        hour , minute = ( int( part ) for part in self.rules.at.split( ":" ) )
        after = date.fromisoformat( self.day ) + timedelta( days=1 )
        at = datetime( after.year , after.month , after.day , hour , minute , tzinfo=ZoneInfo( self.rules.timezone ) )
        return max( each for each in ( at , now , self.retry_at ) if each is not None ).astimezone( UTC )


MAX_DROPPED = 2000


def _key( user_id: int , playlist_id: str ) -> str:
    return f"{user_id}:{playlist_id}"


def get( store: Store , user_id: int , playlist_id: str ) -> Managed | None:
    record = store.get( BUCKET_YT_MANAGED , _key( user_id , playlist_id ) )
    return None if record is None else Managed.from_record( record )


def everyone( store: Store ) -> list[ Managed ]:
    return [ Managed.from_record( record ) for _ , record in store.all( BUCKET_YT_MANAGED ) ]


def of_person( store: Store , user_id: int ) -> list[ Managed ]:
    """The ones switched on, the main one first."""
    return sorted( ( each for each in everyone( store ) if each.user_id == user_id and each.on ) , key=lambda each: ( not each.main , each.playlist_id ) )


def update( store: Store , user_id: int , playlist_id: str , change: Callable[ [ Managed ] , Any ] ) -> Managed | None:
    """Change what is stored now, not a copy read earlier: someone can set a
    rule while a refresh runs."""
    with store.transaction() as tx:
        record = tx.get( BUCKET_YT_MANAGED , _key( user_id , playlist_id ) )
        if record is None:
            return None
        found = Managed.from_record( record )
        change( found )
        tx.put( BUCKET_YT_MANAGED , _key( user_id , playlist_id ) , found.to_record() )
        return found


def switch( store: Store , user_id: int , playlist_id: str , on: bool , timezone: str = "UTC" , pinned: list[ str ] | None = None ) -> Managed:
    """On starts again from a preview, whatever was approved before. The
    person's first playlist is their main one."""
    with store.transaction() as tx:
        rows = [ Managed.from_record( record ) for _ , record in tx.all( BUCKET_YT_MANAGED ) if record[ "user_id" ] == user_id ]
        found = next( ( each for each in rows if each.playlist_id == playlist_id ) , None )
        if found is None:
            found = Managed( user_id , playlist_id , rules=Rules( timezone=timezone ) , pinned=pinned or [] )
        others = [ each for each in rows if each.playlist_id != playlist_id and each.on ]
        if on and not found.on:
            found.approved , found.waiting , found.left_with , found.error = False , WAIT_FIRST , [] , ""
        found.on , found.wanted , found.allowed = on , False , None
        found.main = on and ( found.main or not any( each.main for each in others ) )
        if not on and others and not any( each.main for each in others ):
            others[ 0 ].main = True
            tx.put( BUCKET_YT_MANAGED , _key( user_id , others[ 0 ].playlist_id ) , others[ 0 ].to_record() )
        tx.put( BUCKET_YT_MANAGED , _key( user_id , playlist_id ) , found.to_record() )
        return found


def make_main( store: Store , user_id: int , playlist_id: str ) -> None:
    with store.transaction() as tx:
        for key , record in tx.all( BUCKET_YT_MANAGED ):
            if record[ "user_id" ] == user_id and bool( record.get( "main" ) ) != ( record[ "playlist_id" ] == playlist_id ):
                tx.put( BUCKET_YT_MANAGED , key , { **record , "main": record[ "playlist_id" ] == playlist_id } )


def forget_tx( tx: Transaction , user_id: int ) -> None:
    tx.delete_where( BUCKET_YT_MANAGED , lambda _ , record: record[ "user_id" ] == user_id )

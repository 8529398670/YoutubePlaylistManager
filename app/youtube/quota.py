"""The ledger of YouTube Data API units.

Google gives the whole Google Cloud project 10,000 units a day, plus 100
searches counted on their own, and starts again at midnight Pacific time. The
app cannot raise either. What it can do is share them: the owner gives each
person a daily limit, or none, and "none" still ends where Google's does.

One record per Pacific day, so a restart forgets nothing. A charge is written
before the call it pays for: Google counts a refused call too.
"""
from __future__ import annotations

from dataclasses import dataclass , field
from datetime import datetime , timedelta
from zoneinfo import ZoneInfo

from app.core.db import BUCKET_META , BUCKET_YT_QUOTA , Record , Store
from app.models import utc_now

PACIFIC = ZoneInfo( "America/Los_Angeles" )

DAILY_UNITS = 10_000
DAILY_SEARCHES = 100
READ = 1
WRITE = 50

# Background syncing stops here, so a big first import cannot use up the units
# a playlist change needs.
BACKGROUND_UNITS = 5_000

KEEP_DAYS = 60
SETTINGS_KEY = "yt_limits"

# How a person's daily limit is worked out when they have none of their own.
MODE_UNLIMITED = "unlimited"
MODE_SPLIT = "split"
MODE_FIXED = "fixed"
MODES = ( MODE_UNLIMITED , MODE_SPLIT , MODE_FIXED )


class QuotaError( Exception ):
    """Nothing left to spend. The message is safe to show."""


class GoogleLimitError( QuotaError ):
    def __init__( self ) -> None:
        super().__init__( "Google's daily YouTube limit for this app is used up; it starts again at midnight Pacific time" )


class PersonLimitError( QuotaError ):
    def __init__( self ) -> None:
        super().__init__( "your daily YouTube allowance is used up; it starts again at midnight Pacific time" )


class BackgroundLimitError( QuotaError ):
    def __init__( self ) -> None:
        super().__init__( "syncing has used its share of today's YouTube units; it goes on after midnight Pacific time" )


def day_of( moment: datetime | None = None ) -> str:
    return ( moment or utc_now() ).astimezone( PACIFIC ).strftime( "%Y-%m-%d" )


def resets_at( moment: datetime | None = None ) -> datetime:
    local = ( moment or utc_now() ).astimezone( PACIFIC )
    return ( local + timedelta( days=1 ) ).replace( hour=0 , minute=0 , second=0 , microsecond=0 )


@dataclass
class Day:
    units: int = 0
    searches: int = 0
    background: int = 0
    # Google said "quota exceeded" today, whatever the count here says: another
    # app may share the project.
    exhausted: bool = False
    by_user: dict[ str , int ] = field( default_factory=dict )

    def to_record( self ) -> Record:
        return { "units": self.units , "searches": self.searches , "background": self.background , "exhausted": self.exhausted , "by_user": self.by_user }

    @classmethod
    def from_record( cls , record: Record | None ) -> "Day":
        record = record or {}
        return cls(
            units=record.get( "units" , 0 ) ,
            searches=record.get( "searches" , 0 ) ,
            background=record.get( "background" , 0 ) ,
            exhausted=bool( record.get( "exhausted" ) ) ,
            by_user=dict( record.get( "by_user" ) or {} ) ,
        )

    def left( self ) -> int:
        return 0 if self.exhausted else max( 0 , DAILY_UNITS - self.units )


@dataclass
class Limits:
    mode: str = MODE_UNLIMITED
    units: int = 0
    # A person's own limit by user id; None is "no limit".
    own: dict[ str , int | None ] = field( default_factory=dict )

    def to_record( self ) -> Record:
        return { "mode": self.mode , "units": self.units , "own": self.own }

    @classmethod
    def from_record( cls , record: Record | None ) -> "Limits":
        record = record or {}
        return cls( mode=record.get( "mode" , MODE_UNLIMITED ) , units=record.get( "units" , 0 ) , own=dict( record.get( "own" ) or {} ) )

    def for_user( self , user_id: int , people: int ) -> int | None:
        """The person's daily units, or None for no limit of ours."""
        if str( user_id ) in self.own:
            return self.own[ str( user_id ) ]
        if self.mode == MODE_SPLIT:
            return DAILY_UNITS // max( 1 , people )
        if self.mode == MODE_FIXED:
            return self.units
        return None


def limits( store: Store ) -> Limits:
    return Limits.from_record( store.get( BUCKET_META , SETTINGS_KEY ) )


def set_default( store: Store , mode: str , units: int ) -> None:
    with store.transaction() as tx:
        found = Limits.from_record( tx.get( BUCKET_META , SETTINGS_KEY ) )
        found.mode , found.units = mode , units
        tx.put( BUCKET_META , SETTINGS_KEY , found.to_record() )


def set_own( store: Store , user_id: int , units: int | None , clear: bool = False ) -> None:
    """Give one person a limit of their own: a number, or None for no limit.
    clear puts them back on the default."""
    with store.transaction() as tx:
        found = Limits.from_record( tx.get( BUCKET_META , SETTINGS_KEY ) )
        if clear:
            found.own.pop( str( user_id ) , None )
        else:
            found.own[ str( user_id ) ] = units
        tx.put( BUCKET_META , SETTINGS_KEY , found.to_record() )


def today( store: Store ) -> Day:
    return Day.from_record( store.get( BUCKET_YT_QUOTA , day_of() ) )


def people( store: Store ) -> int:
    """How many share the allowance: everyone with a YouTube account connected."""
    from app.models import youtube_accounts  # here: it imports the store's neighbours

    return len( youtube_accounts.list_accounts( store ) )


def charge( store: Store , user_id: int , units: int , background: bool = False ) -> None:
    """Pay for a call before making it, or raise a QuotaError. Background work
    counts toward Google's limit but not toward the person's own."""
    sharing = people( store )
    with store.transaction() as tx:
        day = Day.from_record( tx.get( BUCKET_YT_QUOTA , day_of() ) )
        if day.exhausted or day.units + units > DAILY_UNITS:
            raise GoogleLimitError()
        if background:
            if day.background + units > BACKGROUND_UNITS:
                raise BackgroundLimitError()
            day.background += units
        else:
            limit = Limits.from_record( tx.get( BUCKET_META , SETTINGS_KEY ) ).for_user( user_id , sharing )
            spent = day.by_user.get( str( user_id ) , 0 )
            if limit is not None and spent + units > limit:
                raise PersonLimitError()
            day.by_user[ str( user_id ) ] = spent + units
        day.units += units
        tx.put( BUCKET_YT_QUOTA , day_of() , day.to_record() )


def charge_search( store: Store ) -> None:
    with store.transaction() as tx:
        day = Day.from_record( tx.get( BUCKET_YT_QUOTA , day_of() ) )
        if day.searches + 1 > DAILY_SEARCHES:
            raise GoogleLimitError()
        day.searches += 1
        tx.put( BUCKET_YT_QUOTA , day_of() , day.to_record() )


def mark_exhausted( store: Store ) -> None:
    with store.transaction() as tx:
        day = Day.from_record( tx.get( BUCKET_YT_QUOTA , day_of() ) )
        day.exhausted = True
        tx.put( BUCKET_YT_QUOTA , day_of() , day.to_record() )


def purge( store: Store ) -> int:
    oldest = day_of( utc_now() - timedelta( days=KEEP_DAYS ) )
    return store.delete_where( BUCKET_YT_QUOTA , lambda key , _: str( key ) < oldest )

"""The library's records as parts of an account's data (app/models/user_data.py),
so a copy, a move to another instance, and a person's own export and import
(app/routes/account_data.py) carry them.

- history: one line per day, {day, entries}, and one {complete_to} line when
  that is known. An import joins each day with what the account has, as a
  Takeout file is joined, so the same bundle read twice changes nothing.
- watched: one line per video. An import keeps the most of both: the parts
  watched together, the larger time and estimate, the earliest first and the
  latest last time.
- places: one line per video played here, with every stretch of it. An import
  adds the stretches the account does not have.
- managed: one line per playlist the app looks after, with its rules. An
  import brings the rules switched off: the other account may be connected to
  another channel, and nothing is changed on YouTube before a person says so.
- offers: videos offered from the YouTube homepage, each yes or no, and those
  passed over.
- playlists and subscriptions: as last synced from YouTube. Sync owns them, so
  an import gives them only to an account that has none.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any , Callable , Iterable

from app.core.db import BUCKET_HISTORY , BUCKET_HISTORY_COMPLETE , BUCKET_HISTORY_HEARD , BUCKET_PLACES , BUCKET_WATCHED , BUCKET_YT_MANAGED , BUCKET_YT_OFFERS , BUCKET_YT_PLAYLISTS , BUCKET_YT_SUBSCRIPTIONS , Transaction
from app.library import history , places , watched
from app.models.user_data import CopyOptions , IDMap , PartReport , register_user_data
from app.models.users import User
from app.playlists import rules , runs

PLAYLIST_ID = re.compile( r"^[A-Za-z0-9_-]{1,64}$" )
VIDEO_ID = re.compile( r"^[A-Za-z0-9_-]{1,20}$" )
DAY = re.compile( r"^\d{4}-\d{2}-\d{2}$" )


def _bad( part: str , why: str ) -> Exception:
    from app.models.transfer import BadBundleError

    return BadBundleError( f"{part}: {why}" )


def _iso( part: str , value: Any ) -> str:
    if not isinstance( value , str ):
        raise _bad( part , "a time is not text" )
    try:
        datetime.fromisoformat( value )
    except ValueError:
        raise _bad( part , f"{value[ :40 ]!r} is not a time" ) from None
    return value


def _text( value: Any , limit: int = 500 ) -> str:
    return value[ :limit ] if isinstance( value , str ) else ""


def _number( value: Any ) -> float:
    return float( value ) if isinstance( value , ( int , float ) ) and not isinstance( value , bool ) and value >= 0 else 0.0


def _copy_by_export( export: Callable[ [ Transaction , User , Any ] , None ] , import_: Callable[ ... , PartReport ] ) -> Callable[ ... , PartReport ]:
    """A copy inside one database is the part's export read straight into its
    import."""

    class Lines:
        def __init__( self ) -> None:
            self.lines: list[ dict[ str , Any ] ] = []

        def write( self , record: dict[ str , Any ] ) -> None:
            self.lines.append( record )

    def copy( tx: Transaction , from_user: User , to_user: User , ids: IDMap , options: CopyOptions ) -> PartReport:
        lines = Lines()
        export( tx , from_user , lines )
        return import_( tx , to_user , iter( lines.lines ) , ids , options )

    return copy


# ---------------------------------------------------------------------------
# history
# ---------------------------------------------------------------------------


def export_history( tx: Transaction , user: User , out: Any ) -> None:
    days = sorted( ( record for _ , record in tx.all( BUCKET_HISTORY ) if record[ "user_id" ] == user.id ) , key=lambda record: record[ "day" ] )
    for record in days:
        out.write( { "day": record[ "day" ] , "entries": record[ "entries" ] } )
    complete = tx.get( BUCKET_HISTORY_COMPLETE , user.id )
    if complete:
        out.write( { "complete_to": complete[ "day" ] } )


def _entry( value: Any ) -> history.Entry:
    if not isinstance( value , dict ) or not isinstance( value.get( "video" ) , str ) or not VIDEO_ID.match( value[ "video" ] ):
        raise _bad( "history" , "an entry has no video id" )
    plays = value.get( "plays" , [] )
    if not isinstance( plays , list ):
        raise _bad( "history" , "plays is not a list" )
    kind = value.get( "kind" )
    return {
        **history.EMPTY , "video": value[ "video" ] , "title": _text( value.get( "title" ) ) , "channel": _text( value.get( "channel" ) ) ,
        "channel_id": _text( value.get( "channel_id" ) , 64 ) , "duration": int( _number( value.get( "duration" ) ) ) ,
        "kind": kind if kind in ( history.KIND_VIDEO , history.KIND_SHORT ) else "" ,
        "plays": sorted( { _iso( "history" , each ) for each in plays } )[ -history.MAX_PLAYS: ] ,
    }


def import_history( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    """Counted by day: copied is a day that changed, skipped one that had all
    of it already."""
    report = PartReport()
    for line in reader:
        if "complete_to" in line:
            day = line[ "complete_to" ]
            if not isinstance( day , str ) or not DAY.match( day ):
                raise _bad( "history" , "complete_to is not a day" )
            record = tx.get( BUCKET_HISTORY_COMPLETE , user.id )
            if not record or record[ "day" ] < day:
                tx.put( BUCKET_HISTORY_COMPLETE , user.id , { "user_id": user.id , "day": day } )
            continue
        day , entries = line.get( "day" ) , line.get( "entries" )
        if not isinstance( day , str ) or not DAY.match( day ) or not isinstance( entries , list ):
            raise _bad( "history" , "a day line needs day and entries" )
        if history.join_day( tx , user.id , day , [ _entry( each ) for each in entries ] ):
            report.copied += 1
        else:
            report.skipped += 1
    return report


def left_history( tx: Transaction , user: User ) -> None:
    tx.delete( BUCKET_HISTORY_COMPLETE , user.id )
    tx.delete( BUCKET_HISTORY_HEARD , user.id )
    tx.delete_where( BUCKET_HISTORY , lambda _ , record: record[ "user_id" ] == user.id )


# ---------------------------------------------------------------------------
# watched
# ---------------------------------------------------------------------------


def export_watched( tx: Transaction , user: User , out: Any ) -> None:
    found = sorted( ( record for _ , record in tx.all( BUCKET_WATCHED ) if record[ "user_id" ] == user.id ) , key=lambda record: record[ "video_id" ] )
    for record in found:
        line = { name: record[ name ] for name in ( "video_id" , "seconds" , "duration" , "parts" , "first_at" , "last_at" ) }
        if record.get( "estimate" ) is not None:
            line[ "estimate" ] = record[ "estimate" ]
        out.write( line )


def import_watched( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    """Counted by video: copied is one that changed."""
    report = PartReport()
    for line in reader:
        video = line.get( "video_id" )
        if not isinstance( video , str ) or not VIDEO_ID.match( video ):
            raise _bad( "watched" , "a line has no video_id" )
        parts = line.get( "parts" , [] )
        if not isinstance( parts , list ) or not all( isinstance( each , list ) and len( each ) == 2 for each in parts ):
            raise _bad( "watched" , "parts is not a list of [start, end]" )
        first_at , last_at = _iso( "watched" , line.get( "first_at" ) ) , _iso( "watched" , line.get( "last_at" ) )
        estimate = line.get( "estimate" )
        estimate = int( min( 100 , _number( estimate ) ) ) if estimate is not None else None
        key = f"{user.id}:{video}"
        old = tx.get( BUCKET_WATCHED , key )
        new_parts = [ [ _number( start ) , _number( end ) ] for start , end in parts ]
        if old is None:
            record: dict[ str , Any ] = {
                "user_id": user.id , "video_id": video , "seconds": _number( line.get( "seconds" ) ) , "duration": _number( line.get( "duration" ) ) ,
                "parts": watched.join( part for part in new_parts if part[ 1 ] > part[ 0 ] ) , "runs": [] , "first_at": first_at , "last_at": last_at ,
            }
            if estimate is not None:
                record[ "estimate" ] = estimate
        else:
            record = {
                **old , "seconds": max( old[ "seconds" ] , _number( line.get( "seconds" ) ) ) , "duration": old[ "duration" ] or _number( line.get( "duration" ) ) ,
                "parts": watched.join( part for part in [ *old[ "parts" ] , *new_parts ] if part[ 1 ] > part[ 0 ] ) ,
                "first_at": min( old[ "first_at" ] , first_at ) , "last_at": max( old[ "last_at" ] , last_at ) ,
            }
            best = max( old.get( "estimate" ) or 0 , estimate or 0 )
            if best:
                record[ "estimate" ] = best
        if record != old:
            tx.put( BUCKET_WATCHED , key , record )
            report.copied += 1
        else:
            report.skipped += 1
    return report


def left_watched( tx: Transaction , user: User ) -> None:
    tx.delete_where( BUCKET_WATCHED , lambda _ , record: record[ "user_id" ] == user.id )


# ---------------------------------------------------------------------------
# places
# ---------------------------------------------------------------------------


def export_places( tx: Transaction , user: User , out: Any ) -> None:
    found = sorted( ( record for _ , record in tx.all( BUCKET_PLACES ) if record[ "user_id" ] == user.id ) , key=lambda record: record[ "video_id" ] )
    for record in found:
        out.write( { name: record[ name ] for name in ( "video_id" , "duration" , "stretches" ) } )


def _stretch( value: Any ) -> places.Stretch:
    if not isinstance( value , dict ) or not isinstance( value.get( "run" ) , str ) or not value[ "run" ]:
        raise _bad( "places" , "a stretch names no playing" )
    return {
        "run": value[ "run" ][ :64 ] , "n": int( _number( value.get( "n" ) ) ) , "device": _text( value.get( "device" ) , 40 ) , "meant": bool( value.get( "meant" ) ) ,
        **{ name: _number( value.get( name ) ) for name in ( "start" , "end" , "at" , "until" ) } ,
    }


def import_places( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    """Counted by video: copied is one that changed."""
    report = PartReport()
    for line in reader:
        video , stretches = line.get( "video_id" ) , line.get( "stretches" )
        if not isinstance( video , str ) or not VIDEO_ID.match( video ) or not isinstance( stretches , list ):
            raise _bad( "places" , "a line needs a video_id and stretches" )
        if places.join_tx( tx , user.id , video , _number( line.get( "duration" ) ) , [ _stretch( each ) for each in stretches[ -places.MAX_STRETCHES: ] ] ):
            report.copied += 1
        else:
            report.skipped += 1
    return report


def left_places( tx: Transaction , user: User ) -> None:
    tx.delete_where( BUCKET_PLACES , lambda _ , record: record[ "user_id" ] == user.id )


# ---------------------------------------------------------------------------
# playlists and subscriptions
# ---------------------------------------------------------------------------


def export_playlists( tx: Transaction , user: User , out: Any ) -> None:
    found = sorted( ( record for _ , record in tx.all( BUCKET_YT_PLAYLISTS ) if record[ "user_id" ] == user.id ) , key=lambda record: record[ "id" ] )
    for record in found:
        out.write( { name: value for name , value in record.items() if name != "user_id" } )


def import_playlists( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    """Only into an account with none: the next sync from YouTube owns them."""
    report = PartReport()
    has_own = any( record[ "user_id" ] == user.id for _ , record in tx.all( BUCKET_YT_PLAYLISTS ) )
    for line in reader:
        playlist_id , items = line.get( "id" ) , line.get( "items" , [] )
        if not isinstance( playlist_id , str ) or not re.match( r"^[A-Za-z0-9_-]{1,64}$" , playlist_id ) or not isinstance( items , list ):
            raise _bad( "playlists" , "a playlist needs an id and items" )
        if has_own:
            report.skipped += 1
            continue
        tx.put( BUCKET_YT_PLAYLISTS , f"{user.id}:{playlist_id}" , {
            "id": playlist_id , "user_id": user.id , "title": _text( line.get( "title" ) ) , "description": _text( line.get( "description" ) , 5000 ) ,
            "privacy": _text( line.get( "privacy" ) , 20 ) or "private" , "thumbnail": _text( line.get( "thumbnail" ) , 500 ) ,
            "items": [ each for each in items if isinstance( each , dict ) and isinstance( each.get( "video" ) , str ) ] ,
            "synced_at": line.get( "synced_at" ) if isinstance( line.get( "synced_at" ) , str ) else None ,
        } )
        report.copied += 1
    return report


def left_playlists( tx: Transaction , user: User ) -> None:
    tx.delete_where( BUCKET_YT_PLAYLISTS , lambda _ , record: record[ "user_id" ] == user.id )


def export_subscriptions( tx: Transaction , user: User , out: Any ) -> None:
    record = tx.get( BUCKET_YT_SUBSCRIPTIONS , user.id )
    if record and record.get( "channels" ):
        out.write( { "channels": record[ "channels" ] , "synced_at": record.get( "synced_at" ) } )


def import_subscriptions( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    """Only into an account with none. Counted by channel."""
    report = PartReport()
    for line in reader:
        channels = line.get( "channels" )
        if not isinstance( channels , dict ):
            raise _bad( "subscriptions" , "channels is not an object" )
        kept = { key: value for key , value in channels.items() if isinstance( key , str ) and isinstance( value , dict ) }
        if ( tx.get( BUCKET_YT_SUBSCRIPTIONS , user.id ) or {} ).get( "channels" ):
            report.skipped += len( kept )
            continue
        tx.put( BUCKET_YT_SUBSCRIPTIONS , user.id , { "user_id": user.id , "channels": kept , "synced_at": line.get( "synced_at" ) } )
        report.copied += len( kept )
    return report


def left_subscriptions( tx: Transaction , user: User ) -> None:
    tx.delete( BUCKET_YT_SUBSCRIPTIONS , user.id )


# ---------------------------------------------------------------------------
# managed playlists
# ---------------------------------------------------------------------------


def export_managed( tx: Transaction , user: User , out: Any ) -> None:
    found = sorted( ( record for _ , record in tx.all( BUCKET_YT_MANAGED ) if record[ "user_id" ] == user.id ) , key=lambda record: record[ "playlist_id" ] )
    for record in found:
        out.write( { name: record[ name ] for name in ( "playlist_id" , "rules" , "pinned" , "dropped" ) } )


def import_managed( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    """Only playlists the account has no rules for."""
    report = PartReport()
    for line in reader:
        playlist_id = line.get( "playlist_id" )
        if not isinstance( playlist_id , str ) or not PLAYLIST_ID.match( playlist_id ):
            raise _bad( "managed" , "a line has no playlist_id" )
        key = f"{user.id}:{playlist_id}"
        if tx.get( BUCKET_YT_MANAGED , key ) is not None:
            report.skipped += 1
            continue
        try:
            kept = rules.checked( line.get( "rules" ) )
        except ValueError as error:
            raise _bad( "managed" , str( error ) ) from None
        videos = { name: [ each for each in line.get( name ) or [] if isinstance( each , str ) and VIDEO_ID.match( each ) ][ -rules.MAX_DROPPED: ] for name in ( "pinned" , "dropped" ) }
        tx.put( BUCKET_YT_MANAGED , key , rules.Managed( user.id , playlist_id , rules=kept , **videos ).to_record() )
        report.copied += 1
    return report


def left_managed( tx: Transaction , user: User ) -> None:
    rules.forget_tx( tx , user.id )
    runs.forget_tx( tx , user.id )


def export_offers( tx: Transaction , user: User , out: Any ) -> None:
    found = sorted( ( record for _ , record in tx.all( BUCKET_YT_OFFERS ) if record[ "user_id" ] == user.id ) , key=lambda record: record[ "video" ] )
    for record in found:
        out.write( { name: value for name , value in record.items() if name != "user_id" } )


def import_offers( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    """An answer the account has already stays."""
    report = PartReport()
    for line in reader:
        video = line.get( "video" )
        if not isinstance( video , str ) or not VIDEO_ID.match( video ):
            raise _bad( "offers" , "a line has no video id" )
        key = f"{user.id}:{video}"
        old = tx.get( BUCKET_YT_OFFERS , key )
        answer = line.get( "answer" ) if line.get( "answer" ) in ( "yes" , "no" ) else ""
        if old is not None and ( old[ "answer" ] or not answer ):
            report.skipped += 1
            continue
        tx.put( BUCKET_YT_OFFERS , key , {
            "user_id": user.id , "video": video , "title": _text( line.get( "title" ) ) , "channel": _text( line.get( "channel" ) ) , "channel_id": _text( line.get( "channel_id" ) , 64 ) ,
            "duration": int( _number( line.get( "duration" ) ) ) , "homepage": bool( line.get( "homepage" ) ) , "times": int( _number( line.get( "times" ) ) ) ,
            "first_at": _iso( "offers" , line.get( "first_at" ) ) , "last_at": _iso( "offers" , line.get( "last_at" ) ) ,
            "answer": answer , "answered_at": _iso( "offers" , line.get( "answered_at" ) ) if answer else "" ,
            "passed_at": _iso( "offers" , line[ "passed_at" ] ) if line.get( "passed_at" ) else "" ,
        } )
        report.copied += 1
    return report


def left_offers( tx: Transaction , user: User ) -> None:
    tx.delete_where( BUCKET_YT_OFFERS , lambda _ , record: record[ "user_id" ] == user.id )


register_user_data( "history" , _copy_by_export( export_history , import_history ) , export=export_history , import_=import_history , left=left_history , not_mirrored="joined from YouTube for each account" )
register_user_data( "watched" , _copy_by_export( export_watched , import_watched ) , export=export_watched , import_=import_watched , left=left_watched , not_mirrored="measured for each account" )
register_user_data( "places" , _copy_by_export( export_places , import_places ) , export=export_places , import_=import_places , left=left_places , not_mirrored="measured for each account" )
register_user_data( "playlists" , _copy_by_export( export_playlists , import_playlists ) , export=export_playlists , import_=import_playlists , left=left_playlists , not_mirrored="synced from YouTube for each account" )
register_user_data( "subscriptions" , _copy_by_export( export_subscriptions , import_subscriptions ) , export=export_subscriptions , import_=import_subscriptions , left=left_subscriptions , not_mirrored="synced from YouTube for each account" )
register_user_data( "managed" , _copy_by_export( export_managed , import_managed ) , export=export_managed , import_=import_managed , left=left_managed , not_mirrored="each account looks after its own YouTube playlists" )
register_user_data( "offers" , _copy_by_export( export_offers , import_offers ) , export=export_offers , import_=import_offers , left=left_offers , not_mirrored="read from each account's own YouTube homepage" )

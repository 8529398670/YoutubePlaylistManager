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
- lists: the app's own playlists, one line each. An import adds them beside
  the account's own; one the account has already is left out.
- skips: videos skipped, and why.
- kinds: what the person said a video or a channel is, one line each. What the
  account says already stays.
- volumes: how loud the person set a video, its sound setting and its
  captions, one line each. What the account
  set already stays.
- managed: one line per playlist the app looks after, with its rules. An
  import brings the rules switched off: the other account may be connected to
  another channel, and nothing is changed on YouTube before a person says so.
- titles: the titles the person typed, their words for the AI, and which
  playlists show real titles for every video or for none. What the account
  says already stays.
  Their MediaTracker is left out: a file is no place for its key.
- censor: the person's words, and which videos and channels are censored, one
  line each. What the account says already stays. Their Modal token is left
  out, and so is what was heard in the videos: it can be listened to again.
- notices: what they are told on their phone, without the keys for it.
- offers: videos offered from the YouTube homepage, each yes or no, and those
  passed over.
- playlists and subscriptions: as last synced from YouTube. Sync owns them, so
  an import gives them only to an account that has none.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any , Callable , Iterable

from app.censor import lists as censor_lists
from app.censor import store as censor
from app.core.db import BUCKET_CENSOR_PEOPLE , BUCKET_HISTORY , BUCKET_HISTORY_COMPLETE , BUCKET_HISTORY_HEARD , BUCKET_KINDS , BUCKET_LISTS , BUCKET_NOTICES , BUCKET_PLACES , BUCKET_SCHEDULES , BUCKET_SKIPS , BUCKET_TITLE_PEOPLE , BUCKET_VOLUMES , BUCKET_WATCHED , BUCKET_YT_MANAGED , BUCKET_YT_OFFERS , BUCKET_YT_PLAYLISTS , BUCKET_YT_SUBSCRIPTIONS , Transaction
from app.library import history , places , player , volumes , watched
from app.lists import schedules , sessions , skips
from app.lists import store as lists
from app.mixes import kinds , recipe
from app.models import notices
from app.models.user_data import CopyOptions , IDMap , PartReport , register_user_data
from app.models.users import User
from app.playlists import rules , runs
from app.titles import by_hand , lookup , media_tracker
from app.titles import store as titles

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
# lists and skips
# ---------------------------------------------------------------------------


def export_lists( tx: Transaction , user: User , out: Any ) -> None:
    found = sorted( ( record for _ , record in tx.all( BUCKET_LISTS ) if record[ "user_id" ] == user.id and not record.get( "deleted_at" ) ) , key=lambda record: record[ "id" ] )
    for record in found:
        out.write( { **{ name: record[ name ] for name in ( "name" , "slug" , "kind" , "items" , "current" , "percent" , "clear_watched" , "lock" ) } , "player": record.get( "player" ) or {} , "mix": record.get( "mix" ) or {} } )


def _source( part: str , value: dict[ str , Any ] ) -> tuple[ str , str ]:
    """(video id, url). A link is read again, as if pasted: what a file says
    must not become an address the page would not take by hand."""
    video , url = value.get( "video" ) , value.get( "url" )
    if url:
        try:
            made , link , _ = lists.read_link( url if isinstance( url , str ) else "" )
        except lists.ListError as error:
            raise _bad( part , str( error ) ) from None
        return made , link
    if not isinstance( video , str ) or not VIDEO_ID.match( video ):
        raise _bad( part , "an item needs a video" )
    return video , ""


CLOCK_TIME = re.compile( r"([01][0-9]|2[0-3]):[0-5][0-9]" )
REASONS = ( "new" , "older" , "episode" , "unfinished" , "homepage" , "again" )


def _clock_time( value: Any ) -> str:
    return value if isinstance( value , str ) and CLOCK_TIME.fullmatch( value ) else ""


def _reason( value: Any ) -> dict[ str , Any ]:
    """Why a mix chose it, or {}."""
    if not isinstance( value , dict ) or value.get( "code" ) not in REASONS or value.get( "kind" ) not in kinds.KINDS:
        return {}
    return {
        "code": value[ "code" ] , "kind": value[ "kind" ] , "channel": _text( value.get( "channel" ) , 60 ) , **( { "trend": value[ "trend" ] } if value.get( "trend" ) in ( "more" , "less" ) else {} ) ,
        **{ name: int( _number( value[ name ] ) ) for name in ( "plays" , "finishes" , "percent" , "season" , "episode" ) if name in value } ,
    }


def _list_item( value: Any ) -> dict[ str , Any ]:
    if not isinstance( value , dict ):
        raise _bad( "lists" , "an item needs a video" )
    video , url = _source( "lists" , value )
    stays , day = value.get( "stays" ) , value.get( "day" )
    return {
        **lists.new_item( video , url , _text( value.get( "title" ) , 300 ) , _text( value.get( "channel" ) , 300 ) , int( _number( value.get( "duration" ) ) ) , stays if stays in lists.STAYS else "" , bool( value.get( "batch" ) ) ,
                          day if isinstance( day , str ) and DAY.match( day ) else "" ) ,
        "added_at": _iso( "lists" , value.get( "added_at" ) ) ,
        "limit": min( 86_400 , int( _number( value.get( "limit" ) ) ) ) , "start_at": min( 1_000_000 , int( _number( value.get( "start_at" ) ) ) ) , "end_at": min( 1_000_000 , int( _number( value.get( "end_at" ) ) ) ) ,
        "from_time": _clock_time( value.get( "from_time" ) ) , "to_time": _clock_time( value.get( "to_time" ) ) ,
        "queued": bool( value.get( "queued" ) ) , "why": _reason( value.get( "why" ) ) ,
    }


def import_lists( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    report = PartReport()
    have = { ( record[ "name" ] , tuple( each[ "video" ] for each in record[ "items" ] ) ) for _ , record in tx.all( BUCKET_LISTS ) if record[ "user_id" ] == user.id and not record.get( "deleted_at" ) }
    for line in reader:
        name , items , kind = _text( line.get( "name" ) , 150 ).strip() , line.get( "items" ) , line.get( "kind" )
        if not name or not isinstance( items , list ) or kind not in lists.KINDS:
            raise _bad( "lists" , "a list needs a name, a kind and items" )
        made = [ _list_item( each ) for each in items ]
        if ( name , tuple( each[ "video" ] for each in made ) ) in have:
            report.skipped += 1
            continue
        at = next( ( n for n , each in enumerate( items ) if each.get( "id" ) == line.get( "current" ) ) , -1 )
        percent = int( _number( line.get( "percent" ) ) )
        try:
            lists.create_tx( tx , user.id , name , kind , made , current=made[ at ][ "id" ] if at >= 0 else "" , percent=percent if 10 <= percent <= 100 else 90 , clear_watched=bool( line.get( "clear_watched" ) ) , lock=bool( line.get( "lock" ) ) , player=player.clean( line.get( "player" ) ) , mix=recipe.clean( line.get( "mix" ) ) )
        except lists.ListError as error:
            raise _bad( "lists" , str( error ) ) from None
        report.copied += 1
    return report


def left_lists( tx: Transaction , user: User ) -> None:
    tx.delete_where( BUCKET_LISTS , lambda _ , record: record[ "user_id" ] == user.id )


def export_schedules( tx: Transaction , user: User , out: Any ) -> None:
    """Its playlists by name: a copy of one has another id."""
    names = { each.id: each.name for each in lists.mine_tx( tx , user.id ) }
    found = sorted( ( record for _ , record in tx.all( BUCKET_SCHEDULES ) if record[ "user_id" ] == user.id and not record.get( "deleted_at" ) ) , key=lambda record: record[ "id" ] )
    for record in found:
        parts = [ { "list": names[ each[ "list" ] ] , "seconds": each[ "seconds" ] , "at": each[ "at" ] } for each in record[ "blocks" ] if each[ "list" ] in names ]
        if parts:
            out.write( { "name": record[ "name" ] , "cut": record[ "cut" ] , "repeat": record[ "repeat" ] , "parts": parts } )


def import_schedules( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    """After the lists: a part whose playlist is not there is left out."""
    report = PartReport()
    known = { each.name: each.id for each in reversed( lists.mine_tx( tx , user.id ) ) }
    have = { record[ "name" ] for _ , record in tx.all( BUCKET_SCHEDULES ) if record[ "user_id" ] == user.id and not record.get( "deleted_at" ) }
    for line in reader:
        name , parts = _text( line.get( "name" ) , 150 ).strip() , line.get( "parts" )
        if not name or not isinstance( parts , list ) or not all( isinstance( each , dict ) for each in parts ):
            raise _bad( "schedules" , "a schedule needs a name and parts" )
        blocks = [
            { "list": known[ each[ "list" ] ] , "seconds": min( schedules.MAX_SECONDS , int( _number( each.get( "seconds" ) ) ) ) , "at": _clock_time( each.get( "at" ) ) }
            for each in parts if isinstance( each.get( "list" ) , str ) and each[ "list" ] in known
        ]
        if name in have or not blocks:
            report.skipped += 1
            continue
        try:
            schedules.create_tx( tx , user.id , name , blocks , cut=bool( line.get( "cut" ) ) , repeat=bool( line.get( "repeat" ) ) )
        except lists.ListError as error:
            raise _bad( "schedules" , str( error ) ) from None
        report.copied += 1
    return report


def left_schedules( tx: Transaction , user: User ) -> None:
    tx.delete_where( BUCKET_SCHEDULES , lambda _ , record: record[ "user_id" ] == user.id )


SKIP_FIELDS = ( "video" , "url" , "title" , "channel" , "duration" , "list_name" , "place" , "why" , "times" , "at" )


def export_skips( tx: Transaction , user: User , out: Any ) -> None:
    found = sorted( ( record for _ , record in tx.all( BUCKET_SKIPS ) if record[ "user_id" ] == user.id ) , key=lambda record: record[ "video" ] )
    for record in found:
        out.write( { name: record[ name ] for name in SKIP_FIELDS } )


def import_skips( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    report = PartReport()
    for line in reader:
        video , url = _source( "skips" , line )
        if tx.get( BUCKET_SKIPS , f"{user.id}:{video}" ) is not None:
            report.skipped += 1
            continue
        why = line.get( "why" )
        # It left a list of the other account, so there is none to go back to.
        tx.put( BUCKET_SKIPS , f"{user.id}:{video}" , {
            "user_id": user.id , "video": video , "url": url , "title": _text( line.get( "title" ) , 300 ) , "channel": _text( line.get( "channel" ) , 300 ) , "duration": int( _number( line.get( "duration" ) ) ) ,
            "item": "" , "list_id": "" , "list_name": _text( line.get( "list_name" ) , 150 ) , "left": False , "place": _number( line.get( "place" ) ) , "why": why if why in skips.REASONS else "" ,
            "times": max( 1 , int( _number( line.get( "times" ) ) ) ) , "at": _iso( "skips" , line.get( "at" ) ) ,
        } )
        report.copied += 1
    return report


def left_skips( tx: Transaction , user: User ) -> None:
    tx.delete_where( BUCKET_SKIPS , lambda _ , record: record[ "user_id" ] == user.id )


def export_kinds( tx: Transaction , user: User , out: Any ) -> None:
    record = tx.get( BUCKET_KINDS , user.id )
    if record is not None:
        for part in ( "videos" , "channels" ):
            for key , kind in sorted( record[ part ].items() ):
                out.write( { "of": part , "id": key , "kind": kind } )


def import_kinds( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    report = PartReport()
    record = tx.get( BUCKET_KINDS , user.id ) or { "user_id": user.id , "videos": {} , "channels": {} }
    for line in reader:
        part , key , kind = line.get( "of" ) , line.get( "id" ) , line.get( "kind" )
        if part not in ( "videos" , "channels" ) or not isinstance( key , str ) or not PLAYLIST_ID.match( key ) or kind not in kinds.KINDS:
            raise _bad( "kinds" , "a line needs a video or a channel, and its kind" )
        if key in record[ part ]:
            report.skipped += 1
            continue
        record[ part ][ key ] = kind
        report.copied += 1
    if report.copied:
        tx.put( BUCKET_KINDS , user.id , record )
    return report


def left_kinds( tx: Transaction , user: User ) -> None:
    tx.delete( BUCKET_KINDS , user.id )


def export_volumes( tx: Transaction , user: User , out: Any ) -> None:
    record = tx.get( BUCKET_VOLUMES , user.id ) or volumes.empty( user.id )
    if record.get( "player" ):
        out.write( { "player": record[ "player" ] } )
    for video in sorted( { *record[ "volume" ] , *record[ "effect" ] , *record[ "captions" ] } ):
        # "level", since in an older export a "volume" of 100 was the usual one.
        out.write( { "video": video , "level": record[ "volume" ].get( video ) , "effect": record[ "effect" ].get( video , "" ) , "captions": record[ "captions" ].get( video , "" ) } )


def import_volumes( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    report = PartReport()
    record = tx.get( BUCKET_VOLUMES , user.id ) or volumes.empty( user.id )
    for line in reader:
        if "player" in line:
            # The settings already here come first.
            kept , wanted = player.clean( record.get( "player" ) ) , player.clean( line[ "player" ] )
            record[ "player" ] = { **wanted , **kept }
            if record[ "player" ] == kept:
                report.skipped += 1
            else:
                report.copied += 1
            continue
        video , effect , captions = line.get( "video" ) , line.get( "effect" ) , line.get( "captions" )
        volume = line.get( "level" ) if "level" in line else line.get( "volume" ) if line.get( "volume" ) != volumes.FULL else None
        if not isinstance( video , str ) or not VIDEO_ID.match( video ) or not ( volume is None or type( volume ) is int and 0 <= volume <= volumes.FULL ) or effect not in volumes.EFFECTS or captions not in volumes.CAPTIONS:
            raise _bad( "volumes" , "a line needs a video, a volume from 0 to 100, an effect and captions" )
        if any( video in record[ part ] for part in ( "volume" , "effect" , "captions" ) ):
            report.skipped += 1
            continue
        if volume is not None:
            record[ "volume" ][ video ] = volume
        if effect:
            record[ "effect" ][ video ] = effect
        if captions:
            record[ "captions" ][ video ] = captions
        report.copied += 1
    if report.copied:
        tx.put( BUCKET_VOLUMES , user.id , record )
    return report


def left_volumes( tx: Transaction , user: User ) -> None:
    tx.delete( BUCKET_VOLUMES , user.id )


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


def export_titles( tx: Transaction , user: User , out: Any ) -> None:
    """Not the keys: a file is no place for them."""
    record = titles.person_tx( tx , user.id )
    if record[ "instructions" ]:
        out.write( { "instructions": record[ "instructions" ] } )
    if record[ "settings" ]:
        out.write( { "settings": record[ "settings" ] } )
    names = { each.id: each.name for each in lists.mine_tx( tx , user.id ) }
    for playlist , mode in sorted( record[ "modes" ].items() ):
        out.write( { "list": names[ playlist ] , "mode": mode } if playlist in names else { "playlist": playlist , "mode": mode } )
    for video , said in sorted( record[ "own" ].items() ):
        out.write( { "video": video , **said } )


def _own_title( line: dict[ str , Any ] ) -> dict[ str , Any ]:
    at = _iso( "titles" , line.get( "at" ) )
    if line.get( "youtube" ) is True:
        return { "youtube": True , "at": at }
    said: dict[ str , Any ] = { **by_hand.typed( _text( line.get( "name" ) , 200 ) ) , "at": at }
    if not said[ "name" ]:
        raise _bad( "titles" , "a line has no title" )
    for name in ( "year" , "season" , "number" ):
        said[ name ] = min( int( _number( line.get( name ) ) ) , 9999 )
    said.update( episode_name=_text( line.get( "episode_name" ) , 200 ) , wiki=_text( line.get( "wiki" ) , 300 ) , kind=line[ "kind" ] if line.get( "kind" ) in ( "movie" , "show" , "episode" ) else "" )
    # These go into addresses, so only what has their shape.
    ident , apple = _text( line.get( "imdb_id" ) , 20 ) , _text( line.get( "apple" ) , 80 )
    said[ "imdb_id" ] = ident if lookup.TITLE_ID.match( ident ) else ""
    kind , _ , place = apple.partition( "/" )
    said[ "apple" ] = apple if kind in ( "movie" , "show" ) and lookup.APPLE_ID.match( place ) else ""
    return said


def import_titles( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    """After the lists: they are known by name, as a copy of one has another
    id."""
    report = PartReport()
    record = titles.person_tx( tx , user.id )
    own , modes = dict( record[ "own" ] ) , dict( record[ "modes" ] )
    known = { each.name: each.id for each in reversed( lists.mine_tx( tx , user.id ) ) }
    for line in reader:
        if "instructions" in line:
            taken = not record[ "instructions" ]
            if taken:
                record[ "instructions" ] = _text( line[ "instructions" ] , 4000 )
        elif "settings" in line:
            given = line[ "settings" ] if isinstance( line[ "settings" ] , dict ) else {}
            fresh = { name: given[ name ] for name in titles.PERSONAL if name in given and name not in record[ "settings" ] and titles.is_good( name , given[ name ] ) }
            taken = bool( fresh )
            record[ "settings" ] = { **record[ "settings" ] , **fresh }
        elif "mode" in line:
            playlist = known.get( _text( line.get( "list" ) ) , "" ) if "list" in line else _text( line.get( "playlist" ) , 64 )
            taken = line[ "mode" ] in ( titles.MODE_ALL , titles.MODE_OFF ) and bool( PLAYLIST_ID.match( playlist ) ) and playlist not in modes
            if taken:
                modes[ playlist ] = line[ "mode" ]
        else:
            video = line.get( "video" )
            if not isinstance( video , str ) or not VIDEO_ID.match( video ):
                raise _bad( "titles" , "a line has no video id" )
            taken = video not in own and len( own ) < titles.MOST_OWN
            if taken:
                own[ video ] = _own_title( line )
        report.copied += taken
        report.skipped += not taken
    if report.copied:
        tx.put( BUCKET_TITLE_PEOPLE , user.id , { **record , "own": own , "modes": modes } )
    return report


def left_titles( tx: Transaction , user: User ) -> None:
    titles.forget_tx( tx , user.id )
    media_tracker.forget_tx( tx , user.id )


def export_censor( tx: Transaction , user: User , out: Any ) -> None:
    """Not the token: a file is no place for it."""
    record = censor.person_tx( tx , user.id )
    mine = censor_lists.layer( record )
    if mine != censor_lists.layer( {} ):
        out.write( { "settings": mine } )
    for channel , on in sorted( record[ "channels" ].items() ):
        out.write( { "channel": channel , "on": on } )
    for video in sorted( record[ "videos" ].keys() | record[ "marks" ].keys() ):
        out.write( { "video": video , **record[ "videos" ].get( video , {} ) , "marks": record[ "marks" ].get( video , [] ) } )


def import_censor( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    report = PartReport()
    record = censor.person_tx( tx , user.id )
    for line in reader:
        if "settings" in line:
            taken = censor_lists.layer( record ) == censor_lists.layer( {} )
            if taken:
                record.update( censor_lists.clean( line[ "settings" ] ) )
        elif "channel" in line:
            channel = line[ "channel" ]
            taken = isinstance( channel , str ) and bool( PLAYLIST_ID.match( channel ) ) and line.get( "on" ) in ( "on" , "off" ) and channel not in record[ "channels" ]
            if taken:
                record[ "channels" ][ channel ] = line[ "on" ]
        else:
            video , marks = line.get( "video" ) , line.get( "marks" )
            if not isinstance( video , str ) or not VIDEO_ID.match( video ):
                raise _bad( "censor" , "a line has no video id" )
            taken = video not in record[ "videos" ] and video not in record[ "marks" ] and len( record[ "videos" ] ) < censor.MOST_VIDEOS
            if taken:
                said = { name: line[ name ] for name , allowed in ( ( "on" , ( "on" , "off" ) ) , ( "sound" , censor_lists.SOUNDS ) ) if line.get( name ) in allowed }
                times = [ int( at ) for at in marks if isinstance( at , int ) and at >= 0 ][ :censor.MOST_MARKS ] if isinstance( marks , list ) else []
                record[ "videos" ].update( { video: said } if said else {} )
                record[ "marks" ].update( { video: times } if times else {} )
        report.copied += taken
        report.skipped += not taken
    if report.copied:
        tx.put( BUCKET_CENSOR_PEOPLE , user.id , record )
    return report


def left_censor( tx: Transaction , user: User ) -> None:
    censor.forget_tx( tx , user.id )


def export_notices( tx: Transaction , user: User , out: Any ) -> None:
    """Not the keys: a file is no place for them."""
    if tx.get( BUCKET_NOTICES , user.id ) is not None:
        record = notices.of_person_tx( tx , user.id )
        out.write( { name: record[ name ] for name in ( *notices.KINDS , "wait" ) } )


def import_notices( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    """The choices already here come first."""
    report = PartReport()
    for line in reader:
        if tx.get( BUCKET_NOTICES , user.id ) is not None:
            report.skipped += 1
            continue
        wait = int( _number( line.get( "wait" ) ) ) or notices.WAIT
        tx.put( BUCKET_NOTICES , user.id , { **notices.empty( user.id ) , **{ name: line.get( name ) is not False for name in notices.KINDS } , "wait": max( notices.SHORTEST_WAIT , min( notices.LONGEST_WAIT , wait ) ) } )
        report.copied += 1
    return report


def left_notices( tx: Transaction , user: User ) -> None:
    notices.forget_tx( tx , user.id )
    sessions.forget_tx( tx , user.id )


def _strings( value: Any ) -> list[ str ]:
    return [ each for each in value if isinstance( each , str ) ] if isinstance( value , list ) else []


def export_offers( tx: Transaction , user: User , out: Any ) -> None:
    found = sorted( ( record for _ , record in tx.all( BUCKET_YT_OFFERS ) if record[ "user_id" ] == user.id ) , key=lambda record: record[ "video" ] )
    names = { each.id: each.name for each in lists.mine_tx( tx , user.id ) }
    for record in found:
        said = record.get( "lists" ) or []
        out.write( { **{ name: value for name , value in record.items() if name not in ( "user_id" , "earlier" , "lists" ) } , "lists": [ names[ each ] for each in said if each in names ] , "playlists": [ each for each in said if each not in names ] } )


def import_offers( tx: Transaction , user: User , reader: Iterable[ dict[ str , Any ] ] , ids: IDMap , options: CopyOptions ) -> PartReport:
    """An answer the account has already stays. After the lists: they are
    known by name, as a copy of one has another id."""
    report = PartReport()
    known = { each.name: each.id for each in reversed( lists.mine_tx( tx , user.id ) ) }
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
            "scoped": bool( answer ) and line.get( "scoped" ) is True , "kind": line[ "kind" ] if answer and line.get( "kind" ) in kinds.KINDS else "" ,
            "lists": [ known[ name ] for name in _strings( line.get( "lists" ) ) if name in known ] + [ each for each in _strings( line.get( "playlists" ) ) if PLAYLIST_ID.match( each ) ] if answer else [] ,
        } )
        report.copied += 1
    return report


def left_offers( tx: Transaction , user: User ) -> None:
    tx.delete_where( BUCKET_YT_OFFERS , lambda _ , record: record[ "user_id" ] == user.id )


register_user_data( "history" , _copy_by_export( export_history , import_history ) , export=export_history , import_=import_history , left=left_history , not_mirrored="joined from YouTube for each account" )
register_user_data( "watched" , _copy_by_export( export_watched , import_watched ) , export=export_watched , import_=import_watched , left=left_watched , not_mirrored="measured for each account" )
register_user_data( "places" , _copy_by_export( export_places , import_places ) , export=export_places , import_=import_places , left=left_places , not_mirrored="measured for each account" )
register_user_data( "lists" , _copy_by_export( export_lists , import_lists ) , export=export_lists , import_=import_lists , left=left_lists , not_mirrored="each account's lists change as it watches" )
register_user_data( "schedules" , _copy_by_export( export_schedules , import_schedules ) , export=export_schedules , import_=import_schedules , left=left_schedules , not_mirrored="each account's own" )
register_user_data( "skips" , _copy_by_export( export_skips , import_skips ) , export=export_skips , import_=import_skips , left=left_skips , not_mirrored="each account's own" )
register_user_data( "kinds" , _copy_by_export( export_kinds , import_kinds ) , export=export_kinds , import_=import_kinds , left=left_kinds , not_mirrored="each account's own" )
register_user_data( "volumes" , _copy_by_export( export_volumes , import_volumes ) , export=export_volumes , import_=import_volumes , left=left_volumes , not_mirrored="each account's own" )
register_user_data( "notices" , _copy_by_export( export_notices , import_notices ) , export=export_notices , import_=import_notices , left=left_notices , not_mirrored="each account's own" )
register_user_data( "titles" , _copy_by_export( export_titles , import_titles ) , export=export_titles , import_=import_titles , left=left_titles , not_mirrored="each account's own" )
register_user_data( "censor" , _copy_by_export( export_censor , import_censor ) , export=export_censor , import_=import_censor , left=left_censor , not_mirrored="each account's own" )
register_user_data( "playlists" , _copy_by_export( export_playlists , import_playlists ) , export=export_playlists , import_=import_playlists , left=left_playlists , not_mirrored="synced from YouTube for each account" )
register_user_data( "subscriptions" , _copy_by_export( export_subscriptions , import_subscriptions ) , export=export_subscriptions , import_=import_subscriptions , left=left_subscriptions , not_mirrored="synced from YouTube for each account" )
register_user_data( "managed" , _copy_by_export( export_managed , import_managed ) , export=export_managed , import_=import_managed , left=left_managed , not_mirrored="each account looks after its own YouTube playlists" )
register_user_data( "offers" , _copy_by_export( export_offers , import_offers ) , export=export_offers , import_=import_offers , left=left_offers , not_mirrored="read from each account's own YouTube homepage" )

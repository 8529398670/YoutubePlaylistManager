"""What is kept about censoring.

- The words heard in a video, whoever asked: one record that says how far it
  was listened to, and the words in pieces, in the instance's own database.
  They say nothing about who has the video. All words are kept and not only
  the bad ones, so a list can change without another scan.
- What a person said: their changes to the lists (lists.py), which videos and
  channels are censored, what is no swear after all, and a Modal token.
- The owner's changes and Modal token, for every instance, in control.db.
- How many minutes were listened to on Modal each day: on the owner's token in
  control.db, and on a person's own in their instance's.
- The spoken replacements, made once.

A token is sealed on its own (sealed.SEALED_FIELDS) and never answered.
"""
from __future__ import annotations

import base64
import json
import zlib
from collections.abc import Iterable , Mapping , Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from app.censor import lists
from app.censor.matching import Word
from app.core import encryption
from app.core.db import BUCKET_CENSOR_PEOPLE , BUCKET_CENSOR_SCANS , BUCKET_CENSOR_SETTINGS , BUCKET_CENSOR_USE , BUCKET_CENSOR_VOICES , BUCKET_CENSOR_WORDS , BUCKET_USERS , Record , Store , Transaction
from app.models import to_iso , utc_now

# What open pages watch.
TOPIC = "censor"
OWNER = "owner"
TOKENS = ( "modal_id" , "modal_secret" )
# The owner's settings beside the lists: whether others may use the Modal
# token, and for how many minutes of video a day each.
SETTINGS: dict[ str , Any ] = { "share": True , "minutes": 240 }
MOST_MINUTES = 10_000
# A Modal token that failed says why, until it works again.
NOTES: dict[ str , Any ] = { "failed": "" }

WAITING , DONE , FAILED = "waiting" , "done" , "failed"
MOST_VIDEOS = 5000
MOST_MARKS = 500
# Two times of the same word, in milliseconds.
SAME_TIME = 400
# Words nobody asked for in this long are dropped.
KEEP_WORDS = timedelta( days=365 )
KEEP_USE = timedelta( days=60 )


# -- words --------------------------------------------------------------------


@dataclass( frozen=True )
class Piece:
    """A stretch of a video that was listened to, in milliseconds. heard has
    each model's words."""

    start: int
    end: int
    heard: Sequence[ Sequence[ Word ] ]


def _pack( heard: Iterable[ Iterable[ Word ] ] ) -> str:
    raw = json.dumps( [ [ [ word.start , word.end - word.start , word.text ] for word in words ] for words in heard ] , ensure_ascii=False , separators=( "," , ":" ) )
    return base64.b85encode( zlib.compress( raw.encode() , 9 ) ).decode()


def _unpack( packed: str ) -> list[ list[ Word ] ]:
    return [ [ Word( start , start + length , text ) for start , length , text in words ] for words in json.loads( zlib.decompress( base64.b85decode( packed ) ) ) ]


def new_scan( video: str ) -> Record:
    return { "video": video , "status": WAITING , "why": "" , "seconds": 0 , "pieces": [] , "captions": False , "who": 0 , "from": 0 , "ahead": True , "asked": "" , "tries": 0 , "after": "" , "used": "" , "by": "" , "round": encryption.url_token( 6 ) }


def scan_of( db: Store , video: str ) -> Record | None:
    return db.get( BUCKET_CENSOR_SCANS , video )


def scans_of( db: Store , videos: Iterable[ str ] ) -> dict[ str , Record ]:
    with db.reading() as tx:
        rows = { video: tx.get( BUCKET_CENSOR_SCANS , video ) for video in set( videos ) }
    return { video: row for video , row in rows.items() if row is not None }


def ask( db: Store , video: str , who: int , at: int = 0 , ahead: bool = False , again: bool = False ) -> Record:
    """Have a video listened to, from at on first. What was heard already is
    kept, but for again. ahead: nobody is waiting for it."""
    with db.transaction() as tx:
        record = tx.get( BUCKET_CENSOR_SCANS , video ) or new_scan( video )
        if again:
            _drop_words( tx , record )
            record = new_scan( video )
        if record[ "status" ] == DONE or ( ahead and record[ "asked" ] ):
            return record
        # Somebody who asks for one that failed wants it tried now.
        if record[ "status" ] == FAILED:
            record.update( status=WAITING , why="" , tries=0 )
        record.update( who=who , ahead=ahead , asked=to_iso( utc_now() ) , after="" , **{ "from": at } )
        tx.put( BUCKET_CENSOR_SCANS , video , record )
    return record


def waiting( db: Store ) -> list[ Record ]:
    """Those to listen to, the most urgent first: what somebody waits for
    now, the latest first, and then the rest in the order it was asked."""
    now = to_iso( utc_now() )
    rows = [ record for _ , record in db.all( BUCKET_CENSOR_SCANS ) if record[ "status" ] == WAITING and record[ "asked" ] and record[ "after" ] <= now ]
    asked = sorted( ( record for record in rows if not record[ "ahead" ] ) , key=lambda record: record[ "asked" ] , reverse=True )
    return asked + sorted( ( record for record in rows if record[ "ahead" ] ) , key=lambda record: record[ "asked" ] )


def _piece_key( video: str , start: int | str ) -> str:
    return f"{video}:{start}"


def save_piece( db: Store , video: str , piece: Piece ) -> None:
    with db.transaction() as tx:
        record = tx.get( BUCKET_CENSOR_SCANS , video )
        if record is None:
            return
        tx.put( BUCKET_CENSOR_WORDS , _piece_key( video , piece.start ) , { "video": video , "words": _pack( piece.heard ) } )
        record[ "pieces" ] = sorted( [ each for each in record[ "pieces" ] if each[ 0 ] != piece.start ] + [ [ piece.start , piece.end ] ] )
        tx.put( BUCKET_CENSOR_SCANS , video , record )


def save_captions( db: Store , video: str , words: Sequence[ Word ] ) -> None:
    with db.transaction() as tx:
        record = tx.get( BUCKET_CENSOR_SCANS , video )
        if record is not None:
            tx.put( BUCKET_CENSOR_WORDS , _piece_key( video , "captions" ) , { "video": video , "words": _pack( [ words ] ) } )
            tx.put( BUCKET_CENSOR_SCANS , video , { **record , "captions": True } )


def note( db: Store , video: str , **changes: Any ) -> None:
    with db.transaction() as tx:
        record = tx.get( BUCKET_CENSOR_SCANS , video )
        if record is not None:
            tx.put( BUCKET_CENSOR_SCANS , video , { **record , **changes } )


def finish( db: Store , video: str , status: str , why: str = "" ) -> None:
    """Who asked is nobody's business any more."""
    note( db , video , status=status , why=why , who=0 , after="" , **{ "from": 0 } )


def covered( record: Mapping[ str , Any ] ) -> list[ list[ int ] ]:
    """The stretches that were listened to, joined where they touch."""
    out: list[ list[ int ] ] = []
    for start , end in record[ "pieces" ]:
        if out and start <= out[ -1 ][ 1 ] + 50:
            out[ -1 ][ 1 ] = max( out[ -1 ][ 1 ] , end )
        else:
            out.append( [ start , end ] )
    return out


def percent( record: Mapping[ str , Any ] | None ) -> int:
    """How much of a video was listened to."""
    if record is None:
        return 0
    if record[ "status" ] == DONE:
        return 100
    heard = sum( end - start for start , end in covered( record ) )
    return min( 99 , heard // ( record[ "seconds" ] * 10 ) ) if record[ "seconds" ] else 0


def words_of( db: Store , record: Mapping[ str , Any ] ) -> tuple[ list[ list[ Word ] ] , list[ Word ] ]:
    """What each model heard in the whole video, and YouTube's captions."""
    video = record[ "video" ]
    heard: list[ list[ Word ] ] = []
    with db.reading() as tx:
        rows = [ tx.get( BUCKET_CENSOR_WORDS , _piece_key( video , start ) ) for start , _ in record[ "pieces" ] ]
        captions = tx.get( BUCKET_CENSOR_WORDS , _piece_key( video , "captions" ) ) if record[ "captions" ] else None
    for row in rows:
        for at , words in enumerate( _unpack( row[ "words" ] ) if row is not None else [] ):
            if at == len( heard ):
                heard.append( [] )
            heard[ at ].extend( words )
    return heard , _unpack( captions[ "words" ] )[ 0 ] if captions is not None else []


def used( db: Store , record: Mapping[ str , Any ] ) -> None:
    today = utc_now().strftime( "%Y-%m-%d" )
    if record[ "used" ] != today:
        note( db , record[ "video" ] , used=today )


def _drop_words( tx: Transaction , record: Mapping[ str , Any ] ) -> None:
    for start in ( "captions" , *( start for start , _ in record[ "pieces" ] ) ):
        tx.delete( BUCKET_CENSOR_WORDS , _piece_key( record[ "video" ] , start ) )


# -- what a person and the owner said -----------------------------------------


def empty( user_id: int ) -> Record:
    return { "user_id": user_id , **lists.layer( {} ) , "videos": {} , "channels": {} , "marks": {} , "modal": "" , **dict.fromkeys( TOKENS , "" ) , **NOTES }


def person_tx( tx: Transaction , user_id: int ) -> Record:
    return { **empty( user_id ) , **( tx.get( BUCKET_CENSOR_PEOPLE , user_id ) or {} ) }


def person( db: Store , user_id: int ) -> Record:
    return { **empty( user_id ) , **( db.get( BUCKET_CENSOR_PEOPLE , user_id ) or {} ) }


def settings( control: Store ) -> Record:
    """The owner's, with the token still sealed."""
    return { **lists.layer( {} ) , **SETTINGS , **dict.fromkeys( TOKENS , "" ) , **NOTES , **( control.get( BUCKET_CENSOR_SETTINGS , OWNER ) or {} ) }


def _changed_layer( record: Record , changes: Mapping[ str , Any ] ) -> None:
    record.update( { name: value for name , value in changes.items() if name in lists.LAYER and value is not None } )


def _seal_tokens( store: Store , record: Record , tokens: Mapping[ str , str | None ] ) -> None:
    for name , value in tokens.items():
        if name in TOKENS and value is not None:
            record[ name ] = encryption.xchacha_encrypt_string( encryption.subkey( store.root , encryption.PURPOSE_CENSOR ) , value ) if value else ""
            record[ "failed" ] = ""


def set_settings( control: Store , layer: Mapping[ str , Any ] , plain: Mapping[ str , Any ] , tokens: Mapping[ str , str | None ] ) -> None:
    """None leaves a value as it is, and "" forgets a token."""
    with control.transaction() as tx:
        record = { **lists.layer( {} ) , **SETTINGS , **dict.fromkeys( TOKENS , "" ) , **NOTES , **( tx.get( BUCKET_CENSOR_SETTINGS , OWNER ) or {} ) }
        _changed_layer( record , layer )
        record.update( { name: value for name , value in plain.items() if name in SETTINGS and value is not None } )
        _seal_tokens( control , record , tokens )
        tx.put( BUCKET_CENSOR_SETTINGS , OWNER , record )


def set_personal( db: Store , user_id: int , layer: Mapping[ str , Any ] , tokens: Mapping[ str , str | None ] , modal: str | None = None ) -> None:
    """modal: "" as the owner has it, "off" never on Modal."""
    with db.transaction() as tx:
        record = person_tx( tx , user_id )
        _changed_layer( record , layer )
        _seal_tokens( db , record , tokens )
        if modal is not None:
            record[ "modal" ] = modal
        tx.put( BUCKET_CENSOR_PEOPLE , user_id , record )


def token_of( store: Store , record: Mapping[ str , Any ] ) -> tuple[ str , str ] | None:
    if not all( record[ name ] for name in TOKENS ):
        return None
    key = encryption.subkey( store.root , encryption.PURPOSE_CENSOR )
    first , second = ( encryption.xchacha_decrypt_string( key , record[ name ] ) for name in TOKENS )
    return first , second


def note_failure( store: Store , who: int , why: str ) -> None:
    """Why a Modal token last did not work, for whose it is. who is 0 for
    the owner's."""
    bucket , key = ( BUCKET_CENSOR_PEOPLE , who ) if who else ( BUCKET_CENSOR_SETTINGS , OWNER )
    with store.transaction() as tx:
        record = tx.get( bucket , key )
        if record is not None and record.get( "failed" , "" ) != why:
            tx.put( bucket , key , { **record , "failed": why } )


def set_videos( db: Store , user_id: int , wanted: Mapping[ str , Mapping[ str , str | None ] ] ) -> dict[ str , dict[ str , str ] ]:
    """{video: {on, sound}}, all at once. "" is as usual again. Answers what
    each was before."""
    with db.transaction() as tx:
        record = person_tx( tx , user_id )
        videos = dict( record[ "videos" ] )
        before = { video: { "on": "" , "sound": "" , **videos.get( video , {} ) } for video in wanted }
        for video , changes in wanted.items():
            now = { name: value for name , value in { **videos.pop( video , {} ) , **{ name: value for name , value in changes.items() if value is not None } }.items() if value }
            if now:
                videos[ video ] = now
        tx.put( BUCKET_CENSOR_PEOPLE , user_id , { **record , "videos": dict( list( videos.items() )[ -MOST_VIDEOS: ] ) } )
    return before


def set_channel( db: Store , user_id: int , channel: str , on: str ) -> None:
    with db.transaction() as tx:
        record = person_tx( tx , user_id )
        channels = { key: value for key , value in record[ "channels" ].items() if key != channel }
        tx.put( BUCKET_CENSOR_PEOPLE , user_id , { **record , "channels": { **channels , channel: on } if on else channels } )


def set_mark( db: Store , user_id: int , video: str , at: int , clean: bool ) -> None:
    """Whether what is at this time is no swear after all."""
    with db.transaction() as tx:
        record = person_tx( tx , user_id )
        marks = { key: value for key , value in record[ "marks" ].items() if key != video }
        mine = [ each for each in record[ "marks" ].get( video , [] ) if abs( each - at ) > SAME_TIME ] + ( [ at ] if clean else [] )
        tx.put( BUCKET_CENSOR_PEOPLE , user_id , { **record , "marks": dict( list( { **marks , **( { video: mine[ -MOST_MARKS: ] } if mine else {} ) }.items() )[ -MOST_VIDEOS: ] ) } )


def is_marked( marks: Iterable[ int ] , at: int ) -> bool:
    return any( abs( each - at ) <= SAME_TIME for each in marks )


# -- minutes on Modal ---------------------------------------------------------


def _use_key( who: str , day: str ) -> str:
    return f"{day}:{who}"


def seconds_today( store: Store , who: str ) -> int:
    day = utc_now().strftime( "%Y-%m-%d" )
    return int( ( store.get( BUCKET_CENSOR_USE , _use_key( who , day ) ) or {} ).get( "seconds" , 0 ) )


def add_seconds( store: Store , who: str , seconds: int ) -> None:
    day = utc_now().strftime( "%Y-%m-%d" )
    oldest = ( utc_now() - KEEP_USE ).strftime( "%Y-%m-%d" )
    with store.transaction() as tx:
        spent = int( ( tx.get( BUCKET_CENSOR_USE , _use_key( who , day ) ) or {} ).get( "seconds" , 0 ) )
        tx.put( BUCKET_CENSOR_USE , _use_key( who , day ) , { "day": day , "seconds": spent + seconds } )
        if not spent:
            tx.delete_where( BUCKET_CENSOR_USE , lambda _ , record: record[ "day" ] < oldest )


# -- the voice ----------------------------------------------------------------


def _voice_key( voice: str , text: str ) -> str:
    return f"{voice}:{text}"


def spoken( db: Store , voice: str , text: str ) -> bytes | None:
    record = db.get( BUCKET_CENSOR_VOICES , _voice_key( voice , text ) )
    return base64.b64decode( record[ "sound" ] ) if record is not None else None


def save_spoken( db: Store , voice: str , text: str , sound: bytes ) -> None:
    db.put( BUCKET_CENSOR_VOICES , _voice_key( voice , text ) , { "voice": voice , "text": text , "sound": base64.b64encode( sound ).decode() } )


# -- clearing up --------------------------------------------------------------


def forget_tx( tx: Transaction , user_id: int ) -> None:
    tx.delete( BUCKET_CENSOR_PEOPLE , user_id )
    tx.delete_where( BUCKET_CENSOR_USE , lambda key , _: str( key ).endswith( f":{user_id}" ) )


def sweep( db: Store ) -> int:
    people = { key for key , _ in db.all( BUCKET_USERS ) }
    removed = 0
    if not all( key in people for key , _ in db.all( BUCKET_CENSOR_PEOPLE ) ):
        removed += db.delete_where( BUCKET_CENSOR_PEOPLE , lambda key , _: key not in people )
    oldest = ( utc_now() - KEEP_WORDS ).strftime( "%Y-%m-%d" )
    for video , record in db.all( BUCKET_CENSOR_SCANS ):
        if record[ "status" ] != WAITING and max( record[ "used" ] , record[ "asked" ][ :10 ] ) < oldest:
            with db.transaction() as tx:
                _drop_words( tx , record )
                tx.delete( BUCKET_CENSOR_SCANS , video )
            removed += 1
    return removed

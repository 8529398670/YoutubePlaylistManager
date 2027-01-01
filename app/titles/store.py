"""What is kept about real titles.

- What a video is, found by the app: one record per video in the instance's
  own database, since it is the same for everybody. It says nothing about who
  has the video.
- What a person said: titles they typed, playlists where they want them on
  every video or on none, and words of their own for the AI.
- The owner's settings and keys, for every instance, and how many AI lookups
  were made each day: in control.db. A key is sealed on its own
  (sealed.SEALED_FIELDS) and never answered.
"""
from __future__ import annotations

import hashlib
from collections.abc import Iterable , Mapping
from datetime import timedelta
from typing import Any

from app.core import encryption
from app.core.db import BUCKET_TITLE_PEOPLE , BUCKET_TITLE_SETTINGS , BUCKET_TITLE_USE , BUCKET_TITLES , BUCKET_USERS , Record , Store , Transaction
from app.models import to_iso , utc_now
from app.titles import ai

OWNER = "owner"
KEYS = ( *ai.SERVICES , "tmdb" , "omdb" , "youtube" , "search" )

# How sure a found title is. waiting: more can still be tried.
SURE , UNSURE , NONE = "sure" , "unsure" , "none"

# What a playlist can say for itself. "": films and TV.
MODE_USUAL , MODE_ALL , MODE_OFF = "" , "all" , "off"
MODES = ( MODE_USUAL , MODE_ALL , MODE_OFF )

# When the AI is asked: for every video the rest could not tell, or only for
# those somebody finished.
AI_ALL , AI_FINISHED , AI_OFF = "all" , "finished" , "off"
AI_WHEN = ( AI_ALL , AI_FINISHED , AI_OFF )

FORMATS = ( "year" , "plain" )
SETTINGS: dict[ str , Any ] = {
    "service": "" , "ai_when": AI_ALL , "instructions": "" , "format": "year" , "per_day": 50 , "steps": 8 , "search_url": "" ,
    **{ service + "_model": "" for service in ai.SERVICES } , "failed": {} ,
}
MOST_OWN = 5000
KEEP_USE = timedelta( days=60 )


# -- the owner's --------------------------------------------------------------


def _seal( store: Store , value: str ) -> str:
    return encryption.xchacha_encrypt_string( encryption.subkey( store.root , encryption.PURPOSE_TITLES ) , value ) if value else ""


def unseal( store: Store , sealed: str ) -> str:
    return encryption.xchacha_decrypt_string( encryption.subkey( store.root , encryption.PURPOSE_TITLES ) , sealed ) if sealed else ""


def seal( store: Store , value: str ) -> str:
    return _seal( store , value )


def settings( control: Store ) -> Record:
    """The owner's settings with their keys still sealed."""
    return { **SETTINGS , **{ name + "_key": "" for name in KEYS } , **( control.get( BUCKET_TITLE_SETTINGS , OWNER ) or {} ) }


def set_settings( control: Store , plain: Mapping[ str , Any ] , keys: Mapping[ str , str | None ] ) -> None:
    """None leaves a value as it is, and "" forgets a key."""
    with control.transaction() as tx:
        record = { **SETTINGS , **{ name + "_key": "" for name in KEYS } , **( tx.get( BUCKET_TITLE_SETTINGS , OWNER ) or {} ) }
        record.update( { name: value for name , value in plain.items() if value is not None and name in SETTINGS } )
        for name , value in keys.items():
            if value is not None and name in KEYS:
                record[ name + "_key" ] = _seal( control , value )
                record[ "failed" ] = { each: why for each , why in ( record.get( "failed" ) or {} ).items() if each != name }
        tx.put( BUCKET_TITLE_SETTINGS , OWNER , record )


def key_of( control: Store , name: str ) -> str:
    return unseal( control , str( settings( control )[ name + "_key" ] ) )


def service_of( found: Mapping[ str , Any ] ) -> str:
    """The AI service to ask: the chosen one, or else the first with a key."""
    if found[ "service" ] and found[ found[ "service" ] + "_key" ]:
        return str( found[ "service" ] )
    return next( ( service for service in ai.SERVICES if found[ service + "_key" ] ) , "" )


def note_failure( control: Store , name: str , why: str ) -> None:
    """Why a service last did not work, for the owner to see. "": it did."""
    if ( settings( control )[ "failed" ] or {} ).get( name , "" ) == why:
        return
    with control.transaction() as tx:
        record = tx.get( BUCKET_TITLE_SETTINGS , OWNER )
        if record is not None:
            record[ "failed" ] = { **( record.get( "failed" ) or {} ) , name: why }
            tx.put( BUCKET_TITLE_SETTINGS , OWNER , record )


def used_today( control: Store ) -> Record:
    return { "lookups": 0 , "read": 0 , "wrote": 0 , **( control.get( BUCKET_TITLE_USE , utc_now().strftime( "%Y-%m-%d" ) ) or {} ) }


def take_lookup( control: Store , per_day: int ) -> bool:
    """Count one AI lookup against today, or False when today's are used up.
    Counted before it is made, so a crash cannot make it free."""
    today = utc_now().strftime( "%Y-%m-%d" )
    with control.transaction() as tx:
        record = { "day": today , "lookups": 0 , "read": 0 , "wrote": 0 , **( tx.get( BUCKET_TITLE_USE , today ) or {} ) }
        if record[ "lookups" ] >= per_day:
            return False
        tx.put( BUCKET_TITLE_USE , today , { **record , "lookups": record[ "lookups" ] + 1 } )
        oldest = ( utc_now() - KEEP_USE ).strftime( "%Y-%m-%d" )
        tx.delete_where( BUCKET_TITLE_USE , lambda key , _: str( key ) < oldest )
    return True


def note_tokens( control: Store , read: int , wrote: int ) -> None:
    today = utc_now().strftime( "%Y-%m-%d" )
    with control.transaction() as tx:
        record = { "day": today , "lookups": 0 , "read": 0 , "wrote": 0 , **( tx.get( BUCKET_TITLE_USE , today ) or {} ) }
        tx.put( BUCKET_TITLE_USE , today , { **record , "read": record[ "read" ] + read , "wrote": record[ "wrote" ] + wrote } )


# -- what the app found -------------------------------------------------------


def print_of( title: str , description: str ) -> str:
    """Changes when the uploader changes what the video says about itself."""
    return hashlib.blake2b( f"{title}\0{description}".encode() , digest_size=8 ).hexdigest()


def found_for( store: Store , videos: Iterable[ str ] ) -> dict[ str , Record ]:
    with store.reading() as tx:
        rows = { video: tx.get( BUCKET_TITLES , video ) for video in set( videos ) }
    return { video: row for video , row in rows.items() if row is not None }


def save_found( store: Store , record: Record ) -> None:
    store.put( BUCKET_TITLES , record[ "video" ] , { **record , "at": to_iso( utc_now() ) } )


# -- what a person said -------------------------------------------------------


def empty( user_id: int ) -> Record:
    return { "user_id": user_id , "modes": {} , "own": {} , "instructions": "" }


def person_tx( tx: Transaction , user_id: int ) -> Record:
    return { **empty( user_id ) , **( tx.get( BUCKET_TITLE_PEOPLE , user_id ) or {} ) }


def person( store: Store , user_id: int ) -> Record:
    return { **empty( user_id ) , **( store.get( BUCKET_TITLE_PEOPLE , user_id ) or {} ) }


def set_mode( store: Store , user_id: int , playlist: str , mode: str ) -> None:
    """playlist is the id of one of their own, or of one on YouTube."""
    with store.transaction() as tx:
        record = person_tx( tx , user_id )
        modes = { key: value for key , value in record[ "modes" ].items() if key != playlist }
        tx.put( BUCKET_TITLE_PEOPLE , user_id , { **record , "modes": { **modes , playlist: mode } if mode else modes } )


def set_instructions( store: Store , user_id: int , text: str ) -> None:
    with store.transaction() as tx:
        tx.put( BUCKET_TITLE_PEOPLE , user_id , { **person_tx( tx , user_id ) , "instructions": text } )


def set_own( store: Store , user_id: int , video: str , said: Record | None ) -> None:
    """What the person says a video is. {"youtube": True} is YouTube's title,
    and None leaves it to the app again."""
    with store.transaction() as tx:
        record = person_tx( tx , user_id )
        own = { key: value for key , value in record[ "own" ].items() if key != video }
        if said is not None:
            own[ video ] = { **said , "at": to_iso( utc_now() ) }
            own = dict( list( own.items() )[ -MOST_OWN: ] )
        tx.put( BUCKET_TITLE_PEOPLE , user_id , { **record , "own": own } )


def _unplaced( said: Record ) -> bool:
    return bool( said.get( "imdb_id" ) ) and not said.get( "asked_apple" ) and not ( said.get( "apple" ) and said.get( "wiki" ) )


def own_unplaced( store: Store ) -> list[ str ]:
    """The IMDb ids of titles people set themselves whose Apple TV and
    Wikipedia pages were not asked for yet."""
    return [ said[ "imdb_id" ] for _ , record in store.all( BUCKET_TITLE_PEOPLE ) for said in record.get( "own" , {} ).values() if _unplaced( said ) ]


def place_own( store: Store , places: dict[ str , tuple[ str , str ] ] ) -> None:
    """Notes those pages, by IMDb id: Apple TV's, then Wikipedia's."""
    for key , _ in store.all( BUCKET_TITLE_PEOPLE ):
        with store.transaction() as tx:
            record = tx.get( BUCKET_TITLE_PEOPLE , key ) or {}
            mine = [ said for said in record.get( "own" , {} ).values() if _unplaced( said ) and said[ "imdb_id" ] in places ]
            for said in mine:
                apple , wiki = places[ said[ "imdb_id" ] ]
                said.update( asked_apple=True , apple=said[ "apple" ] or apple , wiki=said[ "wiki" ] or wiki )
            if mine:
                tx.put( BUCKET_TITLE_PEOPLE , key , record )


def forget_tx( tx: Transaction , user_id: int ) -> None:
    tx.delete( BUCKET_TITLE_PEOPLE , user_id )


def sweep( store: Store ) -> int:
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    if all( key in people for key , _ in store.all( BUCKET_TITLE_PEOPLE ) ):
        return 0
    return store.delete_where( BUCKET_TITLE_PEOPLE , lambda key , _: key not in people )


# -- what is shown ------------------------------------------------------------


def text_of( record: Mapping[ str , Any ] , style: str = "year" ) -> str:
    """A record as one line: "Dangerous Crossing (1953)", or
    "Show S3 E14 – Episode name"."""
    name = str( record.get( "name" ) or "" )
    if record.get( "season" ) or record.get( "number" ):
        episode = record.get( "episode_name" )
        return f"{name} S{record.get( 'season' ) or 0} E{record.get( 'number' ) or 0}" + ( f" – {episode}" if episode else "" )
    return name + ( f" ({record[ 'year' ]})" if style == "year" and record.get( "year" ) and record.get( "kind" ) != "show" else "" )


def shown_for( store: Store , user_id: int , videos: Iterable[ str ] , playlist: str = "" ) -> dict[ str , Record ]:
    """The real title of each video that has one for this person. In a
    playlist where they are off there are none, but for what was typed."""
    said = person( store , user_id )
    wanted = set( videos )
    off = bool( playlist ) and said[ "modes" ].get( playlist ) == MODE_OFF
    out = {} if off else { video: row for video , row in found_for( store , wanted ).items() if row[ "status" ] == SURE }
    for video in wanted & set( said[ "own" ] ):
        mine = said[ "own" ][ video ]
        if mine.get( "youtube" ):
            out.pop( video , None )
        else:
            out[ video ] = { **mine , "by": "you" , "status": SURE }
    return out

"""Marks a film or a TV episode watched in the person's MediaTracker once they
finish it here.

What was finished is written to an outbox first, and a job sends it, so a
MediaTracker that is down loses nothing. Only what their library already has
is marked, and what is marked already is left alone. What it was before is
kept, to put it back.

An episode marks itself, never its show. A MediaTracker that does not know
episodes yet (no "episodes" in the features of GET /api/vocab) gets none: they
are held, and asked about again until it does.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import datetime , timedelta
from typing import Any
from urllib.parse import quote , urlencode

from app.core.db import BUCKET_MEDIA_OUTBOX , BUCKET_MEDIA_TRACKERS , BUCKET_USERS , Record , Store , Transaction
from app.models import from_iso , to_iso , utc_now
from app.titles import names , net
from app.titles import store as titles

FINISHED_PERCENT = 90
# Shorter is a clip, not a film or an episode.
SHORTEST_SECONDS = 15 * 60

# waiting: for its title, or to be sent. held: an episode, for a MediaTracker
# that does not know them yet. missing: the library does not have it. already: it was watched there before.
WAITING , HELD , SENT , MISSING , ALREADY , FAILED , UNDONE = "waiting" , "held" , "sent" , "missing" , "already" , "failed" , "undone"
STATES = ( WAITING , HELD , SENT , MISSING , ALREADY , FAILED , UNDONE )

BACKOFF = ( timedelta( minutes=2 ) , timedelta( minutes=10 ) , timedelta( hours=1 ) , timedelta( hours=6 ) )
GIVE_UP = timedelta( days=7 )
# How long until a MediaTracker without episodes is asked again.
HOLD = timedelta( hours=6 )
# How long a video can wait for its title to be found or reviewed.
WAIT_FOR_TITLE = timedelta( days=60 )
KEEP = 1000


class TrackerError( Exception ):
    """again is whether waiting may fix it."""

    def __init__( self , message: str , again: bool = False ) -> None:
        super().__init__( message )
        self.again = again


# -- the connection -----------------------------------------------------------


def empty( user_id: int ) -> Record:
    return { "user_id": user_id , "url": "" , "key": "" , "on": True , "since": "" , "failed": "" }


def connection( store: Store , user_id: int ) -> Record:
    return { **empty( user_id ) , **( store.get( BUCKET_MEDIA_TRACKERS , user_id ) or {} ) }


def is_ready( found: Record ) -> bool:
    return bool( found[ "on" ] and found[ "url" ] and found[ "key" ] )


def set_connection( store: Store , user_id: int , url: str | None , key: str | None , on: bool | None ) -> None:
    """None leaves a value as it is, and "" forgets it. Only what is finished
    from now on counts for a new address or key."""
    with store.transaction() as tx:
        record = { **empty( user_id ) , **( tx.get( BUCKET_MEDIA_TRACKERS , user_id ) or {} ) }
        fresh = ( url is not None and url != record[ "url" ] ) or bool( key ) or ( on is True and not record[ "on" ] )
        if url is not None:
            record[ "url" ] = url
        if key is not None:
            record[ "key" ] = titles.seal( store , key )
        if on is not None:
            record[ "on" ] = on
        if fresh or not record[ "since" ]:
            record.update( since=to_iso( utc_now() ) , failed="" )
        tx.put( BUCKET_MEDIA_TRACKERS , user_id , record )


def _note( store: Store , user_id: int , why: str ) -> None:
    if connection( store , user_id )[ "failed" ] != why:
        store.update_value( BUCKET_MEDIA_TRACKERS , user_id , lambda found: found.update( failed=why ) )


class Tracker:
    """One person's MediaTracker."""

    def __init__( self , url: str , key: str , allow_private: bool = False ) -> None:
        self.url = url.rstrip( "/" )
        self.key = key
        self.allow_private = allow_private

    def ask( self , method: str , path: str , body: dict[ str , Any ] | None = None ) -> Any:
        headers = { "Authorization": f"Bearer {self.key}" , "Accept": "application/json" , "Content-Type": "application/json" }
        try:
            status , _ , data = net.request( method , self.url + path , headers , json.dumps( body ).encode() if body is not None else None , allow_private=self.allow_private )
        except net.NetError as error:
            raise TrackerError( str( error ) , again=True ) from None
        if status in ( 401 , 403 ):
            raise TrackerError( "it did not accept the key" )
        if not 200 <= status <= 299:
            raise TrackerError( f"status {status}" , again=status >= 500 or status in ( 408 , 429 ) )
        try:
            return json.loads( data )
        except ValueError:
            raise TrackerError( "that address is not a MediaTracker" ) from None

    def test( self ) -> None:
        found = self.ask( "GET" , "/api/library/search?limit=1" )
        if not isinstance( found , dict ) or "titles" not in found:
            raise TrackerError( "that address is not a MediaTracker" )

    def knows_episodes( self ) -> bool:
        found = self.ask( "GET" , "/api/vocab" )
        return isinstance( found , dict ) and "episodes" in ( found.get( "features" ) or [] )

    def title( self , wanted: Record , show: bool ) -> Record | None:
        """The film or the show in their library: the same IMDb id, or else
        exactly the same name, and for a film the same year. Two that fit are
        too many to choose from."""
        # Punctuation has to match there, so ask for the longest plain words.
        words = sorted( ( word for word in str( wanted[ "name" ] ).split() if word.isalnum() ) , key=len , reverse=True )[ :3 ]
        found = self.ask( "GET" , "/api/library/search?" + urlencode( { "text": " ".join( words ) or wanted[ "name" ] , "limit": 500 } ) )
        rows = [ row for row in found.get( "titles" ) or [] if isinstance( row , dict ) and row.get( "id" ) and ( row.get( "type" ) == "tv" ) == show ]
        ident = wanted.get( "imdb_id" )
        same = [ row for row in rows if ident and row.get( "imdb_id" ) == ident ]
        if not same:
            same = [
                row for row in rows if names.alike( row.get( "title" ) , wanted[ "name" ] ) == "same" and not ( ident and row.get( "imdb_id" ) )
                and ( show or ( wanted.get( "year" ) and str( row.get( "year" ) or "" ) == str( wanted[ "year" ] ) ) )
            ]
        return same[ 0 ] if len( same ) == 1 else None

    def set_state( self , title_id: str , state: dict[ str , Any ] ) -> dict[ str , Any ]:
        """What it was before."""
        answer = self.ask( "POST" , f"/api/state/{quote( title_id , safe='' )}" , { "set": state } )
        return dict( answer.get( "previous" ) or {} )

    def episode_watched( self , title_id: str , season: int , number: int ) -> bool:
        found = self.ask( "GET" , f"/api/state/{quote( title_id , safe='' )}/episodes" )
        return any( ( row.get( "season" ) , row.get( "episode" ) ) == ( season , number ) for row in found.get( "episodes" ) or [] if isinstance( row , dict ) and row.get( "watched" , True ) )

    def set_episode( self , title_id: str , season: int , number: int , watched: bool , watched_at: str | None ) -> dict[ str , Any ]:
        """How the episode was before."""
        answer = self.ask( "POST" , f"/api/state/{quote( title_id , safe='' )}/episodes" , { "season": season , "episode": number , "watched": watched , "watched_at": watched_at } )
        return dict( answer.get( "previous" ) or {} )


def tracker( store: Store , user_id: int , allow_private: bool = False ) -> Tracker | None:
    found = connection( store , user_id )
    return Tracker( found[ "url" ] , titles.unseal( store , found[ "key" ] ) , allow_private ) if found[ "url" ] and found[ "key" ] else None


# -- the outbox ---------------------------------------------------------------


def _key( user_id: int , video: str ) -> str:
    return f"{user_id}:{video}"


def finished( store: Store , user_id: int , videos: Iterable[ tuple[ str , str , int ] ] ) -> int:
    """(video, YouTube title, seconds) of what the person just finished. One
    video is noted once: playing it again changes nothing."""
    if not is_ready( connection( store , user_id ) ):
        return 0
    now , count = to_iso( utc_now() ) , 0
    with store.transaction() as tx:
        for video , title , seconds in videos:
            if seconds < SHORTEST_SECONDS or tx.get( BUCKET_MEDIA_OUTBOX , _key( user_id , video ) ) is not None:
                continue
            tx.put( BUCKET_MEDIA_OUTBOX , _key( user_id , video ) , {
                "user_id": user_id , "video": video , "youtube_title": title[ :300 ] , "state": WAITING , "finished_at": now , "next_at": now , "first_try": "" , "tries": 0 ,
                "why": "" , "title_id": "" , "previous": {} , "name": "" , "year": 0 , "season": 0 , "number": 0 , "episode_name": "" ,
            } )
            count += 1
    return count


def outbox( store: Store , user_id: int ) -> list[ Record ]:
    """Newest first."""
    return sorted( ( record for _ , record in store.all( BUCKET_MEDIA_OUTBOX ) if record[ "user_id" ] == user_id ) , key=lambda record: record[ "finished_at" ] , reverse=True )


def _put( store: Store , record: Record , **changes: Any ) -> None:
    store.put( BUCKET_MEDIA_OUTBOX , _key( record[ "user_id" ] , record[ "video" ] ) , { **record , **changes } )


def _send_one( store: Store , record: Record , real: Record | None , to: Tracker , now: datetime ) -> bool:
    """Whether something changed."""
    if real is None:
        if now - ( from_iso( record[ "finished_at" ] ) or now ) > WAIT_FOR_TITLE:
            store.delete( BUCKET_MEDIA_OUTBOX , _key( record[ "user_id" ] , record[ "video" ] ) )
            return True
        return False
    record = { **record , **{ name: real.get( name ) or record[ name ] for name in ( "name" , "year" , "season" , "number" , "episode_name" ) } }
    first = record[ "first_try" ] or to_iso( now )
    # A whole show, or an episode without its numbers, says nothing to mark.
    show = real.get( "kind" ) != "movie" or bool( record[ "number" ] )
    if show and not record[ "number" ]:
        _put( store , record , state=MISSING , why="" )
        return True
    try:
        if show and not to.knows_episodes():
            _put( store , record , state=HELD , why="" , next_at=to_iso( now + HOLD ) )
            _note( store , record[ "user_id" ] , "" )
            return record[ "state" ] != HELD
        title = to.title( { **record , "imdb_id": real.get( "imdb_id" ) or "" } , show )
        ident = "" if title is None else str( title[ "id" ] )
        if title is None:
            _put( store , record , state=MISSING , why="" )
        elif to.episode_watched( ident , record[ "season" ] , record[ "number" ] ) if show else ( title.get( "my_state" ) or {} ).get( "status" ) == "watched":
            _put( store , record , state=ALREADY , title_id=ident , why="" )
        else:
            if show:
                before = to.set_episode( ident , record[ "season" ] , record[ "number" ] , True , record[ "finished_at" ] )
            else:
                before = to.set_state( ident , { "status": "watched" , "watched_at": record[ "finished_at" ] } )
            _put( store , record , state=SENT , title_id=ident , previous=before , why="" )
        _note( store , record[ "user_id" ] , "" )
    except TrackerError as error:
        _note( store , record[ "user_id" ] , str( error ) )
        wait = BACKOFF[ min( record[ "tries" ] , len( BACKOFF ) - 1 ) ]
        over = now + wait - ( from_iso( first ) or now ) > GIVE_UP
        _put( store , record , state=WAITING if error.again and not over else FAILED , why=str( error ) , first_try=first , tries=record[ "tries" ] + 1 , next_at=to_iso( now + wait ) )
    return True


def send_due( store: Store , allow_private: bool = False , most: int = 30 ) -> int:
    """How many changed."""
    now , count = utc_now() , 0
    waiting = [ record for _ , record in store.all( BUCKET_MEDIA_OUTBOX ) if record[ "state" ] in ( WAITING , HELD ) and ( from_iso( record[ "next_at" ] ) or now ) <= now ]
    for user_id in sorted( { record[ "user_id" ] for record in waiting } ):
        to = tracker( store , user_id , allow_private ) if is_ready( connection( store , user_id ) ) else None
        if to is None:
            continue
        mine = [ record for record in waiting if record[ "user_id" ] == user_id ]
        real = titles.shown_for( store , user_id , [ record[ "video" ] for record in mine ] )
        for record in mine:
            if count >= most:
                return count
            count += _send_one( store , record , real.get( record[ "video" ] ) , to , now )
        old = [ record for record in outbox( store , user_id )[ KEEP: ] if record[ "state" ] not in ( WAITING , HELD ) ]
        for record in old:
            store.delete( BUCKET_MEDIA_OUTBOX , _key( user_id , record[ "video" ] ) )
    return count


def undo( store: Store , user_id: int , video: str , allow_private: bool = False ) -> Record | None:
    """Put a film or an episode back as it was. None when there is nothing to undo."""
    record = store.get( BUCKET_MEDIA_OUTBOX , _key( user_id , video ) )
    to = tracker( store , user_id , allow_private )
    if record is None or record[ "state" ] != SENT or to is None:
        return None
    before = record[ "previous" ]
    if "episode" in before:
        to.set_episode( record[ "title_id" ] , before.get( "season" ) or 0 , before.get( "episode" ) or 0 , bool( before.get( "watched" ) ) , before.get( "watched_at" ) )
    else:
        to.set_state( record[ "title_id" ] , { "status": before.get( "status" ) , "watched_at": before.get( "watched_at" ) } )
    _put( store , record , state=UNDONE )
    return { **record , "state": UNDONE }


def try_again( store: Store , user_id: int , video: str ) -> bool:
    record = store.get( BUCKET_MEDIA_OUTBOX , _key( user_id , video ) )
    if record is None or record[ "state" ] not in ( FAILED , MISSING , UNDONE ):
        return False
    _put( store , record , state=WAITING , why="" , tries=0 , first_try="" , next_at=to_iso( utc_now() ) )
    return True


def forget_tx( tx: Transaction , user_id: int ) -> None:
    tx.delete( BUCKET_MEDIA_TRACKERS , user_id )
    tx.delete_where( BUCKET_MEDIA_OUTBOX , lambda _ , record: record[ "user_id" ] == user_id )


def sweep( store: Store ) -> int:
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    gone = { record[ "user_id" ] for bucket in ( BUCKET_MEDIA_TRACKERS , BUCKET_MEDIA_OUTBOX ) for _ , record in store.all( bucket ) } - people
    for user_id in gone:
        with store.transaction() as tx:
            forget_tx( tx , user_id )
    return len( gone )

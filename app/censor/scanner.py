"""Has the worker listen to one video after the other, in every instance, and
keeps what it heard.

What somebody waits for comes first, and interrupts what nobody does. Nothing
is lost by that or by a restart: every piece is kept as soon as it is heard,
and a video goes on where it was left.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from app.censor import modal , store
from app.censor.link import Link , LinkError
from app.censor.matching import Word
from app.core import instances
from app.core.changes import Notifier
from app.core.db import Record , Store
from app.models import to_iso , utc_now

# How long the worker may keep a question open. Also how soon a jump or
# something more urgent is noticed.
FOLLOW_SECONDS = 2.0
IDLE_SECONDS = 20.0
# Open pages hear of each of the first pieces, since somebody may be waiting
# for them, and then only so often.
FIRST_PIECES = 6
TELL_SECONDS = 8.0
# What the worker says of a video that no other try will change.
FINAL = ( "age" , "private" , "gone" , "live" , "long" )
MOST_TRIES = 4
# After each try that failed.
WAITS = ( timedelta( minutes=2 ) , timedelta( minutes=20 ) , timedelta( hours=3 ) )


@dataclass( frozen=True )
class Task:
    scope: str
    video: str
    ahead: bool


class Scanner:
    """app.state.censor."""

    def __init__( self , manager: instances.Manager , link: Link , notifier: Notifier ) -> None:
        self.instances = manager
        self.link = link
        self.notifier = notifier
        self.now: Task | None = None
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # -- for everybody --------------------------------------------------------

    def ask( self , scope: str , db: Store , video: str , who: int , at: int = 0 , ahead: bool = False , again: bool = False ) -> Record:
        record = store.ask( db , video , who , at , ahead , again )
        self._wake.set()
        return record

    def start( self ) -> None:
        self._thread = threading.Thread( target=self._run , name="censor" , daemon=True )
        self._thread.start()

    def stop( self ) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join( 5 )

    # -- the work -------------------------------------------------------------

    def _run( self ) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                task = self.next() if self.link.is_up() else None
                if task is not None:
                    self.scan( task )
                    continue
            except Exception as error:  # noqa: BLE001 -- one video must never end it for the rest
                print( f"[censor] {error!r}" , flush=True )
            self._wake.wait( IDLE_SECONDS )

    def next( self ) -> Task | None:
        """The most urgent of every instance."""
        first: list[ tuple[ Record , str ] ] = []
        for instance in self.instances.active():
            with self.instances.borrow( instance.iid ) as db:
                first += [ ( record , instance.iid ) for record in store.waiting( db )[ :1 ] ]
        if not first:
            return None
        asked = [ each for each in first if not each[ 0 ][ "ahead" ] ]
        record , scope = max( asked , key=lambda each: each[ 0 ][ "asked" ] ) if asked else min( first , key=lambda each: each[ 0 ][ "asked" ] )
        return Task( scope , record[ "video" ] , record[ "ahead" ] )

    def scan( self , task: Task ) -> None:
        self.now = task
        self.tell( task.scope )
        try:
            with self.instances.borrow( task.scope ) as db:
                self._scan( db , task )
        finally:
            self.now = None
            self.tell( task.scope )

    def tell( self , scope: str ) -> None:
        self.notifier.tell( scope , store.TOPIC )

    def _scan( self , db: Store , task: Task ) -> None:
        record = store.scan_of( db , task.video )
        if record is None:
            return
        paid = modal.for_scan( self.instances.control , db , record )
        at = record[ "from" ]
        try:
            scan = self.link.start( task.video , at , [ start for start , _ in record[ "pieces" ] ] , paid.token if paid else None )
            self._follow( db , task , scan , record , paid )
        except LinkError as error:
            # Not the video's fault: it is next again when the worker is back.
            print( f"[censor] {task.video}: {error}" , flush=True )
            self._stop.wait( 3 )

    def _follow( self , db: Store , task: Task , scan: str , record: Record , paid: modal.Paid | None ) -> None:
        after , pieces , told , seconds , at = 0 , 0 , 0.0 , 0 , record[ "from" ]
        failed = ""
        while True:
            answer = self.link.follow( scan , after , FOLLOW_SECONDS )
            after = answer[ "next" ]
            if answer[ "seconds" ] and not seconds:
                seconds = answer[ "seconds" ]
                store.note( db , task.video , seconds=seconds )
            if answer[ "modal_failed" ] and answer[ "modal_failed" ] != failed and paid is not None:
                failed = answer[ "modal_failed" ]
                store.note_failure( paid.place , paid.who , failed )
            for news in answer[ "news" ]:
                if "captions" in news:
                    store.save_captions( db , task.video , _words( news[ "captions" ] ) )
                else:
                    store.save_piece( db , task.video , store.Piece( news[ "start" ] , news[ "end" ] , [ _words( words ) for words in news[ "heard" ] ] ) )
                    pieces += 1
                    if paid is not None and not failed:
                        paid.heard( news[ "end" ] - news[ "start" ] )
            if answer[ "news" ] and ( pieces <= FIRST_PIECES or time.monotonic() - told > TELL_SECONDS ):
                told = time.monotonic()
                self.tell( task.scope )
            if answer[ "state" ] in ( "done" , "failed" ):
                return self._over( db , task , answer , paid , failed )
            at = self._look_around( db , task , scan , record[ "round" ] , at )
            if at < 0:
                self.link.stop( scan )
                return None

    def _look_around( self , db: Store , task: Task , scan: str , begun: str , at: int ) -> int:
        """Whether the person jumped, or something more urgent came: then
        this one waits for its turn again."""
        if self._stop.is_set():
            return -1
        if not self._wake.is_set():
            return at
        self._wake.clear()
        record = store.scan_of( db , task.video )
        # Somebody asked for it all over again.
        if record is None or record[ "round" ] != begun:
            return -1
        first = self.next()
        if first is not None and ( first.scope , first.video ) != ( task.scope , task.video ):
            return -1
        if record[ "from" ] != at:
            self.link.jump( scan , record[ "from" ] )
        return int( record[ "from" ] )

    def _over( self , db: Store , task: Task , answer: dict[ str , Any ] , paid: modal.Paid | None , failed: str ) -> None:
        if answer[ "state" ] == "done":
            store.finish( db , task.video , store.DONE )
            store.note( db , task.video , by=answer[ "by" ] )
            if paid is not None and not failed:
                store.note_failure( paid.place , paid.who , "" )
            return
        why = answer[ "why" ]
        if why == "stopped":
            return
        print( f"[censor] {task.video}: {why} {answer[ 'said' ]}" , flush=True )
        tries = ( store.scan_of( db , task.video ) or { "tries": 0 } )[ "tries" ]
        if why in FINAL or tries + 1 >= MOST_TRIES:
            store.finish( db , task.video , store.FAILED , why )
        else:
            store.note( db , task.video , why=why , tries=tries + 1 , after=to_iso( utc_now() + WAITS[ min( tries , len( WAITS ) - 1 ) ] ) )


def _words( found: list[ list[ Any ] ] ) -> list[ Word ]:
    return [ Word( int( start ) , int( end ) , str( text )[ :80 ] ) for start , end , text in found ]

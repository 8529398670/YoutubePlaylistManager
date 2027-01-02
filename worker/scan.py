"""One video being listened to. Nothing here outlives the worker: the app keeps
what was heard, and asks again for the rest after a restart."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from worker import listen , sound

# A download that takes longer than this has got stuck.
FETCH_SECONDS = 1200
THREADS = 4


class Scan:
    def __init__( self , ident: str , video: str , at: int , done: list[ int ] , token: tuple[ str , str ] | None , folder: Path ) -> None:
        self.id , self.video , self.at , self.done , self.token = ident , video , at , set( done ) , token
        self.folder = folder / ident
        self.state , self.why , self.said = "fetching" , "" , ""
        self.seconds = 0
        # Where it runs: here or modal. modal_failed says why it is not Modal.
        self.by , self.modal_failed = "modal" if token else "here" , ""
        self.news: list[ dict[ str , Any ] ] = []
        # What worker.fetch said: what the video is, and how it ended.
        self.about: dict[ str , Any ] | None = None
        self.fetched: dict[ str , Any ] | None = None
        self.changed = threading.Condition()
        self.stopped = threading.Event()
        self._process: subprocess.Popen[ str ] | None = None

    # -- what the app sees ----------------------------------------------------

    def tell( self , **news: Any ) -> None:
        with self.changed:
            self.news.append( news )
            self.changed.notify_all()

    def _is( self , state: str , why: str = "" , said: str = "" ) -> None:
        with self.changed:
            self.state , self.why , self.said = state , why , said
            self.changed.notify_all()

    def since( self , after: int , wait: float ) -> dict[ str , Any ]:
        """What is new after that many, as soon as there is any."""
        with self.changed:
            self.changed.wait_for( lambda: len( self.news ) > after or self.state in ( "done" , "failed" ) , wait )
            news = self.news[ after : after + 20 ]
            return {
                "state": self.state if after + len( news ) == len( self.news ) else "listening" , "why": self.why , "said": self.said , "seconds": self.seconds , "by": self.by ,
                "modal_failed": self.modal_failed , "news": news , "next": after + len( news ) ,
            }

    def stop( self ) -> None:
        self.stopped.set()
        process = self._process
        if process is not None and process.poll() is None:
            process.terminate()

    # -- the work -------------------------------------------------------------

    def run( self ) -> None:
        try:
            self.folder.mkdir( parents=True )
            self._run()
        except Exception as error:  # noqa: BLE001 -- the app is told, whatever it was
            self._is( "failed" , "stopped" if self.stopped.is_set() else "error" , repr( error )[ :300 ] )
        finally:
            shutil.rmtree( self.folder , ignore_errors=True )

    def _child( self , *arguments: str , extra: dict[ str , str ] | None = None ) -> subprocess.Popen[ str ]:
        self._process = subprocess.Popen( [ sys.executable , "-m" , *arguments ] , stdout=subprocess.PIPE , text=True , env={ **os.environ , **( extra or {} ) } )
        if self.stopped.is_set():
            self._process.terminate()
        return self._process

    def _run( self ) -> None:
        child = self._child( "worker.fetch" , self.video , str( self.folder ) )
        reading = threading.Thread( target=self._read , args=( child , ) , daemon=True )
        reading.start()
        # Meanwhile, so the first words do not wait for it.
        if not self.token:
            for name in listen.HERE:
                listen.load( name , threads=THREADS )
        with self.changed:
            self.changed.wait_for( lambda: self.about is not None or self.fetched is not None )
        if self.about is not None:
            self.seconds = self.about[ "seconds" ]
            self._is( "listening" )
            written = sound.captions( self.folder / "captions.json3" )
            if written:
                self.tell( captions=written )
        english = self.about is None or not self.about[ "language" ] or self.about[ "language" ].startswith( "en" )
        if self.token:
            reading.join()
            if self._complete():
                try:
                    self._abroad( sound.cut( sound.read( self.folder / "sound.pcm" ) ) , english )
                except ModalError as error:
                    self.modal_failed = str( error )[ :300 ]
                    self.by = "here"
        for samples , start , end in self._left():
            names = listen.HERE if english else listen.ABROAD
            heard = [ listen.hear( listen.load( name , threads=THREADS ) , samples[ start:end ] , sound.milliseconds( start ) , "en" if english else None ) for name in names ]
            self._heard( start , end , heard )
        if self.stopped.is_set():
            return self._is( "failed" , "stopped" )
        assert self.fetched is not None
        if self.fetched[ "why" ]:
            return self._is( "failed" , self.fetched[ "why" ] , self.fetched.get( "said" , "" ) )
        self._is( "done" )

    def _read( self , child: subprocess.Popen[ str ] ) -> None:
        """What worker.fetch says, until it is over."""
        late = threading.Timer( FETCH_SECONDS , child.kill )
        late.start()
        told: dict[ str , Any ] = {}
        assert child.stdout is not None
        for line in child.stdout:
            told = json.loads( line )
            if "why" not in told:
                with self.changed:
                    self.about = told
                    self.changed.notify_all()
        child.wait()
        late.cancel()
        with self.changed:
            self.fetched = told if "why" in told else { "why": "download" , "said": "it broke off, or took too long" }
            self.changed.notify_all()

    def _complete( self ) -> bool:
        return self.fetched is not None and not self.fetched[ "why" ]

    def _heard( self , start: int , end: int , heard: list[ Any ] ) -> None:
        self.done.add( sound.milliseconds( start ) )
        self.tell( start=sound.milliseconds( start ) , end=sound.milliseconds( end ) , heard=heard )

    def _left( self ) -> Iterator[ tuple[ Any , int , int ] ]:
        """What is next, looked at again each time: the person may have jumped
        to another place, and more of the sound may be there."""
        while not self.stopped.is_set():
            over = self.fetched
            if over is not None and over[ "why" ]:
                return
            samples = sound.read( self.folder / "sound.pcm" )
            pieces = sound.cut( samples )
            # Where the last one ends is not known while there is more to come.
            left = sound.order( pieces if over is not None else pieces[ :-1 ] , self.at , self.done )
            if left and ( over is not None or sound.milliseconds( left[ 0 ][ 1 ] ) > self.at ):
                yield samples , *left[ 0 ]
            elif over is not None:
                return
            else:
                self.stopped.wait( 0.3 )

    def _abroad( self , pieces: list[ tuple[ int , int ] ] , english: bool ) -> None:
        """On Modal. The token is only in the environment of the process that
        uses it, so those of two people never meet."""
        left = sound.order( pieces , self.at , self.done )
        if not left:
            return
        ( self.folder / "pieces.json" ).write_text( json.dumps( { "pieces": left , "language": "en" if english else None } ) )
        assert self.token is not None
        child = self._child( "worker.modal_run" , str( self.folder ) , extra={ "MODAL_TOKEN_ID": self.token[ 0 ] , "MODAL_TOKEN_SECRET": self.token[ 1 ] , "HOME": str( self.folder ) } )
        assert child.stdout is not None
        failed = ""
        for line in child.stdout:
            try:
                told = json.loads( line )
            except ValueError:
                continue
            if "failed" in told:
                failed = str( told[ "failed" ] )
            elif "heard" in told:
                self._heard( told[ "start" ] , told[ "end" ] , told[ "heard" ] )
        child.wait()
        if not self.stopped.is_set() and ( failed or child.returncode ):
            raise ModalError( failed or "it stopped without an answer" )


class ModalError( Exception ):
    pass


class Scans:
    """One at a time: the models take all the processor the worker has."""

    def __init__( self , folder: Path ) -> None:
        self.folder = folder
        shutil.rmtree( folder , ignore_errors=True )
        self.now: Scan | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def start( self , video: str , at: int , done: list[ int ] , token: tuple[ str , str ] | None ) -> Scan:
        with self._lock:
            if self.now is not None:
                self.now.stop()
            if self._thread is not None:
                self._thread.join()
            self.now = Scan( f"{time.time_ns():x}" , video , at , done , token , self.folder )
            self._thread = threading.Thread( target=self.now.run , daemon=True )
            self._thread.start()
            return self.now

    def get( self , ident: str ) -> Scan | None:
        return self.now if self.now is not None and self.now.id == ident else None

"""The app's side of the worker (worker/server.py), a container of its own on
a private network. Its address and the token are in config/worker.key, which
docker/run.sh writes. Without that file nothing can be scanned, and all else
goes on as usual."""
from __future__ import annotations

import http.client
import json
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

FILE_NAME = "worker.key"
TIMEOUT_SECONDS = 40.0
LARGEST_REPLY = 40_000_000
# How long an answer about the worker's health is good for.
FRESH_SECONDS = 20.0


class LinkError( Exception ):
    """The worker gave no usable answer. status is 0 when there was none."""

    def __init__( self , message: str , status: int = 0 ) -> None:
        super().__init__( message )
        self.status = status


class Link:
    def __init__( self , path: Path ) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._checked = ( -FRESH_SECONDS , False )

    def call( self , method: str , path: str , body: dict[ str , Any ] | None = None , timeout: float = TIMEOUT_SECONDS ) -> bytes:
        try:
            address , token = self.path.read_text( "utf-8" ).split()
        except ( OSError , ValueError ):
            raise LinkError( "there is no worker" ) from None
        parts = urlsplit( address )
        connection = http.client.HTTPConnection( parts.hostname or "" , parts.port , timeout=timeout )
        try:
            connection.request( method , path , json.dumps( body ) if body is not None else None , { "Authorization": f"Bearer {token}" , "Content-Type": "application/json" } )
            reply = connection.getresponse()
            raw = reply.read( LARGEST_REPLY )
        except ( OSError , http.client.HTTPException ) as error:
            raise LinkError( f"the worker does not answer: {error}" ) from None
        finally:
            connection.close()
        if reply.status != 200:
            raise LinkError( f"the worker answered {reply.status}: {raw[ :200 ].decode( 'utf-8' , 'replace' )}" , reply.status )
        return raw

    def ask( self , method: str , path: str , body: dict[ str , Any ] | None = None ) -> dict[ str , Any ]:
        try:
            found = json.loads( self.call( method , path , body ) )
        except ValueError:
            raise LinkError( "the worker's answer makes no sense" ) from None
        if not isinstance( found , dict ):
            raise LinkError( "the worker's answer makes no sense" )
        return found

    def is_up( self ) -> bool:
        with self._lock:
            at , up = self._checked
            if time.monotonic() - at < FRESH_SECONDS:
                return up
            try:
                self.call( "GET" , "/health" , timeout=3.0 )
                up = True
            except LinkError:
                up = False
            self._checked = ( time.monotonic() , up )
            return up

    # -- what it does ---------------------------------------------------------

    def start( self , video: str , at: int , done: list[ int ] , token: tuple[ str , str ] | None ) -> str:
        return str( self.ask( "POST" , "/scans" , { "video": video , "at": at , "done": done , "token": token } )[ "id" ] )

    def follow( self , scan: str , after: int , wait: float ) -> dict[ str , Any ]:
        return self.ask( "GET" , f"/scans/{scan}?after={after}&wait={wait}" )

    def jump( self , scan: str , at: int ) -> None:
        self.ask( "POST" , f"/scans/{scan}" , { "at": at } )

    def stop( self , scan: str ) -> None:
        self.ask( "DELETE" , f"/scans/{scan}" )

    def say( self , text: str , voice: str ) -> bytes:
        return self.call( "POST" , "/say" , { "text": text , "voice": voice } )

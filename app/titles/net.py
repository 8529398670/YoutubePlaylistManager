"""Calls to the film databases and other outside services, politely.

Each host has its own pace, and one that keeps failing is left alone for a
while. The dialler is the webhooks one: it refuses private addresses, looking
at the address that is really dialled. Redirects are not followed.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import socket
import ssl
import threading
import time
from typing import Any
from urllib.parse import parse_qsl , urlsplit

from app.core import webhooks

USER_AGENT = "title-lookup/1.0"
TIMEOUT_SECONDS = 12.0
LARGEST_REPLY = 4_000_000
LONGEST_WAIT = 60.0


# How much of an error is kept. YouTube gives its reason after 2000 bytes.
MOST_ERROR_BYTES = 16_000


class NetError( Exception ):
    """A call that gave no usable answer. status is 0 when there was no reply."""

    def __init__( self , message: str , status: int = 0 , body: bytes = b"" ) -> None:
        super().__init__( message )
        self.status = status
        self.body = body


class Pace:
    """A smallest gap between calls to one host, longer after a refusal."""

    GAPS = {
        "wikipedia.org": 1.1 ,
        "wikidata.org": 1.1 ,
        "api.tvmaze.com": 0.6 ,
        "www.omdbapi.com": 0.4 ,
        "api.themoviedb.org": 0.06 ,
        "media-imdb.com": 0.1 ,
    }
    OTHERS = 0.3

    def __init__( self ) -> None:
        self.next_at: dict[ str , float ] = {}
        self.extra: dict[ str , float ] = {}
        self.lock = threading.Lock()

    def gap( self , host: str ) -> float:
        for name , seconds in self.GAPS.items():
            if host == name or host.endswith( "." + name ):
                return seconds
        return self.OTHERS

    def wait( self , host: str ) -> None:
        with self.lock:
            due = max( self.next_at.get( host , 0.0 ) , time.monotonic() )
            self.next_at[ host ] = due + self.gap( host ) + self.extra.get( host , 0.0 )
        delay = due - time.monotonic()
        if delay > 0:
            time.sleep( min( delay , LONGEST_WAIT ) )

    def refused( self , host: str , retry_after: float ) -> None:
        with self.lock:
            self.extra[ host ] = min( max( self.extra.get( host , 0.0 ) * 2 , 1.0 , retry_after ) , 30.0 )
            self.next_at[ host ] = time.monotonic() + self.extra[ host ]

    def went_well( self , host: str ) -> None:
        with self.lock:
            left = self.extra.get( host , 0.0 ) / 2
            if left < 0.2:
                self.extra.pop( host , None )
            else:
                self.extra[ host ] = left


class Breaker:
    """Leaves a host alone for a while after it fails a few times in a row."""

    def __init__( self , after: int = 3 , rest: float = 600.0 ) -> None:
        self.after = after
        self.rest = rest
        self.failures: dict[ str , tuple[ int , float ] ] = {}
        self.lock = threading.Lock()

    def is_open( self , host: str ) -> bool:
        with self.lock:
            count , until = self.failures.get( host , ( 0 , 0.0 ) )
            return count >= self.after and time.monotonic() < until

    def record( self , host: str , ok: bool ) -> None:
        with self.lock:
            if ok:
                self.failures.pop( host , None )
                return
            count = self.failures.get( host , ( 0 , 0.0 ) )[ 0 ] + 1
            self.failures[ host ] = ( count , time.monotonic() + self.rest )


class Addresses:
    """DNS, with its answers remembered for a few minutes: one video can take
    ten requests to the same few hosts, and a lookup can take seconds."""

    KEPT = 300.0
    MOST = 100

    def __init__( self ) -> None:
        self.known: dict[ tuple[ str , int ] , tuple[ float , Any ] ] = {}
        self.lock = threading.Lock()

    def __call__( self , host: str , port: int ) -> Any:
        with self.lock:
            until , found = self.known.get( ( host , port ) , ( 0.0 , None ) )
        if time.monotonic() < until:
            return found
        found = socket.getaddrinfo( host , port , type=socket.SOCK_STREAM )
        with self.lock:
            if len( self.known ) >= self.MOST:
                self.known.clear()
            self.known[ ( host , port ) ] = ( time.monotonic() + self.KEPT , found )
        return found


def whose( url: str , headers: dict[ str , str ] | None ) -> str:
    """A host and the key a request has, so that one person's refused key does
    not rest the host for everybody."""
    asked , sent = dict( parse_qsl( urlsplit( url ).query ) ) , headers or {}
    key = asked.get( "api_key" ) or asked.get( "apikey" ) or sent.get( "Authorization" ) or sent.get( "X-Goog-Api-Key" ) or ""
    return ( urlsplit( url ).hostname or "" ) + ( " " + hashlib.blake2b( key.encode() , digest_size=8 ).hexdigest() if key else "" )


PACE = Pace()
ADDRESSES = Addresses()
BREAKER = Breaker()


def request( method: str , url: str , headers: dict[ str , str ] | None = None , body: bytes | None = None , timeout: float = TIMEOUT_SECONDS , allow_private: bool = False ) -> tuple[ int , Any , bytes ]:
    """One request: (status, reply headers, body). Raises NetError when there
    is no reply. The timeout covers the whole call."""
    refused = webhooks.check_url( url , allow_private )
    if refused:
        raise NetError( refused )
    parts = urlsplit( url )
    target = ( parts.path or "/" ) + ( f"?{parts.query}" if parts.query else "" )
    connection: http.client.HTTPConnection
    if parts.scheme == "https":
        connection = http.client.HTTPSConnection( parts.hostname or "" , parts.port , timeout=timeout , context=ssl.create_default_context() )
    else:
        connection = http.client.HTTPConnection( parts.hostname or "" , parts.port , timeout=timeout )
    connection._create_connection = webhooks._guarded_dialler( allow_private , ADDRESSES )  # type: ignore[attr-defined]

    def hang_up() -> None:
        if connection.sock is not None:
            try:
                connection.sock.shutdown( socket.SHUT_RDWR )
            except OSError:
                pass

    deadline = threading.Timer( timeout , hang_up )
    deadline.daemon = True
    deadline.start()
    try:
        connection.request( method , target , body=body , headers={ "User-Agent": USER_AGENT , **( headers or {} ) } )
        reply = connection.getresponse()
        data = reply.read( LARGEST_REPLY + 1 )
        if len( data ) > LARGEST_REPLY:
            raise NetError( "the reply is too large" , reply.status )
        return reply.status , reply.headers , data
    except ( OSError , http.client.HTTPException ) as error:
        raise NetError( str( error ) or type( error ).__name__ ) from None
    finally:
        deadline.cancel()
        connection.close()


def get_json( url: str , headers: dict[ str , str ] | None = None , timeout: float = TIMEOUT_SECONDS , tries: int = 2 , refusal: bytes = b"" ) -> Any:
    """The JSON at an address, or NetError. Never names the address in the
    error, since a database's key can be part of it. refusal is in an error
    that is an answer, and no sign that the host is in trouble."""
    host , rests = urlsplit( url ).hostname or "" , whose( url , headers )
    if BREAKER.is_open( rests ):
        raise NetError( f"{host} is resting after failures" )
    for left in range( tries - 1 , -1 , -1 ):
        PACE.wait( host )
        try:
            status , found , data = request( "GET" , url , { "Accept": "application/json" , **( headers or {} ) } , timeout=timeout )
        except NetError:
            if left:
                continue
            BREAKER.record( rests , False )
            raise
        if status in ( 429 , 502 , 503 ) and left:
            try:
                after = float( found.get( "Retry-After" ) or 0 )
            except ValueError:
                after = 0.0
            PACE.refused( host , after )
            continue
        if status == 404:
            BREAKER.record( rests , True )
            raise NetError( f"{host} has no such page" , 404 , data[ :MOST_ERROR_BYTES ] )
        if not 200 <= status <= 299:
            BREAKER.record( rests , bool( refusal ) and refusal in data )
            raise NetError( f"{host} answered {status}" , status , data[ :MOST_ERROR_BYTES ] )
        try:
            answer = json.loads( data )
        except ValueError:
            BREAKER.record( rests , False )
            raise NetError( f"{host} answered with something that is not JSON" , status ) from None
        PACE.went_well( host )
        BREAKER.record( rests , True )
        return answer
    raise NetError( f"{host} gave no answer" )

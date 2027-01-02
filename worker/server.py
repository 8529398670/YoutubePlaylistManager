"""The worker's door: a few JSON calls, for the app alone.

    GET    /health
    POST   /scans            { video, at, done, token }   -> { id }
    GET    /scans/<id>       ?after=&wait=                -> Scan.since
    POST   /scans/<id>       { at }                       the person jumped
    DELETE /scans/<id>
    POST   /say              { text, voice }              -> an MP3
"""
from __future__ import annotations

import argparse
import hmac
import json
import re
from http.server import BaseHTTPRequestHandler , ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs , urlsplit

from worker import voice
from worker.scan import Scans

VIDEO = re.compile( r"^[A-Za-z0-9_-]{11}$" )
MOST_BYTES = 1_000_000
MOST_WAIT = 20.0


class Refused( Exception ):
    def __init__( self , status: int , why: str ) -> None:
        super().__init__( why )
        self.status = status


class Handler( BaseHTTPRequestHandler ):
    protocol_version = "HTTP/1.1"
    timeout = 60
    token: str
    scans: Scans
    home: Path

    def log_message( self , *_: Any ) -> None:
        pass

    def _answer( self , status: int , body: bytes , kind: str = "application/json" ) -> None:
        self.send_response( status )
        self.send_header( "Content-Type" , kind )
        self.send_header( "Content-Length" , str( len( body ) ) )
        self.end_headers()
        self.wfile.write( body )

    def _body( self ) -> dict[ str , Any ]:
        length = int( self.headers.get( "Content-Length" ) or 0 )
        if length > MOST_BYTES:
            raise Refused( 413 , "too much" )
        found = json.loads( self.rfile.read( length ) or b"{}" )
        if not isinstance( found , dict ):
            raise Refused( 400 , "not an object" )
        return found

    def _handle( self ) -> None:
        try:
            given = self.headers.get( "Authorization" , "" ).removeprefix( "Bearer " )
            parts = urlsplit( self.path )
            if parts.path == "/health":
                return self._answer( 200 , b'{"ok": true}' )
            if not hmac.compare_digest( given.encode() , self.token.encode() ):
                raise Refused( 401 , "no" )
            answer = self._route( parts.path.strip( "/" ).split( "/" ) , { name: values[ 0 ] for name , values in parse_qs( parts.query ).items() } )
            if isinstance( answer , bytes ):
                return self._answer( 200 , answer , "audio/mpeg" )
            self._answer( 200 , json.dumps( answer ).encode() )
        except Refused as error:
            self._answer( error.status , json.dumps( { "error": str( error ) } ).encode() )
        except ( KeyError , TypeError , ValueError ) as error:
            self._answer( 400 , json.dumps( { "error": repr( error ) } ).encode() )
        except Exception as error:  # noqa: BLE001 -- one call failing must not end the worker
            print( f"[worker] {self.command} {self.path}: {error!r}" , flush=True )
            self._answer( 500 , json.dumps( { "error": repr( error )[ :300 ] } ).encode() )

    do_GET = do_POST = do_DELETE = _handle

    def _route( self , path: list[ str ] , query: dict[ str , str ] ) -> Any:
        if path == [ "say" ] and self.command == "POST":
            said = self._body()
            if said[ "voice" ] not in voice.VOICES or not 0 < len( said[ "text" ] ) <= 100:
                raise Refused( 400 , "no such voice, or too long" )
            return voice.say( said[ "text" ] , said[ "voice" ] , self.home / "voices" )
        if path == [ "scans" ] and self.command == "POST":
            asked = self._body()
            if not VIDEO.match( asked[ "video" ] ):
                raise Refused( 400 , "not a video" )
            token = asked.get( "token" )
            return { "id": self.scans.start( asked[ "video" ] , int( asked.get( "at" ) or 0 ) , [ int( each ) for each in asked.get( "done" ) or () ] , ( str( token[ 0 ] ) , str( token[ 1 ] ) ) if token else None ).id }
        if len( path ) == 2 and path[ 0 ] == "scans":
            scan = self.scans.get( path[ 1 ] )
            if scan is None:
                raise Refused( 404 , "no such scan" )
            if self.command == "GET":
                return scan.since( int( query.get( "after" , 0 ) ) , min( float( query.get( "wait" , 0 ) ) , MOST_WAIT ) )
            if self.command == "POST":
                scan.at = int( self._body()[ "at" ] )
            else:
                scan.stop()
            return { "ok": True }
        raise Refused( 404 , "no such thing" )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument( "--key-file" , required=True , help="the app's worker.key: an address and the token" )
    parser.add_argument( "--home" , default="/models" , help="where models and unfinished work are kept" )
    parser.add_argument( "--host" , default="0.0.0.0" )
    parser.add_argument( "--port" , type=int , default=8200 )
    given = parser.parse_args()
    Handler.token = Path( given.key_file ).read_text().split()[ 1 ]
    Handler.home = Path( given.home )
    Handler.scans = Scans( Handler.home / "work" )
    print( f"[worker] listening on {given.host}:{given.port}" , flush=True )
    ThreadingHTTPServer( ( given.host , given.port ) , Handler ).serve_forever()


if __name__ == "__main__":
    main()

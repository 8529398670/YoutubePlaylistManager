"""The worker's own tests. They need its libraries, so they run in its image:

    docker run --rm --entrypoint python <image> -m unittest worker.tests.test_worker
"""
from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any
from unittest import mock

import numpy as np

from worker import fetch , listen , scan , sound
from worker.scan import ModalError , Scan , Scans
from worker.server import Handler

RATE = fetch.RATE
VIDEO = "dQw4w9WgXcQ"


def noise( seconds: float , quiet: tuple[ float , ... ] = () ) -> Any:
    made = np.random.default_rng( 1 ).integers( -9000 , 9000 , int( seconds * RATE ) ).astype( np.int16 )
    for at in quiet:
        made[ int( at * RATE ) : int( ( at + 0.4 ) * RATE ) ] = 0
    return made


class SoundTests( unittest.TestCase ):
    def test_cut_where_it_is_quiet( self ) -> None:
        made = noise( 70 , ( 25.0 , 48.0 ) )
        pieces = sound.cut( made )
        self.assertEqual( ( pieces[ 0 ][ 0 ] , pieces[ -1 ][ 1 ] ) , ( 0 , len( made ) ) )
        self.assertEqual( [ end for _ , end in pieces[ :-1 ] ] , [ start for start , _ in pieces[ 1: ] ] )
        for ( _ , end ) , quiet in zip( pieces , ( 25.0 , 48.0 ) , strict=False ):
            self.assertTrue( quiet <= end / RATE <= quiet + 0.4 , end / RATE )
        self.assertTrue( all( end - start <= 30 * RATE for start , end in pieces ) )

    def test_short_and_empty( self ) -> None:
        self.assertEqual( sound.cut( noise( 0 ) ) , [] )
        self.assertEqual( sound.cut( noise( 3 ) ) , [ ( 0 , 3 * RATE ) ] )

    def test_from_where_they_are( self ) -> None:
        pieces = [ ( at * RATE , ( at + 10 ) * RATE ) for at in ( 0 , 10 , 20 , 30 ) ]
        self.assertEqual( [ start // RATE for start , _ in sound.order( pieces , 25_000 , [ 30_000 ] ) ] , [ 20 , 0 , 10 ] )

    def test_captions( self ) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path( folder ) / "captions.json3"
            self.assertEqual( sound.captions( path ) , [] )
            path.write_text( json.dumps( { "events": [
                { "tStartMs": 1000 , "segs": [ { "utf8": "well" } , { "utf8": " [\u00a0__\u00a0]" , "tOffsetMs": 300 } , { "utf8": "\n" } ] } ,
                { "tStartMs": 9000 } ,
            ] } ) )
            self.assertEqual( sound.captions( path ) , [ [ 1000 , 1300 , "well" ] , [ 1300 , 1750 , "[\u00a0__\u00a0]" ] ] )


class FetchTests( unittest.TestCase ):
    def test_reasons( self ) -> None:
        for said , why in (
            ( "Sign in to confirm your age. This video may be inappropriate for some users." , "age" ) ,
            ( "Private video. Sign in if you've been granted access" , "private" ) ,
            ( "Sign in to confirm you're not a bot" , "blocked" ) ,
            ( "Video unavailable. This video has been removed by the uploader" , "gone" ) ,
            ( "The read operation timed out" , "download" ) ,
        ):
            self.assertEqual( fetch.reason_of( said ) , why , said )

    def test_only_captions_of_what_is_said( self ) -> None:
        track = { "en": [ { "ext": "json3" , "url": "https://example.test/en" } ] }
        self.assertEqual( fetch.caption_url( { "language": "en-US" , "automatic_captions": track } ) , "https://example.test/en" )
        self.assertEqual( fetch.caption_url( { "language": "es" , "automatic_captions": track } ) , "" )


class ScanTests( unittest.TestCase ):
    def setUp( self ) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup( folder.cleanup )
        self.folder = Path( folder.name )
        self.said: dict[ str , Any ] = { "why": "" , "seconds": 70 , "language": "en" }
        self.slow = 0.0
        self.hold = threading.Event()
        self.hold.set()
        for patch in ( mock.patch.object( Scan , "_child" , self.child ) , mock.patch.object( listen , "load" , lambda name , **_: name ) , mock.patch.object( listen , "hear" , self.hear ) ):
            patch.start()
            self.addCleanup( patch.stop )
        self.heard: list[ tuple[ str , int ] ] = []

    def child( self , *arguments: str , **_: Any ) -> Any:
        """Half of the sound first, as from a slow download."""
        path , made , said = Path( arguments[ 2 ] ) / "sound.pcm" , noise( 70 , ( 25.0 , 48.0 ) ) , self.said

        def lines() -> Any:
            if said[ "why" ]:
                yield json.dumps( said )
                return
            yield json.dumps( { "seconds": said[ "seconds" ] , "language": said[ "language" ] } )
            made[ : 35 * RATE ].tofile( path )
            time.sleep( self.slow )
            made.tofile( path )
            yield json.dumps( { "why": "" } )

        return mock.Mock( stdout=lines() , poll=lambda: 0 )

    def hear( self , model: str , _sound: Any , offset: int , _language: Any ) -> list[ Any ]:
        self.hold.wait( 10 )
        self.heard.append( ( model , offset // 1000 ) )
        return [ [ offset , offset + 100 , model ] ]

    def finished( self , made: Scan ) -> dict[ str , Any ]:
        until = time.monotonic() + 10
        while made.state not in ( "done" , "failed" ) and time.monotonic() < until:
            time.sleep( 0.01 )
        return made.since( 0 , 1 )

    def test_all_of_it( self ) -> None:
        scans = Scans( self.folder / "work" )
        told = self.finished( scans.start( VIDEO , 30_000 , [] , None ) )
        self.assertEqual( ( told[ "state" ] , told[ "by" ] , len( told[ "news" ] ) , told[ "next" ] ) , ( "done" , "here" , 3 , 3 ) )
        self.assertEqual( [ at for model , at in self.heard if model == listen.HERE[ 0 ] ] , [ 25 , 48 , 0 ] )
        self.assertEqual( list( ( self.folder / "work" ).iterdir() ) , [] )

    def test_only_what_is_left_and_another_language( self ) -> None:
        self.said[ "language" ] = "es"
        first = self.finished( Scans( self.folder / "work" ).start( VIDEO , 0 , [] , None ) )[ "news" ]
        self.assertEqual( { model for model , _ in self.heard } , set( listen.ABROAD ) )
        self.heard.clear()
        told = self.finished( Scans( self.folder / "work" ).start( VIDEO , 0 , [ each[ "start" ] for each in first[ :2 ] ] , None ) )
        self.assertEqual( [ each[ "start" ] for each in told[ "news" ] ] , [ first[ 2 ][ "start" ] ] )

    def test_it_listens_while_it_downloads( self ) -> None:
        self.slow = 1.0
        made = Scans( self.folder / "work" ).start( VIDEO , 0 , [] , None )
        first = made.since( 0 , 0.8 )
        self.assertEqual( ( first[ "state" ] , [ each[ "start" ] for each in first[ "news" ] ] ) , ( "listening" , [ 0 ] ) )
        told = self.finished( made )
        self.assertEqual( [ at for model , at in self.heard if model == listen.HERE[ 0 ] ] , [ 0 , 25 , 48 ] )
        # As cut as if all of it had been there.
        self.assertEqual( [ each[ "start" ] for each in told[ "news" ] ] , [ sound.milliseconds( start ) for start , _ in sound.cut( noise( 70 , ( 25.0 , 48.0 ) ) ) ] )

    def test_why_not( self ) -> None:
        self.said = { "why": "age" , "said": "Sign in" }
        told = self.finished( Scans( self.folder / "work" ).start( VIDEO , 0 , [] , None ) )
        self.assertEqual( ( told[ "state" ] , told[ "why" ] ) , ( "failed" , "age" ) )

    def test_another_one_stops_it( self ) -> None:
        self.hold.clear()
        scans = Scans( self.folder / "work" )
        first = scans.start( VIDEO , 0 , [] , None )
        threading.Timer( 0.2 , self.hold.set ).start()
        second = scans.start( "aaaaaaaaaaa" , 0 , [] , None )
        self.assertEqual( ( first.state , first.why ) , ( "failed" , "stopped" ) )
        self.assertIsNone( scans.get( first.id ) )
        self.assertEqual( self.finished( second )[ "state" ] , "done" )

    def test_modal_failing_goes_on_here( self ) -> None:
        with mock.patch.object( Scan , "_abroad" , side_effect=ModalError( "AuthError: no" ) ):
            told = self.finished( Scans( self.folder / "work" ).start( VIDEO , 0 , [] , ( "ak" , "as" ) ) )
        self.assertEqual( ( told[ "state" ] , told[ "by" ] , told[ "modal_failed" ] , len( told[ "news" ] ) ) , ( "done" , "here" , "AuthError: no" , 3 ) )


class ServerTests( unittest.TestCase ):
    def setUp( self ) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup( folder.cleanup )
        kind = type( "Test" , ( Handler , ) , { "token": "right" , "home": Path( folder.name ) , "scans": mock.Mock( spec=scan.Scans ) } )
        self.scans = kind.scans
        server = ThreadingHTTPServer( ( "127.0.0.1" , 0 ) , kind )
        threading.Thread( target=server.serve_forever , daemon=True ).start()
        self.addCleanup( server.server_close )
        self.addCleanup( server.shutdown )
        self.address = f"http://127.0.0.1:{server.server_port}"

    def call( self , method: str , path: str , body: Any = None , token: str = "right" ) -> int:
        asked = urllib.request.Request( self.address + path , method=method , data=json.dumps( body ).encode() if body is not None else None , headers={ "Authorization": f"Bearer {token}" } )
        try:
            with urllib.request.urlopen( asked , timeout=5 ) as reply:
                return int( reply.status )
        except urllib.error.HTTPError as error:
            with error:
                return error.code

    def test_who_may( self ) -> None:
        self.assertEqual( self.call( "GET" , "/health" , token="" ) , 200 )
        self.assertEqual( self.call( "POST" , "/scans" , { "video": VIDEO } , token="wrong" ) , 401 )
        self.scans.start.assert_not_called()

    def test_what_is_refused( self ) -> None:
        for body in ( { "video": "--exec=id" } , { "video": "https://x" } , {} , [] ):
            self.assertEqual( self.call( "POST" , "/scans" , body ) , 400 , body )
        self.assertEqual( self.call( "POST" , "/say" , { "text": "x" , "voice": "../other" } ) , 400 )
        self.scans.get.return_value = None
        self.assertEqual( self.call( "GET" , "/scans/none" ) , 404 )
        self.scans.start.assert_not_called()


if __name__ == "__main__":
    unittest.main()

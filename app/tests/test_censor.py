"""Censoring: the layers of a list, which words are found and which are left
alone, and where the player goes quiet. Nothing here leaves the machine."""
from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler , ThreadingHTTPServer
from pathlib import Path
from typing import Any
from unittest import mock

from app.censor import lists , matching , modal , rules , store
from app.censor.link import FILE_NAME , Link
from app.censor.matching import Word
from app.censor.scanner import Task
from app.core.db import BUCKET_CENSOR_PEOPLE , BUCKET_CENSOR_SETTINGS , BUCKET_CENSOR_WORDS
from app.library import parts
from app.library import player as player_settings
from app.lists import store as own_lists
from app.models import users
from app.models.sealed import SEALED_FIELDS , rekey_record
from app.models.user_data import CopyOptions , IDMap
from app.tests.route_support import RoutesTestCase

FILE = lists.load()


def said( text: str , start: int = 0 , step: int = 400 , length: int = 300 ) -> list[ Word ]:
    return [ Word( start + at * step , start + at * step + length , word ) for at , word in enumerate( text.split() ) ]


def found( text: str , *layers: dict ) -> list[ tuple[ str , str ] ]:
    return [ ( cut.said , cut.instead ) for cut in matching.cuts( lists.merge( FILE , *layers ) , [ said( text ) ] ) ]


class MatchingTests( unittest.TestCase ):
    def test_forms_have_their_own_words( self ) -> None:
        self.assertEqual( found( "That is fucking great, you shitty thing" ) , [ ( "fucking" , "freaking" ) , ( "shitty" , "crummy" ) ] )

    def test_innocent_words_stay( self ) -> None:
        for text in (
            "We assess the class and pass the grass" , "He'll say hello from his shell" , "I live in Scunthorpe" , "The cocktail was in the cockpit" ,
            "Dick Van Dyke and Dick Tracy" , "I met Dick yesterday" , "Moby Dick is long" , "graduated magna cum laude" , "as s said" , "Essex and Sussex" ,
            "a pussy cat on Hell's Kitchen street" , "shitake mushrooms" , "Therapist for analysis" , "I love God and Jesus very much" , "Praise Jesus Christ our lord" ,
            "flame retardant foam" , "the title and the titan" ,
        ):
            with self.subTest( text ):
                self.assertEqual( found( text ) , [] )

    def test_the_other_meaning_of_a_name( self ) -> None:
        self.assertEqual( found( "don't be a dick about it" ) , [ ( "dick" , "jerk" ) ] )

    def test_several_words( self ) -> None:
        self.assertEqual( found( "you son of a bitch" ) , [ ( "son of a bitch" , "son of a gun" ) ] )
        self.assertEqual( found( "oh my God, really" ) , [ ( "oh my God," , "oh my gosh" ) ] )
        self.assertEqual( found( "god damn it" ) , [ ( "god damn it" , "gosh darn it" ) ] )
        self.assertEqual( found( "goddamn" ) , [ ( "goddamn" , "gosh darn" ) ] )
        self.assertEqual( found( "mother-fucker" ) , [ ( "mother fucker" , "mother lover" ) ] )

    def test_compounds_and_stars( self ) -> None:
        self.assertEqual( found( "a fuckton of it" ) , [ ( "fuckton" , "freak" ) ] )
        self.assertEqual( found( "what f*** is" ) , [ ( "f***" , "freak" ) ] )
        self.assertEqual( found( "two * three" ) , [] )

    def test_exclamations( self ) -> None:
        self.assertEqual( found( "Jesus Christ! Look at that." ) , [ ( "Jesus Christ!" , "jeepers" ) ] )
        self.assertEqual( found( "No. God, that is big" ) , [ ( "God," , "gosh" ) ] )

    def test_a_long_end_is_cut_short( self ) -> None:
        cut , = matching.cuts( lists.merge( FILE ) , [ [ Word( 1000 , 9000 , "damn" ) ] ] )
        self.assertEqual( ( cut.start , cut.end ) , ( 920 , 1000 + matching.LONGEST + 60 ) )


class SourcesTests( unittest.TestCase ):
    def cuts( self , heard: list[ list[ Word ] ] , captions: list[ Word ] , *layers: dict ) -> list[ matching.Cut ]:
        return matching.cuts( lists.merge( FILE , *layers ) , heard , captions )

    def test_two_models_on_one_word( self ) -> None:
        cut , = self.cuts( [ [ Word( 1000 , 1300 , "shit" ) ] , [ Word( 1100 , 1400 , "shit." ) ] ] , [] )
        self.assertEqual( ( cut.start , cut.end , cut.instead ) , ( 920 , 1460 , "shoot" ) )

    def test_a_hidden_word( self ) -> None:
        hidden = Word( 5000 , 5000 , "[\u00a0__\u00a0]" )
        cut , = self.cuts( [ [] ] , [ hidden ] )
        self.assertEqual( ( cut.start , cut.said , cut.instead ) , ( 4920 , "" , "" ) )
        cut , = self.cuts( [ [ Word( 4800 , 5100 , "fuck" ) ] ] , [ hidden ] )
        self.assertEqual( cut.instead , "freak" )
        self.assertEqual( self.cuts( [ [] ] , [ hidden ] , { "groups": { "strong": False , "slurs": False } } ) , [] )

    def test_words_in_a_row_stay_apart( self ) -> None:
        cuts = self.cuts( [ [ Word( 1000 , 1300 , "damn" ) , Word( 1310 , 1600 , "bitch" ) ] ] , [] )
        self.assertEqual( [ cut.instead for cut in cuts ] , [ "darn" , "witch" ] )
        self.assertLessEqual( cuts[ 0 ].end , cuts[ 1 ].start )


class LayersTests( unittest.TestCase ):
    def test_groups( self ) -> None:
        self.assertEqual( found( "damn" , { "groups": { "mild": False } } ) , [] )
        self.assertEqual( found( "damn" , { "groups": { "mild": False } } , { "groups": { "mild": True } } ) , [ ( "damn" , "darn" ) ] )
        # It is in two groups.
        self.assertEqual( found( "goddamn" , { "groups": { "mild": False } } ) , [ ( "goddamn" , "gosh darn" ) ] )

    def test_words_of_their_own( self ) -> None:
        mine = { "add": [ { "words": [ "moist" ] , "instead": "damp" } ] , "off": [ "crap" ] , "instead": { "damn": "dang" } }
        self.assertEqual( found( "moist crap damn" , mine ) , [ ( "moist" , "damp" ) , ( "damn" , "dang" ) ] )

    def test_the_later_layer_comes_first( self ) -> None:
        self.assertEqual( found( "crap" , { "off": [ "crap" ] } , { "add": [ { "words": [ "crap" ] , "instead": "crud" } ] } ) , [ ( "crap" , "crud" ) ] )
        self.assertEqual( found( "moist" , { "add": [ { "words": [ "moist" ] } ] } , { "allow": [ "moist" ] } ) , [] )
        self.assertEqual( lists.merge( FILE , { "sound": "bleep" } , { "sound": "silence" } ).sound , "silence" )
        self.assertEqual( lists.merge( FILE , { "sound": "bleep" } , {} ).sound , "bleep" )


class FileTests( unittest.TestCase ):
    def test_a_broken_file_says_where( self ) -> None:
        for raw in ( b"groups: [" , b"sound: voice" , b"groups: { a: { words: [ { instead: x } ] } }" , b"sound: loud\ngroups: {}" ):
            with self.subTest( raw ) , self.assertRaisesRegex( RuntimeError , "test.yaml" ):
                lists.File( raw , "test.yaml" )


VIDEO , OTHER = "dQw4w9WgXcQ" , "aaaaaaaaaaa"
CHANNEL = "UC" + "a" * 22


class FakeWorker:
    """Answers like worker/server.py, with what a test says it heard."""

    def __init__( self , test: unittest.TestCase , key_file: Path ) -> None:
        self.calls: list[ tuple[ str , str , dict[ str , Any ] ] ] = []
        self.news: list[ dict[ str , Any ] ] = []
        self.end: dict[ str , Any ] = { "state": "done" , "why": "" }
        self.modal_failed = ""
        worker = self

        class Handler( BaseHTTPRequestHandler ):
            def log_message( self , *_: Any ) -> None:
                pass

            def _any( self ) -> None:
                body = json.loads( self.rfile.read( int( self.headers.get( "Content-Length" ) or 0 ) ) or b"{}" )
                worker.calls.append( ( self.command , self.path.partition( "?" )[ 0 ] , body ) )
                good = self.headers.get( "Authorization" ) == "Bearer token"
                raw = worker.answer( self.command , self.path , body ) if good else b"{}"
                self.send_response( 200 if good else 401 )
                self.send_header( "Content-Length" , str( len( raw ) ) )
                self.end_headers()
                self.wfile.write( raw )

            do_GET = do_POST = do_DELETE = _any

        server = ThreadingHTTPServer( ( "127.0.0.1" , 0 ) , Handler )
        threading.Thread( target=server.serve_forever , daemon=True ).start()
        test.addCleanup( server.server_close )
        test.addCleanup( server.shutdown )
        key_file.write_text( f"http://127.0.0.1:{server.server_port} token" )

    def answer( self , method: str , path: str , body: dict[ str , Any ] ) -> bytes:
        if path == "/say":
            return b"sound of " + body[ "text" ].encode()
        if method == "GET" and path.startswith( "/scans/" ):
            return json.dumps( { **self.end , "said": "" , "seconds": 60 , "by": "here" , "modal_failed": self.modal_failed , "news": self.news , "next": len( self.news ) } ).encode()
        return json.dumps( { "id": "one" } ).encode()

    def started( self ) -> list[ dict[ str , Any ] ]:
        return [ body for method , path , body in self.calls if ( method , path ) == ( "POST" , "/scans" ) ]


def piece( start: int , end: int , *words: tuple[ int , str ] ) -> dict[ str , Any ]:
    return { "start": start , "end": end , "heard": [ [ [ at , at + 300 , text ] for at , text in words ] ] }


class CensorRoutes( RoutesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.worker = FakeWorker( self , self.cfg.config_file.parent / FILE_NAME )
        self.scanner = self.app.state.censor

    def ask( self , method: str , path: str , body: dict[ str , Any ] | None = None , cookie: str = "" , status: int = 200 ) -> Any:
        cookie = cookie or self.user_cookie
        reply = self.request( method , path , cookie , body={ **body , "csrf_token": self.csrf( cookie ) } if body is not None else None )
        self.assertEqual( reply.status_code , status , reply.text )
        return reply.json() if "json" in reply.headers.get( "content-type" , "" ) else reply.content

    def scan_all( self ) -> None:
        while ( task := self.scanner.next() ) is not None:
            self.scanner.scan( task )

    def heard( self , video: str = VIDEO , *words: tuple[ int , str ] ) -> None:
        store.ask( self.store , video , self.user.id )
        store.save_piece( self.store , video , store.Piece( 0 , 30000 , [ [ Word( at , at + 300 , text ) for at , text in words ] ] ) )

    def test_from_asking_to_cuts( self ) -> None:
        self.worker.news = [ { "captions": [ [ 20000 , 20400 , "[ __ ]" ] ] } , piece( 0 , 30000 , ( 1000 , "damn" ) ) , piece( 30000 , 60000 , ( 31000 , "hello" ) ) ]
        self.assertEqual( self.ask( "GET" , f"/api/censor/videos/{VIDEO}" )[ "status" ] , "none" )
        made = self.ask( "POST" , f"/api/censor/videos/{VIDEO}" , { "on": "on" } )
        self.assertEqual( ( made[ "on" ] , made[ "because" ] , made[ "status" ] , made[ "available" ] ) , ( True , "video" , "waiting" , True ) )
        self.scan_all()
        made = self.ask( "GET" , f"/api/censor/videos/{VIDEO}" )
        self.assertEqual( ( made[ "status" ] , made[ "seconds" ] , made[ "covered" ] ) , ( "done" , 60 , [ [ 0 , 60000 ] ] ) )
        self.assertEqual( [ ( cut[ "said" ] , cut[ "instead" ] ) for cut in made[ "cuts" ] ] , [ ( "damn" , "darn" ) , ( "" , "" ) ] )
        # It is the same for everyone, but on only for who said so.
        other = self.ask( "GET" , f"/api/censor/videos/{VIDEO}" , cookie=self.admin_cookie )
        self.assertEqual( ( other[ "on" ] , len( other[ "cuts" ] ) ) , ( False , 2 ) )
        self.assertEqual( store.scan_of( self.store , VIDEO )[ "who" ] , 0 )

    def test_each_persons_words( self ) -> None:
        self.heard( VIDEO , ( 1000 , "damn" ) , ( 5000 , "moist" ) )
        said = self.ask( "POST" , "/api/censor/settings" , { "add": [ { "words": [ "moist" ] , "instead": "damp" } ] , "off": [ "damn" ] , "sound": "bleep" } )
        self.assertEqual( ( said[ "sound" ] , said[ "usual_sound" ] , said[ "off" ] ) , ( "bleep" , "voice" , [ "damn" ] ) )
        mine = self.ask( "GET" , f"/api/censor/videos/{VIDEO}" )
        self.assertEqual( ( [ cut[ "said" ] for cut in mine[ "cuts" ] ] , mine[ "sound" ] ) , ( [ "moist" ] , "bleep" ) )
        theirs = self.ask( "GET" , f"/api/censor/videos/{VIDEO}" , cookie=self.admin_cookie )
        self.assertEqual( [ cut[ "said" ] for cut in theirs[ "cuts" ] ] , [ "damn" ] )
        self.ask( "POST" , "/api/censor/settings" , { "off": [ "!!" ] , "add": [ { "words": [ "..." ] } ] } , status=400 )

    def test_more_is_heard_and_a_list_changes( self ) -> None:
        said = lambda: [ cut[ "said" ] for cut in self.ask( "GET" , f"/api/censor/videos/{VIDEO}" )[ "cuts" ] ]
        self.heard( VIDEO , ( 1000 , "damn" ) )
        with mock.patch.object( matching , "cuts" , wraps=matching.cuts ) as looked:
            self.assertEqual( ( said() , said() , looked.call_count ) , ( [ "damn" ] , [ "damn" ] , 1 ) )
        store.save_piece( self.store , VIDEO , store.Piece( 30000 , 60000 , [ [ Word( 31000 , 31300 , "hell" ) ] ] ) )
        self.assertEqual( said() , [ "damn" , "hell" ] )
        self.ask( "POST" , "/api/censor/settings" , { "off": [ "damn" ] } )
        self.assertEqual( said() , [ "hell" ] )
        self.ask( "POST" , "/api/censor/settings" , { "off": [] } )
        self.assertEqual( said() , [ "damn" , "hell" ] )

    def test_the_owners_words_are_everyones( self ) -> None:
        self.heard( VIDEO , ( 1000 , "damn" ) )
        self.ask( "POST" , "/api/owner/censor" , { "groups": { "mild": False } } , status=404 )
        owners = self.ask( "POST" , "/api/owner/censor" , { "groups": { "mild": False } , "minutes": 10 } , cookie=self.control_cookie )
        self.assertEqual( ( owners[ "minutes" ] , owners[ "share" ] ) , ( 10 , True ) )
        self.assertEqual( self.ask( "GET" , f"/api/censor/videos/{VIDEO}" )[ "cuts" ] , [] )
        self.assertIn( { "name": "mild" , "on": False , "usual": False } , self.ask( "GET" , "/api/censor/settings" )[ "groups" ] )
        self.ask( "POST" , "/api/censor/settings" , { "groups": { "mild": True } } )
        self.assertEqual( len( self.ask( "GET" , f"/api/censor/videos/{VIDEO}" )[ "cuts" ] ) , 1 )

    def test_what_comes_first( self ) -> None:
        with self.store.transaction() as tx:
            own = own_lists.create_tx( tx , self.user.id , "Mine" , own_lists.KIND_KEEP , [ own_lists.new_item( VIDEO ) ] , player={ "censor": "off" } )
        where = f"/api/censor/videos/{VIDEO}?playlist={own.id}"
        player_settings.put( self.store , self.user.id , { "censor": "on" } )
        with mock.patch.object( rules.Catalog , "traits" , return_value={ VIDEO: { "channel_id": CHANNEL } } ):
            self.assertEqual( self.ask( "GET" , f"/api/censor/videos/{VIDEO}" )[ "because" ] , "all" )
            self.ask( "POST" , f"/api/censor/channels/{CHANNEL}" , { "on": "off" } )
            self.assertEqual( self.ask( "GET" , f"/api/censor/channels/{CHANNEL}" ) , { "on": "off" } )
            self.assertEqual( self.ask( "GET" , f"/api/censor/videos/{VIDEO}" )[ "because" ] , "channel" )
            self.assertEqual( [ self.ask( "GET" , where )[ name ] for name in ( "channel_id" , "set_channel" ) ] , [ CHANNEL , "off" ] )
            self.assertEqual( self.ask( "GET" , where )[ "because" ] , "playlist" )
            self.ask( "POST" , f"/api/censor/videos/{VIDEO}" , { "on": "on" } )
            found = self.ask( "GET" , where )
        self.assertEqual( ( found[ "on" ] , found[ "because" ] ) , ( True , "video" ) )

    def test_many_videos_and_back( self ) -> None:
        self.ask( "POST" , f"/api/censor/videos/{VIDEO}" , { "sound": "bleep" } )
        before = self.ask( "POST" , "/api/censor/videos" , { "videos": [ VIDEO , OTHER ] , "on": "on" , "sound": "silence" } )[ "before" ]
        self.assertEqual( before , [ { "video_id": VIDEO , "on": "" , "sound": "bleep" } , { "video_id": OTHER , "on": "" , "sound": "" } ] )
        self.assertEqual( { record[ "video" ] for record in store.waiting( self.store ) } , { VIDEO , OTHER } )
        self.ask( "POST" , "/api/censor/videos" , { "each": before } )
        self.assertEqual( store.person( self.store , self.user.id )[ "videos" ] , { VIDEO: { "sound": "bleep" } } )

    def test_no_bad_word_after_all( self ) -> None:
        self.heard( VIDEO , ( 1000 , "damn" ) )
        cut , = self.ask( "GET" , f"/api/censor/videos/{VIDEO}" )[ "cuts" ]
        marked = self.ask( "POST" , f"/api/censor/videos/{VIDEO}/mark" , { "at": cut[ "start" ] , "clean": True } )
        self.assertTrue( marked[ "cuts" ][ 0 ][ "clean" ] )
        back = self.ask( "POST" , f"/api/censor/videos/{VIDEO}/mark" , { "at": cut[ "start" ] , "clean": False } )
        self.assertFalse( back[ "cuts" ][ 0 ][ "clean" ] )

    def test_the_voice_says_only_what_is_in_the_lists( self ) -> None:
        self.assertEqual( self.ask( "GET" , "/api/censor/voice?text=darn" ) , b"sound of darn" )
        before = len( self.worker.calls )
        self.assertEqual( self.ask( "GET" , "/api/censor/voice?text=darn" ) , b"sound of darn" )
        self.assertEqual( len( self.worker.calls ) , before )
        self.ask( "GET" , "/api/censor/voice?text=anything" , status=404 )

    def test_without_a_worker( self ) -> None:
        self.scanner.link = Link( Path( "/nowhere" ) )
        self.assertFalse( self.ask( "GET" , f"/api/censor/videos/{VIDEO}" )[ "available" ] )
        self.ask( "POST" , f"/api/censor/videos/{VIDEO}/scan" , {} , status=503 )
        self.assertEqual( rules.job( self.manager , self.scanner )() , ( "no worker" , "" ) )

    def test_the_queue( self ) -> None:
        store.ask( self.store , OTHER , self.user.id , ahead=True )
        store.ask( self.store , VIDEO , self.user.id , at=5000 )
        self.assertEqual( [ record[ "video" ] for record in store.waiting( self.store ) ] , [ VIDEO , OTHER ] )
        store.save_piece( self.store , VIDEO , store.Piece( 0 , 30000 , [ [] ] ) )
        self.scan_all()
        self.assertEqual( [ ( body[ "video" ] , body[ "at" ] , body[ "done" ] ) for body in self.worker.started() ] , [ ( VIDEO , 5000 , [ 0 ] ) , ( OTHER , 0 , [] ) ] )

    def test_failures( self ) -> None:
        self.worker.end = { "state": "failed" , "why": "age" }
        store.ask( self.store , VIDEO , self.user.id )
        self.scan_all()
        found = self.ask( "GET" , f"/api/censor/videos/{VIDEO}" )
        self.assertEqual( ( found[ "status" ] , found[ "why" ] ) , ( "failed" , "age" ) )
        self.worker.end = { "state": "failed" , "why": "blocked" }
        store.ask( self.store , OTHER , self.user.id )
        self.scan_all()
        record = store.scan_of( self.store , OTHER )
        self.assertEqual( ( record[ "status" ] , record[ "tries" ] ) , ( store.WAITING , 1 ) )
        self.assertEqual( store.waiting( self.store ) , [] )
        # Who asks again does not wait for that.
        self.ask( "POST" , f"/api/censor/videos/{OTHER}/scan" , {} )
        self.assertEqual( len( store.waiting( self.store ) ) , 1 )

    def test_how_far_many_videos_are( self ) -> None:
        with self.store.transaction() as tx:
            own = own_lists.create_tx( tx , self.user.id , "Mine" , own_lists.KIND_KEEP , player={ "censor": "on" } )
        third = "3" * 11

        def states( playlist: str = "" , cookie: str = "" ) -> list[ tuple[ Any , ... ] ]:
            found = self.ask( "GET" , f"/api/censor/videos?videos={VIDEO},{OTHER},{third},{VIDEO}&playlist={playlist}" , cookie=cookie )
            return [ ( each[ "video_id" ] , each[ "on" ] , each[ "status" ] , each[ "percent" ] ) for each in found[ "videos" ] ]

        self.assertEqual( states() , [ ( VIDEO , False , "none" , 0 ) , ( OTHER , False , "none" , 0 ) , ( third , False , "none" , 0 ) ] )
        self.heard( VIDEO )
        store.note( self.store , VIDEO , seconds=120 )
        self.heard( OTHER )
        store.finish( self.store , OTHER , store.DONE )
        self.assertEqual( states( own.id ) , [ ( VIDEO , True , "waiting" , 25 ) , ( OTHER , True , "done" , 100 ) , ( third , True , "none" , 0 ) ] )
        self.scanner.now = Task( self.iid , VIDEO , False )
        self.assertEqual( states( cookie=self.admin_cookie )[ 0 ] , ( VIDEO , False , "listening" , 25 ) )
        store.finish( self.store , VIDEO , store.FAILED , "age" )
        self.assertEqual( self.ask( "GET" , f"/api/censor/videos?videos={VIDEO}" )[ "videos" ][ 0 ][ "why" ] , "age" )
        self.assertEqual( self.ask( "GET" , "/api/censor/videos" )[ "videos" ] , [] )
        for wrong in ( "short" , ",".join( [ VIDEO ] * 101 ) ):
            self.ask( "GET" , f"/api/censor/videos?videos={wrong}" , status=400 )

    def test_all_over_again( self ) -> None:
        self.heard( VIDEO , ( 1000 , "damn" ) )
        store.finish( self.store , VIDEO , store.DONE )
        self.assertEqual( self.ask( "POST" , f"/api/censor/videos/{VIDEO}/scan" , {} )[ "status" ] , "done" )
        again = self.ask( "POST" , f"/api/censor/videos/{VIDEO}/scan" , { "again": True } )
        self.assertEqual( ( again[ "status" ] , again[ "cuts" ] ) , ( "waiting" , [] ) )
        self.assertEqual( self.store.all( BUCKET_CENSOR_WORDS ) , [] )

    def test_ahead( self ) -> None:
        with self.store.transaction() as tx:
            items = [ own_lists.new_item( video ) for video in ( "1" * 11 , VIDEO , OTHER ) ]
            own = own_lists.create_tx( tx , self.user.id , "Mine" , own_lists.KIND_KEEP , items )
            own.current = items[ 1 ][ "id" ]
            own_lists.save_tx( tx , own )
        self.assertEqual( rules.wanted( self.store , self.user.id ) , [] )
        player_settings.put( self.store , self.user.id , { "censor": "on" } )
        store.set_videos( self.store , self.user.id , { OTHER: { "on": "off" } } )
        self.assertEqual( rules.wanted( self.store , self.user.id ) , [ VIDEO ] )
        self.assertEqual( rules.job( self.manager , self.scanner )() , ( "1 to listen to" , "" ) )
        self.assertEqual( rules.job( self.manager , self.scanner )() , ( "0 to listen to" , "" ) )
        self.assertTrue( store.waiting( self.store )[ 0 ][ "ahead" ] )

    # -- Modal ----------------------------------------------------------------

    def paid( self ) -> modal.Paid | None:
        record = { **store.new_scan( VIDEO ) , "who": self.user.id , "seconds": 600 }
        return modal.for_scan( self.control , self.store , record )

    def test_whose_token( self ) -> None:
        self.assertIsNone( self.paid() )
        self.ask( "POST" , "/api/owner/censor/modal" , { "id": "ak-owner" , "secret": "as-owner" } , cookie=self.control_cookie )
        self.assertEqual( ( self.paid().token , self.paid().who ) , ( ( "ak-owner" , "as-owner" ) , 0 ) )
        mine = self.ask( "POST" , "/api/censor/settings/modal" , { "id": "ak-mine" , "secret": "as-mine" } )
        self.assertEqual( ( mine[ "modal_set" ] , mine[ "modal_shared" ] ) , ( True , True ) )
        self.assertNotIn( "ak-mine" , json.dumps( mine ) )
        self.assertEqual( ( self.paid().token , self.paid().who ) , ( ( "ak-mine" , "as-mine" ) , self.user.id ) )
        self.ask( "POST" , "/api/censor/settings" , { "modal": "off" } )
        self.assertIsNone( self.paid() )
        self.ask( "POST" , "/api/censor/settings/modal" , { "id": "ak-mine" , "secret": "" } , status=400 )

    def test_the_owners_minutes( self ) -> None:
        self.ask( "POST" , "/api/owner/censor/modal" , { "id": "ak-owner" , "secret": "as-owner" } , cookie=self.control_cookie )
        self.ask( "POST" , "/api/owner/censor" , { "minutes": 15 } , cookie=self.control_cookie )
        self.paid().heard( 300_000 )
        self.assertIsNotNone( self.paid() )
        self.paid().heard( 60_000 )
        self.assertIsNone( self.paid() )
        self.assertEqual( self.ask( "GET" , "/api/censor/settings" )[ "minutes_used" ] , 6 )

    def test_modal_failing_is_told( self ) -> None:
        self.ask( "POST" , "/api/censor/settings/modal" , { "id": "ak-mine" , "secret": "as-mine" } )
        self.worker.modal_failed = "AuthError: no"
        store.ask( self.store , VIDEO , self.user.id )
        self.scan_all()
        self.assertEqual( self.worker.started()[ 0 ][ "token" ] , [ "ak-mine" , "as-mine" ] )
        self.assertEqual( self.ask( "GET" , "/api/censor/settings" )[ "modal_error" ] , "AuthError: no" )

    def test_tokens_are_sealed_and_survive_a_new_key( self ) -> None:
        store.set_personal( self.store , self.user.id , {} , { "modal_id": "ak-mine" , "modal_secret": "as-mine" } )
        record = self.store.get( BUCKET_CENSOR_PEOPLE , self.user.id )
        self.assertNotIn( "ak-mine" , json.dumps( record ) )
        self.assertEqual( SEALED_FIELDS[ BUCKET_CENSOR_SETTINGS ].keys() , set( store.TOKENS ) )
        rekey_record( self.store.root , "ab" * 32 )( BUCKET_CENSOR_PEOPLE , record )
        self.assertEqual( store.token_of( mock.Mock( root="ab" * 32 ) , record ) , ( "ak-mine" , "as-mine" ) )

    # -- the account ----------------------------------------------------------

    def test_an_account_takes_it_along( self ) -> None:
        store.set_personal( self.store , self.user.id , { "add": [ { "words": [ "moist" ] , "instead": "damp" } ] , "groups": { "mild": False } } , { "modal_id": "ak-mine" , "modal_secret": "as-mine" } )
        store.set_videos( self.store , self.user.id , { VIDEO: { "on": "on" } } )
        store.set_channel( self.store , self.user.id , CHANNEL , "off" )
        store.set_mark( self.store , self.user.id , VIDEO , 1000 , True )
        lines: list[ dict[ str , Any ] ] = []
        with self.store.transaction() as tx:
            parts.export_censor( tx , self.user , mock.Mock( write=lines.append ) )
            self.assertNotIn( "modal" , json.dumps( lines ) )
            report = parts.import_censor( tx , self.admin , json.loads( json.dumps( lines ) ) , IDMap() , CopyOptions() )
        self.assertEqual( ( report.copied , report.skipped ) , ( 3 , 0 ) )
        mine , theirs = store.person( self.store , self.user.id ) , store.person( self.store , self.admin.id )
        for name in ( "add" , "groups" , "videos" , "channels" , "marks" ):
            self.assertEqual( mine[ name ] , theirs[ name ] )
        with self.store.transaction() as tx:
            parts.left_censor( tx , self.admin )
        self.assertIsNone( self.store.get( BUCKET_CENSOR_PEOPLE , self.admin.id ) )


if __name__ == "__main__":
    unittest.main()

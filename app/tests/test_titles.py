"""Real titles: what the rules read from a video, when a film counts as sure,
the four AI services' formats, the steps and their limits, what a person says
themselves, and what goes to MediaTracker. Nothing here leaves the machine."""
from __future__ import annotations

import io
import json
import threading
import unittest
from dataclasses import replace
from http.server import BaseHTTPRequestHandler , HTTPServer
from typing import Any
from unittest import mock

from app import manage
from app.core import encryption
from app.core.db import BUCKET_MEDIA_OUTBOX , BUCKET_MEDIA_TRACKERS , BUCKET_TITLE_PEOPLE , BUCKET_TITLE_SETTINGS
from app.library import parts , watched
from app.library.catalog import Catalog
from app.lists import store as lists
from app.models import to_iso , users , utc_now
from app.models.sealed import SEALED_FIELDS , rekey_record
from app.models.user_data import CopyOptions , IDMap
from app.tests.route_support import RoutesTestCase
from app.titles import agent , ai , apple_tv , by_hand , clean , comments , find , job , lookup , media_tracker , models , net , setup , store
from app.titles.lookup import EPISODE , MOVIE , SHOW , Databases , Episode , Film

HOT = Film( "Hot Saturday" , 1932 , MOVIE , "imdb" , "tt0023028" , ( "Cary Grant" , "Nancy Carroll" ) , minutes=73 )
HOLIDAY_1930 = Film( "Holiday" , 1930 , MOVIE , "imdb" , "tt0020985" , ( "Ann Harding" , "Mary Astor" ) )
HOLIDAY_1938 = Film( "Holiday" , 1938 , MOVIE , "imdb" , "tt0030241" , ( "Cary Grant" , "Katharine Hepburn" ) )
LEISURE = Film( "Ladies of Leisure" , 1930 , MOVIE , "imdb" , "tt0021040" , ( "Barbara Stanwyck" , "Ralph Graves" ) )
SHOW_FILM = Film( "Petticoat Junction" , 1963 , SHOW , "tvmaze" , "tt0056780" , ref="9" )


class FakeDatabases( Databases ):
    def __init__( self , *films: Film , episodes: tuple[ Episode , ... ] = () , down: bool = False ) -> None:
        super().__init__()
        self.films , self.episodes , self.down = films , episodes , down
        self.asked: list[ str ] = []

    def search( self , name: str , year: int = 0 , person: str = "" , trouble: list[ str ] | None = None ) -> list[ Film ]:
        self.asked.append( name )
        if self.down:
            if trouble is not None:
                trouble.append( "imdb: down" )
            return []
        return [ film for film in self.films if clean.names.alike( film.name , name ) ]

    def encyclopedia( self , name: str , year: int = 0 , trouble: list[ str ] | None = None ) -> list[ Film ]:
        return []

    def by_id( self , ident: str ) -> Film | None:
        return next( ( film for film in self.films if film.imdb_id == ident ) , None )

    def details( self , film: Film ) -> Film:
        return film

    def episode( self , show: str , season: int , number: int , trouble: list[ str ] | None = None ) -> Episode | None:
        return next( ( each for each in self.episodes if ( each.season , each.number ) == ( season , number ) and clean.names.alike( each.show.name , show ) == "same" ) , None )


def found( title: str , description: str = "" , minutes: int = 80 , *films: Film , **more: Any ) -> find.Answer:
    return find.find( title , description , minutes * 60 , FakeDatabases( *films , **more ) )


class ReadingTests( unittest.TestCase ):
    def first( self , title: str , description: str = "" ) -> list[ str ]:
        return [ guess.name for guess in clean.read( title , description ).guesses ]

    def test_names_in_real_titles( self ) -> None:
        for title , name in (
            ( "Hot Saturday 1932 Full Movie" , "Hot Saturday" ) ,
            ( "free movie - it happened to jane (1959)" , "it happened to jane" ) ,
            ( '"Dream Wife" Never Seen Before Television Pilot (1965), Shirley Jones, Remastered by SabuCat' , "Dream Wife" ) ,
            ( "Killer Strikes During a Seance - The Thirteenth Chair (1929) 🎬 - Refurbished Full Movie" , "The Thirteenth Chair" ) ,
            ( "Impact (1949) Is Another Film Noir Gem!" , "Impact" ) ,
            ( "Lady İn A Jam I  American Comedy  Flim 1942 I Irene Dunne, Patric Knowles, Ralph Bellamy" , "Lady In A Jam" ) ,
            ( '"The Bubbliest, Frothiest Comedy!" 🥂 Champagne for Caesar (1950) [Classic Comedy]' , "Champagne for Caesar" ) ,
        ):
            with self.subTest( title ):
                self.assertIn( clean.names.key( name ) , [ clean.names.key( each ) for each in self.first( title ) ] )

    def test_a_name_with_with_stays_whole( self ) -> None:
        for title , name in ( ( "My Life With Caroline (1941) Comedy - Full Movie" , "My Life With Caroline" ) , ( "THE TROUBLE WITH ANGELS | English Full Movie | Comedy Movie" , "THE TROUBLE WITH ANGELS" ) ):
            self.assertLess( self.first( title ).index( name ) , self.first( title ).index( " ".join( name.split()[ :2 ] ) ) )

    def test_the_description_names_it( self ) -> None:
        self.assertEqual( self.first( "Newlyweds Face Love | 4K" , "Title: Made for Each Other\nRelease Year: 1939" )[ 0 ] , "Made for Each Other" )
        self.assertEqual( clean.read( "Newlyweds | 4K" , "Title: Made for Each Other\nRelease Year: 1939" ).years , { 1939 } )
        self.assertEqual( self.first( "A Classic Comedy | Original Film" , "Film Title:\nThe Marriage-Go-Round" )[ 0 ] , "The Marriage-Go-Round" )


class JudgingTests( unittest.TestCase ):
    def test_a_year_or_a_person_makes_it_sure( self ) -> None:
        self.assertEqual( find.shown( found( "Hot Saturday 1932 Full Movie" , "" , 73 , HOT ) ) , "1932 - Hot Saturday" )
        self.assertTrue( found( "Hot Saturday 1932 Full Movie" , "" , 20 , HOT ).sure )
        self.assertTrue( found( "Hot Saturday | Cary Grant" , "" , 73 , HOT ).sure )

    def test_a_name_alone_is_not_sure( self ) -> None:
        answer = found( "Hot Saturday" , "" , 60 , HOT )
        self.assertEqual( ( answer.film , answer.sure ) , ( HOT , False ) )

    def test_a_name_alone_with_its_length_is_sure_once( self ) -> None:
        self.assertTrue( found( "Hot Saturday" , "" , 73 , HOT ).sure )
        other = Film( "Hot Saturday" , 1980 , MOVIE , "imdb" , "tt9999999" , minutes=74 )
        self.assertFalse( found( "Hot Saturday" , "" , 73 , HOT , other ).sure )

    def test_films_of_one_name( self ) -> None:
        self.assertEqual( found( "Holiday (1938)" , "" , 95 , HOLIDAY_1930 , HOLIDAY_1938 ).film , HOLIDAY_1938 )
        self.assertEqual( found( "Holiday | Ann Harding" , "" , 91 , HOLIDAY_1930 , HOLIDAY_1938 ).film , HOLIDAY_1930 )
        self.assertFalse( found( "Holiday" , "" , 91 , HOLIDAY_1930 , HOLIDAY_1938 ).sure )

    def test_another_years_film_is_not_it( self ) -> None:
        self.assertIsNone( found( "Holiday (1999)" , "" , 91 , HOLIDAY_1930 , HOLIDAY_1938 ).film )

    def test_a_name_from_outside_needs_more( self ) -> None:
        told = [ clean.Guess( "Ladies of Leisure" , clean.LABELLED , 1930 , own=False ) ]
        databases = FakeDatabases( LEISURE )
        self.assertFalse( find.find( "She inspired his masterpiece" , "" , 5940 , databases , told ).sure )
        self.assertFalse( find.find( "BARBARA STANWYCK: She inspired him" , "" , 5940 , databases , told ).sure )
        self.assertTrue( find.find( "BARBARA STANWYCK: She inspired him" , "With Ralph Graves" , 5940 , databases , told ).sure )

    def test_an_episode( self ) -> None:
        episode = Episode( SHOW_FILM , 3 , 14 , "The Good Luck Ring" )
        answer = found( "Petticoat Junction S3 E14 The Good Luck Ring" , "" , 25 , episodes=( episode , ) )
        self.assertEqual( ( find.shown( answer ) , answer.sure ) , ( "Petticoat Junction S3 E14 – The Good Luck Ring" , True ) )

    def test_an_episode_named_like_another_show( self ) -> None:
        other = Film( "Coming of Age" , 1988 , "show" )
        princess = Episode( Film( "The Elephant Princess" , 2008 , "show" ) , 1 , 1 , "Coming of Age" )
        title = "The Elephant Princess, Season 1 Episode 1 - Coming of Age (full episode)"
        answer = found( title , "" , 25 , episodes=( Episode( other , 1 , 1 , "Pilot Light" ) , princess ) )
        self.assertEqual( ( find.shown( answer ) , answer.sure ) , ( "The Elephant Princess S1 E1 – Coming of Age" , True ) )
        self.assertFalse( found( title , "" , 25 , episodes=( Episode( other , 1 , 1 , "Pilot Light" ) , ) ).sure )
        self.assertTrue( found( "The Elephant Princess | S1E1" , "" , 25 , episodes=( princess , ) ).sure )

    def test_a_show_without_its_episode_is_not_sure( self ) -> None:
        self.assertFalse( found( "Petticoat Junction (1963)" , "" , 25 , SHOW_FILM ).sure )


class AddressTests( unittest.TestCase ):
    def test_an_address_is_looked_up_once_and_still_checked( self ) -> None:
        asked: list[ str ] = []

        def getaddrinfo( host: str , port: int , **_: Any ) -> Any:
            asked.append( host )
            return [ ( 2 , 1 , 6 , "" , ( "127.0.0.1" , port ) ) ]

        with mock.patch.object( net , "ADDRESSES" , net.Addresses() ) , mock.patch( "socket.getaddrinfo" , getaddrinfo ):
            for _ in range( 2 ):
                with self.assertRaises( net.NetError ):
                    net.request( "GET" , "https://films.example.com/" )
        self.assertEqual( asked , [ "films.example.com" ] )


class AiTests( unittest.TestCase ):
    """Each service is asked, calls a tool, gets its result, and answers."""

    def talk( self , service: str , replies: list[ dict[ str , Any ] ] ) -> tuple[ ai.Outcome , list[ dict[ str , Any ] ] ]:
        sent: list[ dict[ str , Any ] ] = []

        def request( method: str , url: str , headers: Any = None , body: bytes | None = None , timeout: float = 0 , allow_private: bool = False ) -> Any:
            sent.append( { "url": url , "headers": headers , "body": json.loads( body or b"{}" ) } )
            return 200 , {} , json.dumps( replies[ len( sent ) - 1 ] ).encode()

        tools = { agent.LOOK_UP.name: ( agent.LOOK_UP , lambda given: f"looked up {given[ 'name' ]}" ) }
        with mock.patch.object( net , "request" , request ):
            return ai.run( service , "secret-key" , "" , "system" , "first" , tools , agent.ANSWER , 4 ) , sent

    def check( self , service: str , call: dict[ str , Any ] , answer: dict[ str , Any ] ) -> list[ dict[ str , Any ] ]:
        outcome , sent = self.talk( service , [ call , answer ] )
        self.assertEqual( ( outcome.given or {} ).get( "title" ) , "Hot Saturday" )
        self.assertEqual( len( sent ) , 2 )
        self.assertIn( "looked up Hot" , json.dumps( sent[ 1 ][ "body" ] ) )
        self.assertNotIn( "secret-key" , sent[ 0 ][ "url" ] )
        return sent

    def test_claude( self ) -> None:
        sent = self.check(
            "claude" ,
            { "stop_reason": "tool_use" , "content": [ { "type": "thinking" , "thinking": "" , "signature": "s" } , { "type": "tool_use" , "id": "t1" , "name": "look_up_title" , "input": { "name": "Hot" , "year": 0 } } ] , "usage": { "input_tokens": 5 , "output_tokens": 3 } } ,
            { "stop_reason": "tool_use" , "content": [ { "type": "tool_use" , "id": "t2" , "name": "answer" , "input": { "title": "Hot Saturday" , "year": 1932 } } ] , "usage": { "input_tokens": 5 , "output_tokens": 3 } } ,
        )
        self.assertEqual( sent[ 1 ][ "body" ][ "messages" ][ 1 ][ "content" ][ 0 ][ "signature" ] , "s" )

    def test_openai_and_muse( self ) -> None:
        for service in ( "openai" , "muse" ):
            sent = self.check(
                service ,
                { "status": "completed" , "output": [ { "type": "reasoning" , "id": "r" , "encrypted_content": "e" } , { "type": "function_call" , "call_id": "c1" , "name": "look_up_title" , "arguments": '{"name":"Hot","year":0}' } ] , "usage": { "input_tokens": 5 , "output_tokens": 3 } } ,
                { "status": "completed" , "output": [ { "type": "function_call" , "call_id": "c2" , "name": "answer" , "arguments": '{"title":"Hot Saturday","year":1932}' } ] , "usage": { "input_tokens": 5 , "output_tokens": 3 } } ,
            )
            self.assertIn( '"encrypted_content": "e"' , json.dumps( sent[ 1 ][ "body" ] ) )
            self.assertIs( sent[ 0 ][ "body" ][ "store" ] , False )

    def test_gemini( self ) -> None:
        def reply( name: str , args: dict[ str , Any ] ) -> dict[ str , Any ]:
            return { "candidates": [ { "content": { "role": "model" , "parts": [ { "functionCall": { "name": name , "args": args } , "thoughtSignature": "sig" } ] } , "finishReason": "STOP" } ] , "usageMetadata": { "promptTokenCount": 5 , "candidatesTokenCount": 3 } }

        sent = self.check( "gemini" , reply( "look_up_title" , { "name": "Hot" , "year": 0 } ) , reply( "answer" , { "title": "Hot Saturday" , "year": 1932 } ) )
        self.assertIn( "sig" , json.dumps( sent[ 1 ][ "body" ] ) )

    def test_a_refused_key_says_so_without_the_key( self ) -> None:
        with mock.patch.object( net , "request" , lambda *_ , **__: ( 401 , {} , b'{"error":{"message":"bad key secret-key"}}' ) ) , self.assertRaises( ai.AiError ) as raised:
            ai.run( "claude" , "secret-key" , "" , "s" , "f" , {} , agent.ANSWER , 3 )
        self.assertNotIn( "secret-key" , str( raised.exception ) )
        self.assertEqual( raised.exception.status , 401 )


    def test_how_hard_it_thinks( self ) -> None:
        sent: list[ dict[ str , Any ] ] = []

        def request( method: str , url: str , headers: Any = None , body: bytes | None = None , timeout: float = 0 , allow_private: bool = False ) -> Any:
            sent.append( json.loads( body or b"{}" ) )
            return 400 , {} , b'{"error":{"message":"no such effort"}}'

        with mock.patch.object( net , "request" , request ):
            for service in ai.SERVICES:
                with self.assertRaises( ai.AiError ):
                    ai.run( service , "k" , "m" , "s" , "f" , {} , agent.ANSWER , 3 , "high" , 0 )
        # Each was asked again without it, as another model may not take it.
        self.assertEqual( len( sent ) , 8 )
        self.assertEqual( ( sent[ 0 ][ "output_config" ] , sent[ 0 ][ "max_tokens" ] , "output_config" in sent[ 1 ] , sent[ 1 ][ "max_tokens" ] ) , ( { "effort": "high" } , 32000 , False , 8000 ) )
        self.assertEqual( ( sent[ 2 ][ "reasoning" ] , "reasoning" in sent[ 3 ] , sent[ 6 ][ "reasoning" ] ) , ( { "effort": "high" } , False , { "effort": "high" } ) )
        self.assertEqual( ( sent[ 4 ][ "generationConfig" ][ "thinkingConfig" ] , sent[ 5 ][ "generationConfig" ] ) , ( { "thinkingLevel": "HIGH" } , { "maxOutputTokens": 8000 } ) )


class ModelTests( unittest.TestCase ):
    """What a service lists, and what is made of it."""

    def test_only_what_can_look_up_a_title( self ) -> None:
        rows = [ { "id": name , "created": made } for name , made in (
            ( "gpt-live-1.2" , 9 ) , ( "gpt-6.3-astra" , 8 ) , ( "gpt-6.2-sol-healthcare" , 7 ) , ( "gpt-6.2-sol" , 6 ) , ( "gpt-image-2.6-flare" , 5 ) , ( "gpt-6-luna" , 4 ) , ( "gpt-5.5" , 3 ) ,
            ( "gpt-5.5-2026-04-23" , 3 ) , ( "gpt-4o" , 2 ) , ( "text-embedding-3-large" , 1 ) , ( "whisper-1" , 1 ) , ( "chat-latest" , 1 ) ) ]
        found = models.read( ai.OPENAI , rows )
        self.assertEqual( [ each[ "id" ] for each in found ] , [ "gpt-6.3-astra" , "gpt-6.2-sol" , "gpt-6-luna" , "gpt-5.5" ] )
        self.assertEqual( [ each[ "efforts" ][ 0 ] for each in found ] , [ "low" , "low" , "none" , "low" ] )

    def test_geminis( self ) -> None:
        rows = [ { "name": "models/" + name , "displayName": name , "thinking": thinks , "supportedGenerationMethods": [ way ] } for name , thinks , way in (
            ( "gemini-3.8-flash" , True , "generateContent" ) , ( "gemini-3.10-flash" , True , "generateContent" ) , ( "gemini-4-neon" , True , "generateContent" ) , ( "gemini-3.8-flash-tts" , None , "generateContent" ) ,
            ( "gemini-4-live" , True , "bidiGenerateContent" ) , ( "gemini-nano-banana-3" , True , "generateContent" ) , ( "gemma-4-31b-it" , True , "generateContent" ) , ( "gemini-flash-latest" , True , "generateContent" ) ) ]
        found = models.read( ai.GEMINI , rows )
        self.assertEqual( [ each[ "id" ] for each in found ] , [ "gemini-4-neon" , "gemini-3.10-flash" , "gemini-3.8-flash" ] )
        self.assertEqual( models.automatic( ai.GEMINI , { "list": found } ) , "gemini-3.10-flash" )
        self.assertEqual( models.automatic( ai.GEMINI , { "list": found , "bad": [ "gemini-3.10-flash" ] } ) , "gemini-3.8-flash" )

    def test_claudes( self ) -> None:
        can = { "effort": { "supported": True , "low": { "supported": True } , "max": { "supported": True } , "xhigh": { "supported": False } } }
        found = models.read( ai.CLAUDE , [ { "id": "claude-opus-5-6" , "display_name": "Claude Opus 5.6" , "created_at": "2026-12-01T00:00:00Z" , "capabilities": can } , { "id": "claude-opus-4-20250514" , "created_at": "2025-05-14T00:00:00Z" , "capabilities": { "effort": { "supported": False } } } ] )
        self.assertEqual( [ each[ "efforts" ] for each in found ] , [ [ "low" , "max" ] , [] ] )
        self.assertEqual( models.automatic( ai.CLAUDE , { "list": found } ) , "claude-opus-5-6" )

    def test_a_service_that_is_down_keeps_its_list( self ) -> None:
        before = { "list": [ { "id": "muse-spark-1.4" , "label": "m" , "efforts": [] } ] , "at": "2026-01-01T00:00:00Z" }
        with mock.patch.object( ai , "listing" , side_effect=ai.AiError( "no reply" ) ):
            after = models.fetch( ai.MUSE , "k" , before )
        self.assertEqual( ( after[ "list" ] , after[ "error" ] , models.automatic( ai.MUSE , after ) , models.is_due( after ) ) , ( before[ "list" ] , "no reply" , "muse-spark-1.4" , False ) )
        self.assertTrue( models.is_due( None ) )

    def test_videos_without_comments_do_not_rest_youtube( self ) -> None:
        # As long as YouTube's own answer, where the reason comes late.
        body = json.dumps( { "error": { "message": "x" * 2100 , "errors": [ { "reason": "commentsDisabled" } ] } } ).encode()
        with mock.patch.object( net , "request" , lambda *_ , **__: ( 403 , {} , body ) ) , mock.patch.object( net , "BREAKER" , net.Breaker() ) , mock.patch.object( net , "PACE" ):
            for _ in range( 5 ):
                with self.assertRaises( comments.NoComments ):
                    comments.fetch( "k" , "vvvvvvvvvv1" )

    def test_a_refused_key_rests_nobody_elses( self ) -> None:
        with mock.patch.object( net , "request" , lambda *_ , **__: ( 401 , {} , b"{}" ) ) , mock.patch.object( net , "BREAKER" , net.Breaker() ) , mock.patch.object( net , "PACE" ):
            for _ in range( 4 ):
                with self.assertRaises( net.NetError ):
                    net.get_json( "https://api.example.com/x?api_key=bad" )
            self.assertTrue( net.BREAKER.is_open( net.whose( "https://api.example.com/y?api_key=bad" , None ) ) )
            self.assertFalse( net.BREAKER.is_open( net.whose( "https://api.example.com/y?api_key=good" , None ) ) )


class Tracker:
    """A MediaTracker: a library, one person's states, and its API's shapes."""

    def __init__( self , episodes: bool = True ) -> None:
        self.titles = [ { "id": "t1" , "title": "Hot Saturday" , "year": 1932 , "type": "movie" , "imdb_id": "tt0023028" , "my_state": None } , { "id": "t2" , "title": "Petticoat Junction" , "year": 1963 , "type": "tv" , "imdb_id": "tt0056780" , "my_state": None } ]
        self.episodes: dict[ tuple[ int , int ] , str | None ] = {}
        self.features = [ "episodes" ] if episodes else []
        self.status = 200
        self.posts: list[ tuple[ str , dict[ str , Any ] ] ] = []
        outer = self

        class Handler( BaseHTTPRequestHandler ):
            def answer( self , body: Any ) -> None:
                data = json.dumps( body ).encode()
                self.send_response( 401 if self.headers[ "Authorization" ] != "Bearer tracker-key" else outer.status )
                self.send_header( "Content-Length" , str( len( data ) ) )
                self.end_headers()
                self.wfile.write( data )

            def do_GET( self ) -> None:
                if self.path.startswith( "/api/vocab" ):
                    self.answer( { "features": outer.features } )
                elif self.path.endswith( "/episodes" ):
                    self.answer( { "title_id": "t2" , "episodes": [ { "season": season , "episode": number , "watched": True , "watched_at": at } for ( season , number ) , at in outer.episodes.items() ] } )
                else:
                    self.answer( { "total": 2 , "titles": outer.titles } )

            def do_POST( self ) -> None:
                body = json.loads( self.rfile.read( int( self.headers[ "Content-Length" ] ) ) )
                if outer.status == 200:
                    outer.posts.append( ( self.path , body ) )
                if self.path.endswith( "/episodes" ):
                    at = ( body[ "season" ] , body[ "episode" ] )
                    before = { "season": at[ 0 ] , "episode": at[ 1 ] , "watched": at in outer.episodes , "watched_at": outer.episodes.get( at ) }
                    self.answer( { "previous": before , "state": body } )
                    if body[ "watched" ]:
                        outer.episodes[ at ] = body[ "watched_at" ]
                    else:
                        outer.episodes.pop( at , None )
                else:
                    self.answer( { "previous": { "status": "queue" , "watched_at": None } , "state": body[ "set" ] } )

            def log_message( self , *_: Any ) -> None:
                pass

        self.server = HTTPServer( ( "127.0.0.1" , 0 ) , Handler )
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread( target=self.server.serve_forever , kwargs={ "poll_interval": 0.02 } , daemon=True ).start()

    def close( self ) -> None:
        self.server.shutdown()
        self.server.server_close()


class TitlesTestCase( RoutesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.control = self.app.state.instances.control
        self.finder: job.Finder = self.app.state.titles
        self.user = users.create_user( self.store , "Ada" , users.ROLE_USER )
        self.client = self.sign_in( self.user.id )
        # What each AI service says it has. Nothing is asked for real.
        self.listed: dict[ str , list[ Any ] ] = {}
        self.databases = FakeDatabases( HOT , HOLIDAY_1930 , HOLIDAY_1938 , LEISURE )
        for patch in ( mock.patch.object( self.finder , "databases" , lambda _: self.databases ) , mock.patch.object( ai , "listing" , lambda service , key: self.listed.get( service , [] ) ) , mock.patch.object( apple_tv , "lookup" , lambda ids: { ident: apple_tv.Places( "movie/umc.cmc.abcdefghij1234567890" , "Hot_Saturday" ) for ident in ids } ) ):
            patch.start()
            self.addCleanup( patch.stop )

    def video( self , ident: str , title: str , description: str = "" , seconds: int = 4400 ) -> None:
        catalog = Catalog( self.store )
        catalog.note_videos( [ ( ident , "UC1" , title , "2026-01-01T00:00:00Z" ) ] )
        with catalog.writing() as connection:
            connection.execute( "UPDATE videos SET title = ?, description = ?, duration = ?, kind = 'video' WHERE id = ?" , ( title , description , seconds , ident ) )

    def playlist( self , *videos: str , mode: str = "all" ) -> str:
        status , made = self.send( self.client , "/api/lists" , name="Films" , kind="keep" )
        self.assertEqual( status , 200 , made )
        name = made[ "playlist" ][ "id" ]
        status , reply = self.send( self.client , f"/api/lists/{name}/items/add" , videos=[ { "link": each } for each in videos ] )
        self.assertEqual( status , 200 , reply )
        self.assertEqual( self.send( self.client , f"/api/title-settings/playlists/{name}" , mode=mode )[ 0 ] , 200 )
        return name

    def run_job( self ) -> None:
        _ , error = self.finder.run()
        self.assertEqual( error , "" )

    def shown( self , name: str ) -> dict[ str , Any ]:
        return { item[ "video" ][ "id" ]: item[ "video" ] for item in self.get( self.client , f"/api/lists/{name}" )[ 1 ][ "items" ] }


class JobTests( TitlesTestCase ):
    def test_a_sure_title_is_shown_with_its_links( self ) -> None:
        self.video( "vvvvvvvvvv1" , "Hot Saturday 1932 Full Movie" )
        name = self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        video = self.shown( name )[ "vvvvvvvvvv1" ]
        self.assertEqual( video[ "title" ] , "1932 - Hot Saturday" )
        real = video[ "real" ]
        self.assertEqual( ( real[ "youtube_title" ] , real[ "by" ] ) , ( "Hot Saturday 1932 Full Movie" , "text" ) )
        self.assertEqual( real[ "parents_guide" ] , "https://www.imdb.com/title/tt0023028/parentalguide" )
        self.assertEqual( ( real[ "apple_tv" ] , real[ "wikipedia" ] ) , ( "https://tv.apple.com/us/movie/umc.cmc.abcdefghij1234567890" , "https://en.wikipedia.org/wiki/Hot_Saturday" ) )

    def test_wikidata_is_left_alone_after_a_refusal( self ) -> None:
        self.video( "vvvvvvvvvv1" , "Hot Saturday 1932 Full Movie" )
        name = self.playlist( "vvvvvvvvvv1" )
        with mock.patch.object( apple_tv , "lookup" , side_effect=net.NetError( "no" , 429 ) ) as asked:
            self.run_job()
            self.run_job()
            self.assertEqual( asked.call_count , 1 )
        self.finder._apple_after = 0.0
        self.run_job()
        self.assertTrue( self.shown( name )[ "vvvvvvvvvv1" ][ "real" ][ "apple_tv" ] )

    def test_off_shows_youtubes_title( self ) -> None:
        self.video( "vvvvvvvvvv1" , "Hot Saturday 1932 Full Movie" )
        name = self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        self.send( self.client , f"/api/title-settings/playlists/{name}" , mode="off" )
        video = self.shown( name )[ "vvvvvvvvvv1" ]
        self.assertEqual( ( video[ "title" ] , video[ "real" ] ) , ( "Hot Saturday 1932 Full Movie" , None ) )
        self.assertEqual( job.wanted( self.store ) , {} )

    def test_an_unsure_one_waits_for_review( self ) -> None:
        self.video( "vvvvvvvvvv1" , "Hot Saturday" , "" , 3000 )
        name = self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        self.assertEqual( self.shown( name )[ "vvvvvvvvvv1" ][ "title" ] , "Hot Saturday" )
        status , reply = self.get( self.client , "/api/titles?show=review" )
        self.assertEqual( ( status , reply[ "review" ] , reply[ "titles" ][ 0 ][ "title" ] ) , ( 200 , 1 , "1932 - Hot Saturday" ) )
        status , reply = self.send( self.client , "/api/titles/vvvvvvvvvv1" , use="found" )
        self.assertEqual( ( status , reply[ "title" ][ "status" ] , reply[ "title" ][ "video" ][ "title" ] ) , ( 200 , "yours" , "1932 - Hot Saturday" ) )

    def test_nothing_is_looked_up_twice( self ) -> None:
        self.video( "vvvvvvvvvv1" , "Something nobody knows" )
        self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        count = len( self.databases.asked )
        self.run_job()
        self.assertEqual( len( self.databases.asked ) , count )

    def test_a_database_that_was_down_is_asked_again( self ) -> None:
        self.databases.down = True
        self.video( "vvvvvvvvvv1" , "Hot Saturday 1932 Full Movie" )
        self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        record = store.found_for( self.store , [ "vvvvvvvvvv1" ] )[ "vvvvvvvvvv1" ]
        self.assertTrue( record[ "next_at" ] )
        self.databases.down = False
        store.save_found( self.store , { **record , "next_at": to_iso( utc_now() ) } )
        self.run_job()
        self.assertEqual( store.found_for( self.store , [ "vvvvvvvvvv1" ] )[ "vvvvvvvvvv1" ][ "status" ] , "sure" )

    def test_which_answers_of_older_rules_are_looked_at_again( self ) -> None:
        film = { "rules": 0 , "status": "sure" , "by": "text" , "season": 0 , "number": 0 }
        self.assertFalse( job.outdated( film ) )
        self.assertTrue( job.outdated( { **film , "status": "unsure" } ) )
        self.assertTrue( job.outdated( { **film , "season": 1 , "number": 1 } ) )
        self.assertFalse( job.outdated( { **film , "season": 1 , "number": 1 , "by": "ai" } ) )
        self.assertTrue( job.outdated( { **film , "by": "ai" } ) )
        self.assertFalse( job.outdated( { **film , "status": "unsure" , "rules": job.RULES } ) )

    def test_a_new_film_database_gives_the_unsure_another_go( self ) -> None:
        self.databases.films = ( replace( HOT , minutes=0 ) , )
        self.video( "vvvvvvvvvv1" , "Hot Saturday" )
        self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        self.assertEqual( store.found_for( self.store , [ "vvvvvvvvvv1" ] )[ "vvvvvvvvvv1" ][ "status" ] , "unsure" )
        store.set_settings( self.control , {} , { "omdb": "k" } )
        self.databases.films = ( HOT , )
        self.run_job()
        self.assertEqual( store.found_for( self.store , [ "vvvvvvvvvv1" ] )[ "vvvvvvvvvv1" ][ "status" ] , "sure" )
        count = len( self.databases.asked )
        self.run_job()
        self.assertEqual( len( self.databases.asked ) , count )

    def test_the_comments_are_read_when_there_is_a_key( self ) -> None:
        self.video( "vvvvvvvvvv1" , "BARBARA STANWYCK: She inspired him" , "With Ralph Graves" )
        self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        self.assertEqual( store.found_for( self.store , [ "vvvvvvvvvv1" ] )[ "vvvvvvvvvv1" ][ "status" ] , "none" )
        store.set_settings( self.control , {} , { "youtube": "k" } )
        with mock.patch.object( comments , "fetch" , lambda key , video: [ "The movie is called Ladies of Leisure (1930)" ] ):
            self.run_job()
        record = store.found_for( self.store , [ "vvvvvvvvvv1" ] )[ "vvvvvvvvvv1" ]
        self.assertEqual( ( record[ "status" ] , record[ "name" ] , record[ "by" ] ) , ( "sure" , "Ladies of Leisure" , "comments" ) )


class AskedTestCase( TitlesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        store.set_settings( self.control , {} , { "claude": "k" } )
        self.asked: list[ agent.Helper ] = []
        self.told = agent.Said( "Ladies of Leisure" , 1930 , confident=True , reason="Stanwyck poses for a painter." )

        def ask( helper: agent.Helper , *_: Any ) -> agent.Said:
            self.asked.append( helper )
            return self.told

        patch = mock.patch.object( agent , "ask" , ask )
        patch.start()
        self.addCleanup( patch.stop )

    def status( self , video: str = "vvvvvvvvvv1" ) -> tuple[ str , str ]:
        record = store.found_for( self.store , [ video ] )[ video ]
        return record[ "status" ] , record[ "name" ]


class AskingTests( AskedTestCase ):
    def test_another_film_of_the_name_is_not_taken( self ) -> None:
        early , late = Film( "Jungle Book" , 1942 , imdb_id="tt0034928" , minutes=104 ) , Film( "The Jungle Book" , 2016 , imdb_id="tt3040964" , minutes=106 )
        for films , told , wanted in (
            ( ( early , late ) , 1942 , ( "sure" , 1942 ) ) , ( ( late , ) , 1942 , ( "unsure" , 1942 ) ) , ( ( late , ) , 0 , ( "unsure" , 2016 ) ) ,
        ):
            self.databases.films = films
            self.told = agent.Said( "Jungle Book" , told , confident=True )
            answer = self.app.state.titles._checked( self.told , "Jungle Book" , "" , 105 * 60 , self.databases )
            self.assertEqual( ( "sure" if answer.sure else "unsure" , answer.film.year ) , wanted )

    def test_it_is_asked_only_when_the_rest_is_not_enough( self ) -> None:
        self.video( "vvvvvvvvvv1" , "BARBARA STANWYCK: She inspired him" , "With Ralph Graves" )
        self.video( "vvvvvvvvvv2" , "Hot Saturday 1932 Full Movie" )
        self.playlist( "vvvvvvvvvv1" , "vvvvvvvvvv2" )
        self.run_job()
        self.assertEqual( ( len( self.asked ) , self.status() , self.status( "vvvvvvvvvv2" ) ) , ( 1 , ( "sure" , "Ladies of Leisure" ) , ( "sure" , "Hot Saturday" ) ) )
        self.run_job()
        self.assertEqual( len( self.asked ) , 1 )

    def test_it_waits_once_for_a_database_that_is_down( self ) -> None:
        self.databases.down = True
        self.video( "vvvvvvvvvv1" , "BARBARA STANWYCK: She inspired him" , "With Ralph Graves" )
        self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        self.assertEqual( len( self.asked ) , 0 )
        record = store.found_for( self.store , [ "vvvvvvvvvv1" ] )[ "vvvvvvvvvv1" ]
        store.save_found( self.store , { **record , "next_at": to_iso( utc_now() ) } )
        self.run_job()
        self.assertEqual( len( self.asked ) , 1 )

    def test_an_answer_no_database_has_is_for_review( self ) -> None:
        self.told = agent.Said( "A Film That Is Not There" , 1940 , confident=True )
        self.video( "vvvvvvvvvv1" , "A tale of love" )
        self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        self.assertEqual( self.status() , ( "unsure" , "A Film That Is Not There" ) )

    def test_only_finished_ones( self ) -> None:
        store.set_settings( self.control , { "ai_when": "finished" } , {} )
        self.video( "vvvvvvvvvv1" , "BARBARA STANWYCK: She inspired him" , "With Ralph Graves" , 1000 )
        self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        self.assertEqual( self.asked , [] )
        watched.add( self.store , self.user.id , [ watched.Report( video_id="vvvvvvvvvv1" , run="r" , duration=1000 , seconds=950 , parts=[ ( 0 , 950 ) ] ) ] )
        self.run_job()
        self.assertEqual( len( self.asked ) , 1 )

    def test_the_days_limit( self ) -> None:
        store.set_settings( self.control , { "per_day": 1 } , {} )
        self.video( "vvvvvvvvvv1" , "One tale" )
        self.video( "vvvvvvvvvv2" , "Another tale" )
        self.playlist( "vvvvvvvvvv1" , "vvvvvvvvvv2" )
        self.run_job()
        self.run_job()
        self.assertEqual( len( self.asked ) , 1 )

    def test_everybodys_own_words_reach_it( self ) -> None:
        store.set_settings( self.control , { "instructions": "Owner words." } , {} )
        self.send( self.client , "/api/title-settings" , instructions="My words." )
        self.video( "vvvvvvvvvv1" , "One tale" )
        self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        self.assertEqual( self.asked[ 0 ].instructions , "Owner words.\nMy words." )


class OwnSettingsTests( AskedTestCase ):
    """A person has the owner's keys and settings until they set their own."""

    def own( self , **values: Any ) -> dict[ str , Any ]:
        status , reply = self.send( self.client , "/api/title-settings" , **values )
        self.assertEqual( status , 200 , reply )
        return reply

    def own_key( self , name: str , **values: Any ) -> dict[ str , Any ]:
        status , reply = self.send( self.client , f"/api/title-settings/keys/{name}" , **values )
        self.assertEqual( status , 200 , reply )
        return { each[ "name" ]: each for each in reply[ "keys" ] }[ name ]

    def mine( self ) -> setup.Setup:
        return setup.of_person( self.control , self.store , self.user.id )

    def test_everything_is_the_owners_at_first( self ) -> None:
        store.set_settings( self.control , { "claude_model": "claude-opus-9" , "claude_effort": "low" , "steps": 5 } , {} )
        found = self.get( self.client , "/api/title-settings" )[ 1 ]
        self.assertEqual( ( found[ "own" ] , found[ "asks" ] , found[ "own_ai_key" ] , found[ "settings" ][ "steps" ] ) , ( [] , "claude" , False , 5 ) )
        claude = found[ "keys" ][ 0 ]
        self.assertEqual( ( claude[ "is_set" ] , claude[ "shared" ] , claude[ "asks_model" ] , claude[ "model" ] ) , ( False , True , "claude-opus-9" , None ) )
        helper = self.mine().helper( [] )
        self.assertEqual( ( helper.key , helper.model , helper.effort , helper.steps ) , ( "k" , "claude-opus-9" , "low" , 5 ) )

    def test_the_owners_key_is_asked_the_owners_way( self ) -> None:
        self.own( steps=20 , per_day=5000 )
        self.own_key( "claude" , model="claude-fable-5-2" , effort="max" , length=64000 )
        helper = self.mine().helper( [] )
        self.assertEqual( ( helper.key , helper.model , helper.effort , helper.length , helper.steps ) , ( "k" , ai.MODELS[ "claude" ] , "" , 0 , 8 ) )

    def test_an_own_key_and_back( self ) -> None:
        self.listed[ "openai" ] = [ { "id": "gpt-7-sol" , "created": 2 } , { "id": "gpt-7-astra" , "created": 3 } ]
        store.set_settings( self.control , { "openai_effort": "low" } , { "openai": "owners" } )
        row = self.own_key( "openai" , key="my-key" )
        self.assertEqual( ( row[ "is_set" ] , row[ "asks_model" ] , [ each[ "id" ] for each in row[ "models" ] ] ) , ( True , "gpt-7-sol" , [ "gpt-7-astra" , "gpt-7-sol" ] ) )
        self.assertNotIn( "my-key" , json.dumps( self.get( self.client , "/api/title-settings" )[ 1 ] ) + json.dumps( self.store.get( BUCKET_TITLE_PEOPLE , self.user.id ) ) )
        helper = self.mine().helper( [] )
        self.assertEqual( ( helper.service , helper.key , helper.model , helper.effort ) , ( "openai" , "my-key" , "gpt-7-sol" , "low" ) )
        self.assertEqual( self.own_key( "openai" , model="gpt-7-astra" , effort="" )[ "effort" ] , "" )
        helper = self.mine().helper( [] )
        self.assertEqual( ( helper.model , helper.effort ) , ( "gpt-7-astra" , "" ) )
        self.assertEqual( self.own( inherit=[ "openai_model" , "openai_effort" ] )[ "own" ] , [] )
        self.own_key( "openai" , key="" )
        helper = self.mine().helper( [] )
        self.assertEqual( ( helper.service , helper.key ) , ( "claude" , "k" ) )

    def test_an_own_key_has_its_own_limit_and_hears_only_its_owner( self ) -> None:
        bob = users.create_user( self.store , "Bob" , users.ROLE_USER )
        store.set_instructions( self.store , bob.id , "Bob's words." )
        store.set_settings( self.control , { "per_day": 0 , "instructions": "Owner words." } , {} )
        self.own( per_day=1 , instructions="My words." )
        self.own_key( "claude" , key="my-key" )
        self.video( "vvvvvvvvvv1" , "One tale" )
        self.video( "vvvvvvvvvv2" , "Another tale" )
        self.playlist( "vvvvvvvvvv1" , "vvvvvvvvvv2" )
        with mock.patch.object( job , "wanted" , lambda _: { video: job.Want( video , { self.user.id , bob.id } ) for video in ( "vvvvvvvvvv1" , "vvvvvvvvvv2" ) } ):
            self.run_job()
            self.run_job()
        self.assertEqual( [ ( each.key , each.instructions ) for each in self.asked ] , [ ( "my-key" , "Owner words.\nMy words." ) ] )
        self.assertEqual( ( store.used_today( self.control )[ "lookups" ] , store.used_today( self.store , self.user.id )[ "lookups" ] ) , ( 0 , 1 ) )

    def test_nobodys_key_is_used_for_anothers_video( self ) -> None:
        store.set_settings( self.control , {} , { "claude": "" } )
        bob = users.create_user( self.store , "Bob" , users.ROLE_USER )
        store.set_personal( self.store , bob.id , {} , (), { "claude": "bobs" } )
        self.video( "vvvvvvvvvv1" , "One tale" )
        self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        self.assertEqual( self.asked , [] )

    def test_off_for_one_person( self ) -> None:
        self.assertFalse( self.own( ai_when="off" )[ "ai" ] )
        self.video( "vvvvvvvvvv1" , "One tale" )
        self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        self.assertEqual( self.asked , [] )

    def test_the_title_format_is_ones_own( self ) -> None:
        self.video( "vvvvvvvvvv1" , "Hot Saturday 1932 Full Movie" )
        name = self.playlist( "vvvvvvvvvv1" )
        self.run_job()
        self.assertEqual( self.shown( name )[ "vvvvvvvvvv1" ][ "title" ] , "1932 - Hot Saturday" )
        self.own( format="plain" )
        self.assertEqual( self.shown( name )[ "vvvvvvvvvv1" ][ "title" ] , "Hot Saturday" )

    def test_a_model_picked_by_itself_that_fails_is_passed_over( self ) -> None:
        self.listed[ "claude" ] = [ { "id": "claude-opus-7" } , { "id": "claude-opus-6" } ]
        asked: list[ str ] = []

        def ask( helper: agent.Helper , *_: Any ) -> agent.Said:
            asked.append( helper.model )
            if helper.model == "claude-opus-7":
                raise ai.AiError( "status 400" , 400 )
            return self.told

        self.video( "vvvvvvvvvv1" , "BARBARA STANWYCK: She inspired him" , "With Ralph Graves" )
        self.playlist( "vvvvvvvvvv1" )
        with mock.patch.object( agent , "ask" , ask ):
            self.run_job()
            self.run_job()
        self.assertEqual( asked , [ "claude-opus-7" , "claude-opus-6" ] )

    def test_what_cannot_be_set( self ) -> None:
        for values in ( { "per_day": 9999 } , { "steps": 1 } , { "service": "other" } , { "inherit": [ "claude_key" ] } ):
            self.assertEqual( self.send( self.client , "/api/title-settings" , **values )[ 0 ] , 400 , values )
        for values in ( { "length": 5 } , { "effort": "huge" } , { "model": "a b" } ):
            self.assertEqual( self.send( self.client , "/api/title-settings/keys/claude" , **values )[ 0 ] , 400 , values )

    def test_settings_travel_without_the_keys( self ) -> None:
        self.own( steps=4 )
        self.own_key( "claude" , key="my-key" , effort="high" )
        lines: list[ dict[ str , Any ] ] = []
        with self.store.reading() as tx:
            parts.export_titles( tx , self.user , mock.Mock( write=lines.append ) )
        self.assertEqual( lines , [ { "settings": { "steps": 4 , "claude_effort": "high" } } ] )
        bob = users.create_user( self.store , "Bob" , users.ROLE_USER )
        with self.store.transaction() as tx:
            parts.import_titles( tx , bob , [ { "settings": { "steps": 4 , "claude_effort": "huge" , "claude_key": "x" } } ] , mock.Mock() , mock.Mock() )
        self.assertEqual( store.person( self.store , bob.id )[ "settings" ] , { "steps": 4 } )


class ByHandTests( TitlesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.video( "vvvvvvvvvv1" , "A tale of love" )
        self.name = self.playlist( "vvvvvvvvvv1" )

    def test_a_typed_title_gets_its_official_name( self ) -> None:
        status , reply = self.send( self.client , "/api/titles/vvvvvvvvvv1" , use="typed" , title="hot saturday" )
        self.assertEqual( ( status , reply[ "title" ][ "video" ][ "title" ] , reply[ "choices" ] ) , ( 200 , "1932 - Hot Saturday" , [] ) )
        self.assertEqual( reply[ "title" ][ "video" ][ "real" ][ "by" ] , "you" )
        self.run_job()
        self.assertTrue( self.shown( self.name )[ "vvvvvvvvvv1" ][ "real" ][ "apple_tv" ] )
        self.assertEqual( self.shown( self.name )[ "vvvvvvvvvv1" ][ "title" ] , "1932 - Hot Saturday" )

    def test_several_films_of_one_name( self ) -> None:
        _ , reply = self.send( self.client , "/api/titles/vvvvvvvvvv1" , use="typed" , title="Holiday" )
        self.assertEqual( { each[ "year" ] for each in reply[ "choices" ] } , { 1930 , 1938 } )
        self.assertEqual( reply[ "title" ][ "video" ][ "title" ] , "A tale of love" )
        _ , reply = self.send( self.client , "/api/titles/vvvvvvvvvv1" , use="typed" , title="tt0030241" )
        self.assertEqual( reply[ "title" ][ "video" ][ "title" ] , "1938 - Holiday" )
        _ , reply = self.send( self.client , "/api/titles/vvvvvvvvvv1" , use="typed" , title="Holiday 1930" )
        self.assertEqual( reply[ "title" ][ "video" ][ "title" ] , "1930 - Holiday" )
        _ , reply = self.send( self.client , "/api/titles/vvvvvvvvvv1" , use="typed" , title="1938 - Holiday" )
        self.assertEqual( reply[ "title" ][ "video" ][ "title" ] , "1938 - Holiday" )
        _ , reply = self.send( self.client , "/api/titles/vvvvvvvvvv1" , use="typed" , title="Holiday - 1930" )
        self.assertEqual( reply[ "title" ][ "video" ][ "title" ] , "1930 - Holiday" )

    def test_one_film_is_asked_about_when_a_database_was_down( self ) -> None:
        databases = FakeDatabases( HOT )

        def down( name: str , year: int = 0 , trouble: list[ str ] | None = None ) -> list[ Film ]:
            if trouble is not None:
                trouble.append( "wikipedia: down" )
            return []

        with mock.patch.object( databases , "encyclopedia" , down ):
            self.assertEqual( [ each[ "name" ] for each in by_hand.look( "hot saturday" , databases ).choices ] , [ "Hot Saturday" ] )
            self.assertEqual( by_hand.look( "hot saturday 1932" , databases ).said[ "name" ] , "Hot Saturday" )

    def test_a_film_without_an_imdb_id_gets_it_by_name_and_year( self ) -> None:
        databases = lookup.Databases()
        plain = Film( "Holiday" , 1938 , MOVIE , "wikipedia" , ref="Holiday_(1938_film)" )
        with mock.patch.object( lookup , "imdb" , lambda words: [ HOLIDAY_1930 , HOLIDAY_1938 ] if words == "Holiday 1938" else [] ):
            self.assertEqual( databases.identified( plain ).imdb_id , "tt0030241" )

    def test_what_no_database_has_stays_as_typed( self ) -> None:
        for title , exact in ( ( "Grandma's Birthday 1994" , False ) , ( "Holiday" , True ) ):
            _ , reply = self.send( self.client , "/api/titles/vvvvvvvvvv1" , use="typed" , title=title , exact=exact )
            self.assertEqual( reply[ "title" ][ "video" ][ "title" ] , title )
            self.assertEqual( reply[ "title" ][ "video" ][ "real" ][ "imdb" ] , "" )

    def test_youtubes_title_and_back( self ) -> None:
        self.video( "vvvvvvvvvv2" , "Hot Saturday 1932 Full Movie" )
        name = self.playlist( "vvvvvvvvvv2" )
        self.run_job()
        self.send( self.client , "/api/titles/vvvvvvvvvv2" , use="youtube" )
        self.assertEqual( self.shown( name )[ "vvvvvvvvvv2" ][ "title" ] , "Hot Saturday 1932 Full Movie" )
        self.send( self.client , "/api/titles/vvvvvvvvvv2" , use="app" )
        self.assertEqual( self.shown( name )[ "vvvvvvvvvv2" ][ "title" ] , "1932 - Hot Saturday" )

    def test_it_is_only_for_that_person( self ) -> None:
        self.send( self.client , "/api/titles/vvvvvvvvvv1" , use="typed" , title="hot saturday" )
        other = users.create_user( self.store , "Bea" , users.ROLE_USER )
        self.assertEqual( store.shown_for( self.store , other.id , [ "vvvvvvvvvv1" ] ) , {} )

    def test_it_travels_with_the_account( self ) -> None:
        self.send( self.client , "/api/titles/vvvvvvvvvv1" , use="typed" , title="hot saturday" )
        other = users.create_user( self.store , "Bea" , users.ROLE_USER )
        lines: list[ dict[ str , Any ] ] = []
        out = mock.Mock( write=lines.append )
        with self.store.transaction() as tx:
            parts.export_titles( tx , self.user , out )
            parts.import_titles( tx , other , lines , IDMap() , CopyOptions() )
        self.assertEqual( store.shown_for( self.store , other.id , [ "vvvvvvvvvv1" ] )[ "vvvvvvvvvv1" ][ "imdb_id" ] , "tt0023028" )
        self.assertEqual( parts._own_title( { "name": "X" , "at": to_iso( utc_now() ) , "imdb_id": "\"><script>" , "apple": "movie/../../x" } )[ "imdb_id" ] , "" )


class TrackerTests( TitlesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.tracker = Tracker()
        self.addCleanup( self.tracker.close )
        self.video( "vvvvvvvvvv1" , "Hot Saturday 1932 Full Movie" )
        self.playlist( "vvvvvvvvvv1" )
        media_tracker.set_connection( self.store , self.user.id , self.tracker.url , "tracker-key" , True )

    def finish( self , video: str = "vvvvvvvvvv1" , seconds: int = 4400 ) -> None:
        watched.add( self.store , self.user.id , [ watched.Report( video_id=video , run="r" , duration=seconds , seconds=seconds , parts=[ ( 0 , seconds * 0.95 ) ] ) ] )
        job.finished_now( self.store , self.user.id , { video } )

    def send_now( self ) -> None:
        media_tracker.send_due( self.store , allow_private=True )

    def state( self , video: str = "vvvvvvvvvv1" ) -> str:
        return next( ( row[ "state" ] for row in media_tracker.outbox( self.store , self.user.id ) if row[ "video" ] == video ) , "" )

    def test_a_finished_film_is_marked_once( self ) -> None:
        self.run_job()
        self.finish()
        self.finish()
        self.send_now()
        self.send_now()
        self.assertEqual( [ path for path , _ in self.tracker.posts ] , [ "/api/state/t1" ] )
        self.assertEqual( self.tracker.posts[ 0 ][ 1 ][ "set" ][ "status" ] , "watched" )
        self.assertEqual( self.state() , "sent" )

    def test_it_waits_for_the_title( self ) -> None:
        self.finish()
        self.send_now()
        self.assertEqual( ( self.tracker.posts , self.state() ) , ( [] , "waiting" ) )
        store.set_own( self.store , self.user.id , "vvvvvvvvvv1" , by_hand.record_of( HOT ) )
        self.send_now()
        self.assertEqual( self.state() , "sent" )

    def test_half_watched_is_not_finished( self ) -> None:
        watched.add( self.store , self.user.id , [ watched.Report( video_id="vvvvvvvvvv1" , run="r" , duration=4400 , seconds=2000 , parts=[ ( 0 , 2000 ) ] ) ] )
        job.finished_now( self.store , self.user.id , { "vvvvvvvvvv1" } )
        self.assertEqual( self.state() , "" )

    def test_undo_puts_back_what_it_was( self ) -> None:
        self.run_job()
        self.finish()
        self.send_now()
        media_tracker.undo( self.store , self.user.id , "vvvvvvvvvv1" , allow_private=True )
        self.assertEqual( self.tracker.posts[ -1 ] , ( "/api/state/t1" , { "set": { "status": "queue" , "watched_at": None } } ) )
        self.assertEqual( self.state() , "undone" )

    def test_not_in_the_library_or_watched_already( self ) -> None:
        self.run_job()
        self.tracker.titles[ 0 ][ "my_state" ] = { "status": "watched" }
        self.finish()
        self.send_now()
        self.assertEqual( ( self.state() , self.tracker.posts ) , ( "already" , [] ) )
        self.store.delete( BUCKET_MEDIA_OUTBOX , f"{self.user.id}:vvvvvvvvvv1" )
        self.tracker.titles.pop( 0 )
        self.finish()
        self.send_now()
        self.assertEqual( ( self.state() , self.tracker.posts ) , ( "missing" , [] ) )

    def test_one_that_is_down_is_tried_again( self ) -> None:
        self.run_job()
        self.tracker.status = 503
        self.finish()
        self.send_now()
        self.assertEqual( self.state() , "waiting" )
        self.tracker.status = 200
        self.store.update_value( BUCKET_MEDIA_OUTBOX , f"{self.user.id}:vvvvvvvvvv1" , lambda row: row.update( next_at=to_iso( utc_now() ) ) )
        self.send_now()
        self.assertEqual( self.state() , "sent" )

    def episode( self ) -> None:
        self.video( "eeeeeeeeee1" , "Petticoat Junction S3 E14" , "" , 1500 )
        store.set_own( self.store , self.user.id , "eeeeeeeeee1" , by_hand.record_of( SHOW_FILM , 3 , 14 , "The Good Luck Ring" ) )
        self.finish( "eeeeeeeeee1" , 1500 )
        self.send_now()

    def test_an_episode_is_marked_and_its_show_is_not( self ) -> None:
        self.episode()
        path , body = self.tracker.posts[ 0 ]
        self.assertEqual( ( len( self.tracker.posts ) , path , body[ "season" ] , body[ "episode" ] , body[ "watched" ] ) , ( 1 , "/api/state/t2/episodes" , 3 , 14 , True ) )
        self.assertEqual( self.state( "eeeeeeeeee1" ) , "sent" )
        media_tracker.undo( self.store , self.user.id , "eeeeeeeeee1" , allow_private=True )
        self.assertEqual( self.tracker.episodes , {} )

    def test_an_episode_waits_for_a_media_tracker_that_knows_them( self ) -> None:
        self.tracker.features = []
        self.episode()
        self.assertEqual( ( self.state( "eeeeeeeeee1" ) , self.tracker.posts ) , ( "held" , [] ) )
        self.tracker.features = [ "episodes" ]
        self.store.update_value( BUCKET_MEDIA_OUTBOX , f"{self.user.id}:eeeeeeeeee1" , lambda row: row.update( next_at=to_iso( utc_now() ) ) )
        self.send_now()
        self.assertEqual( self.state( "eeeeeeeeee1" ) , "sent" )

    def test_the_key_is_never_answered( self ) -> None:
        status , reply = self.get( self.client , "/api/media-tracker" )
        self.assertEqual( ( status , reply[ "key_set" ] ) , ( 200 , True ) )
        self.assertNotIn( "tracker-key" , json.dumps( reply ) )
        self.assertNotIn( "tracker-key" , json.dumps( self.store.get( BUCKET_MEDIA_TRACKERS , self.user.id ) ) )

    def test_another_address_needs_its_own_key( self ) -> None:
        status , _ = self.send( self.client , "/api/media-tracker" , url="https://other.example.com" )
        self.assertEqual( status , 400 )


class OwnerTests( TitlesTestCase ):
    def test_keys_are_sealed_and_survive_a_new_secret( self ) -> None:
        store.set_settings( self.control , {} , { "claude": "claude-key" , "tmdb": "tmdb-key" } )
        record = self.control.get( BUCKET_TITLE_SETTINGS , store.OWNER )
        self.assertNotIn( "claude-key" , json.dumps( record ) )
        self.assertEqual( store.key_of( self.control , "claude" ) , "claude-key" )
        self.assertEqual( set( SEALED_FIELDS[ BUCKET_TITLE_SETTINGS ] ) , { name + "_key" for name in store.KEYS } )
        self.assertEqual( SEALED_FIELDS[ BUCKET_TITLE_PEOPLE ] , SEALED_FIELDS[ BUCKET_TITLE_SETTINGS ] )
        new = "ab" * 32
        rekey_record( self.control.root , new )( BUCKET_TITLE_SETTINGS , record )
        self.assertEqual( encryption.xchacha_decrypt_string( encryption.subkey( new , encryption.PURPOSE_TITLES ) , record[ "tmdb_key" ] ) , "tmdb-key" )

    def test_only_the_owner_sees_the_settings( self ) -> None:
        self.assertEqual( self.get( self.client , "/api/owner/titles" )[ 0 ] , 404 )

    def test_the_keys_of_a_media_tracker_are_taken_over( self ) -> None:
        text = "providers:\n  tmdb_api_key: tmdb-1\n  omdb_api_key: omdb-1\n"
        with mock.patch( "sys.stdin" , io.StringIO( text ) ) , mock.patch( "sys.stdout" , io.StringIO() ) as said:
            manage.command_import_title_keys( self.app.state.instances , None , None )  # type: ignore[arg-type]
        self.assertEqual( ( store.key_of( self.control , "tmdb" ) , store.key_of( self.control , "omdb" ) ) , ( "tmdb-1" , "omdb-1" ) )
        self.assertNotIn( "tmdb-1" , said.getvalue() )

    def test_ai_keys_are_taken_over( self ) -> None:
        def take( text: str ) -> str:
            with mock.patch( "sys.stdin" , io.StringIO( text ) ) , mock.patch( "sys.stdout" , io.StringIO() ) as said:
                manage.command_import_ai_keys( self.app.state.instances , None , None )  # type: ignore[arg-type]
            return said.getvalue()

        said = take( '{"openai": "openai-key-1", "gemini": "gemini-key-1", "fal": "fal-key-1"}' )
        self.assertEqual( ( store.key_of( self.control , "openai" ) , store.key_of( self.control , "gemini" ) , store.key_of( self.control , "claude" ) ) , ( "openai-key-1" , "gemini-key-1" , "" ) )
        self.assertNotIn( "key-1" , said )
        for wrong in ( "" , "[]" , "{}" , '{"openai": "a b"}' ):
            with self.assertRaises( manage.ManageError ):
                take( wrong )


if __name__ == "__main__":
    unittest.main()

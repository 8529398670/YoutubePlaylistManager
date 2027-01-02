"""Never losing a place: what the player's reports leave behind, whatever was
scrubbed, sent twice, sent late or played on another device."""
from __future__ import annotations

import time
import unittest
from typing import Any

from app.library import history , parts , places , player , volumes , watched
from app.models import api_keys , users
from app.models.user_data import CopyOptions , IDMap
from app.tests.route_support import RoutesTestCase

NOW = 1_800_000_000.0


def stretch( n: int , start: float , end: float , at: float = 0 , run: str = "run-1" , meant: bool = False , **more: Any ) -> places.Stretch:
    return { "run": run , "n": n , "start": start , "end": end , "at": NOW + at , "until": NOW + at + end - start , "device": "iPad" , "meant": meant , **more }


class SpotTest( unittest.TestCase ):
    def test_it_follows_steady_play( self ) -> None:
        self.assertEqual( places.settled( [] ) , 0 )
        self.assertEqual( places.settled( [ stretch( 0 , 0 , 5 ) ] ) , 5 )
        self.assertEqual( places.settled( [ stretch( 0 , 0 , 5 ) , stretch( 1 , 6 , 9 , at=100 ) ] ) , 9 )

    def test_a_slip_of_the_finger_does_not_move_it( self ) -> None:
        slip = [ stretch( 0 , 0 , 600 ) , stretch( 1 , 3000 , 3010 , at=601 ) ]
        self.assertEqual( places.settled( slip ) , 600 )
        self.assertEqual( places.settled( [ *slip , stretch( 2 , 200 , 204 , at=620 ) , stretch( 3 , 599 , 602 , at=630 ) ] ) , 602 )

    def test_a_jump_that_plays_on_or_was_a_button_moves_it( self ) -> None:
        self.assertEqual( places.settled( [ stretch( 0 , 0 , 600 ) , stretch( 1 , 3000 , 3025 , at=601 ) ] ) , 3025 )
        self.assertEqual( places.settled( [ stretch( 0 , 0 , 600 ) , stretch( 1 , 585 , 588 , at=601 , meant=True ) ] ) , 588 )

    def test_the_last_device_to_play_counts( self ) -> None:
        self.assertEqual( places.settled( [ stretch( 0 , 900 , 1000 , at=5000 , run="phone" ) , stretch( 0 , 0 , 300 , run="tablet" ) ] ) , 1000 )

    def test_the_trail_has_each_place_that_was_left( self ) -> None:
        played = [ stretch( 0 , 0 , 600 ) , stretch( 1 , 3000 , 3010 , at=601 ) , stretch( 2 , 200 , 200.5 , at=620 ) , stretch( 3 , 600 , 700 , at=630 ) ]
        self.assertEqual( [ each[ "end" ] for each in places.trail( played ) ] , [ 700 , 3010 ] )

    def test_trimming_keeps_the_spot( self ) -> None:
        jumps = [ stretch( n + 1 , n * 50 , n * 50 + 4 , at=1000 + n * 10 ) for n in range( places.MAX_STRETCHES + 40 ) ]
        # Nothing here goes on from 25 seconds, so that is where the spot stays.
        jumps = [ each for each in jumps if abs( each[ "start" ] - 25 ) > places.JOIN_SECONDS ]
        kept = places._trimmed( [ stretch( 0 , 0 , 25 ) , *jumps ] )
        self.assertLessEqual( len( kept ) , places.MAX_STRETCHES )
        self.assertEqual( places.settled( kept ) , 25 )


class PlacesRouteTest( RoutesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.key , _ = api_keys.issue_api_key( self.store , self.user.id , "Player" , users.ROLE_USER , 3600 )
        self.at = time.time() - 10_000

    def send( self , *stretches: tuple[ Any , ... ] , run: str = "run-00001" , expect: int = 200 , **changes: Any ) -> None:
        rows = [ { "n": n , "start": start , "end": end , "at": self.at + at , "until": self.at + at + end - start } for n , start , end , at in stretches ]
        body = { "video_id": "v1" , "run": run , "duration": 1000 , "seconds": sum( row[ "end" ] - row[ "start" ] for row in rows ) , "stretches": rows , "device": "iPad" , "day": "2026-12-29" , "title": "A video" , **changes }
        status , reply = self.call( "POST" , "/api/places" , key=self.key , body={ "reports": [ body ] } )
        self.assertEqual( status , expect , reply )

    def place( self , video: str = "v1" ) -> dict[ str , Any ]:
        status , reply = self.call( "GET" , f"/api/places/{video}" , key=self.key )
        self.assertEqual( status , 200 , reply )
        return reply

    def test_one_report_fills_places_progress_and_history( self ) -> None:
        self.send( ( 0 , 0 , 300 , 0 ) )
        self.assertEqual( ( self.place()[ "spot" ] , self.place()[ "trail" ][ 0 ][ "device" ] ) , ( 300 , "iPad" ) )
        self.assertEqual( watched.of_videos( self.store , self.user.id , [ "v1" ] )[ "v1" ].percent , 30 )
        ( day , entry ) , = history.entries( self.store , self.user.id )
        self.assertEqual( ( day , entry[ "title" ] , len( entry[ "plays" ] ) ) , ( "2026-12-29" , "A video" , 1 ) )

    def test_a_repeated_and_a_late_report_change_nothing( self ) -> None:
        self.send( ( 0 , 0 , 300 , 0 ) , ( 1 , 800 , 805 , 301 ) )
        before = self.place()
        self.send( ( 0 , 0 , 300 , 0 ) , ( 1 , 800 , 805 , 301 ) )
        self.send( ( 0 , 0 , 100 , 0 ) )
        self.assertEqual( self.place() , before )
        self.assertEqual( ( before[ "spot" ] , [ each[ "at" ] for each in before[ "trail" ] ] ) , ( 300 , [ 805 , 300 ] ) )
        self.assertEqual( watched.of_videos( self.store , self.user.id , [ "v1" ] )[ "v1" ].seconds , 305 )

    def test_the_end_counts_only_when_it_was_played_to( self ) -> None:
        self.send( ( 0 , 0 , 300 , 0 ) , ( 1 , 990 , 1000 , 301 ) )
        self.assertEqual( ( self.place()[ "spot" ] , self.place()[ "finished" ] ) , ( 300 , False ) )
        self.send( ( 0 , 300 , 999 , 400 ) , run="run-00002" )
        self.assertEqual( ( self.place()[ "spot" ] , self.place()[ "finished" ] ) , ( 0 , True ) )

    def test_a_clock_that_is_ahead_does_not_win( self ) -> None:
        self.send( ( 0 , 0 , 300 , 1_000_000 ) )
        self.assertLessEqual( places.of_video( self.store , self.user.id , "v1" ).last_at.timestamp() , time.time() )

    def test_a_video_only_youtube_knows_opens_near_its_place( self ) -> None:
        history.read_page( self.store , self.user.id , { "2026-12-28": [ { "video": "v2" , "duration": 200 } , { "video": "v3" , "duration": 200 } ] } )
        watched.estimate( self.store , self.user.id , { "v2": 40 , "v3": 100 } )
        self.assertEqual( ( self.place( "v2" )[ "spot" ] , self.place( "v2" )[ "guessed" ] ) , ( 80 , True ) )
        self.assertEqual( self.place( "v3" )[ "spot" ] , 0 )
        self.assertEqual( self.place( "never" )[ "spot" ] , 0 )

    def test_a_live_stream_has_history_but_no_place( self ) -> None:
        self.send( ( 0 , 9000 , 9100 , 0 ) , duration=0 )
        self.assertIsNone( places.of_video( self.store , self.user.id , "v1" ) )
        self.assertEqual( len( history.entries( self.store , self.user.id ) ) , 1 )

    def test_nobody_else_sees_it_and_clearing_removes_it( self ) -> None:
        self.send( ( 0 , 0 , 300 , 0 ) )
        _ , reply = self.call( "GET" , "/api/places/v1" , cookie=self.session( self.admin.id ) )
        self.assertEqual( reply[ "spot" ] , 0 )
        self.call( "POST" , "/api/watched/clear" , key=self.key , body={} )
        self.assertEqual( self.place()[ "spot" ] , 0 )

    def test_a_video_keeps_its_volume( self ) -> None:
        def put( expect: int = 200 , **values: Any ) -> None:
            status , reply = self.call( "POST" , "/api/volumes/v1" , key=self.key , body=values )
            self.assertEqual( status , expect , reply )

        def sound() -> tuple[ int , str ]:
            return self.place()[ "volume" ] , self.place()[ "effect" ]

        self.assertEqual( sound() , ( 100 , "" ) )
        put( volume=0 )
        self.assertEqual( sound() , ( 0 , "" ) )
        put( volume=40 )
        self.send( ( 0 , 0 , 300 , 0 ) )
        put( effect="off" )
        put( captions="on" )
        self.assertEqual( self.place()[ "captions" ] , "on" )
        self.assertEqual( sound() , ( 40 , "off" ) )
        self.assertEqual( self.place( "v2" )[ "volume" ] , 100 )
        put( volume=101 , expect=400 )
        put( effect="x" , expect=400 )
        self.assertEqual( volumes.of_video( self.store , self.admin.id , "v1" ) , volumes.Sound() )
        with self.store.transaction() as tx:
            for copied in ( 1 , 0 ):
                self.assertEqual( parts._copy_by_export( parts.export_volumes , parts.import_volumes )( tx , self.user , self.admin , IDMap() , CopyOptions() ).copied , copied )
        self.assertEqual( volumes.of_video( self.store , self.admin.id , "v1" ) , volumes.Sound( 40 , "off" , "on" ) )
        # An explicit 100 is the video's own, and beats a playlist's.
        put( volume=100 , effect="" , captions="" )
        self.assertEqual( ( sound() , self.place()[ "volume_set" ] ) , ( ( 100 , "" ) , True ) )
        put( volume=-1 )
        self.assertEqual( ( sound() , self.place()[ "volume_set" ] ) , ( ( 100 , "" ) , False ) )
        put( volume=-2 , expect=400 )
        self.store.delete( "users" , self.admin.id )
        self.assertEqual( ( volumes.sweep( self.store ) , volumes.sweep( self.store ) ) , ( 1 , 0 ) )

    def test_many_videos_get_their_sound_at_once_and_back( self ) -> None:
        def put( expect: int = 200 , **values: Any ) -> Any:
            status , reply = self.call( "POST" , "/api/volumes" , key=self.key , body=values )
            self.assertEqual( status , expect , reply )
            return reply.get( "before" )

        self.call( "POST" , "/api/volumes/v1" , key=self.key , body={ "volume": 20 , "captions": "on" } )
        before = put( videos=[ "v1" , "v2" ] , volume=37 , effect="voice" )
        self.assertEqual( before , [ { "video_id": "v1" , "volume": 20 , "effect": "" , "captions": "on" } , { "video_id": "v2" , "volume": -1 , "effect": "" , "captions": "" } ] )
        self.assertEqual( volumes.of_video( self.store , self.user.id , "v1" ) , volumes.Sound( 37 , "voice" , "on" ) )
        self.assertEqual( volumes.of_video( self.store , self.user.id , "v2" ) , volumes.Sound( 37 , "voice" ) )
        put( each=before )
        self.assertEqual( volumes.of_video( self.store , self.user.id , "v1" ) , volumes.Sound( 20 , "" , "on" ) )
        self.assertEqual( volumes.of_video( self.store , self.user.id , "v2" ) , volumes.Sound() )
        put( videos=[ "v1" , "v2" ] , volume=101 , expect=400 )
        put( videos=[ "v1" , "not a video" ] , volume=5 , expect=400 )
        self.assertEqual( volumes.of_video( self.store , self.user.id , "v1" ).volume , 20 )
        self.assertEqual( put( videos=[ f"m{n}" for n in range( 5000 ) ] , volume=50 )[ 0 ][ "volume" ] , -1 )
        self.assertEqual( put( volume=50 ) , [] )

    def test_an_older_export_calls_the_usual_volume_100( self ) -> None:
        lines = [ { "video": "v1" , "volume": 100 , "effect": "off" , "captions": "" } , { "video": "v2" , "volume": 40 , "effect": "" , "captions": "" } , { "video": "v3" , "level": 100 , "effect": "" , "captions": "" } ]
        with self.store.transaction() as tx:
            self.assertEqual( parts.import_volumes( tx , self.user , lines , IDMap() , CopyOptions() ).copied , 3 )
        self.assertEqual( [ volumes.of_video( self.store , self.user.id , video ).volume for video in ( "v1" , "v2" , "v3" ) ] , [ None , 40 , 100 ] )

    def test_the_player_has_settings_of_its_own( self ) -> None:
        def ask( method: str , body: Any = None , expect: int = 200 ) -> Any:
            status , reply = self.call( method , "/api/player" , key=self.key , body=body )
            self.assertEqual( status , expect , reply )
            return reply.get( "player" )

        usual = { "volume": "" , "captions": "" , "effect": "" , "buttons": "" , "design": "" , "fullscreen": "" , "history": "" , "together": "" , "notices": "" , "censor": "" }
        self.assertEqual( ask( "GET" ) , usual )
        ask( "POST" , { "captions": "off" } )
        self.assertEqual( ask( "POST" , { "buttons": "fold" } ) , { **usual , "captions": "off" , "buttons": "fold" } )
        ask( "POST" , { "captions": "x" } , 400 )
        for wrong in ( "101" , "-1" , "07" , "x" ):
            ask( "POST" , { "volume": wrong } , 400 )
        self.assertEqual( [ ask( "POST" , { "volume": level } )[ "volume" ] for level in ( "0" , "100" , "37" , "" ) ] , [ "0" , "100" , "37" , "" ] )
        self.assertEqual( ask( "POST" , { "history": "off" } )[ "history" ] , "off" )
        ask( "POST" , { "history": "" } )
        # A video keeps its own, and the settings stay beside it.
        self.call( "POST" , "/api/volumes/v1" , key=self.key , body={ "captions": "on" } )
        self.assertEqual( ask( "POST" , { "buttons": "" } ) , { **usual , "captions": "off" } )
        self.assertEqual( self.place()[ "captions" ] , "on" )
        self.assertEqual( player.of_person( self.store , self.admin.id ) , {} )
        with self.store.transaction() as tx:
            for copied in ( 2 , 0 ):
                self.assertEqual( parts._copy_by_export( parts.export_volumes , parts.import_volumes )( tx , self.user , self.admin , IDMap() , CopyOptions() ).copied , copied )
        self.assertEqual( player.of_person( self.store , self.admin.id ) , { "captions": "off" } )

    def test_places_of_a_deleted_account_go( self ) -> None:
        self.send( ( 0 , 0 , 300 , 0 ) )
        other = users.create_user( self.store , "Gone" , users.ROLE_USER )
        places.add( self.store , other.id , [ places.Report( "v1" , "run-9" , "" , 100 , [ stretch( 0 , 0 , 50 ) ] ) ] )
        self.store.delete( "users" , other.id )
        self.assertEqual( ( places.sweep( self.store ) , len( places.everything( self.store , self.user.id ) ) ) , ( 1 , 1 ) )

"""Schedules and queued playlists: lengths, times of day, what runs out, and
two devices that say the same thing."""
from __future__ import annotations

import unittest
from datetime import UTC , datetime , timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.lists import schedules
from app.lists import store as lists
from app.models import to_iso
from app.tests.test_lists import A , B , C , ListsTestCase

ZONE = ZoneInfo( "America/New_York" )


def local( hour: int , minute: int = 0 , day: int = 10 , month: int = 6 ) -> datetime:
    return datetime( 2026 , month , day , hour , minute , tzinfo=ZONE ).astimezone( UTC )


def part( list_id: str , minutes: int = 0 , at: str = "" ) -> schedules.Block:
    return { "id": "b" + list_id , "list": list_id , "seconds": minutes * 60 , "at": at }


class ScheduleTest( unittest.TestCase ):
    def setUp( self ) -> None:
        self.known = { name: lists.OwnList( name , 1 , name , name , items=[ lists.new_item( A ) ] ) for name in ( "now" , "asmr" , "film" ) }

    def made( self , *blocks: schedules.Block , **more: Any ) -> schedules.Schedule:
        return schedules.Schedule( "s" , 1 , "Mix" , "mix" , list( blocks ) , **more )

    def opened( self , found: schedules.Schedule , now: datetime ) -> str:
        schedules.settle( found , self.known , now , ZONE )
        return self.on( found )

    def on( self , base: schedules.Base ) -> str:
        found = schedules.playing( base , self.known )
        return found.id if found else ""

    def go( self , base: schedules.Base , now: datetime , how: str = schedules.NEXT ) -> bool:
        return schedules.go_on( base , self.known , schedules.run_of( base ) , how , now , ZONE )

    def test_one_after_the_other( self ) -> None:
        found = self.made( part( "now" , 60 ) , part( "asmr" , 60 ) , part( "film" ) )
        self.assertEqual( self.opened( found , local( 10 ) ) , "now" )
        self.assertEqual( ( found.length( self.known ) , found.ends_at( self.known , local( 10 ) , ZONE ) ) , ( 3600 , None ) )
        self.assertTrue( self.go( found , local( 11 ) ) )
        self.assertEqual( self.on( found ) , "asmr" )
        self.assertTrue( self.go( found , local( 12 ) ) )
        self.assertEqual( ( self.on( found ) , found.length( self.known ) ) , ( "film" , 0 ) )
        self.assertFalse( self.go( found , local( 13 ) , schedules.OVER ) )
        self.assertEqual( self.opened( found , local( 13 , 1 ) ) , "now" )

    def test_a_pause_uses_nothing_up_and_a_long_one_begins_anew( self ) -> None:
        found = self.made( part( "now" , 60 ) , part( "asmr" , 60 ) )
        self.opened( found , local( 8 ) )
        self.go( found , local( 9 ) )
        schedules.heard( found , schedules.run_of( found ) , 600 , local( 9 , 10 ) )
        schedules.heard( found , schedules.run_of( found ) , 30 , local( 9 , 11 ) )
        self.assertEqual( ( self.opened( found , local( 14 ) ) , found.now[ "played" ] ) , ( "asmr" , 600 ) )
        self.assertEqual( ( self.opened( found , local( 21 ) ) , found.now[ "played" ] ) , ( "now" , 0 ) )

    def test_two_devices_say_the_same( self ) -> None:
        found = self.made( part( "now" , 60 ) , part( "asmr" , 60 ) , part( "film" ) )
        self.opened( found , local( 10 ) )
        run = schedules.run_of( found )
        for _ in range( 2 ):
            self.assertTrue( schedules.go_on( found , self.known , run , schedules.NEXT , local( 11 ) , ZONE ) )
        self.assertEqual( self.on( found ) , "asmr" )

    def test_a_time_of_day( self ) -> None:
        found = self.made( part( "now" , 60 ) , part( "asmr" , 60 , "21:00" ) , part( "film" ) )
        self.assertEqual( self.opened( found , local( 19 ) ) , "now" )
        # It plays on until the next one's time, however long its own length.
        self.assertEqual( ( found.length( self.known ) , found.ends_at( self.known , local( 19 ) , ZONE ) ) , ( 0 , local( 21 ) ) )
        self.assertTrue( self.go( found , local( 21 , 4 ) ) )
        self.assertEqual( ( self.on( found ) , found.length( self.known ) , found.ends_at( self.known , local( 21 , 4 ) , ZONE ) ) , ( "asmr" , 3600 , None ) )
        self.assertEqual( self.opened( self.made( part( "now" , 60 ) , part( "asmr" , 60 , "21:00" ) ) , local( 23 ) ) , "asmr" )

    def test_opened_as_a_time_passed( self ) -> None:
        found = self.made( part( "now" ) , part( "asmr" , 0 , "21:00" ) )
        self.opened( found , local( 20 , 50 ) )
        self.assertEqual( self.opened( found , local( 21 , 10 ) ) , "asmr" )

    def test_across_midnight( self ) -> None:
        found = self.made( part( "now" , 0 , "08:00" ) , part( "asmr" , 0 , "22:00" ) )
        self.assertEqual( self.opened( found , local( 1 ) ) , "asmr" )
        self.assertEqual( found.ends_at( self.known , local( 1 ) , ZONE ) , local( 8 ) )
        self.assertEqual( self.opened( found , local( 8 , 30 ) ) , "now" )
        self.assertEqual( found.ends_at( self.known , local( 8 , 30 ) , ZONE ) , local( 22 ) )
        # A night of 25 hours: the time on the clock counts.
        self.assertEqual( schedules.clock( "22:00" , local( 23 , 0 , 31 , 10 ) , ZONE )[ 1 ] , local( 22 , 0 , 1 , 11 ) )

    def test_what_is_empty_is_passed_over( self ) -> None:
        self.known[ "asmr" ].items = []
        found = self.made( part( "asmr" , 60 ) , part( "now" , 60 ) , part( "gone" ) , part( "asmr" , 5 , "09:00" ) , part( "film" ) )
        self.assertEqual( self.opened( found , local( 10 ) ) , "now" )
        self.assertEqual( schedules.next_name( found , self.known , local( 10 ) , ZONE ) , "film" )
        self.go( found , local( 11 ) , schedules.OVER )
        self.assertEqual( self.on( found ) , "film" )
        self.known = { name: each for name , each in self.known.items() if name == "asmr" }
        self.assertEqual( self.opened( found , local( 12 ) ) , "" )

    def test_round_again( self ) -> None:
        found = self.made( part( "now" , 60 ) , part( "asmr" , 60 ) , repeat=True )
        self.opened( found , local( 10 ) )
        self.go( found , local( 11 ) )
        self.assertTrue( self.go( found , local( 12 ) ) )
        self.assertEqual( self.on( found ) , "now" )
        alone = self.made( part( "now" , 60 ) , repeat=True )
        self.opened( alone , local( 10 ) )
        before = schedules.run_of( alone )
        self.assertTrue( self.go( alone , local( 11 ) ) )
        self.assertNotEqual( schedules.run_of( alone ) , before )

    def test_queued_playlists_play_through_and_go_back( self ) -> None:
        base = self.known[ "now" ]
        schedules.queue( base , [ self.known[ "asmr" ] ] , False )
        schedules.queue( base , [ self.known[ "film" ] ] , True )
        self.assertTrue( self.go( base , local( 10 ) ) )
        self.assertEqual( ( self.on( base ) , schedules.next_name( base , self.known , local( 10 ) , ZONE ) ) , ( "film" , "asmr" ) )
        self.go( base , local( 11 ) , schedules.OVER )
        self.assertEqual( ( self.on( base ) , schedules.next_name( base , self.known , local( 11 ) , ZONE ) ) , ( "asmr" , "now" ) )
        self.assertTrue( self.go( base , local( 12 ) , schedules.OVER ) )
        self.assertEqual( ( self.on( base ) , schedules.run_of( base ) ) , ( "now" , "" ) )
        with self.assertRaises( lists.ListError ):
            schedules.queue( base , [ base ] , False )

    def test_queued_behind_the_last_video( self ) -> None:
        base = self.known[ "now" ]
        schedules.queue( base , [ self.known[ "asmr" ] ] , False )
        self.assertTrue( self.go( base , local( 10 ) , schedules.OVER ) )
        self.assertEqual( schedules.next_name( base , self.known , local( 10 ) , ZONE ) , "" )
        self.assertFalse( self.go( base , local( 11 ) , schedules.OVER ) )
        self.assertEqual( base.away , {} )

    def test_a_queue_does_not_use_up_a_part( self ) -> None:
        found = self.made( part( "now" , 60 ) , part( "asmr" , 60 ) )
        self.opened( found , local( 10 ) )
        schedules.queue( found , [ self.known[ "film" ] ] , False )
        run = schedules.run_of( found )
        schedules.heard( found , run , 1800 , local( 10 , 30 ) )
        self.go( found , local( 10 , 30 ) )
        self.assertEqual( self.on( found ) , "film" )
        schedules.heard( found , schedules.run_of( found ) , 5000 , local( 12 ) )
        self.go( found , local( 12 ) , schedules.OVER )
        self.assertEqual( ( self.on( found ) , schedules.run_of( found ) , found.now[ "played" ] ) , ( "now" , run , 1800 ) )
        # One that was full already is not gone back to.
        schedules.queue( found , [ self.known[ "film" ] ] , False )
        schedules.heard( found , run , 3600 , local( 12 , 30 ) )
        self.go( found , local( 12 , 30 ) )
        self.go( found , local( 13 ) , schedules.OVER )
        self.assertEqual( self.on( found ) , "asmr" )

    def test_a_queued_one_is_let_go_of( self ) -> None:
        base = self.known[ "now" ]
        for later , on in ( ( local( 12 ) , "asmr" ) , ( local( 23 ) , "now" ) ):
            base.away = { "id": "x" , "list": "asmr" , "touched": to_iso( local( 10 ) ) , "last": False }
            self.assertEqual( self.opened_list( base , later ) , on )
        base.away = { "id": "x" , "list": "asmr" , "touched": to_iso( local( 10 ) ) , "last": False }
        schedules.go_on( base , self.known , "" , schedules.BACK , local( 10 ) , ZONE )
        self.assertEqual( self.on( base ) , "now" )

    def opened_list( self , base: lists.OwnList , now: datetime ) -> str:
        schedules.settle( base , self.known , now , ZONE )
        return self.on( base )


class ScheduleRouteTest( ListsTestCase ):
    def two( self ) -> None:
        self.make( "keep" , A , B )
        self.send( "/api/lists" , { "name": "Sleep" , "kind": "keep" } )
        self.send( "/api/lists/sleep/items/add" , { "videos": [ { "link": C } ] } )

    def test_a_schedule_at_its_address( self ) -> None:
        self.two()
        made = self.send( "/api/schedules" , { "name": "Default mix" , "parts": [ { "list": "mix" , "seconds": 3600 } , { "list": "sleep" } ] } )[ "schedule" ]
        self.assertEqual( ( made[ "slug" ] , [ each[ "name" ] for each in made[ "parts" ] ] ) , ( "default-mix" , [ "Mix" , "Sleep" ] ) )
        reply = self.send( "/api/lists/default-mix/open" , { "timezone": "America/New_York" } )
        part = reply[ "part" ]
        self.assertEqual( ( reply[ "playlist" ][ "slug" ] , part[ "schedule" ] , part[ "length" ] , part[ "next" ] ) , ( "mix" , True , 3600 , "Sleep" ) )
        self.send( "/api/play/default-mix/played" , { "run": part[ "run" ] , "played": 120 } )
        self.assertEqual( self.send( "/api/play/default-mix" )[ "part" ][ "played" ] , 120 )
        for _ in range( 2 ):
            reply = self.send( "/api/play/default-mix/on" , { "run": part[ "run" ] , "how": "next" } )
            self.assertEqual( ( reply[ "playlist" ][ "slug" ] , reply[ "part" ][ "next" ] ) , ( "sleep" , "" ) )
        reply = self.send( "/api/play/default-mix/on" , { "run": reply[ "part" ][ "run" ] , "how": "over" } )
        self.assertEqual( ( reply[ "playlist" ] , reply[ "part" ][ "ends_at" ] ) , ( None , None ) )
        reply = self.send( "/api/play/default-mix/on" , { "how": "start" } )
        self.assertEqual( ( reply[ "playlist" ][ "slug" ] , reply[ "part" ][ "played" ] ) , ( "mix" , 0 ) )
        device = "device-one-1"
        self.assertEqual( self.send( "/api/lists/default-mix/together" , { "device": device , "item": "0" * 12 , "place": 1 , "playing": True } )[ "lead" ] , True )

    def test_changing_one_goes_on_with_what_is_on( self ) -> None:
        self.two()
        self.send( "/api/schedules" , { "name": "Day" , "parts": [ { "list": "mix" , "seconds": 60 } , { "list": "sleep" , "at": "21:00" } ] } )
        run = self.send( "/api/lists/day/open" , {} )[ "part" ][ "run" ]
        self.send( "/api/schedules/day/edit" , { "title": "Night" , "slug": "night" , "cut": True , "parts": [ { "list": "sleep" , "at": "21:00" } , { "list": "mix" , "seconds": 90 } ] } )
        found = self.send( "/api/play/night" )[ "part" ]
        self.assertEqual( ( found[ "run" ] , found[ "name" ] ) , ( run , "Night" ) )
        self.send( "/api/schedules/night/edit" , { "slug": "mix" } , 409 )
        self.send( "/api/lists/mix/edit" , { "slug": "night" } , 409 )
        self.send( "/api/schedules/night/edit" , { "parts": [ { "list": "nothing" } ] } , 409 )
        for bad in ( [] , [ { "list": "mix" , "at": "25:00" } ] , [ { "list": "mix" , "seconds": -1 } ] ):
            self.assertIn( self.call( "POST" , "/api/schedules/night/edit" , key=self.key , body={ "parts": bad } )[ 0 ] , ( 400 , 409 , 422 ) )

    def test_a_deleted_schedule_comes_back( self ) -> None:
        self.two()
        made = self.send( "/api/schedules" , { "name": "Day" , "parts": [ { "list": "sleep" } , { "list": "mix" } ] } )[ "schedule" ]
        self.send( "/api/schedules/day/delete" , {} )
        self.send( "/api/lists/day/open" , {} , 404 )
        self.send( "/api/lists" , { "name": "Day" , "kind": "keep" } )
        self.assertEqual( self.send( f"/api/schedules/{made[ 'id' ]}/undelete" , {} )[ "schedule" ][ "slug" ] , "day-2" )
        self.send( "/api/lists/sleep/delete" , {} )
        self.assertEqual( [ each[ "name" ] for each in self.send( "/api/schedules" )[ "schedules" ][ 0 ][ "parts" ] ] , [ "" , "Mix" ] )
        self.assertEqual( self.send( "/api/lists/day-2/open" , {} )[ "playlist" ][ "slug" ] , "mix" )

    def test_queued_playlists( self ) -> None:
        self.two()
        self.send( "/api/lists/mix/open" , {} )
        added = self.send( "/api/play/mix/queue" , { "lists": [ "sleep" , "sleep" ] } )[ "added" ]
        self.send( "/api/play/mix/queue/remove" , { "waiting": added[ :1 ] } )
        self.assertEqual( [ each[ "id" ] for each in self.send( "/api/play/mix" )[ "part" ][ "waiting" ] ] , added[ 1: ] )
        reply = self.send( "/api/play/mix/on" , {} )
        self.assertEqual( ( reply[ "playlist" ][ "slug" ] , reply[ "part" ][ "queued" ] , reply[ "part" ][ "next" ] ) , ( "sleep" , True , "Mix" ) )
        # The same after a reload.
        self.assertEqual( self.send( "/api/lists/mix/open" , {} )[ "playlist" ][ "slug" ] , "sleep" )
        self.assertEqual( self.send( "/api/play/mix/on" , { "run": reply[ "part" ][ "run" ] , "how": "over" } )[ "playlist" ][ "slug" ] , "mix" )
        self.send( "/api/play/mix/queue" , { "lists": [ "mix" ] } , 409 )
        self.send( "/api/play/mix/queue" , { "lists": [ "nothing" ] } , 404 )

    def test_nobody_reaches_anyone_elses_schedule( self ) -> None:
        from app.models import api_keys , users

        self.two()
        self.send( "/api/schedules" , { "name": "Day" , "parts": [ { "list": "mix" } ] } )
        other , _ = api_keys.issue_api_key( self.store , self.admin.id , "Other" , users.ROLE_USER , 3600 )
        self.assertEqual( self.send( "/api/schedules" , key=other )[ "schedules" ] , [] )
        for path in ( "/api/lists/day/open" , "/api/schedules/day/delete" , "/api/play/day/on" ):
            self.send( path , {} , 404 , key=other )
        self.send( "/api/schedules" , { "name": "Mine" , "parts": [ { "list": "mix" } ] } , 409 , key=other )

    def test_a_copied_account_has_the_schedules( self ) -> None:
        from app.library import parts
        from app.models.user_data import CopyOptions , IDMap

        self.two()
        self.send( "/api/schedules" , { "name": "Day" , "repeat": True , "parts": [ { "list": "sleep" , "seconds": 60 } , { "list": "mix" , "at": "21:00" } ] } )
        with self.store.transaction() as tx:
            for export , import_ in ( ( parts.export_lists , parts.import_lists ) , ( parts.export_schedules , parts.import_schedules ) ):
                parts._copy_by_export( export , import_ )( tx , self.user , self.admin , IDMap() , CopyOptions() )
        found = schedules.of_person( self.store , self.admin.id )[ 0 ]
        names = { each.id: each.name for each in lists.of_person( self.store , self.admin.id ) }
        self.assertEqual( ( found.repeat , [ ( names[ each[ "list" ] ] , each[ "seconds" ] , each[ "at" ] ) for each in found.blocks ] ) , ( True , [ ( "Sleep" , 60 , "" ) , ( "Mix" , 0 , "21:00" ) ] ) )

    def test_the_sweep_takes_deleted_ones( self ) -> None:
        self.two()
        made = self.send( "/api/schedules" , { "name": "Day" , "parts": [ { "list": "mix" } ] } )[ "schedule" ]
        self.assertEqual( schedules.sweep( self.store ) , 0 )

        def work( _: Any , found: schedules.Schedule ) -> None:
            found.deleted_at = datetime.now( UTC ) - timedelta( days=31 )

        schedules.change( self.store , self.user.id , made[ "id" ] , work )
        self.assertEqual( schedules.sweep( self.store ) , 1 )


if __name__ == "__main__":
    unittest.main()

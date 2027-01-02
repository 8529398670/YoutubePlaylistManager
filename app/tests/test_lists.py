"""The app's own playlists: what leaves each kind and when, what comes back,
direct links, skipping, the first import, and that no one reaches anyone
else's."""
from __future__ import annotations

import asyncio
import time
import unittest
from datetime import UTC , datetime , timedelta
from typing import Any
from unittest import mock

from app.core.db import BUCKET_LISTS
from app.library import owned
from app.lists import keeping , skips
from app.lists import store as lists
from app.lists import together
from app.models import api_keys , to_iso , users
from app.tests.route_support import RoutesTestCase

A , B , C , D = ( name * 11 for name in "abcd" )
SOUND = "https://media.example.com/rain%20sounds.mp3"


class ListTest( unittest.TestCase ):
    def setUp( self ) -> None:
        self.list = lists.OwnList( "x" , 1 , "X" , "x" )
        self.items = [ lists.new_item( video ) for video in ( A , B , C , D ) ]
        self.list.put_in( self.items )
        self.ids = [ each[ "id" ] for each in self.items ]

    def videos( self ) -> str:
        return "".join( each[ "video" ][ 0 ] for each in self.list.items )

    def test_what_is_put_back_goes_where_it_was( self ) -> None:
        self.list.take_out( self.ids[ 1:3 ] , lists.GONE_HAND )
        self.assertEqual( self.videos() , "ad" )
        self.assertEqual( self.list.put_back( self.ids[ 1:3 ] ) , 2 )
        self.assertEqual( ( self.videos() , self.list.gone ) , ( "abcd" , [] ) )
        self.assertEqual( self.list.put_back( self.ids ) , 0 )

    def test_the_one_playing_passes_to_the_next( self ) -> None:
        self.list.current = self.ids[ 1 ]
        self.list.take_out( self.ids[ 1:3 ] , lists.GONE_HAND )
        self.assertEqual( self.list.current , self.ids[ 3 ] )
        self.list.take_out( [ self.ids[ 3 ] ] , lists.GONE_HAND )
        self.assertEqual( self.list.current , "" )

    def test_moving_and_places_to_add( self ) -> None:
        self.list.move( [ self.ids[ 3 ] , self.ids[ 1 ] ] , self.ids[ 0 ] )
        self.assertEqual( self.videos() , "abdc" )
        self.list.move( [ self.ids[ 2 ] ] , "" )
        self.assertEqual( self.videos() , "cabd" )
        self.list.put_in( [ lists.new_item( "e" * 11 ) ] , "next" )
        self.assertEqual( self.videos() , "ceabd" )
        with self.assertRaises( lists.ListError ):
            self.list.put_in( [ lists.new_item( A ) ] * lists.MAX_ITEMS )

    def test_links( self ) -> None:
        for link in ( A , f"https://www.youtube.com/watch?v={A}&t=3" , f"https://youtu.be/{A}?si=x" , f"https://youtube.com/shorts/{A}" ):
            self.assertEqual( lists.read_link( link ) , ( A , "" , "" ) )
        video , url , title = lists.read_link( SOUND )
        self.assertTrue( lists.is_link( video ) )
        self.assertEqual( ( url , title ) , ( SOUND , "rain sounds.mp3" ) )
        self.assertEqual( lists.read_link( SOUND )[ 0 ] , video )
        for bad in ( "" , "http://example.com/a.mp3" , "javascript:alert(1)" , "file:///etc/passwd" , "https://a:b@example.com/a.mp3" , "https://example.com/a b.mp3" , "https://youtube.com/@someone" , "https://[bad" ):
            with self.assertRaises( lists.ListError , msg=bad ):
                lists.read_link( bad )


class RoomsTest( unittest.IsolatedAsyncioTestCase ):
    KEY = ( "" , 1 , "list" )

    def state( self , place: float = 0 , playing: bool = True ) -> together.State:
        return together.State( "x" , place , playing , 1.0 , 0.0 )

    async def here( self ) -> bool:
        return False

    async def test_a_held_request_hears_at_once( self ) -> None:
        rooms = together.Rooms()
        room = rooms.say( self.KEY , "one" , "iPad" , self.state() , False )
        rooms.enter( self.KEY , "two" , "Mac" )
        held = asyncio.create_task( rooms.wait( self.KEY , "two" , "Mac" , room.mark() , self.here ) )
        await asyncio.sleep( 0.05 )
        self.assertFalse( held.done() )
        rooms.say( self.KEY , "one" , "iPad" , self.state( 9 , False ) , False )
        heard = await asyncio.wait_for( held , 0.5 )
        assert heard.state is not None
        self.assertEqual( ( heard.state.place , heard.state.playing ) , ( 9 , False ) )

    async def test_the_next_one_leads_when_the_leader_is_gone( self ) -> None:
        rooms = together.Rooms()
        room = rooms.say( self.KEY , "one" , "iPad" , self.state() , False )
        rooms.enter( self.KEY , "two" , "Mac" )
        room.devices[ "one" ].seen -= together.AWAY_SECONDS + 1
        self.assertEqual( room.leader() , "two" )

    async def test_an_empty_room_is_not_gone_back_to( self ) -> None:
        rooms = together.Rooms()
        old = rooms.say( self.KEY , "one" , "iPad" , self.state( 70 ) , False )
        rooms.leave( self.KEY , "one" )
        self.assertIsNone( rooms.enter( self.KEY , "one" , "iPad" ).state )
        self.assertGreaterEqual( rooms.rooms[ self.KEY ].version , old.version - 1 )
        rooms.leave( self.KEY , "one" )
        rooms.enter( ( "" , 2 , "other" ) , "x" , "Mac" )
        self.assertEqual( list( rooms.rooms ) , [ ( "" , 2 , "other" ) ] )

    async def test_closing_answers_what_is_held( self ) -> None:
        rooms = together.Rooms()
        room = rooms.enter( self.KEY , "one" , "iPad" )
        held = asyncio.create_task( rooms.wait( self.KEY , "one" , "iPad" , room.mark() , self.here ) )
        await asyncio.sleep( 0.05 )
        rooms.close()
        await asyncio.wait_for( held , 0.5 )


class ListsTestCase( RoutesTestCase ):
    """What the tests of playlists and schedules share."""

    def setUp( self ) -> None:
        super().setUp()
        self.key , _ = api_keys.issue_api_key( self.store , self.user.id , "Player" , users.ROLE_USER , 3600 )

    def send( self , path: str , body: dict[ str , Any ] | None = None , expect: int = 200 , key: str = "" ) -> Any:
        status , reply = self.call( "POST" if body is not None else "GET" , path , key=key or self.key , body=body )
        self.assertEqual( status , expect , reply )
        return reply

    def make( self , kind: str , *videos: str , name: str = "Mix" ) -> list[ str ]:
        self.send( "/api/lists" , { "name": name , "kind": kind } )
        return self.add( *videos ) if videos else []

    def add( self , *videos: str , **more: Any ) -> list[ str ]:
        return self.send( "/api/lists/mix/items/add" , { "videos": [ { "link": each } for each in videos ] , **more } )[ "added" ]

    def shown( self , name: str = "mix" ) -> str:
        return "".join( each[ "video" ][ "id" ][ 0 ] for each in self.send( f"/api/lists/{name}" )[ "items" ] )

    def play( self , video: str , start: float , end: float , stopped: bool = True ) -> None:
        now = time.time()
        self.send( "/api/places" , { "reports": [ {
            "video_id": video , "run": f"run-{video}-{start}"[ :40 ] , "duration": 100 , "seconds": end - start , "device": "iPad" , "day": "2026-12-29" , "title": "T" , "stopped": stopped ,
            "stretches": [ { "n": 0 , "start": start , "end": end , "at": now , "until": now + end - start } ] ,
        } ] } )

    def tomorrow( self ) -> Any:
        return mock.patch.object( lists , "utc_now" , return_value=datetime.now( UTC ) + timedelta( days=1 ) )


class ListsRouteTest( ListsTestCase ):
    def test_a_new_day_replaces_the_batch_and_leaves_the_keepers( self ) -> None:
        self.make( "daily" )
        self.add( D , stays="keep" )
        first = self.add( A , B )
        self.assertEqual( self.shown() , "abd" )
        self.add( C )
        self.assertEqual( self.shown() , "abcd" )
        with self.tomorrow():
            reply = self.send( "/api/lists/mix/items/add" , { "videos": [ { "link": "e" * 11 } ] } )
        self.assertEqual( len( reply[ "left" ] ) , 3 )
        self.assertEqual( self.shown() , "ed" )
        self.send( "/api/lists/mix/items/restore" , { "items": first } )
        self.assertEqual( sorted( self.shown() ) , sorted( "abed" ) )

    def test_a_watched_one_leaves_once_it_is_over( self ) -> None:
        ids = self.make( "watch" , A , B )
        self.send( "/api/lists/mix/playing" , { "item": ids[ 0 ] } )
        self.play( A , 0 , 50 )
        self.assertEqual( self.shown() , "ab" )
        self.play( A , 50 , 100 )
        self.assertEqual( self.shown() , "b" )
        self.assertEqual( self.send( "/api/lists/mix" )[ "playlist" ][ "current" ] , ids[ 1 ] )

    def test_scrubbing_to_the_end_is_not_watching( self ) -> None:
        self.make( "watch" , A )
        self.play( A , 95 , 100 )
        self.assertEqual( self.shown() , "a" )

    def test_a_single_video_can_stay_or_go( self ) -> None:
        ids = self.make( "keep" , A , B )
        self.send( "/api/lists/mix/items/stays" , { "items": [ ids[ 0 ] ] , "stays": "watched" } )
        self.play( A , 0 , 100 )
        self.play( B , 0 , 100 )
        self.assertEqual( self.shown() , "b" )
        self.send( "/api/lists/mix/items/stays" , { "items": [ ids[ 1 ] ] , "stays": "today" } )
        self.send( "/api/lists/mix/open" , {} )
        self.assertEqual( self.shown() , "b" )
        with self.tomorrow():
            self.send( "/api/lists/mix/open" , {} )
        self.assertEqual( self.shown() , "" )

    def test_what_was_seen_before_it_went_in_does_not_count( self ) -> None:
        self.play( A , 0 , 100 )
        with mock.patch.object( lists , "utc_now" , return_value=datetime.now( UTC ) + timedelta( minutes=10 ) ):
            self.make( "watch" , A )
        self.send( "/api/lists/mix/open" , {} )
        self.assertEqual( self.shown() , "a" )

    def test_opening_goes_on_after_one_that_is_over( self ) -> None:
        ids = self.make( "keep" , A , B )
        self.send( "/api/lists/mix/playing" , { "item": ids[ 0 ] } )
        self.assertEqual( self.send( "/api/lists/mix/open" , { "timezone": "America/New_York" } )[ "playlist" ][ "current" ] , ids[ 0 ] )
        self.play( A , 0 , 100 )
        self.assertEqual( self.send( "/api/lists/mix/open" , {} )[ "playlist" ][ "current" ] , ids[ 1 ] )
        self.send( "/api/lists/mix/open" , { "timezone": "Nowhere" } , expect=409 )

    def test_addresses( self ) -> None:
        self.assertEqual( self.send( "/api/lists" , { "name": "Sleep / ASMR" } )[ "playlist" ][ "slug" ] , "sleep-asmr" )
        self.assertEqual( self.send( "/api/lists" , { "name": "sleep asmr" } )[ "playlist" ][ "slug" ] , "sleep-asmr-2" )
        self.assertEqual( self.send( "/api/lists/sleep-asmr/edit" , { "slug": "night" , "title": "Night" , "lock": True } )[ "playlist" ][ "lock" ] , True )
        self.send( "/api/lists/night/edit" , { "slug": "sleep-asmr-2" } , expect=409 )
        edited = self.send( "/api/lists/night/edit" , { "player": { "captions": "off" , "buttons": "fold" } } )[ "playlist" ]
        self.assertEqual( ( edited[ "player" ][ "captions" ] , edited[ "lock" ] ) , ( "off" , True ) )
        self.assertEqual( self.send( "/api/lists/night/edit" , { "player": { "buttons": "" } } )[ "playlist" ][ "player" ] , { "volume": "" , "captions": "off" , "effect": "" , "buttons": "" , "design": "" , "fullscreen": "" , "history": "" , "together": "" , "notices": "" , "censor": "" } )
        for bad in ( "Night" , "a--b" , "a/b" , "-a" ):
            self.send( "/api/lists/night/edit" , { "slug": bad } , expect=409 )
        found = self.send( "/api/lists/night" )[ "playlist" ][ "id" ]
        self.send( "/api/lists/night/delete" , {} )
        self.send( "/api/lists/night" , expect=404 )
        self.send( f"/api/lists/{found}/undelete" , {} )
        self.assertEqual( self.send( "/api/lists/night" )[ "playlist" ][ "name" ] , "Night" )

    def test_a_direct_link_has_its_place_like_a_video( self ) -> None:
        self.make( "watch" , A , SOUND )
        item = self.send( "/api/lists/mix" )[ "items" ][ 1 ]
        self.assertEqual( ( item[ "url" ] , item[ "video" ][ "title" ] , item[ "video" ][ "thumbnail" ] ) , ( SOUND , "rain sounds.mp3" , "" ) )
        self.play( item[ "video" ][ "id" ] , 0 , 60 )
        going = self.send( "/api/unfinished" )[ "unfinished" ]
        self.assertEqual( [ ( each[ "url" ] , each[ "spot" ] ) for each in going ] , [ ( SOUND , 60 ) ] )
        self.play( item[ "video" ][ "id" ] , 60 , 100 )
        self.assertEqual( ( self.shown() , self.send( "/api/unfinished" )[ "total" ] ) , ( "a" , 0 ) )
        self.send( "/api/lists/mix/items/add" , { "videos": [ { "link": "http://example.com/a.mp3" } ] } , expect=409 )

    def test_skipping_collects_and_can_be_taken_back( self ) -> None:
        ids = self.make( "watch" , A , B )
        self.send( "/api/lists/mix/playing" , { "item": ids[ 0 ] } )
        self.play( A , 0 , 40 )
        self.assertEqual( self.send( "/api/lists/mix/skip" , { "item": ids[ 0 ] , "at": 40 } )[ "playlist" ][ "current" ] , ids[ 1 ] )
        self.send( f"/api/skipped/{A}/why" , { "why": "dull" } )
        found = self.send( "/api/skipped" )[ "skipped" ][ 0 ]
        self.assertEqual( ( found[ "video" ][ "id" ] , found[ "why" ] , found[ "place" ] , found[ "left" ] , found[ "list_name" ] ) , ( A , "dull" , 40 , True , "Mix" ) )
        self.assertEqual( ( self.shown() , self.send( "/api/unfinished" )[ "total" ] ) , ( "b" , 0 ) )
        self.send( f"/api/skipped/{A}/undo" , {} )
        self.assertEqual( ( self.shown() , self.send( "/api/skipped" )[ "total" ] , self.send( "/api/unfinished" )[ "total" ] ) , ( "ab" , 0 , 1 ) )
        self.send( f"/api/skipped/{A}/undo" , {} , expect=404 )
        self.send( "/api/lists/mix/skip" , { "item": "0" * 12 } , expect=404 )

    def test_a_skipped_keeper_stays( self ) -> None:
        ids = self.make( "keep" , A )
        for _ in range( 2 ):
            self.send( "/api/lists/mix/skip" , { "item": ids[ 0 ] } )
        self.assertEqual( ( self.shown() , self.send( "/api/skipped" )[ "skipped" ][ 0 ][ "times" ] ) , ( "a" , 2 ) )

    def test_queued_videos_play_after_the_current_one( self ) -> None:
        self.make( "daily" , A , B , C )
        first = self.send( "/api/lists/mix" )[ "items" ][ 0 ][ "item" ]
        self.send( "/api/lists/mix/playing" , { "item": first } )
        later = [ letter * 11 for letter in "efg" ]
        with self.tomorrow():
            for video , where in zip( later , ( "queue" , "queue" , "next" ) ):
                added = self.send( "/api/lists/mix/items/add" , { "videos": [ { "link": video } ] , "where": where , "stays": "watched" , "queued": True } )
                # Not the new day's videos: yesterday's stay.
                self.assertEqual( added[ "left" ] , [] )
        rows = self.send( "/api/lists/mix" )[ "items" ]
        self.assertEqual( [ each[ "video" ][ "id" ] for each in rows ] , [ A , later[ 2 ] , later[ 0 ] , later[ 1 ] , B , C ] )
        self.assertEqual( [ each[ "leaves" ] for each in rows ][ 1:4 ] , [ "watched" ] * 3 )

    def test_a_direct_link_in_the_history_can_be_played( self ) -> None:
        self.make( "keep" , SOUND )
        video = self.send( "/api/lists/mix" )[ "items" ][ 0 ][ "video" ][ "id" ]
        self.play( video , 0 , 60 )
        found = self.send( "/api/history" )[ "entries" ][ 0 ][ "video" ]
        self.assertEqual( ( found[ "id" ] , found[ "url" ] , found[ "thumbnail" ] ) , ( video , SOUND , "" ) )

    def test_timing( self ) -> None:
        ids = self.make( "keep" , A , B )
        timing = { "limit": 1800 , "start_at": 90 , "end_at": 2700 , "from_time": "21:00" , "to_time": "02:30" }
        self.send( "/api/lists/mix/items/timing" , { "items": [ ids[ 0 ] ] , **timing } )
        first , second = self.send( "/api/lists/mix" )[ "items" ]
        self.assertEqual( { name: first[ name ] for name in timing } , timing )
        self.assertEqual( { name: second[ name ] for name in timing } , lists.TIMING )
        for bad in ( { "from_time": "24:00" } , { "to_time": "9:00" } , { "limit": -1 } , { "start_at": 60 , "end_at": 60 } , { "limit": 100_000 } ):
            self.send( "/api/lists/mix/items/timing" , { "items": ids , **bad } , expect=400 )
        self.send( "/api/lists/mix/items/timing" , { "items": ids } )
        self.assertEqual( self.send( "/api/lists/mix" )[ "items" ][ 0 ][ "limit" ] , 0 )

    def test_only_a_part_is_wanted( self ) -> None:
        ids = self.make( "watch" , A , B )
        self.send( "/api/lists/mix/items/timing" , { "items": [ ids[ 0 ] ] , "start_at": 20 , "end_at": 60 } )
        self.send( "/api/lists/mix/playing" , { "item": ids[ 1 ] } )
        # Outside of the part, and half of it.
        self.play( A , 60 , 95 )
        self.play( A , 20 , 40 )
        self.assertEqual( [ each[ "item" ] for each in self.send( "/api/lists/mix" )[ "items" ] ] , ids )
        self.assertEqual( len( self.send( "/api/unfinished" )[ "unfinished" ] ) , 1 )
        self.play( A , 40 , 60 )
        self.assertEqual( [ each[ "item" ] for each in self.send( "/api/lists/mix" )[ "items" ] ] , ids[ 1: ] )
        self.assertEqual( self.send( "/api/unfinished" )[ "unfinished" ] , [] )

    def test_items_from_before_there_was_a_timing( self ) -> None:
        ids = self.make( "keep" , A , B )
        self.send( "/api/lists/mix/items/remove" , { "items": [ ids[ 1 ] ] } )
        for key , record in list( self.store.all( BUCKET_LISTS ) ):
            for item in [ *record[ "items" ] , *( each[ "item" ] for each in record[ "gone" ] ) ]:
                for name in lists.TIMING:
                    del item[ name ]
            with self.store.transaction() as tx:
                tx.put( BUCKET_LISTS , key , record )
        self.send( "/api/lists/mix/items/restore" , { "items": [ ids[ 1 ] ] } )
        self.assertEqual( [ each[ "limit" ] for each in self.send( "/api/lists/mix" )[ "items" ] ] , [ 0 , 0 ] )

    def test_a_playlist_that_is_over_begins_at_the_top( self ) -> None:
        ids = self.make( "keep" , A , B )
        self.send( "/api/lists/mix/playing" , { "item": ids[ 1 ] } )
        self.send( "/api/lists/mix/playing" , { "item": "" } )
        self.assertEqual( self.send( "/api/lists/mix/open" , {} )[ "playlist" ][ "current" ] , "" )

    def test_devices_play_in_step( self ) -> None:
        ids = self.make( "keep" , A , B )
        ipad , mac = "device-ipad" , "device-mac"
        path = "/api/lists/mix/together"
        first = self.send( f"{path}?device={ipad}&label=iPad" )
        self.assertEqual( ( first[ "item" ] , first[ "lead" ] , first[ "others" ] ) , ( "" , True , [] ) )
        said = self.send( path , { "device": ipad , "label": "iPad" , "item": ids[ 0 ] , "place": 40 , "playing": True } )
        heard = self.send( f"{path}?device={mac}&label=Mac" )
        self.assertEqual( ( heard[ "item" ] , heard[ "playing" ] , heard[ "lead" ] , heard[ "others" ] ) , ( ids[ 0 ] , True , False , [ "iPad" ] ) )
        self.assertGreaterEqual( heard[ "place" ] , 40 )
        self.assertLess( heard[ "place" ] , 50 )
        # Falling behind moves the others only when the leader does it.
        slip = self.send( path , { "device": mac , "item": ids[ 0 ] , "place": 10 , "playing": True , "slip": True } )
        self.assertEqual( ( slip[ "version" ] , slip[ "lead" ] ) , ( said[ "version" ] , False ) )
        paused = self.send( path , { "device": mac , "label": "Mac" , "item": ids[ 1 ] , "place": 5 , "playing": False } )
        self.assertTrue( paused[ "lead" ] )
        # What changed since the mark is answered at once.
        heard = self.send( f"{path}?device={ipad}&label=iPad&mark={said[ 'mark' ]}" )
        self.assertEqual( ( heard[ "item" ] , heard[ "place" ] , heard[ "playing" ] , heard[ "lead" ] ) , ( ids[ 1 ] , 5 , False , False ) )
        self.send( f"{path}/leave" , { "device": mac } )
        heard = self.send( f"{path}?device={ipad}&label=iPad&mark={heard[ 'mark' ]}" )
        self.assertEqual( ( heard[ "lead" ] , heard[ "others" ] , heard[ "item" ] ) , ( True , [] , ids[ 1 ] ) )
        self.send( path , expect=400 )
        self.send( f"/api/lists/none/together?device={ipad}" , expect=404 )

    def test_nobody_reaches_anyone_elses( self ) -> None:
        ids = self.make( "keep" , A )
        found = self.send( "/api/lists/mix" )[ "playlist" ][ "id" ]
        self.send( "/api/lists/mix/skip" , { "item": ids[ 0 ] } )
        other = self.user_key
        self.assertEqual( ( self.send( "/api/lists" , key=other )[ "total" ] , self.send( "/api/skipped" , key=other )[ "total" ] ) , ( 0 , 0 ) )
        for path , body in ( ( "" , None ) , ( "/edit" , { "title": "x" } ) , ( "/delete" , {} ) , ( "/undelete" , {} ) , ( "/open" , {} ) , ( "/playing" , { "item": ids[ 0 ] } ) , ( "/items/remove" , { "items": ids } ) ):
            self.send( f"/api/lists/{found}{path}" , body , expect=404 , key=other )
        self.assertEqual( self.shown() , "a" )

    def test_only_a_link_can_be_renamed( self ) -> None:
        ids = self.make( "keep" , A , SOUND )
        self.send( "/api/lists/mix/items/rename" , { "item": ids[ 1 ] , "title": "Rain" } )
        self.assertEqual( self.send( "/api/lists/mix" )[ "items" ][ 1 ][ "video" ][ "title" ] , "Rain" )
        self.send( "/api/lists/mix/items/rename" , { "item": ids[ 0 ] , "title": "x" } , expect=409 )

    def test_an_icon_opens_its_own_playlist( self ) -> None:
        page = self.client.get( "/play/sleep-mix" ).text
        self.assertIn( 'href="/site.webmanifest?play=sleep-mix"' , page )
        found = self.client.get( "/site.webmanifest?play=sleep-mix" ).json()
        self.assertEqual( ( found[ "start_url" ] , found[ "name" ] ) , ( "/play/sleep-mix" , "Sleep Mix" ) )
        # One of an address that also starts it does that too.
        for under in ( "playlists" , "play" , "youtube-playlists" ):
            self.assertIn( f'href="/site.webmanifest?play=sleep-mix&amp;do=play-next&amp;under={under}"' , self.client.get( f"/{under}/sleep-mix/play-next" ).text )
            self.assertEqual( self.client.get( f"/site.webmanifest?play=sleep-mix&do=play-next&under={under}" ).json()[ "start_url" ] , f"/{under}/sleep-mix/play-next" )
        self.assertEqual( self.client.get( "/site.webmanifest?play=sleep-mix&do=play-next&under=x" ).json()[ "start_url" ] , "/play/sleep-mix/play-next" )
        self.assertEqual( self.client.get( "/site.webmanifest?play=sleep-mix&do=x" ).json()[ "start_url" ] , "/play/sleep-mix" )
        for path in ( "/site.webmanifest" , "/site.webmanifest?play=../x" , "/site.webmanifest?play=%22%3E" ):
            self.assertEqual( self.client.get( path ).json()[ "start_url" ] , "/" )
        self.assertIn( 'href="/site.webmanifest"' , self.client.get( "/playlists" ).text )
        self.assertEqual( self.client.get( "/youtube-playlists/some" ).status_code , 200 )

    # -- from YouTube ---------------------------------------------------------

    def on_youtube( self , *entries: tuple[ str , float ] ) -> None:
        now = datetime.now( UTC )
        owned.save_playlist( self.store , owned.Playlist( id="PLnow" , user_id=self.user.id , title="Now Playing" , items=[ { "item": f"i-{video}" , "video": video , "added": to_iso( now - timedelta( days=ago ) ) } for video , ago in entries ] ) )

    def test_now_playing_is_brought_in_once( self ) -> None:
        self.on_youtube( ( A , 0.5 ) , ( B , 30 ) , ( C , 1 ) )
        self.assertEqual( keeping.run_instance( self.store ) , ( 1 , [] ) )
        reply = self.send( "/api/lists/now-playing" )
        self.assertEqual( [ ( each[ "video" ][ "id" ] , each[ "leaves" ] ) for each in reply[ "items" ] ] , [ ( A , "today" ) , ( B , "keep" ) , ( C , "today" ) ] )
        self.assertEqual( ( reply[ "playlist" ][ "kind" ] , reply[ "playlist" ][ "today" ] ) , ( "daily" , 2 ) )
        # Not again, even after it was deleted.
        self.send( "/api/lists/now-playing/delete" , {} )
        self.assertEqual( keeping.run_instance( self.store ) , ( 0 , [] ) )
        self.assertEqual( self.send( "/api/lists" )[ "total" ] , 0 )

    def test_following_takes_only_what_is_new( self ) -> None:
        self.on_youtube( ( A , 9 ) )
        self.send( "/api/lists" , { "name": "Mix" , "kind": "keep" } )
        self.send( "/api/lists/mix/edit" , { "follow": "PLnow" } )
        found = lists.called( self.store , self.user.id , "mix" )
        self.assertEqual( keeping.follow( self.store , found ) , 0 )
        self.on_youtube( ( A , 9 ) , ( B , 0 ) )
        self.assertEqual( keeping.follow( self.store , found ) , 1 )
        self.assertEqual( keeping.follow( self.store , lists.called( self.store , self.user.id , "mix" ) ) , 0 )
        self.assertEqual( self.shown() , "b" )

    # -- upkeep ---------------------------------------------------------------

    def test_a_copied_account_has_the_lists_and_skips( self ) -> None:
        from app.library import parts
        from app.models.user_data import CopyOptions , IDMap

        ids = self.make( "watch" , A , SOUND )
        self.send( "/api/lists/mix/playing" , { "item": ids[ 1 ] } )
        self.send( "/api/lists/mix/skip" , { "item": ids[ 0 ] , "why": "seen" } )
        with self.store.transaction() as tx:
            for export , import_ in ( ( parts.export_lists , parts.import_lists ) , ( parts.export_skips , parts.import_skips ) ):
                for copied in ( 1 , 0 ):
                    self.assertEqual( parts._copy_by_export( export , import_ )( tx , self.user , self.admin , IDMap() , CopyOptions() ).copied , copied )
        found = lists.of_person( self.store , self.admin.id )[ 0 ]
        self.assertEqual( ( found.name , found.items[ 0 ][ "url" ] , found.current ) , ( "Mix" , SOUND , found.items[ 0 ][ "id" ] ) )
        self.assertEqual( [ each[ "why" ] for each in skips.of_person( self.store , self.admin.id ) ] , [ "seen" ] )

    def test_a_file_cannot_bring_in_a_link_the_page_refuses( self ) -> None:
        from app.library import parts
        from app.models.transfer import BadBundleError

        for bad in ( { "video": "f-0" , "url": "javascript:alert(1)" } , { "video": "../x" } , "x" ):
            with self.assertRaises( BadBundleError ):
                parts._list_item( bad )

    def test_the_sweep_drops_only_what_is_over( self ) -> None:
        self.make( "keep" , A )
        self.send( "/api/lists/mix/delete" , {} )
        self.assertEqual( lists.sweep( self.store ) , 0 )
        with mock.patch.object( lists , "utc_now" , return_value=datetime.now( UTC ) + timedelta( days=31 ) ):
            self.assertEqual( lists.sweep( self.store ) , 1 )
        self.assertEqual( list( self.store.all( BUCKET_LISTS ) ) , [] )


if __name__ == "__main__":
    unittest.main()

"""An own playlist kept in sync with one on YouTube, against the fake YouTube
of test_edits: each way, changes on both sides at once, and everything that
has to stop it."""
from __future__ import annotations

import random
import unittest
from datetime import timedelta
from typing import Any
from unittest import mock

from app.edits import queue
from app.library import owned , sync
from app.library.catalog import Catalog
from app.lists import keeping , linking
from app.lists import store as lists
from app.models import utc_now
from app.playlists import rules
from app.tests.test_edits import EditsCase


class CarryTest( unittest.TestCase ):
    def test_added_removed_and_moved_are_told_apart( self ) -> None:
        self.assertEqual( linking.carry( "abc" , "abxc" , "abc" ) , [ *"abxc" ] )
        self.assertEqual( linking.carry( "abc" , "ac" , "abcy" ) , [ *"acy" ] )
        self.assertEqual( linking.carry( "abcd" , "dabc" , "abycd" ) , [ *"dabyc" ] )
        # The other side removed it: it does not come back.
        self.assertEqual( linking.carry( "abc" , "abc" , "ab" ) , [ *"ab" ] )

    def test_a_second_copy_never_comes_first( self ) -> None:
        entries = [ { "video": video , "n": n } for n , video in enumerate( "dhbagcd" ) ]
        for wanted in ( "hbagcd" , "hbdagc" , "dhbagc" ):
            order = "".join( each[ "video" ] for each in linking.arranged( entries , wanted ) )
            self.assertEqual( "".join( dict.fromkeys( order ) ) , wanted )

    def test_the_first_time_removes_nothing( self ) -> None:
        self.assertEqual( sorted( linking.carry( "" , "abx" , "bca" ) ) , [ *"abcx" ] )

    def test_whatever_happens_on_both_sides_both_changes_arrive( self ) -> None:
        for seed in range( 300 ):
            chance = random.Random( seed )
            base = [ *"abcdefghij" ]
            sides = []
            for new in ( "vwx" , "xyz" ):
                side = [ each for each in base if chance.random() > 0.2 ]
                for each in chance.sample( new , 2 ):
                    side.insert( chance.randint( 0 , len( side ) ) , each )
                if side and chance.random() > 0.5:
                    side.insert( chance.randint( 0 , len( side ) - 1 ) , side.pop( chance.randrange( len( side ) ) ) )
                sides.append( side )
            here , there = sides
            both = linking.carry( base , here , there , linking.moved( base , there ) )
            kept = { each for each in base if each in here and each in there }
            self.assertEqual( set( both ) , kept | ( set( here ) | set( there ) ) - set( base ) )
            self.assertEqual( len( both ) , len( set( both ) ) )
            # What YouTube moved stands as it does there.
            common = [ each for each in there if each in kept ]
            if not linking.moved( base , here ):
                self.assertEqual( [ each for each in both if each in kept ] , common )
            # Nothing is left to do once both have it.
            self.assertEqual( linking.carry( there , both , both ) , both )

    def test_the_steps_end_in_that_order( self ) -> None:
        for seed in range( 200 ):
            chance = random.Random( seed )
            names = chance.sample( "abcdefgh" , 6 )
            playlist = owned.Playlist( "PL" , 1 , "t" , items=[ { "item": f"i{n}" , "video": name } for n , name in enumerate( [ *names , names[ 0 ] ] ) ] )
            wanted = chance.sample( "abcdefghxyz" , 7 )
            now = [ dict( each ) for each in playlist.items ]
            for n , step in enumerate( linking.steps_to( playlist , wanted , () ) ):
                if step[ "do" ] in ( "remove" , "move" ):
                    entry = next( each for each in now if each[ "item" ] == step[ "item" ] )
                    now.remove( entry )
                    if step[ "do" ] == "remove":
                        continue
                else:
                    entry = { "item": f"new{n}" , "video": step[ "video" ] }
                if step.get( "after" ) is None:
                    now.append( entry )
                else:
                    now.insert( next( ( n + 1 for n , each in enumerate( now ) if each[ "item" ] == step[ "after" ] ) , 0 ) , entry )
            self.assertEqual( [ *dict.fromkeys( each[ "video" ] for each in now ) ] , wanted )


class LinkCase( EditsCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.fake.add_playlist( "PL3" , "Three" , "a" , "b" , "c" )
        self.read()
        mock.patch( "app.routes.lists.youtube_of" , lambda control: self.api ).start()
        linking._compared.clear()
        self.ids = self.make( "Mine" , "a" , "b" , "c" )

    def make( self , name: str , *videos: str , kind: str = lists.KIND_KEEP ) -> str:
        with self.store.transaction() as tx:
            return lists.create_tx( tx , self.uid , name , kind , [ lists.new_item( each ) for each in videos ] ).id

    def read( self ) -> None:
        """The hourly sync."""
        owned._touched.clear()
        sync.sync_person( self.store , Catalog( self.store ) , self.api( self.store , self.uid ) , self.uid )
        owned._touched.clear()

    def now( self ) -> lists.OwnList:
        found = lists.called( self.store , self.uid , self.ids )
        assert found is not None
        return found

    def here( self ) -> str:
        return "".join( each[ "video" ] for each in self.now().items )

    def there( self ) -> str:
        return "".join( self.fake.videos( "PL3" ) )

    def set( self , videos: str ) -> None:
        """The playlist here, changed by hand to these."""
        def work( _: Any , found: lists.OwnList ) -> None:
            found.take_out( [ each[ "id" ] for each in found.items if each[ "video" ] not in videos ] , lists.GONE_HAND )
            by_video = { each[ "video" ]: each for each in found.items }
            found.items = [ by_video.get( video ) or lists.new_item( video ) for video in videos ]

        lists.change( self.store , self.uid , self.ids , work )

    def on_youtube( self , videos: str ) -> None:
        entries = { each[ "video" ]: each for each in self.fake.playlists[ "PL3" ][ "items" ] }
        self.fake.playlists[ "PL3" ][ "items" ] = [ entries.get( video ) or { "item": "yt-" + video , "video": video } for video in videos ]
        self.read()

    def link( self , way: str , expect: int = 200 , **more: Any ) -> Any:
        status , answer = self.post( f"/api/lists/{self.ids}/link" , playlist="PL3" , way=way , **more )
        self.assertEqual( status , expect , answer )
        return answer

    def later( self ) -> None:
        """The minutes after: what is due is made, and YouTube is read."""
        self.tick()
        with mock.patch.object( linking , "GATHER" , timedelta( 0 ) ):
            self.tick()
        self.run_job()
        self.read()
        self.tick()

    def tick( self ) -> None:
        linking.run( self.store , self.uid , self.ids )

    def both_have( self , videos: str ) -> None:
        self.assertEqual( ( self.here() , self.there() ) , ( videos , videos ) )
        self.assertEqual( self.now().link[ "paused" ] , "" )
        # And that is the end of it.
        self.fake.writes.clear()
        self.later()
        self.assertEqual( ( self.here() , self.there() , self.fake.writes ) , ( videos , videos , [] ) )


class BothWaysTest( LinkCase ):
    def test_it_starts_with_a_preview_and_joins_without_removing( self ) -> None:
        self.set( "axb" )
        self.on_youtube( "abcy" )
        asked = self.link( "both" , preview=True )
        self.assertEqual( ( asked[ "here" ] , asked[ "there" ] , asked[ "units" ] , asked[ "playlist" ][ "link" ] ) , ( 2 , 1 , 50 , None ) )
        self.assertEqual( ( self.here() , self.there() ) , ( "axb" , "abcy" ) )
        answer = self.link( "both" )
        self.assertTrue( answer[ "playlist" ][ "link" ][ "waiting" ] )
        self.later()
        self.both_have( "axbcy" )

    def test_changes_on_either_side_arrive_on_the_other( self ) -> None:
        self.link( "both" )
        self.later()
        self.on_youtube( "cab" )
        self.tick()
        self.both_have( "cab" )
        self.set( "cbx" )
        self.later()
        self.both_have( "cbx" )
        self.on_youtube( "xbd" )
        self.set( "ycbx" )
        self.later()
        self.both_have( "yxbd" )

    def test_a_random_life_ends_in_agreement( self ) -> None:
        self.link( "both" )
        self.later()
        chance = random.Random( 7 )
        for _ in range( 25 ):
            for side , change in ( ( self.here() , self.set ) , ( self.there() , self.on_youtube ) ):
                videos = [ each for each in side if chance.random() > 0.15 ]
                videos += [ each for each in chance.sample( "defghijklm" , 2 ) if each not in side ]
                if chance.random() > 0.5:
                    chance.shuffle( videos )
                change( "".join( videos ) or "a" )
            self.later()
            self.later()
            self.assertEqual( self.here() , self.there() )
            self.assertEqual( self.now().link[ "paused" ] , "" )

    def test_changes_are_gathered_and_undone_on_edits( self ) -> None:
        self.link( "both" )
        self.later()
        self.set( "abcx" )
        self.tick()
        self.tick()
        self.assertEqual( queue.waiting( self.store , self.uid ) , [] )
        self.set( "abcxy" )
        self.later()
        edits = [ each for each in queue.of_person( self.store , self.uid ) if each.kind == "sync" ]
        self.assertEqual( ( len( edits ) , len( edits[ 0 ].steps ) ) , ( 1 , 2 ) )
        self.assertEqual( self.post( f"/api/edits/{edits[ 0 ].id}/undo" )[ 0 ] , 200 )
        self.run_job()
        self.later()
        self.both_have( "abc" )

    def test_links_copies_and_videos_that_are_gone_stay_where_they_are( self ) -> None:
        video , url , _ = lists.read_link( "https://example.com/a.mp3" )
        self.on_youtube( "abc" )
        self.fake.playlists[ "PL3" ][ "items" ].insert( 1 , { "item": "twice" , "video": "a" } )
        self.fake.playlists[ "PL3" ][ "items" ].append( { "item": "gone" , "video": "z" } )
        self.read()
        Catalog( self.store ).note_videos( [ ( "z" , "" , "Deleted video" , "" ) ] )
        lists.change( self.store , self.uid , self.ids , lambda _ , found: found.items.insert( 1 , lists.new_item( video , url ) ) )
        real = linking.plans.gone
        with mock.patch.object( linking.plans , "gone" , lambda store , user , videos: real( store , user , videos ) | ( { "z" } & set( videos ) ) ):
            self.link( "both" )
            self.later()
            self.on_youtube_move_last_first()
            self.later()
        self.assertEqual( [ each[ "video" ] for each in self.now().items ] , [ "c" , "a" , video , "b" ] )
        self.assertEqual( self.there() , "caabz" )

    def on_youtube_move_last_first( self ) -> None:
        items = self.fake.playlists[ "PL3" ][ "items" ]
        items.insert( 0 , items.pop( next( n for n , each in enumerate( items ) if each[ "video" ] == "c" ) ) )
        self.read()

    def test_one_youtube_refuses_stays_here( self ) -> None:
        self.link( "both" )
        self.later()
        self.set( "abcx" )
        self.fake.fail = [ ( 404 , "videoNotFound" ) ]
        self.later()
        self.later()
        self.assertEqual( ( self.here() , self.there() ) , ( "abcx" , "abc" ) )
        self.assertEqual( ( self.now().link[ "paused" ] , self.now().link[ "edit" ] , self.now().link[ "refused" ] ) , ( "" , "" , [ "x" ] ) )
        self.assertEqual( len( queue.of_person( self.store , self.uid ) ) , 1 )

    def test_a_watched_video_leaves_youtube_too( self ) -> None:
        self.link( "both" )
        self.later()
        lists.change( self.store , self.uid , self.ids , lambda _ , found: found.take_out( [ found.items[ 0 ][ "id" ] ] , lists.GONE_WATCHED ) )
        self.later()
        self.both_have( "bc" )

    def test_a_daily_mix_gets_new_ones_as_todays_batch( self ) -> None:
        self.ids = self.make( "Day" , "a" , "b" , kind=lists.KIND_DAILY )
        self.link( "both" )
        self.later()
        self.assertEqual( [ each[ "batch" ] for each in self.now().items ] , [ False ] * 3 )
        self.on_youtube( "abcd" )
        self.later()
        self.assertEqual( { each[ "video" ]: each[ "batch" ] for each in self.now().items }[ "d" ] , True )
        self.assertEqual( self.here() , self.there() )


class OneWayTest( LinkCase ):
    def test_in_takes_changes_and_never_writes( self ) -> None:
        self.link( "in" )
        self.set( "xab" )
        self.on_youtube( "dbca" )
        self.later()
        # c was removed here, and that stays so.
        self.assertEqual( sorted( self.here() ) , [ *"abdx" ] )
        self.on_youtube( "db" )
        self.later()
        self.assertEqual( sorted( self.here() ) , [ *"bdx" ] )
        self.assertEqual( ( self.there() , self.fake.writes ) , ( "db" , [] ) )

    def test_out_makes_changes_there_and_takes_none( self ) -> None:
        self.link( "out" )
        self.on_youtube( "abcz" )
        self.set( "cxa" )
        self.later()
        self.assertEqual( ( self.here() , sorted( self.there() ) ) , ( "cxa" , [ *"acxz" ] ) )
        self.on_youtube( "xz" )
        self.later()
        # What was removed there by hand does not come back.
        self.assertEqual( ( self.here() , self.there() ) , ( "cxa" , "xz" ) )


class StopsTest( LinkCase ):
    MANY = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMN"

    def paused( self ) -> str:
        return str( self.now().link[ "paused" ] )

    def test_many_removals_wait_for_a_yes( self ) -> None:
        self.on_youtube( self.MANY )
        self.link( "both" )
        self.later()
        self.on_youtube( "abc" )
        self.later()
        self.assertEqual( ( self.paused() , self.now().link[ "removing" ] , len( self.here() ) ) , ( "many_here" , 37 , 40 ) )
        # Pressing Sync now without the yes asks again.
        self.assertEqual( self.post( f"/api/lists/{self.ids}/sync" )[ 1 ][ "playlist" ][ "link" ][ "paused" ] , "many_here" )
        self.assertEqual( self.post( f"/api/lists/{self.ids}/sync" , anyway=True )[ 1 ][ "playlist" ][ "link" ][ "paused" ] , "" )
        self.both_have( "abc" )

    def test_many_removed_here_by_hand_but_not_by_itself( self ) -> None:
        self.on_youtube( self.MANY )
        self.link( "both" )
        self.later()
        self.set( "abc" )
        self.later()
        self.assertEqual( ( self.paused() , len( self.there() ) ) , ( "many_there" , 40 ) )
        lists.change( self.store , self.uid , self.ids , lambda _ , found: [ note.update( why=lists.GONE_BATCH ) for note in found.gone ] )
        self.post( f"/api/lists/{self.ids}/sync" )
        for _ in range( 3 ):
            self.run_job()
        self.later()
        self.both_have( "abc" )

    def test_an_emptied_playlist_waits( self ) -> None:
        self.on_youtube( "abcdef" )
        self.link( "in" )
        self.on_youtube( "" )
        self.later()
        self.assertEqual( ( self.paused() , self.here() ) , ( "many_here" , "abcdef" ) )

    def test_a_missing_playlist_changes_nothing_and_goes_on_when_it_is_back( self ) -> None:
        self.link( "both" )
        self.later()
        kept = self.fake.playlists.pop( "PL3" )
        self.read()
        self.tick()
        self.assertEqual( ( self.paused() , self.here() ) , ( "missing" , "abc" ) )
        self.fake.playlists[ "PL3" ] = kept
        self.on_youtube( "abcd" )
        self.later()
        self.both_have( "abcd" )

    def test_a_failed_read_changes_nothing( self ) -> None:
        self.link( "both" )
        self.later()
        self.fake.playlists[ "PL3" ][ "items" ] = []
        with mock.patch.object( self.fake , "read" , return_value=type( self.fake.read( "playlists" , {} ) )( 200 , b"{}" ) ):
            owned._touched.clear()
            self.assertEqual( self.post( f"/api/lists/{self.ids}/sync" )[ 0 ] , 409 )
        self.assertEqual( self.here() , "abc" )

    def test_a_playlist_youtube_sorts( self ) -> None:
        self.link( "both" )
        self.later()
        self.fake.by_hand = False
        self.set( "cab" )
        self.later()
        self.assertEqual( ( self.paused() , self.there() ) , ( "sorted" , "abc" ) )

    def test_a_stopped_edit_is_not_made_again( self ) -> None:
        self.link( "both" )
        self.later()
        self.set( "abcx" )
        with mock.patch.object( linking , "GATHER" , timedelta( 0 ) ):
            self.tick()
        queue.ask_stop( self.store , queue.waiting( self.store , self.uid )[ 0 ].id )
        self.later()
        self.later()
        self.assertEqual( ( self.paused() , self.there() ) , ( "stopped" , "abc" ) )

    def test_what_cannot_be_linked( self ) -> None:
        rules.switch( self.store , self.uid , "PL3" , True )
        self.link( "both" , expect=409 )
        self.link( "out" , expect=409 )
        self.link( "in" )
        lists.change( self.store , self.uid , self.ids , lambda _ , found: found.link.update( way="both" ) )
        self.tick()
        self.assertEqual( self.paused() , "managed" )
        first , self.ids = self.ids , self.make( "Second" , "a" )
        self.link( "in" , expect=409 )
        self.assertEqual( self.post( f"/api/lists/{first}/edit" , follow="PL1" )[ 0 ] , 409 )

    def test_ending_it_leaves_both( self ) -> None:
        self.link( "both" )
        self.assertEqual( self.post( f"/api/lists/{self.ids}/link" , playlist="" )[ 1 ][ "playlist" ][ "link" ] , None )
        self.on_youtube( "a" )
        keeping.run_instance( self.store )
        self.assertEqual( self.here() , "abc" )
        self.assertEqual( self.post( f"/api/lists/{self.ids}/sync" )[ 0 ] , 409 )

    def test_one_that_fails_holds_up_no_other( self ) -> None:
        self.link( "both" )
        with mock.patch.object( linking , "run" , side_effect=RuntimeError( "broken" ) ):
            _ , errors = keeping.run_instance( self.store )
        self.assertEqual( errors , [ f"user {self.uid}: sync: broken" ] )

    def test_the_minute_job_syncs( self ) -> None:
        self.link( "both" )
        self.on_youtube( "abcd" )
        keeping.run_instance( self.store )
        self.assertEqual( self.here() , "abcd" )
        self.assertEqual( utc_now().year , self.now().updated_at.year if self.now().updated_at else 0 )


if __name__ == "__main__":
    unittest.main()

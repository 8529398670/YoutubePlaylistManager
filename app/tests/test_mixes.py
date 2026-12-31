"""The mixes: what kind a video is, what the history teaches, what is chosen,
when a playlist fills itself, and what a person sets or says about it."""
from __future__ import annotations

import sqlite3
import unittest
from datetime import UTC , date , datetime , timedelta
from typing import Any
from unittest import mock

from app.library import history , owned , suggestions , watched
from app.library.catalog import Catalog
from app.lists import skips
from app.lists import store as lists
from app.mixes import build , kinds , learn , recipe
from app.models import api_keys , to_iso , users
from app.tests.route_support import RoutesTestCase

M = 60


def row( title: str , minutes: float = 10 , channel: str = "UCx" , **more: Any ) -> dict[ str , Any ]:
    return { "id": title , "title": title , "channel_id": channel , "channel_title": channel , "duration": int( minutes * M ) , "category": "" , "topics": "" , **more }


class KindsTest( unittest.TestCase ):
    def test_titles_say_it( self ) -> None:
        for title , minutes , kind in (
            ( "ASMR Sleepy haircut" , 30 , kinds.ASMR ) , ( "The Show - Season 4, Episode 5 - Home" , 25 , kinds.TV ) , ( "Lost Girls S1 E23" , 24 , kinds.TV ) ,
            ( "A week in my life | vlog" , 20 , kinds.VLOG ) , ( "Our Podcast - Episode 249" , 80 , kinds.PODCAST ) , ( "Dark House (1941) Full Movie" , 85 , kinds.MOVIE ) ,
        ):
            self.assertEqual( kinds.Sorter().of( row( title , minutes ) )[ 0 ] , kind , title )

    def test_a_channel_says_it_where_the_title_does_not( self ) -> None:
        sorter = kinds.Sorter()
        sorter.learn( row( f"ASMR number {n}" , 30 ) for n in range( 10 ) )
        self.assertEqual( sorter.of( row( "Falling rain" , 30 ) ) , ( kinds.ASMR , "channel" ) )
        self.assertEqual( sorter.of( row( "Falling rain" , 30 , "UCy" , category="10" ) ) , ( kinds.MUSIC , "youtube" ) )

    def test_what_the_person_said_counts_most( self ) -> None:
        sorter = kinds.Sorter( kinds.Said( { "ASMR one": "vlog" } , { "UCx": "learning" } ) )
        self.assertEqual( sorter.of( row( "ASMR one" ) ) , ( "vlog" , "said" ) )
        self.assertEqual( sorter.of( row( "ASMR two" ) ) , ( "learning" , "said" ) )

    def test_episodes_are_read( self ) -> None:
        found = kinds.episode_of( "Mermaids Season 1 Episode 6 - Tale" )
        assert found is not None
        self.assertEqual( found[ 1: ] , ( 1 , 6 ) )
        self.assertIsNone( kinds.episode_of( "A walk in the park" ) )


class LearnTest( unittest.TestCase ):
    TODAY = date( 2026 , 6 , 30 )

    def days( self , count: int , *order: str ) -> list[ learn.Seen ]:
        out = []
        for ago in range( count ):
            day = ( self.TODAY - timedelta( days=ago ) ).isoformat()
            out += [ learn.Seen( day , f"{day}{n}" , kind , "UC" + kind , kind , 100 ) for n , kind in enumerate( order ) ][ ::-1 ]
        return out

    def test_with_nothing_watched_it_is_the_usual( self ) -> None:
        made = learn.learn( [] , [] , {} , {} , self.TODAY )
        self.assertEqual( made.size , learn.SIZE )
        self.assertAlmostEqual( sum( made.share.values() ) , 1 )

    def test_shares_places_and_what_follows( self ) -> None:
        made = learn.learn( self.days( 20 , "music" , "vlog" , "asmr" , "vlog" , "asmr" , "vlog" , "asmr" ) , [] , {} , {} , self.TODAY )
        self.assertGreater( made.share[ "vlog" ] , 2 * made.share[ "podcast" ] )
        self.assertLess( made.place[ "music" ] , 0.1 )
        self.assertGreater( made.follow[ ( "vlog" , "asmr" ) ] , 1.4 )
        self.assertEqual( made.size , 7 )
        self.assertEqual( made.channels[ "vlog" ][ 0 ] , ( "UCvlog" , "vlog" , 60 ) )

    def test_one_evening_moves_little( self ) -> None:
        made = learn.learn( self.days( 1 , *[ "movie" ] * 5 ) , [] , {} , {} , self.TODAY )
        self.assertLess( made.share[ "movie" ] , 0.25 )

    def test_skips_and_their_reasons( self ) -> None:
        def skip( why: str ) -> learn.Learned:
            return learn.learn( self.days( 10 , "vlog" , "asmr" ) , [ { "video": "v" , "why": why , "duration": 3600 , "at": self.TODAY.isoformat() } ] , { "v": "vlog" } , { "v": "UCa" } , self.TODAY )

        self.assertGreater( skip( "never" ).against[ "UCa" ] , skip( "" ).against[ "UCa" ] )
        self.assertEqual( skip( "not_now" ).against.get( "UCa" , 0 ) , 0 )
        self.assertLess( skip( "mood" ).share[ "vlog" ] , skip( "not_now" ).share[ "vlog" ] )
        self.assertEqual( ( skip( "long" ).length_cost( "vlog" , 3600 ) , skip( "long" ).length_cost( "vlog" , 600 ) ) , ( 0.2 , 0 ) )

    def test_no_kind_twice_in_a_row( self ) -> None:
        learned = learn.Learned()
        for wanted in ( { "vlog": 3 , "asmr": 2 , "tv": 2 } , { "vlog": 4 , "asmr": 2 , "tv": 1 } , { "vlog": 1 , "asmr": 1 } ):
            order = learn.arrange( wanted , learned )
            self.assertEqual( { kind: order.count( kind ) for kind in wanted } , wanted )
            self.assertTrue( all( a != b for a , b in zip( order , order[ 1: ] , strict=False ) ) , order )
        self.assertEqual( learn.arrange( { "vlog": 3 } , learned ) , [ "vlog" ] * 3 )


class RecipeTest( unittest.TestCase ):
    def test_the_last_open_part_takes_the_rest( self ) -> None:
        learned = learn.Learned()
        for size in ( 1 , 3 , 8 , 20 ):
            counts = build.counts( recipe.now_playing() , learned , size )
            self.assertEqual( counts[ 0 ] , 1 )
            self.assertGreaterEqual( min( counts ) , 0 )
        self.assertEqual( sum( build.counts( recipe.now_playing() , learned , 12 ) ) , 12 )

    def test_a_recipe_from_a_file_is_checked( self ) -> None:
        self.assertEqual( recipe.clean( { **recipe.now_playing() , "made_day": "x" } ) , recipe.now_playing() )
        for bad in ( None , [] , {} , { "style": "x" , "steps": [ recipe.step( "vlog" ) ] } , { "style": "calm" , "steps": [ { "kinds": [ "x" ] } ] } ):
            self.assertEqual( recipe.clean( bad ) , {} )
        made = recipe.clean( { "style": "calm" , "steps": [ { "kinds": [ "vlog" , "x" ] , "count": 999 } , "x" ] , "size": -4 , "hour": 99 , "keepers": True } )
        self.assertEqual( ( made[ "steps" ] , made[ "size" ] , made[ "hour" ] , made[ "keepers" ] ) , ( [ recipe.step( "vlog" , count=recipe.MAX_COUNT ) ] , 0 , 23 , 0 ) )


class MixesTest( RoutesTestCase ):
    NOW = datetime( 2026 , 6 , 30 , 12 , tzinfo=UTC )

    def setUp( self ) -> None:
        super().setUp()
        self.key , _ = api_keys.issue_api_key( self.store , self.user.id , "Player" , users.ROLE_USER , 3600 )
        self.uid = self.user.id
        self.titles: dict[ str , str ] = {}

    def send( self , path: str , body: dict[ str , Any ] | None = None , expect: int = 200 ) -> Any:
        status , reply = self.call( "POST" if body is not None else "GET" , path , key=self.key , body=body )
        self.assertEqual( status , expect , reply )
        return reply

    def publish( self , channel: str , *videos: tuple[ str , str , float , float ] , **more: Any ) -> None:
        """videos are (id, title, minutes, days ago)."""
        catalog = Catalog( self.store )
        catalog.save_videos( [ each[ 0 ] for each in videos ] , [ {
            "id": video , "snippet": { "title": title , "channelId": channel , "channelTitle": channel , "publishedAt": to_iso( self.NOW - timedelta( days=ago ) ) } , "contentDetails": { "duration": f"PT{int( minutes * M )}S" } , **more ,
        } for video , title , minutes , ago in videos ] )
        catalog.note_channels( [ ( channel , channel , "" ) ] )

    def play( self , ago: int , video: str , title: str , channel: str , minutes: float , percent: int = 95 ) -> None:
        day = ( self.NOW - timedelta( days=ago ) ).date().isoformat()
        history.read_page( self.store , self.uid , { day: [ { **history.EMPTY , "video": video , "title": title , "channel": channel , "channel_id": channel , "duration": int( minutes * M ) } ] } )
        watched.read_estimates( self.store , self.uid , [ ( video , percent ) ] ) if hasattr( watched , "read_estimates" ) else None

    def library( self ) -> None:
        for channel , title , minutes in ( ( "UCsong" , "{n} official music video" , 4 ) , ( "UCvlog" , "vlog day {n}" , 15 ) , ( "UCsleep" , "ASMR {n}" , 30 ) , ( "UCtalk" , "The Podcast - Episode {n}" , 60 ) , ( "UCshow" , "Mermaids Season 1 Episode {n}" , 24 ) ):
            self.publish( channel , *[ ( f"{channel}{n}" , title.format( n=n ) , minutes , 200 - n ) for n in range( 1 , 16 ) ] )
            for n in range( 1 , 4 ):
                self.play( 10 - n , f"{channel}{n}" , title.format( n=n ) , channel , minutes )
        owned.set_subscriptions( self.store , self.uid , { each: { "title": each } for each in ( "UCsong" , "UCvlog" , "UCsleep" , "UCtalk" , "UCshow" ) } )

    def world( self ) -> build.World:
        return build.read( self.store , self.uid , self.NOW , self.NOW.date() )

    def mix( self , name: str = "now-playing" ) -> lists.OwnList:
        found = lists.called( self.store , self.uid , name )
        assert found is not None
        return found

    # -- choosing -------------------------------------------------------------

    def test_a_day_begins_with_a_song_and_takes_turns( self ) -> None:
        self.library()
        build.run_person( self.store , self.uid , self.NOW )
        found = self.mix()
        order = [ each[ "why" ][ "kind" ] for each in found.items ]
        self.assertEqual( len( order ) , learn.SIZE )
        self.assertEqual( order[ :2 ] , [ "music" , "vlog" ] )
        rest = order[ order.index( next( kind for kind in order[ 1: ] if kind != "vlog" ) ): ]
        self.assertTrue( all( a != b for a , b in zip( rest , rest[ 1: ] , strict=False ) ) , order )
        self.assertFalse( { each[ "video" ] for each in found.items } & { f"{channel}{n}" for channel in ( "UCsong" , "UCvlog" ) for n in ( 1 , 2 , 3 ) } )
        self.assertTrue( all( each[ "batch" ] for each in found.items ) )

    def test_a_show_goes_on_with_its_next_episodes( self ) -> None:
        self.library()
        self.assertEqual( set( build.next_episodes( self.world() ) ) , { "UCshow4" , "UCshow5" , "UCshow6" } )
        build.run_person( self.store , self.uid , self.NOW )
        # Whatever Now Playing left for it, in order.
        shown = [ each[ "why" ][ "episode" ] for each in self.mix( "tv-movies" ).items if each[ "why" ][ "code" ] == build.EPISODE ]
        self.assertEqual( shown , sorted( shown ) )
        everything = [ each[ "video" ] for one in lists.of_person( self.store , self.uid ) for each in one.items ]
        self.assertEqual( len( everything ) , len( set( everything ) ) )

    def test_what_is_never_chosen( self ) -> None:
        self.library()
        self.publish( "UCvlog" , ( "short" , "vlog short" , 0.5 , 1 ) , ( "trailer" , "vlog official trailer" , 3 , 1 ) , ( "closed" , "vlog closed" , 10 , 1 ) , ( "fine" , "vlog fine" , 10 , 1 ) )
        self.publish( "UCvlog" , ( "closed" , "vlog closed" , 10 , 1 ) , status={ "embeddable": False } )
        suggestions.answer( self.store , self.uid , { "video": "UCvlog5" } , False )
        for video , why in ( ( "UCvlog6" , "never" ) , ( "UCvlog7" , "not_now" ) ):
            skips.add( self.store , self.uid , lists.new_item( video ) , "x" , "X" , 3 , why , False )
        with mock.patch.object( build , "NEWEST" , 100 ):
            with self.store.transaction() as tx:
                found = lists.create_tx( tx , self.uid , "M" , lists.KIND_DAILY , mix=recipe.now_playing() )
            offered = { each.video: each for each in build.candidates( self.world() , found )[ "vlog" ] }
        self.assertFalse( { "short" , "trailer" , "closed" , "UCvlog5" , "UCvlog6" , "UCvlog1" } & set( offered ) )
        self.assertEqual( offered[ "fine" ].code , build.NEW )
        # Not now is over after some days; the skip was written today.
        self.assertIn( "UCvlog8" , offered )

    def test_removing_by_hand_teaches( self ) -> None:
        self.library()
        with self.store.transaction() as tx:
            found = lists.create_tx( tx , self.uid , "M" , lists.KIND_DAILY , mix=recipe.now_playing() )
        item = { **lists.new_item( "UCvlog9" ) , "why": { "code": "older" , "kind": "vlog" , "channel": "UCvlog" } }
        found.put_in( [ item ] )
        found.take_out( [ item[ "id" ] ] , lists.GONE_HAND )
        with mock.patch.object( build , "_days" , return_value=1.0 ):
            self.assertIn( "UCvlog9" , build.blocked( self.world() , found ) )
        self.assertAlmostEqual( build.against( self.world() , found )[ "UCvlog" ] , build.HAND_AGAINST )
        found.gone[ 0 ][ "why" ] = lists.GONE_BATCH
        self.assertAlmostEqual( build.against( self.world() , found )[ "UCvlog" ] , build.BATCH_AGAINST )

    # -- when -----------------------------------------------------------------

    def test_the_next_day_replaces_the_batch_and_brings_keepers_up( self ) -> None:
        self.library()
        self.publish( "UCkeep" , *[ ( f"k{n}" , f"keeper {n}" , 10 , 900 ) for n in range( 5 ) ] )
        build.run_person( self.store , self.uid , self.NOW )

        def keep( tx: Any , found: lists.OwnList ) -> None:
            found.put_in( [ lists.new_item( f"k{n}" , duration=600 , stays="keep" ) for n in range( 5 ) ] )
            for each in found.items:
                each[ "day" ] = "2026-06-30"

        lists.change( self.store , self.uid , "now-playing" , keep )
        first = { each[ "video" ] for each in self.mix().items if each[ "batch" ] }
        self.assertEqual( build.run_person( self.store , self.uid , self.NOW + timedelta( hours=3 ) ) , 0 )
        tomorrow = self.NOW + timedelta( days=1 )
        with mock.patch.object( lists , "utc_now" , return_value=tomorrow ):
            self.assertGreater( build.run_person( self.store , self.uid , tomorrow ) , 0 )
        found = self.mix()
        second = [ each[ "video" ] for each in found.items if each[ "batch" ] ]
        self.assertFalse( first & set( second ) )
        self.assertEqual( { each[ "video" ] for each in found.items if not each[ "batch" ] } , { f"k{n}" for n in range( 5 ) } )
        last = max( n for n , each in enumerate( found.items ) if each[ "batch" ] )
        self.assertEqual( { each[ "video" ] for each in found.items[ :last ] if not each[ "batch" ] } , { "k3" , "k4" } )
        self.assertEqual( found.current , "" )

    def test_it_waits_for_its_hour_and_for_who_is_watching( self ) -> None:
        self.library()
        build.begin( self.store , self.uid )
        found = self.mix()
        self.assertFalse( build.is_due( self.store , found , self.NOW.replace( hour=4 ) ) )
        self.assertTrue( build.is_due( self.store , found , self.NOW.replace( hour=5 ) ) )
        found.put_in( [ lists.new_item( "k1" ) ] )
        for ago , due in ( ( 1 , False ) , ( 11 , True ) ):
            with mock.patch.object( build.places , "of_video" , return_value=mock.Mock( last_at=self.NOW - timedelta( minutes=ago ) ) ):
                self.assertEqual( build.is_due( self.store , found , self.NOW ) , due )

    def test_one_that_empties_is_filled_when_low( self ) -> None:
        self.library()
        build.run_person( self.store , self.uid , self.NOW )
        full = len( self.mix( "podcasts" ).items )
        self.assertGreater( full , build.LOW )
        lists.change( self.store , self.uid , "podcasts" , lambda _ , found: found.take_out( [ each[ "id" ] for each in found.items[ 1: ] ] , lists.GONE_WATCHED ) )
        self.assertFalse( build.is_due( self.store , self.mix( "podcasts" ) , self.NOW + timedelta( minutes=30 ) ) )
        self.assertTrue( build.is_due( self.store , self.mix( "podcasts" ) , self.NOW + timedelta( minutes=61 ) ) )

    def test_the_first_playlists_are_made_once( self ) -> None:
        self.assertFalse( build.begin( self.store , self.uid ) )
        self.library()
        with self.store.transaction() as tx:
            lists.create_tx( tx , self.uid , "Podcasts" , lists.KIND_KEEP )
        self.assertTrue( build.begin( self.store , self.uid ) )
        self.assertEqual( sorted( each.slug for each in lists.of_person( self.store , self.uid ) ) , [ "music" , "now-playing" , "podcasts" , "sleep" , "tv-movies" ] )
        self.assertEqual( self.mix( "podcasts" ).mix , {} )
        lists.delete( self.store , self.uid , "music" )
        self.assertFalse( build.begin( self.store , self.uid ) )
        self.assertIsNone( lists.called( self.store , self.uid , "music" ) )

    # -- what the page and the menu do ----------------------------------------

    def test_a_mix_is_shown_set_and_switched_off( self ) -> None:
        self.library()
        build.begin( self.store , self.uid )
        shown = self.send( "/api/lists/now-playing/mix" )
        self.assertEqual( ( shown[ "on" ] , shown[ "size" ] , [ each[ "kinds" ] for each in shown[ "steps" ] ][ 0 ] ) , ( True , 0 , [ "music" ] ) )
        self.assertEqual( sum( each[ "learned" ] for each in shown[ "steps" ] ) , shown[ "learned_size" ] )
        self.send( "/api/lists/now-playing/mix" , { "on": True , "size": 5 , "steps": [ { "kinds": [ "asmr" ] , "count": 2 } , { "kinds": [ "vlog" ] } ] } )
        shown = self.send( "/api/lists/now-playing/mix" )
        self.assertEqual( ( shown[ "size" ] , [ each[ "learned" ] for each in shown[ "steps" ] ] , shown[ "keepers" ] ) , ( 5 , [ 2 , 3 ] , 2 ) )
        self.assertEqual( self.send( "/api/lists/now-playing/mix/make" , {} )[ "count" ] , 5 )
        items = self.send( "/api/lists/now-playing" )[ "items" ]
        self.assertEqual( [ each[ "why" ][ "kind" ] for each in items ] , [ "asmr" ] * 2 + [ "vlog" ] * 3 )
        before = { each[ "video" ][ "id" ] for each in items }
        self.assertEqual( self.send( "/api/lists/now-playing/mix/make" , {} )[ "count" ] , 5 )
        self.assertFalse( before & { each[ "video" ][ "id" ] for each in self.send( "/api/lists/now-playing" )[ "items" ] } )
        self.send( "/api/lists/now-playing/mix" , { "on": False } )
        self.assertFalse( self.send( "/api/lists/now-playing" )[ "playlist" ][ "mix" ] )
        self.send( "/api/lists/now-playing/mix/make" , {} , expect=409 )
        self.send( "/api/lists/nothing/mix" , expect=404 )

    def test_saying_what_a_video_is( self ) -> None:
        self.library()
        self.assertEqual( { **self.send( "/api/kinds?video=UCvlog5" ) , "channel_title": "" } , { "kind": "vlog" , "why": "title" , "channel_id": "UCvlog" , "channel_title": "" } )
        self.assertEqual( self.send( "/api/kinds" , { "video": "UCvlog5" , "kind": "learning" } )[ "why" ] , "said" )
        self.send( "/api/kinds" , { "video": "UCvlog6" , "kind": "podcast" , "whole_channel": True } )
        self.assertEqual( [ self.send( f"/api/kinds?video=UCvlog{n}" )[ "kind" ] for n in ( 5 , 6 , 7 ) ] , [ "learning" , "podcast" , "podcast" ] )
        self.send( "/api/kinds" , { "video": "UCvlog5" , "kind": "" } )
        self.assertEqual( self.send( "/api/kinds?video=UCvlog5" )[ "kind" ] , "podcast" )
        self.assertEqual( self.send( "/api/kinds?video=unknown" )[ "kind" ] , "" )
        self.send( "/api/kinds" , { "video": "unknown" , "kind": "vlog" , "whole_channel": True } , expect=404 )

    def test_more_and_less_like_this( self ) -> None:
        self.library()
        self.send( "/api/taste/UCvlog5" , { "say": "less" } )
        record = suggestions.get( self.store , self.uid , "UCvlog5" )
        assert record is not None
        self.assertEqual( ( record[ "answer" ] , record[ "channel_id" ] ) , ( suggestions.NO , "UCvlog" ) )
        self.send( "/api/taste/UCvlog5" , { "say": "" } )
        self.assertEqual( ( suggestions.get( self.store , self.uid , "UCvlog5" ) or {} )[ "answer" ] , "" )

    def said( self , video: str ) -> tuple[ Any , ... ]:
        record = suggestions.get( self.store , self.uid , video ) or {}
        return tuple( record.get( name ) for name in ( "answer" , "scoped" , "lists" , "kind" ) )

    def test_more_like_this_counts_most_where_it_was_said( self ) -> None:
        self.library()
        with self.store.transaction() as tx:
            here , there = ( lists.create_tx( tx , self.uid , name , lists.KIND_DAILY , mix=recipe.now_playing() ) for name in ( "Here" , "There" ) )

        def scores( place: lists.OwnList ) -> dict[ str , float ]:
            return { each.video: each.score for found in build.candidates( self.world() , place ).values() for each in found }

        self.publish( "UCvlog" , ( "talk" , "The Podcast - Episode 90" , 60 , 300 ) )
        before = { place.id: scores( place ) for place in ( here , there ) }
        self.send( "/api/taste/UCvlog5" , { "say": "more" , "list": here.slug } )
        self.assertEqual( self.said( "UCvlog5" ) , ( "yes" , True , [ here.id ] , "vlog" ) )

        def gain( place: lists.OwnList , video: str ) -> float:
            return scores( place )[ video ] - before[ place.id ][ video ]

        full , half , little = ( 0.4 * weight / ( weight + 2 ) for weight in ( suggestions.IN_PLAYLIST , suggestions.SAME_KIND , suggestions.ELSEWHERE ) )
        # The trends learn a little from it as well, the same in both.
        self.assertAlmostEqual( gain( here , "UCvlog8" ) - gain( there , "UCvlog8" ) , full - half )
        self.assertAlmostEqual( gain( here , "talk" ) - gain( there , "talk" ) , full - little )
        self.assertGreater( gain( there , "UCvlog8" ) , gain( there , "talk" ) )
        # Nothing about other channels.
        self.assertLess( abs( gain( here , "UCsleep8" ) ) , 0.05 )

    def test_not_interested_is_never_chosen_anywhere( self ) -> None:
        self.library()
        with self.store.transaction() as tx:
            here , there = ( lists.create_tx( tx , self.uid , name , lists.KIND_DAILY , mix=recipe.now_playing() ) for name in ( "Here" , "There" ) )
        self.send( "/api/taste/UCvlog5" , { "say": "less" , "list": here.id } )
        self.assertIn( "UCvlog5" , build.blocked( self.world() , there ) )

    def test_many_at_once_and_back_one_by_one( self ) -> None:
        self.library()
        with self.store.transaction() as tx:
            here , there = ( lists.create_tx( tx , self.uid , name , lists.KIND_KEEP ) for name in ( "Here" , "There" ) )
        suggestions.answer( self.store , self.uid , { "video": "UCvlog5" } , False )
        both = [ "UCvlog5" , "UCsong5" ]
        self.send( "/api/taste" , { "videos": both , "say": "more" , "list": here.id } )
        self.send( "/api/taste" , { "videos": both , "say": "more" , "list": there.id } )
        self.assertEqual( self.said( "UCsong5" ) , ( "yes" , True , [ here.id , there.id ] , "music" ) )
        self.send( "/api/taste" , { "videos": both , "say": "" } )
        self.assertEqual( self.said( "UCsong5" )[ 2 ] , [ here.id ] )
        self.send( "/api/taste" , { "videos": both , "say": "" } )
        self.assertEqual( [ self.said( each ) for each in both ] , [ ( "no" , False , [] , "" ) , ( "" , False , [] , "" ) ] )
        self.send( "/api/taste" , { "videos": both , "say": "more" , "list": "nothing" } , expect=404 )

    def test_a_copied_account_keeps_where_it_was_said( self ) -> None:
        from app.library import parts
        from app.models.user_data import CopyOptions , IDMap

        self.library()
        for user in ( self.uid , self.admin.id ):
            with self.store.transaction() as tx:
                lists.create_tx( tx , user , "Mine" , lists.KIND_KEEP )
        self.send( "/api/taste/UCvlog5" , { "say": "more" , "list": "mine" } )
        with self.store.transaction() as tx:
            parts._copy_by_export( parts.export_offers , parts.import_offers )( tx , self.user , self.admin , IDMap() , CopyOptions() )
        theirs = lists.called( self.store , self.admin.id , "mine" )
        record = suggestions.get( self.store , self.admin.id , "UCvlog5" )
        assert theirs is not None and record is not None
        self.assertEqual( ( record[ "scoped" ] , record[ "lists" ] , record[ "kind" ] ) , ( True , [ theirs.id ] , "vlog" ) )

    def test_the_day_is_the_persons_own( self ) -> None:
        self.send( "/api/timezone" , { "timezone": "Asia/Tokyo" } )
        self.assertEqual( build.local( self.store , self.uid , self.NOW ).hour , 21 )
        self.send( "/api/timezone" , { "timezone": "Mars/One" } , expect=409 )

    def test_a_copied_account_keeps_mix_timing_and_kinds( self ) -> None:
        from app.library import parts
        from app.models.user_data import CopyOptions , IDMap

        item = { **lists.new_item( "UCvlog5" ) , "limit": 1800 , "start_at": 12 , "end_at": 900 , "from_time": "21:00" , "to_time": "23:30" , "why": { "code": "episode" , "kind": "tv" , "channel": "UCx" , "plays": 3 , "finishes": 2 , "season": 1 , "episode": 4 } }
        with self.store.transaction() as tx:
            lists.create_tx( tx , self.uid , "M" , lists.KIND_DAILY , [ item ] , mix=recipe.now_playing() )
        kinds.say( self.store , self.uid , "vlog" , channel="UCx" )
        with self.store.transaction() as tx:
            for export , import_ in ( ( parts.export_lists , parts.import_lists ) , ( parts.export_kinds , parts.import_kinds ) ):
                for copied in ( 1 , 0 ):
                    self.assertEqual( parts._copy_by_export( export , import_ )( tx , self.user , self.admin , IDMap() , CopyOptions() ).copied , copied )
        found = lists.of_person( self.store , self.admin.id )[ 0 ]
        self.assertEqual( { **found.items[ 0 ] , "id": "" } , { **item , "id": "" } )
        self.assertEqual( found.mix , recipe.now_playing() )
        self.assertEqual( kinds.said_by( self.store , self.admin.id ).channels , { "UCx": "vlog" } )

    def test_an_older_catalog_gets_its_new_columns( self ) -> None:
        self.publish( "UCa" , ( "old" , "vlog" , 10 , 3 ) )
        catalog = Catalog( self.store )
        connection = sqlite3.connect( catalog.path )
        for name in ( "videos_playable" , "videos_listed" , "videos_unsure" , "videos_no_category" ):
            connection.execute( f"DROP INDEX {name}" )
        for name in ( "category" , "topics" , "embeddable" ):
            connection.execute( f"ALTER TABLE videos DROP COLUMN {name}" )
        connection.commit()
        connection.close()
        Catalog._ready.discard( catalog.path )
        self.assertEqual( [ each[ "id" ] for each in catalog.pool( [ "UCa" ] , 5 , 5 , 0 ) ] , [ "old" ] )


if __name__ == "__main__":
    unittest.main()

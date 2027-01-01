"""Refreshing playlists against a fake YouTube: what leaves, what goes in, that
nothing is written before a person approves it, what happens when units run
out, undo, and that no one reaches anyone else's."""
from __future__ import annotations

import json
import unittest
from datetime import UTC , datetime , timedelta
from typing import Any
from unittest import mock

from app.library import history , owned , suggestions , watched
from app.library.catalog import Catalog
from app.models import to_iso , users , youtube_accounts
from app.playlists import apply , job , planner , rules , runs
from app.playlists.planner import Pick , Played
from app.tests.route_support import RoutesTestCase
from app.youtube import client , quota , web

NOW = datetime.now( UTC ).replace( microsecond=0 )


def day( ago: int ) -> str:
    return ( NOW - timedelta( days=ago ) ).strftime( "%Y-%m-%d" )


def stamp( ago: float ) -> str:
    return ( NOW - timedelta( days=ago ) ).strftime( "%Y-%m-%dT%H:%M:%SZ" )


def item( video: str , ago: float = 20 ) -> dict[ str , Any ]:
    return { "item": f"i-{video}" , "video": video , "added": stamp( ago ) }


def pick( video: str , channel: str = "UCa" , likely: bool = True ) -> Pick:
    return Pick( video , channel , video , 600 , { "code": "new" } , likely=likely )


class PlannerTest( unittest.TestCase ):
    def plan( self , items: list[ Any ] , played: dict[ str , Played ] | None = None , percents: dict[ str , int ] | None = None , picks: list[ Pick ] | None = None , pinned: set[ str ] | None = None , fresh: bool = True , **changed: Any ) -> planner.Plan:
        return planner.plan( items , rules.Rules( **changed ) , pinned or set() , played or {} , percents or {} , picks or [] , day( 0 ) , fresh )

    def removed( self , *args: Any , **kwargs: Any ) -> list[ tuple[ str , str ] ]:
        return [ ( each[ "video" ] , each[ "reason" ][ "code" ] ) for each in self.plan( *args , **kwargs ).remove ]

    def test_finished_and_left_alone_leave_and_the_rest_stay( self ) -> None:
        items = [ item( each ) for each in ( "done" , "left" , "recent" , "never" ) ]
        played = { "done": Played( day( 0 ) ) , "left": Played( day( 7 ) ) , "recent": Played( day( 6 ) ) }
        self.assertEqual( self.removed( items , played , { "done": 90 , "left": 20 , "recent": 89 } ) , [ ( "done" , "finished" ) , ( "left" , "left" ) ] )
        self.assertEqual( self.removed( items , played , { "done": 90 } , left_days=0 ) , [ ( "done" , "finished" ) ] )
        self.assertEqual( self.removed( items , played , { "done": 90 } , removals=False ) , [] )

    def test_one_watched_before_it_was_added_stays( self ) -> None:
        self.assertEqual( self.removed( [ item( "a" , 5 ) ] , { "a": Played( day( 30 ) ) } , { "a": 100 } ) , [] )
        # On the day itself the time decides.
        added = datetime.fromisoformat( day( 5 ) + "T12:00:00+00:00" )
        same = [ { "item": "i" , "video": "a" , "added": added.strftime( "%Y-%m-%dT%H:%M:%SZ" ) } ]
        for hours , expected in ( ( -1 , [] ) , ( 1 , [ ( "a" , "finished" ) ] ) ):
            self.assertEqual( self.removed( same , { "a": Played( day( 5 ) , to_iso( added + timedelta( hours=hours ) ) ) } , { "a": 100 } ) , expected )

    def test_pinned_stays_and_new_ones_go_below_it( self ) -> None:
        made = self.plan( [ item( "p" ) , item( "x" ) ] , { "p": Played( day( 1 ) ) } , { "p": 100 } , [ pick( "n" ) ] , { "p" } )
        self.assertEqual( ( made.remove , [ each.video for each in made.add ] , made.position ) , ( [] , [ "n" ] , 1 ) )

    def test_caps_hold_and_the_rest_is_offered( self ) -> None:
        picks = [ pick( "a1" ) , pick( "a2" ) , pick( "a3" ) , pick( "b1" , "UCb" ) , pick( "c1" , "UCc" , False ) , pick( "x" , "UCd" ) , pick( "d1" , "UCd" ) ]
        made = self.plan( [ item( "x" ) ] , picks=picks , adds=3 , per_channel=2 )
        self.assertEqual( [ each.video for each in made.add ] , [ "a1" , "a2" , "b1" ] )
        self.assertEqual( [ each.video for each in made.over ] , [ "a3" , "c1" , "d1" ] )
        self.assertIn( "c1" , [ each.video for each in self.plan( [] , picks=picks , picky=False ).add ] )
        self.assertEqual( self.plan( [] , picks=picks , subscriptions=False ).add , [] )

    def test_an_old_history_holds_back_only_the_left_alone( self ) -> None:
        made = self.plan( [ item( "done" ) , item( "left" ) ] , { "done": Played( day( 9 ) ) , "left": Played( day( 9 ) ) } , { "done": 100 } , fresh=False )
        self.assertEqual( ( [ each[ "video" ] for each in made.remove ] , made.held ) , ( [ "done" ] , 1 ) )

    def test_more_than_half_is_many( self ) -> None:
        items = [ item( str( n ) ) for n in range( 10 ) ]
        for count , many in ( ( 5 , False ) , ( 6 , True ) ):
            played = { str( n ): Played( day( 1 ) ) for n in range( count ) }
            self.assertEqual( self.plan( items , played , dict.fromkeys( played , 100 ) ).many , many )


class RulesTest( unittest.TestCase ):
    def test_due_once_a_day_at_its_own_time( self ) -> None:
        managed = rules.Managed( 1 , "PL" , on=True , approved=True , rules=rules.Rules( at="06:00" , timezone="America/New_York" ) )
        early , late = datetime( 2026 , 12 , 22 , 10 , 59 , tzinfo=UTC ) , datetime( 2026 , 12 , 22 , 11 , 0 , tzinfo=UTC )
        managed.day = "2026-12-21"
        self.assertEqual( ( managed.due( early ) , managed.due( late ) ) , ( False , True ) )
        self.assertEqual( managed.next_at( early ) , late )
        # One missed until after midnight is still made.
        managed.day = "2026-12-20"
        self.assertTrue( managed.due( early ) )
        managed.day , managed.waiting = "2026-12-20" , "many"
        self.assertFalse( managed.due( late ) )
        managed.waiting = ""
        managed.day = "2026-12-22"
        self.assertFalse( managed.due( late ) )
        self.assertEqual( managed.next_at( late ) , late + timedelta( days=1 ) )
        self.assertFalse( rules.Managed( 1 , "PL" , on=True ).due( late ) )

    def test_bad_rules_are_refused( self ) -> None:
        for bad in ( { "at": "25:00" } , { "timezone": "Nowhere" } , { "adds": 51 } , { "adds": True } , { "finished": 0 } , { "longest": 5 , "shortest": 9 } , { "channels": [ 1 ] } , { "removals": 1 } , [] ):
            with self.assertRaises( ValueError , msg=str( bad ) ):
                rules.checked( bad )


class FakePlaylist:
    """One YouTube playlist that can be changed."""

    def __init__( self , *entries: tuple[ str , float ] ) -> None:
        self.items = [ item( video , ago ) for video , ago in entries ]
        self.writes: list[ tuple[ str , str ] ] = []
        self.fail: list[ tuple[ int , str ] | Exception | None ] = []
        self.by_hand = True
        self.made = 0

    @property
    def videos( self ) -> list[ str ]:
        return [ each[ "video" ] for each in self.items ]

    def send( self , method: str , url: str , * , query: dict[ str , Any ] , body: Any = None , token: str = "" ) -> web.Reply:
        if url == client.API + "videos":
            return web.Reply( 200 , json.dumps( { "items": [ { "id": each , "snippet": { "title": each , "channelId": "UCn" , "publishedAt": stamp( 1 ) } , "contentDetails": { "duration": "PT600S" } } for each in query[ "id" ].split( "," ) ] } ).encode() )
        assert url == client.API + "playlistItems" , url
        if method == "GET":
            found = [ each for each in self.items if query.get( "videoId" , each[ "video" ] ) == each[ "video" ] ]
            start = int( query.get( "pageToken" , 0 ) )
            rows = [ self.row( each ) for each in found[ start:start + 50 ] ]
            return web.Reply( 200 , json.dumps( { "items": rows , **( { "nextPageToken": str( start + 50 ) } if start + 50 < len( found ) else {} ) } ).encode() )
        problem = self.fail.pop( 0 ) if self.fail else None
        if isinstance( problem , Exception ):
            raise problem
        if problem is not None:
            return self.no( *problem )
        if method == "DELETE":
            at = next( ( n for n , each in enumerate( self.items ) if each[ "item" ] == query[ "id" ] ) , None )
            if at is None:
                return self.no( 404 , "playlistItemNotFound" )
            self.writes.append( ( "remove" , self.items.pop( at )[ "video" ] ) )
            return web.Reply( 204 , b"" )
        video , position = body[ "snippet" ][ "resourceId" ][ "videoId" ] , body[ "snippet" ].get( "position" )
        if position is not None and not self.by_hand:
            return self.no( 400 , "manualSortRequired" )
        self.made += 1
        entry = { "item": f"new{self.made}" , "video": video , "added": stamp( 0 ) }
        self.items.insert( len( self.items ) if position is None else position , entry )
        self.writes.append( ( "add" , video ) )
        return web.Reply( 200 , json.dumps( self.row( entry ) ).encode() )

    def row( self , entry: dict[ str , Any ] ) -> dict[ str , Any ]:
        return { "id": entry[ "item" ] , "snippet": { "title": entry[ "video" ] , "publishedAt": entry[ "added" ] , "position": self.items.index( entry ) , "resourceId": { "videoId": entry[ "video" ] } } , "contentDetails": { "videoId": entry[ "video" ] } }

    @staticmethod
    def no( status: int , reason: str ) -> web.Reply:
        return web.Reply( status , json.dumps( { "error": { "errors": [ { "reason": reason } ] } } ).encode() )


class RefreshTest( RoutesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.uid = self.user.id
        self.fake = FakePlaylist( ( "pin" , 100 ) , ( "done" , 20 ) , ( "left" , 20 ) , ( "keep" , 20 ) , ( "again" , 2 ) , ( "e1" , 20 ) , ( "e2" , 20 ) )
        youtube_accounts.connect( self.store , self.uid , "UCme" , "Me" , "" , "refresh" )
        client.remember_token( self.store.scope , self.uid , "token" , 3600 )
        owned.set_subscriptions( self.store , self.uid , { "UCa": { "id": "s" , "since": "" } , "UCb": { "id": "s" , "since": "" } } )
        owned.save_playlist( self.store , owned.Playlist( "PL1" , self.uid , "Now" , items=[ dict( each ) for each in self.fake.items ] ) )
        self.video( "pin" , "UCz" , 900 , seconds=1 )
        for name in ( "done" , "left" , "keep" , "again" , "e1" , "e2" ):
            self.video( name , "UCz" , 900 )
        for n in range( 3 ):
            self.video( f"a{n}" , "UCa" , 0.1 * ( n + 1 ) )
        self.video( "b0" , "UCb" , 1 )
        self.video( "old" , "UCa" , 5 )
        self.video( "short" , "UCa" , 0.2 , seconds=30 )
        Catalog( self.store ).set_short( { "short": True } )
        self.watch( "done" , 1 , 95 )
        self.watch( "left" , 8 , 30 )
        self.watch( "keep" , 2 , 30 )
        self.watch( "again" , 40 , 100 )
        # Alpha is the channel this person plays, so its videos rank first.
        self.watch( "old" , 3 , 100 )
        history.mark_heard( self.store , self.uid )
        patched = mock.patch.object( job , "of_person" , lambda control: self.api )
        patched.start()
        self.addCleanup( patched.stop )
        mock.patch( "app.routes.suggestions.of_person" , lambda control: self.api ).start()
        self.addCleanup( mock.patch.stopall )
        mock.patch.object( apply.time , "sleep" ).start()
        self.path = "/api/playlists/PL1/managed"

    def api( self , store: Any , user_id: int ) -> client.YouTube:
        return client.YouTube( self.control , store , user_id , send=self.fake.send )

    def video( self , name: str , channel: str , ago: float , seconds: int = 600 ) -> None:
        Catalog( self.store ).save_videos( [ name ] , [ { "id": name , "snippet": { "title": name , "channelId": channel , "publishedAt": stamp( ago ) } , "contentDetails": { "duration": f"PT{seconds}S" } } ] )

    def watch( self , video: str , ago: int , percent: int ) -> None:
        history.read_page( self.store , self.uid , { day( ago ): [ { "video": video , "duration": 600 } ] } )
        watched.estimate( self.store , self.uid , { video: percent } )

    def post( self , path: str , cookie: str = "" , **body: Any ) -> tuple[ int , Any ]:
        cookie = cookie or self.user_cookie
        return self.call( "POST" , path , cookie=cookie , body={ **body , "csrf_token": self.csrf( cookie ) } )

    def manage( self , **changed: Any ) -> None:
        self.assertEqual( self.post( self.path , on=True )[ 0 ] , 200 )
        self.assertEqual( self.post( self.path + "/rules" , **{ "picky": False , **changed } )[ 0 ] , 200 )

    def approve( self ) -> None:
        _ , preview = self.call( "GET" , self.path + "/preview" , cookie=self.user_cookie )
        self.assertEqual( self.post( self.path + "/approve" , remove=[ each[ "id" ] for each in preview[ "remove" ] ] )[ 0 ] , 200 )

    def run_job( self ) -> tuple[ int , int , list[ str ] ]:
        return job.run_instance( self.store , self.api )

    def again( self ) -> None:
        """As if a day had passed."""
        rules.update( self.store , self.uid , "PL1" , lambda found: ( setattr( found , "day" , "" ) , setattr( found , "counted" , "" ) , setattr( found , "retry_at" , None ) , setattr( found , "rules" , rules.checked( { **found.rules.to_record() , "at": "00:00" } ) ) ) )

    def state( self ) -> Any:
        return rules.get( self.store , self.uid , "PL1" )

    def test_nothing_is_written_before_the_preview_is_approved( self ) -> None:
        self.manage()
        self.assertEqual( self.state().pinned , [ "pin" ] )
        self.again()
        self.run_job()
        self.assertEqual( self.post( self.path + "/refresh" )[ 0 ] , 409 )
        self.assertEqual( self.fake.writes , [] )
        status , preview = self.call( "GET" , self.path + "/preview" , cookie=self.user_cookie )
        self.assertEqual( status , 200 )
        self.assertEqual( [ ( each[ "id" ] , each[ "reason" ][ "code" ] ) for each in preview[ "remove" ] ] , [ ( "done" , "finished" ) , ( "left" , "left" ) ] )
        self.assertEqual( [ each[ "id" ] for each in preview[ "add" ] ] , [ "a0" , "a1" , "b0" ] )
        self.assertEqual( self.fake.writes , [] )

    def test_a_refresh_matches_its_preview_and_undo_puts_it_all_back( self ) -> None:
        before = self.fake.videos
        self.manage()
        self.approve()
        self.assertEqual( self.run_job() , ( 1 , 5 , [] ) )
        after = [ "pin" , "a0" , "a1" , "b0" , "keep" , "again" , "e1" , "e2" ]
        self.assertEqual( self.fake.videos , after )
        self.assertEqual( [ each[ "video" ] for each in owned.playlist( self.store , self.uid , "PL1" ).items ] , after )
        self.assertEqual( quota.today( self.control ).background , 0 )
        # Once a day: another run changes nothing.
        self.assertEqual( self.run_job() , ( 0 , 0 , [] ) )
        _ , log = self.call( "GET" , self.path + "/log" , cookie=self.user_cookie )
        self.assertEqual( [ ( each[ "do" ] , each[ "video_id" ] ) for each in log[ "runs" ][ 0 ][ "changes" ] ] , self.fake.writes )
        self.assertEqual( self.post( self.path + "/undo" , run_id=log[ "runs" ][ 0 ][ "id" ] )[ 0 ] , 200 )
        self.run_job()
        self.assertEqual( self.fake.videos , before )
        self.assertEqual( self.post( self.path + "/undo" , run_id=log[ "runs" ][ 0 ][ "id" ] )[ 0 ] , 409 )
        # What was undone is neither added nor removed again the next day.
        self.again()
        self.run_job()
        self.assertEqual( self.fake.videos , [ "pin" , "a2" , *before[ 1: ] ] )

    def test_only_approved_removals_are_made( self ) -> None:
        self.manage( adds=0 )
        self.post( self.path + "/approve" , remove=[ "done" ] )
        self.run_job()
        self.assertEqual( self.fake.writes , [ ( "remove" , "done" ) ] )

    def test_what_someone_took_out_on_youtube_is_not_added_again( self ) -> None:
        self.manage()
        self.approve()
        self.run_job()
        del self.fake.items[ 1 ]
        self.fake.writes.clear()
        self.again()
        self.run_job()
        self.assertEqual( self.fake.writes , [ ( "add" , "a2" ) ] )
        self.assertIn( "a0" , self.state().dropped )

    def test_removing_more_than_half_waits( self ) -> None:
        self.manage( adds=0 )
        self.approve()
        self.run_job()
        self.fake.writes.clear()
        for name in ( "keep" , "again" , "e1" , "e2" ):
            self.watch( name , 0 , 100 )
        self.again()
        self.run_job()
        self.assertEqual( ( self.fake.writes , self.state().waiting ) , ( [] , "many" ) )
        self.approve()
        self.run_job()
        self.assertEqual( ( self.fake.videos , self.state().waiting ) , ( [ "pin" ] , "" ) )

    def test_waiting_adds_nothing_and_does_not_approve_itself( self ) -> None:
        self.manage( adds=0 )
        self.approve()
        self.run_job()
        self.fake.writes.clear()
        for name in ( "keep" , "again" , "e1" , "e2" ):
            self.watch( name , 0 , 100 )
        self.post( self.path + "/rules" , adds=20 )
        for _ in range( 3 ):
            self.again()
            self.run_job()
        self.assertEqual( ( self.fake.writes , self.state().waiting ) , ( [] , "many" ) )

    def test_an_approval_that_was_cut_short_still_covers_only_what_was_approved( self ) -> None:
        self.manage( adds=0 )
        self.post( self.path + "/approve" , remove=[ "done" ] )
        self.fake.fail = [ ( 503 , "backendError" ) ]
        self.run_job()
        self.assertEqual( ( self.fake.writes , self.state().allowed ) , ( [] , [ "done" ] ) )
        self.again()
        self.run_job()
        self.assertEqual( ( self.fake.writes , self.state().allowed ) , ( [ ( "remove" , "done" ) ] , None ) )

    def test_a_removal_that_got_no_answer_is_logged_and_can_be_undone( self ) -> None:
        self.manage( adds=0 )
        self.post( self.path + "/approve" , remove=[ "done" ] )
        self.fake.fail = [ web.WebError( "could not reach www.googleapis.com" ) ]
        self.run_job()
        # It had happened all the same.
        before = self.fake.videos
        del self.fake.items[ 1 ]
        self.again()
        self.run_job()
        run = runs.of_person( self.store , self.uid )[ -1 ]
        self.assertEqual( ( [ each[ "video" ] for each in run.changes ] , run.pending ) , ( [ "done" ] , None ) )
        self.assertEqual( self.post( self.path + "/undo" , run_id=run.id )[ 0 ] , 200 )
        self.run_job()
        self.assertEqual( self.fake.videos , before )

    def test_what_an_undo_put_back_stays_until_it_is_played_again( self ) -> None:
        self.watch( "done" , 0 , 95 )
        self.manage( adds=0 )
        self.approve()
        self.run_job()
        self.post( self.path + "/undo" , run_id=runs.of_person( self.store , self.uid )[ 0 ].id )
        self.run_job()
        self.fake.writes.clear()
        self.again()
        self.run_job()
        self.assertEqual( self.fake.writes , [] )
        rules.update( self.store , self.uid , "PL1" , lambda found: found.restored.update( done=day( 3 ) ) )
        self.again()
        self.run_job()
        self.assertEqual( self.fake.writes , [ ( "remove" , "done" ) ] )

    def test_an_undo_says_what_it_could_not_do_and_goes_on( self ) -> None:
        self.manage( adds=0 )
        self.approve()
        self.run_job()
        run = runs.of_person( self.store , self.uid )[ 0 ].id
        self.post( self.path + "/undo" , run_id=run )
        self.fake.fail = [ ( 404 , "videoNotFound" ) , ( 403 , "forbidden" ) ]
        self.run_job()
        _ , log = self.call( "GET" , self.path + "/log" , cookie=self.user_cookie )
        self.assertEqual( [ ( each[ "video_id" ] , each[ "undone" ] , each[ "lost" ] ) for each in log[ "runs" ][ 0 ][ "changes" ] ] , [ ( "done" , False , False ) , ( "left" , False , True ) ] )
        self.assertIsNone( log[ "runs" ][ 0 ][ "undone_at" ] )
        self.post( self.path + "/undo" , run_id=run )
        self.run_job()
        self.assertIn( "done" , self.fake.videos )
        self.assertIsNotNone( runs.of_person( self.store , self.uid )[ 0 ].undone_at )

    def test_an_undo_works_from_a_list_that_is_behind( self ) -> None:
        before , old = self.fake.videos , [ dict( each ) for each in self.fake.items ]
        self.manage()
        self.approve()
        self.run_job()
        self.post( self.path + "/undo" , run_id=runs.of_person( self.store , self.uid )[ 0 ].id )
        with mock.patch.object( apply , "read_items" , lambda *_: ( old , [] ) ):
            self.run_job()
        self.assertEqual( self.fake.videos , before )

    def test_an_undo_leaves_a_copy_someone_added_themselves( self ) -> None:
        self.manage()
        self.approve()
        self.run_job()
        at = self.fake.videos.index( "a0" )
        self.fake.items[ at ] = { **self.fake.items[ at ] , "item": "by hand" }
        self.post( self.path + "/undo" , run_id=runs.of_person( self.store , self.uid )[ 0 ].id )
        self.run_job()
        self.assertIn( "a0" , self.fake.videos )
        self.assertNotIn( "a1" , self.fake.videos )

    def test_stop_a_pin_and_an_undo_count_while_a_refresh_runs( self ) -> None:
        self.manage()
        self.approve()
        real , sent = self.fake.send , []

        def send( method: str , *args: Any , **kwargs: Any ) -> web.Reply:
            reply = real( method , *args , **kwargs )
            if method != "GET":
                sent.append( method )
                if len( sent ) == 1:
                    rules.update( self.store , self.uid , "PL1" , lambda found: found.pinned.append( "left" ) )
                    self.post( self.path + "/undo" , run_id=runs.of_person( self.store , self.uid )[ 0 ].id )
                if len( sent ) == 2:
                    self.post( self.path , on=False )
            return reply

        with mock.patch.object( self.fake , "send" , send ):
            self.run_job()
        self.assertEqual( self.fake.writes , [ ( "remove" , "done" ) , ( "add" , "a0" ) ] )
        self.assertTrue( runs.of_person( self.store , self.uid )[ 0 ].undo_wanted )
        self.assertFalse( self.state().on )

    def test_an_answer_that_cannot_be_read_is_not_an_empty_playlist( self ) -> None:
        self.manage()
        self.approve()
        self.run_job()
        before = self.fake.writes[ : ]
        self.again()
        with mock.patch.object( self.fake , "send" , lambda *_ , **__: web.Reply( 200 , b"<html>" ) ):
            self.run_job()
        self.assertEqual( ( self.fake.writes , self.state().dropped ) , ( before , [] ) )
        self.assertIn( "could not be read" , self.state().error )

    def test_running_out_of_units_midway_goes_on_without_doubles( self ) -> None:
        self.manage()
        self.approve()
        real = quota.charge
        paid = []

        def charge( *args: Any , **kwargs: Any ) -> None:
            if args[ 2 ] == quota.WRITE:
                paid.append( 1 )
                if len( paid ) > 3:
                    raise quota.GoogleLimitError()
            real( *args , **kwargs )

        with mock.patch.object( quota , "charge" , charge ):
            self.run_job()
        self.assertEqual( self.fake.writes , [ ( "remove" , "done" ) , ( "remove" , "left" ) , ( "add" , "a0" ) ] )
        self.assertIn( "limit" , self.state().error )
        self.assertEqual( runs.of_person( self.store , self.uid )[ 0 ].left , 2 )
        self.again()
        self.run_job()
        self.assertEqual( len( self.fake.videos ) , len( set( self.fake.videos ) ) )
        self.assertLessEqual( { "a1" , "a2" , "b0" } , set( self.fake.videos ) )
        self.assertEqual( self.state().error , "" )

    def test_a_write_without_an_answer_stops_and_is_not_repeated( self ) -> None:
        self.manage()
        self.approve()
        self.fake.fail = [ None , None , web.WebError( "could not reach www.googleapis.com" ) ]
        self.run_job()
        # It had happened all the same.
        self.fake.items.insert( 1 , item( "a0" , 0 ) )
        self.assertEqual( self.run_job()[ 0 ] , 0 )
        rules.update( self.store , self.uid , "PL1" , lambda found: ( setattr( found , "retry_at" , None ) , setattr( found , "wanted" , True ) ) )
        self.run_job()
        self.assertEqual( self.fake.videos.count( "a0" ) , 1 )

    def test_a_refused_video_is_skipped_and_logged( self ) -> None:
        self.manage()
        self.approve()
        self.fake.fail = [ None , None , ( 404 , "videoNotFound" ) , ( 409 , "SERVICE_UNAVAILABLE" ) ]
        self.run_job()
        self.assertEqual( self.fake.videos[ :3 ] , [ "pin" , "a1" , "b0" ] )
        run = runs.of_person( self.store , self.uid )[ 0 ]
        self.assertEqual( [ ( each[ "video" ] , each[ "error" ] ) for each in run.refused ] , [ ( "a0" , "videoNotFound" ) ] )
        self.assertIn( "a0" , self.state().dropped )

    def test_a_playlist_youtube_sorts_still_takes_videos( self ) -> None:
        self.fake.by_hand = False
        self.manage()
        self.approve()
        self.run_job()
        self.assertEqual( self.fake.videos[ -3: ] , [ "a0" , "a1" , "b0" ] )
        self.assertTrue( self.state().sorted_by_youtube )

    def test_a_silent_extension_keeps_the_left_alone( self ) -> None:
        self.manage( adds=0 )
        with mock.patch.object( history , "heard_at" , return_value=NOW - timedelta( days=3 ) ):
            _ , preview = self.call( "GET" , self.path + "/preview" , cookie=self.user_cookie )
            self.assertEqual( ( [ each[ "id" ] for each in preview[ "remove" ] ] , preview[ "held" ] ) , ( [ "done" ] , 1 ) )
            self.approve()
            self.run_job()
        self.assertEqual( self.fake.writes , [ ( "remove" , "done" ) ] )

    def test_a_key_cannot_hand_over_a_playlist_or_approve( self ) -> None:
        youtube_accounts.connect( self.store , self.owner.id , "UCo" , "Owner" , "" , "refresh" )
        owned.save_playlist( self.store , owned.Playlist( "PLo" , self.owner.id , "Mine" ) )
        base = "/api/playlists/PLo/managed"
        self.assertEqual( self.call( "GET" , base , key=self.user_key ) , ( 200 , { "managed": None } ) )
        self.assertEqual( self.call( "POST" , base , key=self.user_key , body={ "on": True } )[ 0 ] , 403 )
        self.assertEqual( self.call( "POST" , base + "/refresh" , key=self.user_key , body={} )[ 0 ] , 404 )
        rules.switch( self.store , self.owner.id , "PLo" , True )
        self.assertEqual( self.call( "POST" , base + "/approve" , key=self.user_key , body={ "remove": [] } )[ 0 ] , 403 )
        self.assertEqual( self.call( "POST" , base + "/rules" , key=self.user_key , body={ "adds": 5 } )[ 0 ] , 200 )

    def test_nobody_reaches_anyone_elses( self ) -> None:
        self.manage()
        self.approve()
        self.run_job()
        run = runs.of_person( self.store , self.uid )[ 0 ].id
        suggestions.read_homepage( self.store , self.uid , [ { "video": "secret" , "title": "Secret" } ] )
        for path in ( self.path , self.path + "/preview" , self.path + "/log" ):
            self.assertEqual( self.call( "GET" , path , cookie=self.admin_cookie )[ 0 ] , 404 )
        for path , body in ( ( "" , { "on": False } ) , ( "/rules" , { "adds": 1 } ) , ( "/refresh" , {} ) , ( "/undo" , { "run_id": run } ) , ( "/approve" , { "remove": [] } ) , ( "/pin" , { "video_id": "keep" , "on": True } ) ):
            self.assertEqual( self.post( self.path + path , self.admin_cookie , **body )[ 0 ] , 404 , path )
        _ , today = self.call( "GET" , "/api/suggestions" , cookie=self.admin_cookie )
        self.assertEqual( ( today[ "homepage" ] , today[ "uploads" ] , today[ "playlists" ] , today[ "runs" ] ) , ( [] , [] , [] , [] ) )
        self.assertEqual( self.post( "/api/suggestions/answer" , self.admin_cookie , video_id="secret" , yes=False )[ 0 ] , 404 )
        self.assertEqual( self.call( "GET" , "/api/managed" , cookie=self.admin_cookie )[ 1 ] , { "playlists": [] } )

    def test_homepage_yes_adds_it_and_no_hides_it( self ) -> None:
        self.manage()
        videos = [ { "video_id": name , "title": name , "channel": "Z" , "channel_id": "UCz" , "duration": 600 } for name in ( "h1" , "h2" , "h3" , "done" , "keep" ) ]
        self.assertEqual( self.post( "/api/suggestions/homepage" , videos=videos )[ 1 ] , { "ok": True , "new": 5 } )
        self.assertEqual( self.post( "/api/suggestions/homepage" , videos=videos )[ 1 ][ "new" ] , 0 )
        _ , today = self.call( "GET" , "/api/suggestions" , cookie=self.user_cookie )
        # Watched ones, and those in the playlist, are not offered.
        self.assertEqual( [ each[ "id" ] for each in today[ "homepage" ] ] , [ "h1" , "h2" , "h3" ] )
        self.assertEqual( { each[ "id" ] for each in today[ "uploads" ] } , { "a0" , "a1" , "a2" , "b0" } )
        self.assertEqual( Catalog( self.store ).videos( [ "h1" ] ) , {} )
        self.assertEqual( self.post( "/api/suggestions/answer" , video_id="h1" , yes=True )[ 0 ] , 200 )
        self.assertEqual( self.post( "/api/suggestions/answer" , video_id="h2" , yes=False )[ 0 ] , 200 )
        self.assertEqual( self.post( "/api/suggestions/answer" , video_id="a0" , yes=False )[ 0 ] , 200 )
        self.assertEqual( self.fake.videos[ :2 ] , [ "pin" , "h1" ] )
        # The playlist's own page has it at once, not after the next sync.
        self.assertIn( "h1" , [ each[ "id" ] for each in self.call( "GET" , "/api/playlists/PL1" , cookie=self.user_cookie )[ 1 ][ "videos" ] ] )
        _ , today = self.call( "GET" , "/api/suggestions" , cookie=self.user_cookie )
        self.assertEqual( [ each[ "id" ] for each in today[ "homepage" ] ] , [ "h3" ] )
        self.assertNotIn( "a0" , [ each[ "id" ] for each in today[ "uploads" ] ] )
        self.assertEqual( today[ "runs" ][ 0 ][ "changes" ][ 0 ][ "reason" ] , { "code": "homepage" } )
        # Asking twice adds it once, and a no can be taken back.
        self.post( "/api/suggestions/answer" , video_id="h1" , yes=True )
        self.assertEqual( self.fake.videos.count( "h1" ) , 1 )
        self.post( "/api/suggestions/forget" , video_id="h2" )
        self.assertIn( "h2" , [ each[ "id" ] for each in self.call( "GET" , "/api/suggestions" , cookie=self.user_cookie )[ 1 ][ "homepage" ] ] )

    def test_a_yes_can_go_in_a_playlist_of_ones_own( self ) -> None:
        # Without any managed playlist.
        self.post( "/api/suggestions/homepage" , videos=[ { "video_id": "h1" , "title": "One" , "channel": "Z" , "channel_id": "UCz" , "duration": 600 } ] )
        self.assertEqual( self.post( "/api/lists" , name="Now Playing" , kind="watch" )[ 0 ] , 200 )
        self.assertEqual( self.post( "/api/suggestions/answer" , video_id="h1" , yes=True , list="nothing" )[ 0 ] , 404 )
        status , reply = self.post( "/api/suggestions/answer" , video_id="h1" , yes=True , list="now-playing" )
        self.assertEqual( ( status , len( reply[ "added" ] ) , reply[ "left" ] ) , ( 200 , 1 , [] ) )
        _ , found = self.call( "GET" , "/api/lists/now-playing" , cookie=self.user_cookie )
        self.assertEqual( [ ( each[ "video" ][ "id" ] , each[ "video" ][ "title" ] ) for each in found[ "items" ] ] , [ ( "h1" , "One" ) ] )
        self.assertEqual( self.call( "GET" , "/api/suggestions" , cookie=self.user_cookie )[ 1 ][ "homepage" ] , [] )
        self.assertEqual( self.post( "/api/suggestions/answer" , self.admin_cookie , video_id="h1" , yes=True , list="now-playing" )[ 0 ] , 404 )

    def test_a_yes_goes_where_it_is_asked_to( self ) -> None:
        names = [ "h1" , "h2" , "h3" , "h4" ]
        self.post( "/api/suggestions/homepage" , videos=[ { "video_id": name , "title": name , "channel": "Z" , "channel_id": "UCz" , "duration": 600 } for name in names ] )
        self.post( "/api/lists" , name="Mine" , kind="keep" )
        for name , where in zip( names , ( "" , "top" , "end" ) ):
            self.assertEqual( self.post( "/api/suggestions/answer" , video_id=name , yes=True , list="mine" , where=where )[ 0 ] , 200 )
        # Added some other way: only remembered.
        self.assertEqual( self.post( "/api/suggestions/answer" , video_id="h4" , yes=True , added=True )[ 0 ] , 200 )
        _ , found = self.call( "GET" , "/api/lists/mine" , cookie=self.user_cookie )
        self.assertEqual( [ each[ "video" ][ "id" ] for each in found[ "items" ] ] , [ "h2" , "h1" , "h3" ] )
        self.assertEqual( self.call( "GET" , "/api/suggestions" , cookie=self.user_cookie )[ 1 ][ "homepage" ] , [] )

    def test_unanswered_ones_are_forgotten_and_answers_kept( self ) -> None:
        suggestions.read_homepage( self.store , self.uid , [ { "video": "h1" } , { "video": "h2" } ] )
        suggestions.answer( self.store , self.uid , { "video": "h2" } , False )
        with mock.patch.object( suggestions , "utc_now" , return_value=NOW + timedelta( days=8 ) ):
            self.assertEqual( suggestions.sweep( self.store ) , 1 )
        self.assertEqual( [ each[ "video" ] for each in suggestions.everything( self.store , self.uid ) ] , [ "h2" ] )

    def test_letting_go_of_youtube_forgets_the_rules( self ) -> None:
        self.manage()
        youtube_accounts.disconnect( self.store , self.uid )
        self.assertIsNone( self.state() )

    def test_the_first_playlist_is_main_until_another_is( self ) -> None:
        owned.save_playlist( self.store , owned.Playlist( "PL2" , self.uid , "Two" ) )
        self.manage()
        self.post( "/api/playlists/PL2/managed" , on=True )
        mains = lambda: [ each.playlist_id for each in rules.of_person( self.store , self.uid ) if each.main ]
        self.assertEqual( mains() , [ "PL1" ] )
        self.post( "/api/playlists/PL2/managed/rules" , main=True )
        self.assertEqual( mains() , [ "PL2" ] )
        self.post( "/api/playlists/PL2/managed" , on=False )
        self.assertEqual( mains() , [ "PL1" ] )


if __name__ == "__main__":
    unittest.main()

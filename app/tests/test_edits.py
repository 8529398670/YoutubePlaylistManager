"""Changing YouTube from the app against a fake YouTube: every edit and its
undo, what happens without a clear answer or without units, previews, and that
a key cannot do what needs a person and no one reaches anyone else's."""
from __future__ import annotations

import base64
import json
import random
import unittest
from datetime import timedelta
from typing import Any
from unittest import mock

from app.edits import carry_out , job , plans , queue
from app.library import owned , sync , watched
from app.library.catalog import Catalog
from app.models import utc_now , youtube_accounts
from app.playlists import apply , rules
from app.tests.route_support import RoutesTestCase
from app.youtube import client , oauth , quota , web


def reply( body: Any , status: int = 200 ) -> web.Reply:
    return web.Reply( status , json.dumps( body ).encode() )


def no( status: int , reason: str ) -> web.Reply:
    return reply( { "error": { "errors": [ { "reason": reason } ] } } , status )


class FakeYouTube:
    """Playlists, subscriptions and ratings that can be changed."""

    def __init__( self ) -> None:
        self.playlists: dict[ str , dict[ str , Any ] ] = {}
        self.subscriptions: dict[ str , str ] = {}
        self.ratings: dict[ str , str ] = {}
        self.writes: list[ tuple[ str , str ] ] = []
        self.sent: list[ tuple[ str , str , dict[ str , Any ] , dict[ str , Any ] ] ] = []
        # What the next writes meet: a refusal, an Exception before it is
        # made, or "lost": made, but the answer never arrives.
        self.fail: list[ Any ] = []
        self.by_hand = True
        self.made = 0

    def add_playlist( self , playlist_id: str , title: str , *videos: str ) -> None:
        self.playlists[ playlist_id ] = { "title": title , "description": "About " + title , "privacy": "private" , "items": [ { "item": f"{playlist_id}-{n}-{video}" , "video": video } for n , video in enumerate( videos ) ] }

    def videos( self , playlist_id: str ) -> list[ str ]:
        return [ each[ "video" ] for each in self.playlists[ playlist_id ][ "items" ] ]

    def called( self , title: str ) -> str:
        return next( key for key , each in self.playlists.items() if each[ "title" ] == title )

    def send( self , method: str , url: str , * , query: dict[ str , Any ] , token: str , body: Any = None , **more: Any ) -> web.Reply:
        path = url.removeprefix( client.UPLOAD ).removeprefix( client.API )
        self.sent.append( ( method , path , query , { "body": body , **more } ) )
        if method == "GET":
            return self.read( path , query )
        problem = self.fail.pop( 0 ) if self.fail else None
        if isinstance( problem , Exception ):
            raise problem
        if isinstance( problem , tuple ):
            return no( *problem )
        answer = self.write( method , path , query , body )
        if answer.status < 300:
            self.writes.append( ( method , path ) )
        if problem == "lost":
            raise web.WebError( "timed out" )
        return answer

    def item_row( self , playlist_id: str , entry: dict[ str , Any ] ) -> dict[ str , Any ]:
        return {
            "id": entry[ "item" ] , "contentDetails": { "videoId": entry[ "video" ] } ,
            "snippet": { "title": "T " + entry[ "video" ] , "publishedAt": "2026-01-01T00:00:00Z" , "position": self.playlists[ playlist_id ][ "items" ].index( entry ) , "resourceId": { "videoId": entry[ "video" ] } , "videoOwnerChannelId": "UCother" } ,
        }

    def read( self , path: str , query: dict[ str , Any ] ) -> web.Reply:
        if path == "playlists":
            ids = [ query[ "id" ] ] if "id" in query else list( self.playlists )
            return reply( { "items": [ { "id": key , "snippet": { "title": self.playlists[ key ][ "title" ] , "description": self.playlists[ key ][ "description" ] } , "status": { "privacyStatus": self.playlists[ key ][ "privacy" ] } } for key in ids if key in self.playlists ] } )
        if path == "playlistItems":
            if query[ "playlistId" ] not in self.playlists:
                return no( 404 , "playlistNotFound" )
            return reply( { "items": [ self.item_row( query[ "playlistId" ] , each ) for each in self.playlists[ query[ "playlistId" ] ][ "items" ] ] } )
        if path == "videos/getRating":
            return reply( { "items": [ { "videoId": each , "rating": self.ratings.get( each , "none" ) } for each in query[ "id" ].split( "," ) ] } )
        if path == "channels":
            return reply( { "items": [ { "id": each , "snippet": { "title": "C " + each } } for each in query[ "id" ].split( "," ) if each != "UCmissing0000" ] } )
        if path == "subscriptions":
            return reply( { "items": [ { "id": key , "snippet": { "title": "C " + channel , "resourceId": { "channelId": channel } } } for channel , key in self.subscriptions.items() if query.get( "forChannelId" , channel ) == channel ] } )
        if path == "search":
            return reply( { "items": [ { "id": { "videoId": "v9" } } ] , "nextPageToken": "NEXT" } )
        if path == "videos":
            return reply( { "items": [ {
                "id": each , "snippet": { "title": "T " + each , "description": "Old" , "tags": [ "a" ] , "categoryId": "10" , "channelId": "UCother" if each.startswith( "v" ) else "UCme" , "channelTitle": "Ch" } ,
                "contentDetails": { "duration": "PT60S" } , "statistics": { "viewCount": "5" } , "status": { "privacyStatus": "private" , "publishAt": "2027-01-01T00:00:00Z" , "embeddable": True , "uploadStatus": "processed" } ,
            } for each in query[ "id" ].split( "," ) ] } )
        if path == "commentThreads":
            return reply( { "items": [ { "id": "c1" , "snippet": { "videoId": "mine1" , "totalReplyCount": 0 , "canReply": True , "topLevelComment": { "id": "c1" , "snippet": { "authorDisplayName": "Fan" , "textDisplay": "Hi" , "likeCount": 1 , "publishedAt": "2026-01-01T00:00:00Z" } } } } ] } )
        if path == "playlistImages":
            return reply( { "items": [] } )
        raise AssertionError( path )

    def write( self , method: str , path: str , query: dict[ str , Any ] , body: Any ) -> web.Reply:
        self.made += 1
        if path == "playlists":
            if method == "POST":
                key = f"PLnew{self.made}"
                self.playlists[ key ] = { "title": body[ "snippet" ][ "title" ] , "description": body[ "snippet" ][ "description" ] , "privacy": body[ "status" ][ "privacyStatus" ] , "items": [] }
                return reply( { "id": key , "snippet": body[ "snippet" ] } )
            key = query[ "id" ] if method == "DELETE" else body[ "id" ]
            if key not in self.playlists:
                return no( 404 , "playlistNotFound" )
            if method == "DELETE":
                del self.playlists[ key ]
                return web.Reply( 204 , b"" )
            self.playlists[ key ].update( title=body[ "snippet" ][ "title" ] , description=body[ "snippet" ].get( "description" , "" ) , privacy=body[ "status" ][ "privacyStatus" ] )
            return reply( {} )
        if path == "playlistItems":
            if method == "DELETE":
                for each in self.playlists.values():
                    for entry in each[ "items" ]:
                        if entry[ "item" ] == query[ "id" ]:
                            each[ "items" ].remove( entry )
                            return web.Reply( 204 , b"" )
                return no( 404 , "playlistItemNotFound" )
            snippet = body[ "snippet" ]
            items = self.playlists[ snippet[ "playlistId" ] ][ "items" ]
            if "position" in snippet and not self.by_hand:
                return no( 400 , "manualSortRequired" )
            if method == "PUT":
                entry = next( each for each in items if each[ "item" ] == body[ "id" ] )
                items.remove( entry )
            else:
                entry = { "item": f"new{self.made}" , "video": snippet[ "resourceId" ][ "videoId" ] }
            items.insert( snippet.get( "position" , len( items ) ) , entry )
            return reply( self.item_row( snippet[ "playlistId" ] , entry ) )
        if path == "subscriptions":
            if method == "DELETE":
                self.subscriptions = { channel: key for channel , key in self.subscriptions.items() if key != query[ "id" ] }
                return web.Reply( 204 , b"" )
            channel = body[ "snippet" ][ "resourceId" ][ "channelId" ]
            if channel in self.subscriptions:
                return no( 400 , "subscriptionDuplicate" )
            self.subscriptions[ channel ] = f"s{self.made}"
            return reply( { "id": f"s{self.made}" , "snippet": { "publishedAt": "2026-01-01T00:00:00Z" } } )
        if path == "videos/rate":
            self.ratings[ query[ "id" ] ] = query[ "rating" ]
            return web.Reply( 204 , b"" )
        if path == "videos" and method == "POST":
            return web.Reply( 200 , b"" , { "location": client.UPLOAD + "videos?upload_id=x" } )
        return reply( {} )


CHANNEL = "UCaaaaaaaaaaa"


class EditsCase( RoutesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.uid = self.user.id
        self.fake = FakeYouTube()
        self.fake.add_playlist( "PL1" , "One" , "a" , "b" , "c" , "d" , "b" )
        self.fake.add_playlist( "PL2" , "Two" , "c" , "x" )
        self.fake.subscriptions = { CHANNEL: "s0" }
        youtube_accounts.connect( self.store , self.uid , "UCme" , "Me" , "" , "refresh" )
        client.remember_token( self.store.scope , self.uid , "token" , 3600 )
        sync.sync_person( self.store , Catalog( self.store ) , self.api( self.store , self.uid ) , self.uid )
        self.fake.sent.clear()
        # As if that sync, and whatever another test did, were long ago.
        owned._touched.clear()
        for where in ( "app.routes.discover.of_person" , "app.edits.job.of_person" ):
            mock.patch( where , lambda control: self.api ).start()
        mock.patch.object( apply.time , "sleep" ).start()
        self.addCleanup( mock.patch.stopall )

    def api( self , store: Any , user_id: int ) -> client.YouTube:
        return client.YouTube( self.control , store , user_id , send=self.fake.send )

    def post( self , path: str , cookie: str = "" , **body: Any ) -> tuple[ int , Any ]:
        cookie = cookie or self.user_cookie
        return self.call( "POST" , path , cookie=cookie , body={ **body , "csrf_token": self.csrf( cookie ) } )

    def run_job( self ) -> int:
        made , errors = job.run_instance( self.store , self.api )
        self.assertEqual( errors , [] )
        return made

    def edit( self , path: str , **body: Any ) -> dict[ str , Any ]:
        """Ask for it, make it, and answer how it ended."""
        status , answer = self.post( path , **body )
        self.assertEqual( status , 200 , answer )
        self.run_job()
        return self.edit_now( answer[ "edit" ][ "id" ] )

    def edit_now( self , edit_id: str ) -> dict[ str , Any ]:
        return self.call( "GET" , f"/api/edits/{edit_id}" , cookie=self.user_cookie )[ 1 ][ "edit" ]

    def confirmed( self , path: str , **body: Any ) -> dict[ str , Any ]:
        status , answer = self.post( path , preview=True , **body )
        self.assertEqual( status , 200 , answer )
        return self.edit( path , plan=answer[ "plan" ][ "name" ] , **body )

    def undo( self , edit: dict[ str , Any ] ) -> dict[ str , Any ]:
        self.assertTrue( edit[ "can_undo" ] )
        return self.edit( f"/api/edits/{edit[ 'id' ]}/undo" )

    def entries( self , playlist_id: str ) -> list[ str ]:
        return [ each[ "item" ] for each in self.fake.playlists[ playlist_id ][ "items" ] ]

    def in_step( self ) -> None:
        """What the app holds is what YouTube has."""
        held = { each.id: ( each.title , each.description , each.privacy , [ item[ "item" ] for item in each.items ] ) for each in owned.playlists( self.store , self.uid ) }
        there = { key: ( each[ "title" ] , each[ "description" ] , each[ "privacy" ] , self.entries( key ) ) for key , each in self.fake.playlists.items() }
        self.assertEqual( held , there )


class PlansTest( unittest.TestCase ):
    def test_arranging_takes_the_fewest_moves_and_ends_in_order( self ) -> None:
        for seed in range( 100 ):
            chance = random.Random( seed )
            names = [ *"abcdefghij" ]
            chance.shuffle( names )
            playlist = owned.Playlist( "PL" , 1 , "t" , items=[ { "item": name , "video": name } for name in names ] )
            wanted = list( playlist.items )
            chance.shuffle( wanted )
            steps = plans.arrange( playlist , wanted , 0 )
            for step in steps:
                names.remove( step[ "item" ] )
                names.insert( names.index( step[ "after" ] ) + 1 if step[ "after" ] else 0 , step[ "item" ] )
            self.assertEqual( names , [ item[ "item" ] for item in wanted ] )
            self.assertLess( len( steps ) , 10 )


class PlaylistEditsTest( EditsCase ):
    def test_create_with_videos_and_undo( self ) -> None:
        made = self.edit( "/api/playlists" , title=" Cooking " , description="Yum" , privacy="unlisted" , videos=[ "x" , "y" , "x" ] )
        self.assertEqual( ( made[ "state" ] , made[ "made" ] , made[ "about" ] ) , ( "done" , 3 , "Cooking" ) )
        key = self.fake.called( "Cooking" )
        self.assertEqual( self.fake.videos( key ) , [ "x" , "y" ] )
        self.in_step()
        # Its page shows the videos at once, before any sync.
        page = self.call( "GET" , "/api/playlists/cooking" , cookie=self.user_cookie )[ 1 ]
        self.assertEqual( ( [ each[ "title" ] for each in page[ "videos" ] ] , len( page[ "entries" ] ) ) , ( [ "T x" , "T y" ] , 2 ) )
        self.undo( made )
        self.assertNotIn( key , self.fake.playlists )
        self.in_step()

    def test_edit_details_keeps_the_rest_and_undo( self ) -> None:
        made = self.edit( "/api/playlists/one/edit" , title="Uno" )
        self.assertEqual( { name: self.fake.playlists[ "PL1" ][ name ] for name in ( "title" , "description" , "privacy" ) } , { "title": "Uno" , "description": "About One" , "privacy": "private" } )
        self.in_step()
        self.undo( made )
        self.assertEqual( self.fake.playlists[ "PL1" ][ "title" ] , "One" )
        self.assertEqual( self.post( "/api/playlists/PL1/edit" , title="One" ) , ( 200 , { "edit": None , "plan": None } ) )
        self.assertEqual( self.post( "/api/playlists/PL1/edit" , title="a<b" )[ 0 ] , 400 )

    def test_delete_and_undo_makes_it_again( self ) -> None:
        rules.switch( self.store , self.uid , "PL1" , True )
        made = self.edit( "/api/playlists/PL1/delete" )
        self.assertNotIn( "PL1" , self.fake.playlists )
        self.assertFalse( rules.get( self.store , self.uid , "PL1" ).on )
        self.in_step()
        self.assertEqual( made[ "changes" ][ 0 ][ "title" ] , "One" )
        self.undo( made )
        self.assertEqual( self.fake.videos( self.fake.called( "One" ) ) , [ "a" , "b" , "c" , "d" , "b" ] )
        self.in_step()

    def test_add_at_either_end_skips_what_is_there( self ) -> None:
        made = self.edit( "/api/playlists/PL1/videos/add" , videos=[ "y" , "a" , "z" ] )
        self.assertEqual( self.fake.videos( "PL1" ) , [ "a" , "b" , "c" , "d" , "b" , "y" , "z" ] )
        self.undo( made )
        self.edit( "/api/playlists/PL1/videos/add" , videos=[ "y" , "z" ] , top=True )
        self.assertEqual( self.fake.videos( "PL1" ) , [ "y" , "z" , "a" , "b" , "c" , "d" , "b" ] )
        self.in_step()

    def test_added_on_top_goes_below_the_pinned( self ) -> None:
        rules.switch( self.store , self.uid , "PL1" , True , pinned=[ "a" ] )
        self.edit( "/api/playlists/PL1/videos/add" , videos=[ "y" , "z" ] , top=True )
        self.assertEqual( self.fake.videos( "PL1" ) , [ "a" , "y" , "z" , "b" , "c" , "d" , "b" ] )

    def test_added_where_the_app_would_put_it( self ) -> None:
        self.edit( "/api/playlists/PL1/videos/add" , videos=[ "y" ] , where="usual" )
        self.assertEqual( self.fake.videos( "PL1" ) , [ "a" , "b" , "c" , "d" , "b" , "y" ] )
        rules.switch( self.store , self.uid , "PL1" , True , pinned=[ "a" ] )
        self.edit( "/api/playlists/PL1/videos/add" , videos=[ "z" ] , where="usual" )
        self.edit( "/api/playlists/PL1/videos/add" , videos=[ "w" ] , where="end" )
        self.assertEqual( self.fake.videos( "PL1" ) , [ "a" , "z" , "b" , "c" , "d" , "b" , "y" , "w" ] )

    def test_remove_one_copy_and_several_and_undo_restores_the_places( self ) -> None:
        entries = self.entries( "PL1" )
        made = self.edit( "/api/playlists/PL1/videos/remove" , entries=[ entries[ 0 ] , entries[ 1 ] , entries[ 4 ] ] )
        self.assertEqual( self.fake.videos( "PL1" ) , [ "c" , "d" ] )
        self.in_step()
        self.undo( made )
        self.assertEqual( self.fake.videos( "PL1" ) , [ "a" , "b" , "c" , "d" , "b" ] )
        self.in_step()
        self.assertEqual( self.post( "/api/playlists/PL1/videos/remove" , entries=[ "gone" ] )[ 0 ] , 409 )

    def test_move_and_undo( self ) -> None:
        entries = self.entries( "PL1" )
        made = self.edit( "/api/playlists/PL1/videos/move" , entries=[ entries[ 0 ] , entries[ 2 ] ] , after=entries[ 3 ] )
        self.assertEqual( self.entries( "PL1" ) , [ entries[ 1 ] , entries[ 3 ] , entries[ 0 ] , entries[ 2 ] , entries[ 4 ] ] )
        self.in_step()
        self.undo( made )
        self.assertEqual( self.entries( "PL1" ) , entries )
        self.assertEqual( self.post( "/api/playlists/PL1/videos/move" , entries=[ entries[ 0 ] ] , after=entries[ 0 ] )[ 0 ] , 400 )

    def test_send_moves_or_copies_and_undo( self ) -> None:
        entries = self.entries( "PL1" )
        made = self.edit( "/api/playlists/PL1/videos/send" , entries=[ entries[ 0 ] , entries[ 2 ] ] , to="two" )
        self.assertEqual( ( self.fake.videos( "PL1" ) , self.fake.videos( "PL2" ) ) , ( [ "b" , "d" , "b" ] , [ "c" , "x" , "a" ] ) )
        self.undo( made )
        self.assertEqual( ( self.fake.videos( "PL1" ) , self.fake.videos( "PL2" ) ) , ( [ "a" , "b" , "c" , "d" , "b" ] , [ "c" , "x" ] ) )
        self.edit( "/api/playlists/PL1/videos/send" , entries=[ entries[ 3 ] ] , new_title="Fresh" , keep=True )
        self.assertEqual( ( self.fake.videos( self.fake.called( "Fresh" ) ) , len( self.fake.videos( "PL1" ) ) ) , ( [ "d" ] , 5 ) )
        self.in_step()
        for bad in ( { "to": "two" , "new_title": "x" } , {} , { "to": "one" } ):
            self.assertEqual( self.post( "/api/playlists/PL1/videos/send" , entries=[ entries[ 3 ] ] , **bad )[ 0 ] , 400 , bad )

    def test_one_that_cannot_be_added_does_not_leave( self ) -> None:
        self.fake.fail = [ ( 404 , "videoNotFound" ) ]
        made = self.edit( "/api/playlists/PL1/videos/send" , entries=self.entries( "PL1" )[ :2 ] , to="PL2" )
        self.assertEqual( self.fake.videos( "PL1" ) , [ "a" , "c" , "d" , "b" ] )
        self.assertEqual( [ each[ "state" ] for each in made[ "changes" ] ] , [ "refused" , "skipped" , "made" , "made" ] )

    def test_no_new_playlist_means_nothing_leaves( self ) -> None:
        self.fake.fail = [ ( 403 , "playlistForbidden" ) ]
        self.edit( "/api/playlists/PL1/videos/send" , entries=self.entries( "PL1" )[ :2 ] , new_title="Never" )
        self.assertEqual( ( len( self.fake.videos( "PL1" ) ) , len( self.fake.playlists ) ) , ( 5 , 2 ) )


class CleanUpTest( EditsCase ):
    def test_tidy_needs_the_plan_that_was_shown( self ) -> None:
        path = "/api/playlists/PL1/tidy"
        self.assertEqual( self.post( path , what=[ "duplicates" ] )[ 0 ] , 409 )
        plan = self.post( path , what=[ "duplicates" ] , preview=True )[ 1 ][ "plan" ]
        self.assertEqual( ( plan[ "total" ] , plan[ "units" ] , plan[ "changes" ][ 0 ][ "why" ] ) , ( 1 , 50 , "duplicates" ) )
        self.assertEqual( self.fake.writes , [] )
        self.edit( "/api/playlists/PL1/videos/add" , videos=[ "y" ] )
        self.edit( "/api/playlists/PL1/videos/remove" , entries=[ self.entries( "PL1" )[ 4 ] ] )
        self.assertEqual( self.post( path , what=[ "duplicates" ] , plan=plan[ "name" ] )[ 0 ] , 409 )

    def test_tidy_takes_what_was_named_and_leaves_pinned( self ) -> None:
        catalog = Catalog( self.store )
        catalog.save_videos( [ "a" , "b" , "c" , "d" ] , [ { "id": each , "snippet": { "title": each , "channelId": "UCz" } , "contentDetails": { "duration": "PT30S" } } for each in ( "a" , "b" , "c" ) ] )
        catalog.set_short( { "c": True } )
        watched.estimate( self.store , self.uid , { "a": 95 , "b": 40 } )
        rules.switch( self.store , self.uid , "PL1" , True , pinned=[ "b" ] )
        self.confirmed( "/api/playlists/PL1/tidy" , what=[ "gone" , "watched" , "shorts" , "duplicates" , "old" ] , percent=90 , days=1 )
        self.assertEqual( self.fake.videos( "PL1" ) , [ "b" ] )

    def test_your_own_private_video_is_not_gone( self ) -> None:
        catalog = Catalog( self.store )
        catalog.save_videos( [ "a" ] , [ { "id": "a" , "snippet": { "title": "a" , "channelId": "UCme" } } ] )
        catalog.save_videos( [ "a" , "b" ] , [] )
        self.assertEqual( plans.gone( self.store , self.uid , [ "a" , "b" ] ) , { "b" } )

    def test_sort_shuffle_and_undo( self ) -> None:
        self.confirmed( "/api/playlists/PL1/sort" , by="title" , dir="desc" )
        self.assertEqual( self.fake.videos( "PL1" ) , [ "d" , "c" , "b" , "b" , "a" ] )
        self.in_step()
        before = self.entries( "PL1" )
        made = self.confirmed( "/api/playlists/PL1/sort" , by="random" , seed=7 )
        self.undo( made )
        self.assertEqual( self.entries( "PL1" ) , before )

    def test_a_playlist_youtube_sorts_stops_at_once( self ) -> None:
        self.fake.by_hand = False
        made = self.confirmed( "/api/playlists/PL1/sort" , by="reverse" )
        self.assertEqual( ( made[ "state" ] , made[ "error" ] , made[ "refused" ] , made[ "made" ] ) , ( "stopped" , "manualSortRequired" , 1 , 0 ) )

    def test_split_and_undo( self ) -> None:
        made = self.confirmed( "/api/playlists/PL1/split" , by="size" , size=2 , keep=False )
        self.assertEqual( [ self.fake.videos( self.fake.called( title ) ) for title in ( "One" , "One 2" , "One 3" ) ] , [ [ "a" , "b" ] , [ "c" , "d" ] , [ "b" ] ] )
        self.undo( made )
        self.assertEqual( ( self.fake.videos( "PL1" ) , len( self.fake.playlists ) ) , ( [ "a" , "b" , "c" , "d" , "b" ] , 2 ) )
        self.in_step()

    def test_merge_deletes_only_once_all_arrived( self ) -> None:
        self.fake.fail = [ ( 403 , "forbidden" ) ]
        self.confirmed( "/api/playlists/merge" , playlists=[ "one" ] , to="two" , delete=True )
        self.assertIn( "PL1" , self.fake.playlists )
        made = self.confirmed( "/api/playlists/merge" , playlists=[ "one" , "two" ] , to="two" , delete=True )
        self.assertEqual( { key: sorted( self.fake.videos( key ) ) for key in self.fake.playlists } , { "PL2": [ "a" , "b" , "c" , "d" , "x" ] } )
        self.undo( made )
        self.assertEqual( self.fake.videos( self.fake.called( "One" ) ) , [ "a" , "b" , "c" , "d" , "b" ] )


class QueueTest( EditsCase ):
    def test_a_lost_answer_is_settled_without_doubles( self ) -> None:
        for body , check in (
            ( ( "/api/playlists" , { "title": "New" , "videos": [ "q" ] } ) , lambda: [ each[ "title" ] for each in self.fake.playlists.values() ].count( "New" ) ) ,
            ( ( "/api/playlists/PL1/videos/add" , { "videos": [ "y" ] } ) , lambda: self.fake.videos( "PL1" ).count( "y" ) ) ,
            ( ( "/api/subscriptions/add" , { "channel_ids": [ "UCbbbbbbbbbbb" ] } ) , lambda: len( self.fake.subscriptions ) - 1 ) ,
        ):
            self.fake.fail = [ "lost" ]
            made = self.edit( body[ 0 ] , **body[ 1 ] )
            self.assertEqual( made[ "state" ] , "waiting" , body )
            self.later()
            self.run_job()
            made = self.edit_now( made[ "id" ] )
            self.assertEqual( ( made[ "state" ] , made[ "left" ] , made[ "refused" ] , check() ) , ( "done" , 0 , 0 , 1 ) , body )
        self.in_step()

    def test_a_lost_removal_can_still_be_undone( self ) -> None:
        self.fake.fail = [ "lost" ]
        made = self.edit( "/api/playlists/PL1/videos/remove" , entries=[ self.entries( "PL1" )[ 2 ] ] )
        self.later()
        self.run_job()
        self.undo( self.edit_now( made[ "id" ] ) )
        self.assertEqual( self.fake.videos( "PL1" ) , [ "a" , "b" , "c" , "d" , "b" ] )

    def leave( self , units: int ) -> None:
        """Spend all but this many of the day's units."""
        quota.charge( self.control , "x" , quota.today( self.control ).left() - units )

    def later( self ) -> None:
        """As if the wait were over."""
        for edit in queue.waiting( self.store ):
            edit.retry_at = None
            queue.save( self.store , edit )
        owned._touched.clear()

    def test_out_of_units_waits_and_goes_on( self ) -> None:
        self.leave( 101 )
        made = self.edit( "/api/playlists/PL2/videos/add" , videos=[ "p" , "q" , "r" ] )
        self.assertEqual( ( made[ "state" ] , made[ "made" ] , made[ "left" ] ) , ( "waiting" , 2 , 1 ) )
        self.assertIn( "midnight" , made[ "error" ] )
        self.assertIsNotNone( made[ "retry_at" ] )
        with mock.patch.object( quota , "day_of" , lambda moment=None: "2099-01-01" ):
            self.later()
            self.run_job()
        self.assertEqual( self.fake.videos( "PL2" ) , [ "c" , "x" , "p" , "q" , "r" ] )

    def test_a_long_edit_leaves_units_for_the_rest( self ) -> None:
        self.leave( carry_out.RESERVE + 60 )
        made = self.edit( "/api/playlists/PL2/videos/add" , videos=[ f"n{n}" for n in range( 25 ) ] )
        self.assertEqual( ( made[ "state" ] , made[ "error" ] ) , ( "waiting" , carry_out.RESERVE_WORDS ) )
        self.assertLessEqual( made[ "made" ] , 2 )
        self.assertEqual( self.edit( "/api/playlists/PL1/edit" , title="Uno" )[ "state" ] , "done" )

    def test_short_ones_go_first_but_not_on_the_same_playlist( self ) -> None:
        now = utc_now()
        long = queue.add( self.store , self.uid , "add" , "" , [ { "do": "add" , "playlist": "PL1" , "video": f"n{n}" } for n in range( 3 ) ] )
        queue.add( self.store , self.uid , "edit" , "" , [ { "do": "update" , "playlist": "PL1" , "changes": {} } ] )
        self.assertEqual( queue.ready( self.store , self.uid , now ).id , long.id )
        other = queue.add( self.store , self.uid , "edit" , "" , [ { "do": "update" , "playlist": "PL2" , "changes": {} } ] )
        self.assertEqual( queue.ready( self.store , self.uid , now ).id , other.id )
        long.retry_at = now + timedelta( hours=1 )
        queue.save( self.store , long )
        self.assertEqual( queue.ready( self.store , self.uid , now ).id , other.id )

    def test_stop_keeps_what_was_made( self ) -> None:
        self.leave( 51 )
        made = self.edit( "/api/playlists/PL2/videos/add" , videos=[ "p" , "q" ] )
        self.assertEqual( self.post( f"/api/edits/{made[ 'id' ]}/undo" )[ 0 ] , 409 )
        self.assertEqual( self.post( f"/api/edits/{made[ 'id' ]}/stop" )[ 0 ] , 200 )
        self.run_job()
        made = self.edit_now( made[ "id" ] )
        self.assertEqual( ( made[ "state" ] , made[ "made" ] , made[ "left" ] , made[ "can_undo" ] ) , ( "stopped" , 1 , 0 , True ) )
        self.assertEqual( self.post( f"/api/edits/{made[ 'id' ]}/stop" )[ 0 ] , 409 )

    def test_many_refusals_end_it( self ) -> None:
        self.fake.fail = [ ( 403 , "forbidden" ) ] * 9
        made = self.edit( "/api/playlists/PL2/videos/add" , videos=[ f"n{n}" for n in range( 9 ) ] )
        self.assertEqual( ( made[ "state" ] , made[ "refused" ] , len( self.fake.fail ) ) , ( "stopped" , carry_out.MAX_REFUSED , 4 ) )

    def test_what_changed_on_youtube_since_the_sync_is_seen( self ) -> None:
        self.fake.playlists[ "PL2" ][ "items" ].insert( 0 , { "item": "hand" , "video": "y" } )
        made = self.edit( "/api/playlists/PL2/videos/add" , videos=[ "y" ] )
        self.assertEqual( ( made[ "changes" ][ 0 ][ "state" ] , self.fake.videos( "PL2" ) ) , ( "same" , [ "y" , "c" , "x" ] ) )
        self.in_step()

    def test_a_sync_under_way_does_not_undo_an_edit( self ) -> None:
        old = json.loads( json.dumps( self.fake.playlists ) )
        self.edit( "/api/playlists" , title="New" )
        self.edit( "/api/playlists/PL2/delete" )
        self.edit( "/api/playlists/PL1/edit" , title="Uno" )
        now , self.fake.playlists = self.fake.playlists , old
        sync.sync_person( self.store , Catalog( self.store ) , self.api( self.store , self.uid ) , self.uid )
        self.fake.playlists = now
        self.in_step()

    def test_an_undo_is_made_once_and_can_be_undone( self ) -> None:
        made = self.edit( "/api/playlists/PL1/edit" , title="Uno" )
        back = self.undo( made )
        self.assertEqual( self.post( f"/api/edits/{made[ 'id' ]}/undo" )[ 0 ] , 409 )
        self.undo( back )
        self.assertEqual( self.fake.playlists[ "PL1" ][ "title" ] , "Uno" )


class AccessTest( EditsCase ):
    def test_a_key_cannot_delete_a_playlist( self ) -> None:
        from app.models import api_keys

        key , _ = api_keys.issue_api_key( self.store , self.uid , "agent" , "user" , 3600 )
        status , answer = self.call( "POST" , "/api/playlists" , key=key , body={ "title": "By key" } )
        self.assertEqual( status , 200 )
        self.run_job()
        for path , body in (
            ( "/api/playlists/PL1/delete" , {} ) , ( f"/api/edits/{answer[ 'edit' ][ 'id' ]}/undo" , {} ) , ( "/api/playlists/merge" , { "playlists": [ "one" ] , "to": "two" , "delete": True , "preview": True } ) ,
            ( "/api/channel/uploads/mine1/edit" , { "title": "x" } ) , ( "/api/channel/comments/reply" , { "comment_id": "c1" , "text": "x" } ) ,
        ):
            self.assertEqual( self.call( "POST" , path , key=key , body=body )[ 0 ] , 403 , path )

    def test_nobody_reaches_anyone_elses( self ) -> None:
        made = self.edit( "/api/playlists/PL1/edit" , title="Uno" )
        other = self.admin_cookie
        self.assertEqual( self.call( "GET" , "/api/edits" , cookie=other )[ 1 ][ "total" ] , 0 )
        self.assertEqual( self.call( "GET" , f"/api/edits/{made[ 'id' ]}" , cookie=other )[ 0 ] , 404 )
        for path in ( f"/api/edits/{made[ 'id' ]}/undo" , f"/api/edits/{made[ 'id' ]}/stop" , "/api/playlists/PL1/delete" ):
            self.assertEqual( self.post( path , cookie=other )[ 0 ] , 404 , path )
        self.assertEqual( self.post( "/api/playlists" , cookie=other , title="x" )[ 0 ] , 409 )

    def test_letting_go_of_youtube_forgets_the_edits( self ) -> None:
        self.edit( "/api/playlists/PL1/edit" , title="Uno" )
        youtube_accounts.disconnect( self.store , self.uid )
        self.assertEqual( queue.of_person( self.store , self.uid ) , [] )


class ChannelsTest( EditsCase ):
    def test_subscribe_unsubscribe_and_undo( self ) -> None:
        self.edit( "/api/subscriptions/add" , channel_ids=[ CHANNEL , "UCbbbbbbbbbbb" ] )
        self.assertEqual( set( self.fake.subscriptions ) , { CHANNEL , "UCbbbbbbbbbbb" } )
        made = self.edit( "/api/subscriptions/remove" , channel_ids=[ CHANNEL ] )
        self.assertEqual( set( owned.subscriptions( self.store , self.uid ) ) , { "UCbbbbbbbbbbb" } )
        self.undo( made )
        self.assertEqual( set( owned.subscriptions( self.store , self.uid ) ) , set( self.fake.subscriptions ) )
        self.assertEqual( self.post( "/api/subscriptions/add" , channel_ids=[ "UCmissing0000" ] )[ 0 ] , 404 )
        self.assertEqual( self.post( "/api/subscriptions/remove" , channel_ids=[ "UCmissing0000" ] )[ 0 ] , 404 )

    def test_rate_and_undo_puts_the_old_rating_back( self ) -> None:
        self.fake.ratings = { "a": "dislike" , "b": "like" }
        made = self.edit( "/api/youtube/rate" , videos=[ "a" , "b" , "c" ] , rating="like" )
        self.assertEqual( ( self.fake.ratings , made[ "made" ] ) , ( { "a": "like" , "b": "like" , "c": "like" } , 2 ) )
        self.undo( made )
        self.assertEqual( self.fake.ratings , { "a": "dislike" , "b": "like" , "c": "none" } )

    def test_search_counts_as_a_search( self ) -> None:
        status , answer = self.call( "GET" , "/api/youtube/search?q=cats" , cookie=self.user_cookie )
        self.assertEqual( ( status , answer[ "found" ][ 0 ][ "title" ] , answer[ "found" ][ 0 ][ "duration" ] , answer[ "next" ] ) , ( 200 , "T v9" , 60 , "NEXT" ) )
        self.assertEqual( quota.today( self.control ).searches , 1 )
        self.assertEqual( self.call( "GET" , "/api/youtube/search" , cookie=self.user_cookie )[ 0 ] , 400 )


class OwnChannelTest( EditsCase ):
    def last( self , path: str ) -> tuple[ str , dict[ str , Any ] , dict[ str , Any ] ]:
        method , _ , query , more = next( each for each in reversed( self.fake.sent ) if each[ 1 ] == path )
        return method , query , more

    def test_editing_an_upload_keeps_what_was_not_sent( self ) -> None:
        self.assertEqual( self.post( "/api/channel/uploads/mine1/edit" , title="Better" )[ 0 ] , 200 )
        self.assertEqual( self.last( "videos" )[ 2 ][ "body" ] , { "id": "mine1" , "snippet": { "title": "Better" , "description": "Old" , "tags": [ "a" ] , "categoryId": "10" } } )
        self.assertEqual( self.post( "/api/channel/uploads/mine1/edit" , privacy="public" )[ 0 ] , 200 )
        self.assertEqual( self.last( "videos" )[ 2 ][ "body" ][ "status" ] , { "privacyStatus": "public" , "embeddable": True } )
        self.assertEqual( self.post( "/api/channel/uploads/v1/edit" , title="Not mine" )[ 0 ] , 404 )

    def test_pictures( self ) -> None:
        image = base64.b64encode( b"\xff\xd8\xff" + bytes( 20 ) ).decode()
        self.assertEqual( self.post( "/api/channel/uploads/mine1/thumbnail" , image=image )[ 0 ] , 200 )
        self.assertEqual( self.last( "thumbnails/set" )[ 2 ][ "raw" ][ 0 ] , "image/jpeg" )
        self.assertEqual( self.post( "/api/playlists/PL1/cover" , image=image )[ 0 ] , 200 )
        method , _ , more = self.last( "playlistImages" )
        self.assertEqual( ( method , b'"hero"' in more[ "raw" ][ 1 ] , bytes( 20 ) in more[ "raw" ][ 1 ] ) , ( "POST" , True , True ) )
        self.assertEqual( self.post( "/api/playlists/PL1/cover" , image=base64.b64encode( b"<svg></svg>" ).decode() )[ 0 ] , 400 )

    def test_an_upload_is_opened_for_this_address_only( self ) -> None:
        status , answer = self.post( "/api/channel/uploads" , title="New" , made_for_kids=False , size=10 , type="video/mp4" )
        self.assertEqual( status , 200 , answer )
        self.assertTrue( answer[ "url" ].startswith( client.UPLOAD ) )
        self.assertTrue( self.holder.get().url.startswith( self.last( "videos" )[ 2 ][ "more_headers" ][ "Origin" ] ) )
        self.assertEqual( quota.today( self.control ).uploads , 1 )
        self.assertEqual( self.post( "/api/channel/uploads" , title="New" , made_for_kids=False , size=10 , type="text/html" )[ 0 ] , 400 )

    def test_google_is_asked_for_comments_only_on_request( self ) -> None:
        for comments in ( False , True ):
            url = oauth.consent_url( "id" , "http://localhost" , "state" , "verifier" , comments )
            self.assertEqual( "youtube.force-ssl" in url , comments )
            answer = reply( { "access_token": "a" , "refresh_token": "r" , "expires_in": 3600 , "scope": f"{oauth.SCOPE} {oauth.COMMENTS_SCOPE}" if comments else oauth.SCOPE } )
            with mock.patch.object( web , "request" , lambda *sent , **more: answer ):
                self.assertEqual( oauth.exchange( youtube_accounts.Client( "id" , "secret" ) , "http://localhost" , "code" , "verifier" ) , ( "r" , "a" , 3600 , comments ) )

    def test_comments_need_their_own_yes( self ) -> None:
        self.assertEqual( self.call( "GET" , "/api/channel/comments" , cookie=self.user_cookie )[ 0 ] , 409 )
        youtube_accounts.connect( self.store , self.uid , "UCme" , "Me" , "" , "refresh" , comments=True )
        status , answer = self.call( "GET" , "/api/channel/comments" , cookie=self.user_cookie )
        self.assertEqual( ( status , answer[ "threads" ][ 0 ][ "comment" ][ "text" ] ) , ( 200 , "Hi" ) )
        self.assertEqual( self.post( "/api/channel/comments/reply" , comment_id="c1" , text="Thanks" )[ 0 ] , 200 )
        self.assertEqual( self.post( "/api/channel/comments/moderate" , comment_id="c1" , do="reject" )[ 0 ] , 200 )
        self.assertEqual( self.last( "comments/setModerationStatus" )[ 1 ][ "moderationStatus" ] , "rejected" )


if __name__ == "__main__":
    unittest.main()

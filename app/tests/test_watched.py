"""Watch progress: how the browser extension's reports add up, who sees them,
and what the download holds."""
from __future__ import annotations

import io
import json
import zipfile
from typing import Any

from app.core.db import BUCKET_USERS
from app.library import owned , watched
from app.library.catalog import Catalog
from app.models import api_keys , users , youtube_accounts
from app.tests.route_support import RoutesTestCase

RUN = "11111111-aaaa"


class WatchedTest( RoutesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.key , _ = api_keys.issue_api_key( self.store , self.user.id , "Watch tracker" , users.ROLE_USER , 3600 )

    def report( self , expect: int = 200 , key: str = "" , **changes: Any ) -> None:
        body = { "video_id": "v1" , "run": RUN , "duration": 100 , "seconds": 10 , "parts": [ [ 0 , 10 ] ] , **changes }
        status , reply = self.call( "POST" , "/api/watched" , key=key or self.key , body={ "reports": [ body ] } )
        self.assertEqual( status , expect , reply )

    def progress( self , video: str = "v1" ) -> tuple[ float , int | None ]:
        found = watched.of_videos( self.store , self.user.id , [ video ] )[ video ]
        return found.seconds , found.percent

    def test_the_same_playing_again_counts_once( self ) -> None:
        self.report()
        self.report()
        self.assertEqual( self.progress() , ( 10 , 10 ) )
        self.report( seconds=30 , parts=[ [ 0 , 30 ] ] )
        self.report()  # an older one, late
        self.assertEqual( self.progress() , ( 30 , 30 ) )

    def test_watching_again_adds_time_but_not_percent( self ) -> None:
        self.report()
        self.report( run="22222222-bbbb" )
        self.assertEqual( self.progress() , ( 20 , 10 ) )

    def test_skipping_to_the_end_is_not_the_whole_video( self ) -> None:
        self.report( seconds=20 , parts=[ [ 0 , 10 ] , [ 90 , 100.4 ] ] )
        self.assertEqual( self.progress() , ( 20 , 20 ) )
        self.report( run="22222222-bbbb" , seconds=79 , parts=[ [ 11 , 90 ] ] )
        self.assertEqual( self.progress() , ( 99 , 100 ) )

    def test_a_live_stream_has_time_and_no_percent( self ) -> None:
        self.report( duration=0 , seconds=50 , parts=[ [ 9000 , 9050 ] ] )
        self.assertEqual( self.progress() , ( 50 , None ) )

    def test_many_parts_are_kept_within_bounds( self ) -> None:
        parts = watched.join( [ n * 10 , n * 10 + 5 ] for n in range( watched.MAX_PARTS + 50 ) )
        self.assertEqual( ( len( parts ) , parts[ 0 ][ 0 ] , parts[ -1 ][ 1 ] ) , ( watched.MAX_PARTS , 0 , 2495 ) )

    def test_nonsense_is_refused( self ) -> None:
        for wrong in ( { "video_id": "a/b" } , { "run": "x" } , { "seconds": -1 } , { "parts": [ [ 1 ] ] } , { "duration": "long" } ):
            self.report( 400 , **wrong )
        viewer , _ = api_keys.issue_api_key( self.store , self.user.id , "viewer" , users.ROLE_VIEWER , 3600 )
        self.report( 403 , key=viewer )

    def test_the_library_shows_it_to_no_one_else( self ) -> None:
        self.report( duration=600 , seconds=90 , parts=[ [ 0 , 60 ] ] )
        for user in ( self.user , self.admin ):
            owned.save_playlist( self.store , owned.Playlist( id=f"PL{user.id}" , user_id=user.id , title="Mine" , items=[ { "item": "i" , "video": "v1" , "added": "" } ] ) )
        Catalog( self.store ).save_videos( [ "v1" ] , [ { "id": "v1" , "snippet": { "title": "One" , "channelId": "UCa" } , "contentDetails": { "duration": "PT10M" } } ] )
        _ , mine = self.call( "GET" , "/api/playlists/mine" , cookie=self.user_cookie )
        self.assertEqual( ( mine[ "watched_seconds" ] , mine[ "videos" ][ 0 ][ "watched" ][ "seconds" ] , mine[ "videos" ][ 0 ][ "watched" ][ "percent" ] ) , ( 60 , 90 , 10 ) )
        _ , theirs = self.call( "GET" , "/api/playlists/mine" , cookie=self.admin_cookie )
        self.assertEqual( ( theirs[ "watched_seconds" ] , theirs[ "videos" ][ 0 ][ "watched" ] ) , ( 0 , None ) )

    def test_the_history_page_is_an_estimate_beside_what_was_measured( self ) -> None:
        def send( **percents: int ) -> int:
            status , reply = self.call( "POST" , "/api/watched/history" , key=self.key , body={ "videos": [ { "video_id": key , "percent": value } for key , value in percents.items() ] } )
            self.assertEqual( status , 200 , reply )
            return reply[ "changed" ]

        self.report()
        self.assertEqual( send( v1=80 , v2=50 ) , 2 )
        self.assertEqual( send( v1=80 , v2=10 ) , 0 )
        self.assertEqual( self.progress() , ( 10 , 10 ) )
        self.report( seconds=30 , parts=[ [ 0 , 30 ] ] )
        found = watched.of_videos( self.store , self.user.id , [ "v1" , "v2" ] )
        self.assertEqual( [ ( each.seconds , each.estimate ) for each in found.values() ] , [ ( 30 , 80 ) , ( 0 , 50 ) ] )
        _ , whole = self.call( "GET" , "/api/watched" , key=self.key )
        self.assertEqual( ( whole[ "videos" ] , whole[ "estimated" ] ) , ( 1 , 1 ) )
        owned.save_playlist( self.store , owned.Playlist( id="PL1" , user_id=self.user.id , title="Mine" , items=[ { "item": key , "video": key , "added": "" } for key in ( "v1" , "v2" ) ] ) )
        Catalog( self.store ).save_videos( [ "v1" , "v2" ] , [ { "id": key , "snippet": { "title": key , "channelId": "UCa" } , "contentDetails": { "duration": "PT100S" } } for key in ( "v1" , "v2" ) ] )
        _ , page = self.call( "GET" , "/api/playlists/mine" , cookie=self.user_cookie )
        self.assertEqual( ( page[ "watched_seconds" ] , page[ "watched_estimated" ] ) , ( 80 , True ) )
        self.assertEqual( [ ( row[ "watched" ][ "percent" ] , row[ "watched" ][ "estimate" ] ) for row in page[ "videos" ] ] , [ ( 30 , 80 ) , ( None , 50 ) ] )
        self.assertEqual( self.call( "POST" , "/api/watched/history" , key=self.key , body={ "videos": [ { "video_id": "v1" , "percent": 101 } ] } )[ 0 ] , 400 )

    def test_clearing_and_deleting_the_account( self ) -> None:
        self.report()
        watched.add( self.store , self.admin.id , [ watched.Report( "v1" , RUN , 100 , 10 , [ [ 0 , 10 ] ] ) ] )
        self.assertEqual( self.call( "GET" , "/api/watched" , key=self.key )[ 1 ][ "videos" ] , 1 )
        self.assertEqual( self.call( "POST" , "/api/watched/clear" , key=self.key )[ 0 ] , 200 )
        self.assertEqual( self.call( "GET" , "/api/watched" , key=self.key )[ 1 ] , { "videos": 0 , "estimated": 0 , "seconds": 0 , "last_at": None } )
        youtube_accounts.sweep( self.store )
        self.assertEqual( len( watched.everything( self.store , self.admin.id ) ) , 1 )
        self.store.delete( BUCKET_USERS , self.admin.id )
        youtube_accounts.sweep( self.store )
        self.assertEqual( watched.everything( self.store , self.admin.id ) , [] )

    def test_the_download_is_the_extension( self ) -> None:
        self.assertEqual( self.call( "GET" , "/api/extension.zip" )[ 0 ] , 401 )
        reply = self.request( "GET" , "/api/extension.zip" , cookie=self.user_cookie )
        self.assertEqual( reply.status_code , 200 )
        with zipfile.ZipFile( io.BytesIO( reply.content ) ) as archive:
            manifest = json.loads( archive.read( "youtube-watch-tracker/manifest.json" ) )
            names = { name.removeprefix( "youtube-watch-tracker/" ) for name in archive.namelist() }
        named = { manifest[ "background" ][ "service_worker" ] , manifest[ "action" ][ "default_popup" ] , *manifest[ "icons" ].values() , *manifest[ "content_scripts" ][ 0 ][ "js" ] }
        self.assertLessEqual( named , names )

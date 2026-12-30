"""Watch progress: how the browser extension's reports add up, who sees them,
and what the download holds."""
from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import datetime
from typing import Any

from app.core.db import BUCKET_USERS
from app.library import history , owned , watched
from app.library.catalog import Catalog
from app.models import api_keys , users , youtube_accounts
from app.routes.watched import EXTENSION_DIR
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

    def page( self , *rows: dict[ str , Any ] , expect: int = 200 ) -> dict[ str , Any ]:
        status , reply = self.call( "POST" , "/api/watched/history" , key=self.key , body={ "videos": list( rows ) } )
        self.assertEqual( status , expect , reply )
        return reply

    def listed( self , query: str = "" , cookie: str = "" ) -> list[ tuple[ str , str ] ]:
        status , reply = self.call( "GET" , "/api/history" + query , cookie=cookie or self.user_cookie )
        self.assertEqual( status , 200 , reply )
        return [ ( each[ "day" ] , each[ "video" ][ "id" ] ) for each in reply[ "entries" ] ]

    def test_a_day_is_joined_in_the_order_of_the_page( self ) -> None:
        def join( old: str , new: str ) -> str:
            return "".join( each[ "video" ] for each in history.merge( [ { **history.EMPTY , "video": each } for each in old ] , [ { "video": each } for each in new ] ) )

        for old , new , want in (
            ( "" , "ab" , "ab" ) , ( "abc" , "abc" , "abc" ) ,
            ( "abc" , "nab" , "nabc" ) ,  # the first part, with a new one on top
            ( "ab" , "cd" , "abcd" ) ,  # the next part
            ( "abcd" , "cd" , "abcd" ) ,
            ( "axb" , "nab" , "naxb" ) ,  # x is not on the page
            ( "xab" , "nab" , "nxab" ) ,
            ( "abc" , "cab" , "cab" ) ,  # c was played again
        ):
            self.assertEqual( join( old , new ) , want , ( old , new ) )

    def test_the_history_lists_every_day_a_video_was_watched( self ) -> None:
        one = { "video_id": "v1" , "title": "Bread" , "channel": "Baker" , "channel_id": "UCa" , "duration": 100 , "kind": "video" , "percent": 40 }
        two = { "video_id": "v2" , "title": "Cats" , "kind": "short" }
        rows = [ { **two , "day": "2026-12-17" } , { **one , "day": "2026-12-17" } , { **one , "day": "2026-12-15" } , { **two , "day": "" , "video_id": "v3" } ]
        self.assertEqual( self.page( *rows ) , { "ok": True , "changed": 1 , "days": 2 } )
        self.assertEqual( self.page( *rows ) , { "ok": True , "changed": 0 , "days": 0 } )
        everything = [ ( "2026-12-17" , "v2" ) , ( "2026-12-17" , "v1" ) , ( "2026-12-15" , "v1" ) ]
        self.assertEqual( self.listed() , everything )
        self.assertEqual( self.listed( "?limit=1&offset=1" ) , everything[ 1:2 ] )
        self.assertEqual( self.listed( "?q=bake" ) , everything[ 1: ] )
        self.assertEqual( self.listed( "?kind=short" ) , everything[ :1 ] )
        self.assertEqual( self.listed( "?since=2026-12-16&kind=video" ) , everything[ 1:2 ] )
        self.assertEqual( self.listed( "?until=2026-12-16" ) , everything[ 2: ] )
        self.assertEqual( self.listed( cookie=self.admin_cookie ) , [] )
        _ , reply = self.call( "GET" , "/api/history?limit=2" , cookie=self.user_cookie )
        video = reply[ "entries" ][ 1 ][ "video" ]
        self.assertEqual( ( reply[ "next" ] , reply[ "total" ] , reply[ "entries" ][ 1 ][ "plays" ] ) , ( 2 , 3 , [] ) )
        self.assertEqual( ( video[ "title" ] , video[ "channel_title" ] , video[ "duration" ] , video[ "kind" ] , video[ "watched" ][ "estimate" ] ) , ( "Bread" , "Baker" , 100 , "video" , 40 ) )
        self.assertEqual( Catalog( self.store ).videos( [ "v1" , "v2" ] ) , {} )  # the catalog is everyone's
        self.page( { **one , "day": "2026-02-30" } , expect=400 )

    def test_each_playing_has_its_time_in_the_history( self ) -> None:
        self.page( { "video_id": "v2" , "title": "Two" , "day": "2026-12-17" } , { "video_id": "v1" , "title": "One" , "day": "2026-12-17" } )
        self.report( day="2026-12-17" , at=1_797_500_000 , title="One, longer" )
        self.report( day="2026-12-17" , at=1_797_500_000 , title="One, longer" )
        self.report( run="33333333-cccc" , day="2026-12-17" , at=1_797_503_600 )
        self.report( video_id="v3" , run="22222222-bbbb" , day="2026-12-17" , at=1_797_500_100 , title="Three" )
        _ , reply = self.call( "GET" , "/api/history" , cookie=self.user_cookie )
        self.assertEqual( [ ( each[ "video" ][ "title" ] , len( each[ "plays" ] ) ) for each in reply[ "entries" ] ] , [ ( "Three" , 1 ) , ( "Two" , 0 ) , ( "One" , 2 ) ] )
        self.assertEqual( [ datetime.fromisoformat( each ).timestamp() for each in reply[ "entries" ][ 2 ][ "plays" ] ] , [ 1_797_500_000 , 1_797_503_600 ] )
        self.page( *( { "video_id": key , "title": key , "day": "2026-12-17" } for key in ( "v3" , "v1" , "v2" ) ) )
        _ , reply = self.call( "GET" , "/api/history" , cookie=self.user_cookie )
        self.assertEqual( [ ( each[ "video" ][ "title" ] , len( each[ "plays" ] ) ) for each in reply[ "entries" ] ] , [ ( "v3" , 1 ) , ( "v1" , 2 ) , ( "v2" , 0 ) ] )

    def takeout( self , *playings: tuple[ str , int ] , complete_to: str = "" ) -> int:
        rows = [ { "video_id": video , "at": at , "day": "2026-12-17" , "title": f"Takeout {video}" , "channel": "Baker" } for video , at in playings ]
        status , reply = self.call( "POST" , "/api/watched/takeout" , key=self.key , body={ "playings": rows , "complete_to": complete_to } )
        self.assertEqual( status , 200 , reply )
        return reply[ "days" ]

    def test_takeout_is_joined_with_what_is_known( self ) -> None:
        start = 1_797_500_000
        self.page( *( { "video_id": key , "title": f"Page {key}" , "day": "2026-12-17" } for key in ( "new" , "v2" , "v1" ) ) )
        self.report( day="2026-12-17" , at=start )  # v1, as the extension timed it
        playings = [ ( "v1" , start + 40 ) , ( "v1" , start + 90 ) , ( "v3" , start + 600 ) , ( "v2" , start + 900 ) , ( "v1" , start - 5000 ) ]
        self.assertEqual( self.takeout( *playings ) , 1 )
        self.assertEqual( self.takeout( *playings ) , 0 )
        _ , reply = self.call( "GET" , "/api/history" , cookie=self.user_cookie )
        found = [ ( each[ "video" ][ "title" ] , [ round( datetime.fromisoformat( play ).timestamp() ) - start for play in each[ "plays" ] ] ) for each in reply[ "entries" ] ]
        self.assertEqual( found , [ ( "Page new" , [] ) , ( "Page v2" , [ 900 ] ) , ( "Takeout v3" , [ 600 ] ) , ( "Page v1" , [ -5000 , 0 , 90 ] ) ] )
        self.assertEqual( reply[ "entries" ][ 2 ][ "video" ][ "channel_title" ] , "Baker" )

    def test_how_far_the_history_is_complete( self ) -> None:
        def complete() -> str:
            return str( self.call( "GET" , "/api/watched" , key=self.key )[ 1 ][ "history_complete_to" ] )

        self.assertEqual( complete() , "" )
        self.takeout( ( "v1" , 1_797_500_000 ) , complete_to="2026-12-17" )
        self.takeout( complete_to="2026-12-10" )  # an older file
        self.assertEqual( complete() , "2026-12-17" )
        self.assertEqual( self.call( "POST" , "/api/watched/history" , key=self.key , body={ "videos": [] , "complete_to": "2026-12-19" } )[ 0 ] , 200 )
        self.assertEqual( complete() , "2026-12-19" )
        self.assertEqual( self.call( "POST" , "/api/watched/history" , key=self.key , body={ "videos": [] , "complete_to": "2026-02-30" } )[ 0 ] , 400 )

    def test_clearing_and_deleting_the_account( self ) -> None:
        self.report()
        for user in ( self.user , self.admin ):
            history.set_complete( self.store , user.id , "2026-12-17" )
        for user in ( self.user , self.admin ):
            history.read_page( self.store , user.id , { "2026-12-17": [ { "video": "v1" } ] } )
        watched.add( self.store , self.admin.id , [ watched.Report( "v1" , RUN , 100 , 10 , [ [ 0 , 10 ] ] ) ] )
        self.assertEqual( self.call( "GET" , "/api/watched" , key=self.key )[ 1 ][ "videos" ] , 1 )
        self.assertEqual( self.call( "POST" , "/api/watched/clear" , key=self.key )[ 0 ] , 200 )
        self.assertEqual( self.call( "GET" , "/api/watched" , key=self.key )[ 1 ] , { "videos": 0 , "estimated": 0 , "seconds": 0 , "last_at": None , "history_days": 0 , "history_complete_to": "" } )
        self.assertEqual( history.entries( self.store , self.user.id ) , [] )
        youtube_accounts.sweep( self.store )
        self.assertEqual( ( len( watched.everything( self.store , self.admin.id ) ) , len( history.entries( self.store , self.admin.id ) ) ) , ( 1 , 1 ) )
        self.store.delete( BUCKET_USERS , self.admin.id )
        youtube_accounts.sweep( self.store )
        self.assertEqual( ( watched.everything( self.store , self.admin.id ) , history.entries( self.store , self.admin.id ) ) , ( [] , [] ) )
        self.assertEqual( history.complete_to( self.store , self.admin.id ) , "" )

    def test_the_sound_script_needs_no_sign_in( self ) -> None:
        reply = self.request( "GET" , "/api/stable-volume.user.js" )
        self.assertEqual( reply.status_code , 200 )
        self.assertTrue( reply.headers[ "content-type" ].startswith( "text/javascript" ) )
        self.assertTrue( reply.text.startswith( "// ==UserScript==" ) )
        for name in ( "updateURL" , "downloadURL" ):
            address = re.search( rf"@{name} +(\S+)" , reply.text )[ 1 ]
            self.assertTrue( ( EXTENSION_DIR / address.rpartition( "/extension/" )[ 2 ] ).is_file() )

    def test_the_download_is_the_extension( self ) -> None:
        self.assertEqual( self.call( "GET" , "/api/extension.zip" )[ 0 ] , 401 )
        reply = self.request( "GET" , "/api/extension.zip" , cookie=self.user_cookie )
        self.assertEqual( reply.status_code , 200 )
        with zipfile.ZipFile( io.BytesIO( reply.content ) ) as archive:
            manifest = json.loads( archive.read( "youtube-watch-tracker/manifest.json" ) )
            names = { name.removeprefix( "youtube-watch-tracker/" ) for name in archive.namelist() }
        named = { manifest[ "background" ][ "service_worker" ] , manifest[ "action" ][ "default_popup" ] , *manifest[ "icons" ].values() , *manifest[ "content_scripts" ][ 0 ][ "js" ] }
        self.assertLessEqual( named , names )

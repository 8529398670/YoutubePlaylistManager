"""A person's own export and import, and what the history adds up to: each
video over its days, a video's own page, and the Insights totals."""
from __future__ import annotations

from datetime import date
from typing import Any

from app.library import history , insights , owned , watched
from app.tests.route_support import RoutesTestCase


def entry( video: str , *plays: str , title: str = "" , channel: str = "" , duration: int = 0 ) -> history.Entry:
    return { **history.EMPTY , "video": video , "title": title or video.upper() , "channel": channel or "Chan" , "channel_id": "UC" + ( channel or "Chan" ) , "duration": duration , "plays": list( plays ) }


class HistoryDataTest( RoutesTestCase ):
    def fill( self , user_id: int ) -> None:
        history.read_takeout( self.store , user_id , {
            "2026-12-01": [ entry( "aaa" , "2026-12-01T10:00:00Z" , duration=100 ) , entry( "bbb" , "2026-12-01T09:00:00Z" , duration=60 , channel="Other" ) ] ,
            "2026-12-02": [ entry( "aaa" , "2026-12-02T20:00:00Z" , duration=100 ) ] ,
            "2026-12-03": [ entry( "aaa" , "2026-12-03T20:00:00Z" , duration=100 ) ] ,
        } )
        history.played( self.store , user_id , [ ( "2026-12-03" , entry( "aaa" , "2026-12-03T21:30:00Z" , duration=100 ) ) ] )
        history.set_complete( self.store , user_id , "2026-11-30" )
        watched.add( self.store , user_id , [ watched.Report( "aaa" , "run-1" , 100 , 150 , [ [ 0 , 100 ] ] ) ] )
        owned.save_playlist( self.store , owned.Playlist( id="PL1" , user_id=user_id , title="Mine" , items=[ { "item": "i" , "video": "aaa" , "added": "" } ] ) )

    def export( self , cookie: str ) -> bytes:
        response = self.request( "GET" , "/api/account/export" , cookie=cookie )
        self.assertEqual( response.status_code , 200 , response.text )
        return response.content

    def import_( self , cookie: str , bundle: bytes , dry_run: bool = False ) -> tuple[ int , Any ]:
        response = self.client.post(
            "/api/account/import" + ( "?dry_run=true" if dry_run else "" ) , content=bundle ,
            headers={ "cookie": cookie , "content-type": "application/octet-stream" , "x-csrf-token": self.csrf( cookie ) } ,
        )
        return response.status_code , response.json()

    def counts( self , reply: dict[ str , Any ] ) -> dict[ str , tuple[ int , int ] ]:
        return { part[ "name" ]: ( part[ "imported" ] , part[ "skipped" ] ) for part in reply[ "parts" ] }

    def test_the_owner_exports_and_reimporting_changes_nothing( self ) -> None:
        self.fill( self.owner.id )
        bundle = self.export( self.owner_cookie )
        before = history.entries( self.store , self.owner.id )
        status , reply = self.import_( self.owner_cookie , bundle )
        self.assertEqual( status , 200 , reply )
        counts = self.counts( reply )
        self.assertEqual( counts[ "history" ] , ( 0 , 3 ) )
        self.assertEqual( counts[ "watched" ] , ( 0 , 1 ) )
        self.assertEqual( counts[ "playlists" ] , ( 0 , 1 ) )
        self.assertEqual( history.entries( self.store , self.owner.id ) , before )

    def test_an_export_fills_another_account( self ) -> None:
        self.fill( self.owner.id )
        bundle = self.export( self.owner_cookie )
        status , reply = self.import_( self.user_cookie , bundle , dry_run=True )
        self.assertEqual( ( status , reply[ "dry_run" ] , self.counts( reply )[ "history" ] ) , ( 200 , True , ( 3 , 0 ) ) )
        self.assertEqual( history.entries( self.store , self.user.id ) , [] )
        status , reply = self.import_( self.user_cookie , bundle )
        self.assertEqual( status , 200 , reply )
        self.assertEqual( history.entries( self.store , self.user.id ) , history.entries( self.store , self.owner.id ) )
        self.assertEqual( history.complete_to( self.store , self.user.id ) , "2026-11-30" )
        self.assertEqual( watched.of_videos( self.store , self.user.id , [ "aaa" ] )[ "aaa" ].seconds , 150 )
        self.assertEqual( [ each.id for each in owned.playlists( self.store , self.user.id ) ] , [ "PL1" ] )

    def test_an_import_joins_days_and_keeps_what_is_there( self ) -> None:
        self.fill( self.owner.id )
        bundle = self.export( self.owner_cookie )
        history.read_takeout( self.store , self.user.id , { "2026-12-02": [ entry( "ccc" , "2026-12-02T08:00:00Z" ) ] } )
        self.import_( self.user_cookie , bundle )
        self.assertEqual( [ each[ "video" ] for day , each in history.entries( self.store , self.user.id ) if day == "2026-12-02" ] , [ "aaa" , "ccc" ] )

    def test_a_broken_file_is_refused_and_changes_nothing( self ) -> None:
        status , reply = self.import_( self.user_cookie , b"not a bundle" )
        self.assertEqual( status , 400 , reply )
        self.assertEqual( history.entries( self.store , self.user.id ) , [] )

    def test_videos_are_counted_over_their_days( self ) -> None:
        self.fill( self.user.id )
        status , reply = self.call( "GET" , "/api/history/videos" , cookie=self.user_cookie )
        self.assertEqual( status , 200 , reply )
        rows = [ ( row[ "video" ][ "id" ] , row[ "plays" ] , row[ "days" ] , row[ "watch_seconds" ] , row[ "measured" ] ) for row in reply[ "videos" ] ]
        self.assertEqual( rows , [ ( "aaa" , 4 , 3 , 150 , True ) , ( "bbb" , 1 , 1 , 60 , False ) ] )
        _ , reply = self.call( "GET" , "/api/history/videos?sort=title&q=other" , cookie=self.user_cookie )
        self.assertEqual( [ row[ "video" ][ "id" ] for row in reply[ "videos" ] ] , [ "bbb" ] )
        _ , reply = self.call( "GET" , "/api/history/videos?since=2026-12-02" , cookie=self.user_cookie )
        self.assertEqual( [ ( row[ "video" ][ "id" ] , row[ "plays" ] ) for row in reply[ "videos" ] ] , [ ( "aaa" , 3 ) ] )

    def test_a_video_shows_every_playing( self ) -> None:
        self.fill( self.user.id )
        status , reply = self.call( "GET" , "/api/history/videos/aaa" , cookie=self.user_cookie )
        self.assertEqual( status , 200 , reply )
        self.assertEqual( ( reply[ "plays" ] , reply[ "first" ] , reply[ "last" ] ) , ( 4 , "2026-12-01T10:00:00Z" , "2026-12-03T21:30:00Z" ) )
        self.assertEqual( [ each[ "day" ] for each in reply[ "playings" ] ] , [ "2026-12-03" , "2026-12-03" , "2026-12-02" , "2026-12-01" ] )
        self.assertEqual( reply[ "months" ] , [ { "month": "2026-12" , "plays": 4 , "seconds": 0 } ] )
        self.assertEqual( self.call( "GET" , "/api/history/videos/zzz" , cookie=self.user_cookie )[ 0 ] , 404 )
        self.assertEqual( self.call( "GET" , "/api/history/videos/aaa" , cookie=self.admin_cookie )[ 0 ] , 404 )

    def test_insights_add_it_up( self ) -> None:
        self.fill( self.user.id )
        status , reply = self.call( "GET" , "/api/history/insights?tz_offset=-300" , cookie=self.user_cookie )
        self.assertEqual( status , 200 , reply )
        self.assertEqual( ( reply[ "plays" ] , reply[ "videos" ] , reply[ "rewatched" ] , reply[ "channels" ] , reply[ "active_days" ] ) , ( 5 , 2 , 1 , 2 , 3 ) )
        self.assertEqual( ( reply[ "watch_seconds" ] , reply[ "measured_seconds" ] ) , ( 210 , 150 ) )
        self.assertEqual( reply[ "longest_streak" ] , { "days": 3 , "start": "2026-12-01" , "end": "2026-12-03" } )
        self.assertEqual( ( reply[ "busiest_day" ] , reply[ "busiest_day_plays" ] ) , ( "2026-12-03" , 2 ) )
        # 2026-12-01 10:00 UTC is a Tuesday, 05:00 in New York.
        self.assertEqual( reply[ "hours" ][ 1 ][ 5 ] , 1 )
        self.assertEqual( reply[ "top_videos" ][ 0 ][ "video" ][ "id" ] , "aaa" )
        self.assertEqual( reply[ "top_channels" ][ 0 ][ "channel" ] , "Chan" )
        _ , empty = self.call( "GET" , "/api/history/insights" , cookie=self.admin_cookie )
        self.assertEqual( ( empty[ "plays" ] , empty[ "months" ] ) , ( 0 , [] ) )

    def test_streaks( self ) -> None:
        days = [ "2026-01-01" , "2026-01-02" , "2026-01-05" , "2026-01-06" , "2026-01-07" ]
        self.assertEqual( insights.streaks( days , date( 2026 , 1 , 8 ) ) , ( ( 3 , "2026-01-05" , "2026-01-07" ) , 3 ) )
        self.assertEqual( insights.streaks( days , date( 2026 , 1 , 9 ) )[ 1 ] , 0 )

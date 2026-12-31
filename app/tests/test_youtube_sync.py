"""The sync against a fake YouTube: what lands in the library, what it costs,
what happens when units run out, and that no one reads anyone else's."""
from __future__ import annotations

import json
import sqlite3
import tarfile
import io
from contextlib import contextmanager
from pathlib import Path
from typing import Any , Iterator
from unittest import mock

from app.core import backup
from app.core.static_files import StaticServer
from app.library import owned , sync
from app.library.catalog import SORTS , Catalog , Filter , match_query , seconds_of
from app.models import users , youtube_accounts
from app.tests.route_support import RoutesTestCase
from app.youtube import client , feeds , oauth , quota , web


class FakeYouTube:
    """Answers web.request's arguments from a few dictionaries."""

    def __init__( self ) -> None:
        self.subscriptions = { "UCa": "Alpha" , "UCb": "Beta" }
        self.uploads = { "UCa": [ f"a{n}" for n in range( 60 ) ] , "UCb": [ "b0" ] }
        self.playlists = { "PL1": [ "a1" , "b0" , "a0" ] }
        self.gone: set[ str ] = set()
        self.calls: list[ tuple[ str , str ] ] = []
        self.refuse = ""

    def send( self , method: str , url: str , * , query: dict[ str , Any ] , body: Any = None , token: str = "" ) -> web.Reply:
        path = url.removeprefix( client.API )
        self.calls.append( ( method , path ) )
        if self.refuse:
            return web.Reply( 403 , json.dumps( { "error": { "errors": [ { "reason": self.refuse } ] } } ).encode() )
        return web.Reply( 200 , json.dumps( getattr( self , "_" + path )( query ) ).encode() )

    def _page( self , rows: list[ Any ] , query: dict[ str , Any ] ) -> dict[ str , Any ]:
        start = int( query.get( "pageToken" , 0 ) )
        end = start + 50
        return { "items": rows[ start:end ] , **( { "nextPageToken": str( end ) } if end < len( rows ) else {} ) }

    def _subscriptions( self , query: dict[ str , Any ] ) -> dict[ str , Any ]:
        return self._page( [ { "id": f"s{key}" , "snippet": { "title": name , "publishedAt": "2024-01-01T00:00:00Z" , "resourceId": { "channelId": key } } } for key , name in self.subscriptions.items() ] , query )

    def _playlists( self , query: dict[ str , Any ] ) -> dict[ str , Any ]:
        return self._page( [ { "id": key , "snippet": { "title": key } , "status": { "privacyStatus": "private" } } for key in self.playlists ] , query )

    def _playlistItems( self , query: dict[ str , Any ] ) -> dict[ str , Any ]:
        key = query[ "playlistId" ]
        ids = self.playlists[ key ] if key in self.playlists else self.uploads[ key.replace( "UU" , "UC" ) ]
        return self._page( [ { "id": f"i{video}" , "snippet": { "title": video , "resourceId": { "videoId": video } } , "contentDetails": { "videoId": video } } for video in ids ] , query )

    def _channels( self , query: dict[ str , Any ] ) -> dict[ str , Any ]:
        return { "items": [ {
            "id": key , "snippet": { "title": self.subscriptions[ key ] } , "statistics": { "videoCount": str( len( self.uploads[ key ] ) ) } ,
            "contentDetails": { "relatedPlaylists": { "uploads": key.replace( "UC" , "UU" ) } } ,
        } for key in query[ "id" ].split( "," ) ] }

    def _videos( self , query: dict[ str , Any ] ) -> dict[ str , Any ]:
        return { "items": [ {
            "id": video , "snippet": { "title": f"Video {video}" , "channelId": f"UC{video[0]}" , "publishedAt": f"2025-01-{1 + int(video[1:]) % 28:02d}T00:00:00Z" } ,
            "contentDetails": { "duration": "PT10M" } , "statistics": { "viewCount": "5" } ,
        } for video in query[ "id" ].split( "," ) if video not in self.gone ] }


class SyncTest( RoutesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.fake = FakeYouTube()
        youtube_accounts.connect( self.store , self.user.id , "UCme" , "Me" , "" , "refresh" )
        client.remember_token( self.store.scope , self.user.id , "token" , 3600 )
        for patched in (
            mock.patch.object( feeds , "newest" , return_value=[ feeds.Entry( "a0" , "a0" , "2025-01-01T00:00:00Z" ) ] ) ,
            mock.patch.object( sync , "is_short" , return_value=False ) ,
        ):
            patched.start()
            self.addCleanup( patched.stop )

    def calls( self , store: Any , user_id: int ) -> client.YouTube:
        return client.YouTube( self.control , store , user_id , background=True , send=self.fake.send )

    def sync( self ) -> tuple[ int , int , list[ str ] ]:
        return sync.sync_instance( self.store , self.calls )

    def test_everything_lands_in_order( self ) -> None:
        people , _ , errors = self.sync()
        self.assertEqual( ( people , errors ) , ( 1 , [] ) )
        rows , total = Catalog( self.store ).search( Filter( channels=[ "UCa" , "UCb" ] , limit=100 ) )
        self.assertEqual( total , 61 )
        self.assertTrue( all( row[ "duration" ] == 600 for row in rows ) )
        days = lambda **dates: sorted( { row[ "published_at" ][ :10 ] for row in Catalog( self.store ).search( Filter( channels=[ "UCa" , "UCb" ] , limit=100 , **dates ) )[ 0 ] } )
        self.assertEqual( days( since="2025-01-27" ) , [ "2025-01-27" , "2025-01-28" ] )
        self.assertEqual( days( until="2025-01-02" ) , [ "2025-01-01" , "2025-01-02" ] )
        self.assertEqual( days( since="2025-01-05" , until="2025-01-05" ) , [ "2025-01-05" ] )
        found = owned.playlist( self.store , self.user.id , "PL1" )
        self.assertEqual( [ item[ "video" ] for item in found.items ] , [ "a1" , "b0" , "a0" ] )

    def test_a_second_run_within_the_hour_reads_nothing_again( self ) -> None:
        self.sync()
        self.fake.calls.clear()
        people , _ , _ = self.sync()
        self.assertEqual( ( people , self.fake.calls ) , ( 0 , [] ) )

    def test_every_call_is_paid_for( self ) -> None:
        self.sync()
        self.assertEqual( quota.today( self.control ).units , len( self.fake.calls ) )

    def test_out_of_units_stops_quietly_and_goes_on_later( self ) -> None:
        self.fake.refuse = "quotaExceeded"
        _ , _ , errors = self.sync()
        self.assertEqual( errors , [] )
        self.assertEqual( quota.today( self.control ).left() , 0 )
        made = len( self.fake.calls )
        youtube_accounts.want_sync( self.store , self.user.id )
        self.sync()
        self.assertEqual( len( self.fake.calls ) , made )

    def test_old_videos_stop_at_their_share( self ) -> None:
        quota.charge( self.control , "other:1" , quota.BACKFILL_UNITS , background=True )
        self.sync()
        self.assertEqual( Catalog( self.store ).search( Filter( channels=[ "UCa" , "UCb" ] , limit=100 ) )[ 1 ] , 3 )

    def test_lists_and_counts_do_not_read_whole_rows( self ) -> None:
        self.sync()
        catalog , plans = Catalog( self.store ) , []
        reading = Catalog.reading

        @contextmanager
        def watching( this: Catalog ) -> Iterator[ sqlite3.Connection ]:
            with reading( this ) as connection:
                asked: list[ str ] = []
                connection.set_trace_callback( asked.append )
                yield connection
                connection.set_trace_callback( None )
                for query in asked:
                    plans.extend( row[ 3 ] for row in connection.execute( "EXPLAIN QUERY PLAN " + query ) )

        with mock.patch.object( Catalog , "reading" , watching ):
            for sort in SORTS:
                self.assertEqual( catalog.search( Filter( channels=[ "UCa" , "UCb" ] , kinds=( "video" , ) , sort=sort , limit=100 ) )[ 1 ] , 61 )
            catalog.channels( [ "UCa" ] )
            catalog.counts( [ "UCa" ] )
        used = [ step for step in plans if "videos_" in step ]
        self.assertGreaterEqual( len( used ) , 2 * len( SORTS ) + 2 )
        self.assertEqual( [ step for step in used if "COVERING INDEX videos_listed" not in step ] , [] )

    def test_looking_for_long_gone_videos_uses_an_index_and_no_write( self ) -> None:
        self.sync()
        catalog = Catalog( self.store )
        with catalog.reading() as connection:
            plan = [ row[ 3 ] for row in connection.execute( "EXPLAIN QUERY PLAN SELECT 1 FROM videos WHERE gone_at < 'x' LIMIT 1" ) ]
        self.assertEqual( [ step for step in plan if "videos_gone" not in step ] , [] )
        with mock.patch.object( Catalog , "writing" , side_effect=AssertionError( "nothing is due" ) ):
            self.assertEqual( catalog.purge_gone() , 0 )
        with catalog.writing() as connection:
            connection.execute( "UPDATE videos SET gone_at = '2000-01-01T00:00:00Z' WHERE id = 'b0'" )
        self.assertEqual( catalog.purge_gone() , 1 )
        self.assertEqual( catalog.videos( [ "b0" ] ) , {} )

    def test_noting_videos_counts_only_the_new( self ) -> None:
        catalog = Catalog( self.store )
        one , two = ( "n1" , "UCa" , "One" , "2026-01-01T00:00:00Z" ) , ( "n2" , "UCa" , "Two" , "2026-01-01T00:00:00Z" )
        self.assertEqual( catalog.note_videos( [ one , one ] ) , 1 )
        self.assertEqual( catalog.note_videos( [ one , two ] ) , 1 )
        self.assertEqual( catalog.note_videos( [ one , two ] ) , 0 )
        self.assertEqual( catalog.durations( [ "n1" , "n2" , "none" ] ) , {} )

    def test_a_deleted_video_is_marked_gone_and_keeps_its_title( self ) -> None:
        self.sync()
        catalog = Catalog( self.store )
        self.fake.gone.add( "b0" )
        catalog.save_videos( [ "b0" ] , list( self.calls( self.store , self.user.id ).by_id( "videos" , "snippet" , [ "b0" ] ) ) )
        self.assertIsNotNone( catalog.videos( [ "b0" ] )[ "b0" ][ "gone_at" ] )
        self.assertEqual( catalog.videos( [ "b0" ] )[ "b0" ][ "title" ] , "Video b0" )

    def test_unsubscribing_and_deleting_a_playlist_follow( self ) -> None:
        self.sync()
        del self.fake.subscriptions[ "UCb" ]
        self.fake.playlists.clear()
        youtube_accounts.want_sync( self.store , self.user.id )
        self.sync()
        self.assertEqual( list( owned.subscriptions( self.store , self.user.id ) ) , [ "UCa" ] )
        self.assertEqual( owned.playlists( self.store , self.user.id ) , [] )

    def test_no_one_reads_anyone_elses( self ) -> None:
        self.sync()
        for path , rows in ( ( "/api/library/videos" , "videos" ) , ( "/api/subscriptions" , "subscriptions" ) , ( "/api/playlists" , "playlists" ) ):
            status , mine = self.call( "GET" , path , cookie=self.user_cookie )
            self.assertEqual( status , 200 )
            self.assertGreater( mine[ "total" ] , 0 )
            status , theirs = self.call( "GET" , path , cookie=self.admin_cookie )
            self.assertEqual( ( status , theirs[ rows ] ) , ( 200 , [] ) )
        self.assertEqual( self.call( "GET" , "/api/playlists/PL1" , cookie=self.user_cookie )[ 0 ] , 200 )
        self.assertEqual( self.call( "GET" , "/api/playlists/PL1" , cookie=self.admin_cookie )[ 0 ] , 404 )

    def test_a_playlist_opens_by_the_name_in_its_address( self ) -> None:
        self.sync()
        for key , title in ( ( "PLa" , "Road Trip!" ) , ( "PLb" , "Été 2026" ) , ( "PLc" , "Same" ) , ( "PLd" , "same?" ) , ( "PLe" , "🎵" ) ):
            owned.save_playlist( self.store , owned.Playlist( id=key , user_id=self.user.id , title=title ) )
        _ , found = self.call( "GET" , "/api/playlists" , cookie=self.user_cookie )
        slugs = { row[ "id" ]: row[ "slug" ] for row in found[ "playlists" ] }
        slugs.pop( "PL1" )
        self.assertEqual( slugs , { "PLa": "road-trip" , "PLb": "été-2026" , "PLc": "same-PLc" , "PLd": "same-PLd" , "PLe": "PLe" } )
        for key , slug in slugs.items():
            status , page = self.call( "GET" , "/api/playlists/" + slug , cookie=self.user_cookie )
            self.assertEqual( ( status , page[ "playlist" ][ "id" ] ) , ( 200 , key ) )
        self.assertEqual( self.call( "GET" , "/api/playlists/same" , cookie=self.user_cookie )[ 0 ] , 404 )

    def test_a_playlists_address_is_a_page( self ) -> None:
        server = StaticServer( Path( __file__ ).resolve().parents[ 2 ] / "static" )
        for page , served in ( ( "playlists" , True ) , ( "playlists/road-trip" , True ) , ( "playlists/a/b" , False ) , ( "playlists/road-trip/play" , True ) , ( "playlists/road-trip/play-next" , True ) , ( "youtube-playlists/x/play" , True ) , ( "playlists/.env/play" , False ) , ( "play/road-trip/play" , True ) , ( "play/road-trip/play-next" , True ) , ( "play/road-trip/x" , False ) , ( "library/x/play" , False ) , ( "playlists/.env" , False ) , ( "library/x" , False ) ):
            self.assertEqual( server.is_screen( page ) , served , page )

    def test_disconnecting_forgets_what_was_read( self ) -> None:
        self.sync()
        youtube_accounts.disconnect( self.store , self.user.id )
        self.assertEqual( owned.subscriptions( self.store , self.user.id ) , {} )
        self.assertEqual( owned.playlists( self.store , self.user.id ) , [] )

    def test_the_catalog_is_copied_whole_into_a_backup( self ) -> None:
        self.sync()
        out = io.BytesIO()
        with tarfile.open( fileobj=out , mode="w" ) as archive:
            backup._add_storage( archive , self.store.storage_dir )
        out.seek( 0 )
        with tarfile.open( fileobj=out ) as archive:
            names = [ name for name in archive.getnames() if "library/" in name ]
            self.assertEqual( names , [ "storage/library/catalog.db" ] )
            copied = self.store.dir / "copied.db"
            copied.write_bytes( archive.extractfile( names[ 0 ] ).read() )
        connection = sqlite3.connect( copied )
        self.addCleanup( connection.close )
        self.assertEqual( connection.execute( "SELECT count(*) FROM videos" ).fetchone()[ 0 ] , 61 )


class AllowanceTest( RoutesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.person = quota.person_key( self.iid , self.user.id )

    def test_a_persons_limit_holds_and_no_limit_ends_at_googles( self ) -> None:
        quota.set_default( self.control , quota.MODE_FIXED , 100 )
        quota.charge( self.control , self.person , 100 )
        with self.assertRaises( quota.PersonLimitError ):
            quota.charge( self.control , self.person , 1 )
        quota.set_own( self.control , self.person , None )
        quota.charge( self.control , self.person , quota.DAILY_UNITS - 100 )
        with self.assertRaises( quota.GoogleLimitError ):
            quota.charge( self.control , self.person , 1 )

    def test_syncing_leaves_units_for_changes( self ) -> None:
        quota.charge( self.control , self.person , quota.BACKGROUND_UNITS , background=True )
        with self.assertRaises( quota.BackgroundLimitError ):
            quota.charge( self.control , self.person , 1 , background=True )
        quota.charge( self.control , self.person , quota.WRITE )

    def test_an_even_split_counts_everyone_connected( self ) -> None:
        quota.set_default( self.control , quota.MODE_SPLIT , 0 )
        quota.set_people( self.control , [ self.person , "other:1" ] )
        _ , found = self.call( "GET" , "/api/youtube/allowance" , cookie=self.user_cookie )
        self.assertEqual( found[ "limit" ] , quota.DAILY_UNITS // 2 )


class SharedSetupTest( RoutesTestCase ):
    """One Google client and one ledger for every instance, the owner's alone."""

    CLIENT = { "client_id": "1234567890-abc.apps.googleusercontent.com" , "client_secret": "a-pretend-secret" }

    def post( self , path: str , cookie: str , **body: Any ) -> tuple[ int , Any ]:
        return self.call( "POST" , path , cookie=cookie , body={ **body , "csrf_token": self.csrf( cookie ) } )

    def test_set_once_it_is_ready_in_every_instance( self ) -> None:
        _ , other , _ = self.second_instance()
        person = users.create_user( other , "Someone" , users.ROLE_USER )
        status , reply = self.post( "/api/owner/youtube/client" , self.control_cookie , **self.CLIENT )
        self.assertEqual( status , 200 , reply )
        for cookie in ( self.user_cookie , self.session( person.id , other ) ):
            self.assertTrue( self.call( "GET" , "/api/youtube" , cookie=cookie )[ 1 ][ "google_ready" ] )
            status , reply = self.post( "/api/youtube/connect" , cookie )
            self.assertEqual( status , 200 )
            self.assertIn( self.CLIENT[ "client_id" ] , reply[ "url" ] )
        shown = self.call( "GET" , "/api/owner/youtube" , cookie=self.control_cookie )[ 1 ]
        self.assertNotIn( self.CLIENT[ "client_secret" ] , json.dumps( shown ) )

    def test_instances_spend_from_one_ledger( self ) -> None:
        instance , other , _ = self.second_instance()
        youtube_accounts.set_client( self.control , **self.CLIENT )
        fake = FakeYouTube()
        for store , user_id in ( ( self.store , self.user.id ) , ( other , 2 ) ):
            client.remember_token( store.scope , user_id , "token" , 3600 )
            client.YouTube( self.control , store , user_id , send=fake.send ).call( "GET" , "subscriptions" , {} )
        day = quota.today( self.control )
        self.assertEqual( day.units , 2 )
        self.assertEqual( day.by_user , { f"{self.iid}:{self.user.id}": 1 , f"{instance.iid}:2": 1 } )
        self.assertEqual( quota.today( self.store ).units , 0 )

    def test_the_same_user_id_in_two_instances_is_two_people( self ) -> None:
        instance , other , _ = self.second_instance()
        person = users.create_user( other , "Same id" , users.ROLE_USER )
        youtube_accounts.connect( self.store , person.id , "UCa" , "A" , "" , "refresh" )
        youtube_accounts.connect( other , person.id , "UCb" , "B" , "" , "refresh" )
        path = f"/api/owner/youtube/allowances/{instance.iid}/{person.id}"
        self.assertEqual( self.post( path , self.control_cookie , mode="fixed" , units=500 )[ 0 ] , 200 )
        people = self.call( "GET" , "/api/owner/youtube" , cookie=self.control_cookie )[ 1 ][ "people" ]
        self.assertEqual( { row[ "iid" ]: row[ "limit" ] for row in people } , { self.iid: None , instance.iid: 500 } )
        self.assertEqual( self.post( f"/api/owner/youtube/allowances/{instance.iid}/999" , self.control_cookie , mode="default" )[ 0 ] , 404 )

    def test_no_one_inside_an_instance_reaches_it( self ) -> None:
        for cookie in ( self.owner_cookie , self.instance_admin_cookie , self.admin_cookie , self.user_cookie ):
            # Whichever guard answers first, it is a refusal and nothing is set.
            self.assertIn( self.call( "GET" , "/api/owner/youtube" , cookie=cookie )[ 0 ] , ( 403 , 404 ) )
            self.assertIn( self.post( "/api/owner/youtube/client" , cookie , **self.CLIENT )[ 0 ] , ( 403 , 404 ) )
            self.assertIn( self.post( "/api/owner/youtube/allowances/default" , cookie , mode="fixed" , units=1 )[ 0 ] , ( 403 , 404 ) )
        self.assertEqual( self.call( "GET" , "/api/owner/youtube" , key=self.admin_key )[ 0 ] , 404 )
        self.assertEqual( youtube_accounts.client_id( self.control ) , "" )
        self.assertEqual( quota.limits( self.control ).mode , quota.MODE_UNLIMITED )

    def test_the_job_counts_the_people_connected( self ) -> None:
        youtube_accounts.connect( self.store , self.user.id , "UCme" , "Me" , "" , "refresh" )
        with mock.patch.object( sync , "sync_instance" , return_value=( 0 , 0 , [] ) ):
            sync.job( self.manager , self.holder , mock.Mock() )()
        self.assertEqual( quota.people( self.control ) , 1 )


class SignInTest( RoutesTestCase ):
    def test_a_sign_in_finishes_once_and_only_for_who_started_it( self ) -> None:
        state = youtube_accounts.start_state( self.store , self.user.id , "verifier" )
        self.assertIsNone( youtube_accounts.take_state( self.store , self.admin.id , state ) )
        self.assertEqual( youtube_accounts.take_state( self.store , self.user.id , state ) , "verifier" )
        self.assertIsNone( youtube_accounts.take_state( self.store , self.user.id , state ) )

    def test_the_secrets_are_sealed( self ) -> None:
        youtube_accounts.set_client( self.control , "id.apps.googleusercontent.com" , "the-secret" )
        account = youtube_accounts.connect( self.store , self.user.id , "UCme" , "Me" , "" , "the-token" )
        self.assertNotIn( "the-token" , json.dumps( account.to_record() ) )
        self.assertEqual( youtube_accounts.refresh_token( self.store , account ) , "the-token" )
        self.assertEqual( youtube_accounts.get_client( self.control ).client_secret , "the-secret" )

    def test_the_pkce_challenge( self ) -> None:
        # RFC 7636, appendix B.
        self.assertEqual( oauth.challenge_of( "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk" ) , "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM" )


class ReadingTest( RoutesTestCase ):
    def test_lengths_and_searches( self ) -> None:
        self.assertEqual( [ seconds_of( text ) for text in ( "PT1H2M3S" , "P1DT1S" , "PT0S" , "junk" ) ] , [ 3723 , 86401 , 0 , None ] )
        self.assertEqual( match_query( 'cats OR "dogs' ) , '"cats" "OR" "dogs"*' )

    def test_a_feed_with_a_document_type_is_refused( self ) -> None:
        self.assertEqual( feeds.parse( b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><feed/>' ) , [] )

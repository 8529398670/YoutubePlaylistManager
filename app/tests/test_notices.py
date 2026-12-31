"""Notifications: when a playlist counts as started, stopped or finished, who
is told of it and with whose keys, and how it is sent. A small server here
stands in for Pushover and iPB."""
from __future__ import annotations

import json
import secrets
import threading
import unittest
from datetime import UTC , datetime , timedelta
from http.server import BaseHTTPRequestHandler , HTTPServer
from typing import Any
from unittest import mock
from urllib.parse import parse_qs

from app.core import encryption
from app.core.db import BUCKET_NOTICE_OUTBOX , BUCKET_NOTICES , BUCKET_PLAYING
from app.library import parts
from app.lists import sessions
from app.lists import store as lists
from app.models import api_keys , notices , users
from app.models.sealed import SEALED_FIELDS , rekey_record
from app.models.user_data import CopyOptions , IDMap
from app.tests.route_support import RoutesTestCase

NOW = datetime( 2026 , 12 , 30 , 20 , 0 , tzinfo=UTC )
USER , TOKEN = "user-key-12345" , "app-token-12345"


class Receiver:
    """Takes what is sent, and answers as told."""

    def __init__( self ) -> None:
        self.got: list[ dict[ str , str ] ] = []
        self.status , self.reply = 200 , "{}"
        outer = self

        class Handler( BaseHTTPRequestHandler ):
            def do_POST( self ) -> None:
                body = self.rfile.read( int( self.headers[ "Content-Length" ] ) ).decode()
                outer.got.append( { "path": self.path , **{ name: value[ 0 ] for name , value in parse_qs( body ).items() } } )
                self.send_response( outer.status )
                self.end_headers()
                self.wfile.write( outer.reply.encode() )

            def log_message( self , *_: Any ) -> None:
                pass

        self.server = HTTPServer( ( "127.0.0.1" , 0 ) , Handler )
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread( target=self.server.serve_forever , kwargs={ "poll_interval": 0.02 } , daemon=True ).start()

    def close( self ) -> None:
        self.server.shutdown()
        self.server.server_close()


class NoticesTestCase( RoutesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.uid = self.user.id
        self.key , _ = api_keys.issue_api_key( self.store , self.uid , "Player" , users.ROLE_USER , 3600 )
        with self.store.transaction() as tx:
            self.mix = lists.create_tx( tx , self.uid , "Sleep Mix" , lists.KIND_KEEP )
            self.other = lists.create_tx( tx , self.uid , "Morning" , lists.KIND_KEEP )

    def ask( self , path: str , body: dict[ str , Any ] | None = None , expect: int = 200 ) -> Any:
        status , reply = self.call( "POST" if body is not None else "GET" , path , key=self.key , body=body )
        self.assertEqual( status , expect , reply )
        return reply


class PlayingTest( NoticesTestCase ):
    """The times are minutes after NOW."""

    def setUp( self ) -> None:
        super().setUp()
        self.events: list[ tuple[ str , str ] ] = []
        self.last: sessions.Event | None = None

    def tell( self , _tx: Any , _user: int , event: sessions.Event ) -> None:
        self.events.append( ( event.kind , event.name ) )
        self.last = event

    def play( self , at: float , seconds: float , run: str = "run-1" , sent: float | None = None , **more: Any ) -> list[ tuple[ str , str ] ]:
        self.events = []
        report = sessions.Heard( more.pop( "playlist" , self.mix.id ) , run , seconds , NOW.timestamp() + at * 60 , more.pop( "title" , "A video" ) , "iPad" , **more )
        sessions.heard( self.store , self.uid , [ report ] , NOW + timedelta( minutes=at if sent is None else sent ) , self.tell )
        return self.events

    def look( self , at: float ) -> list[ tuple[ str , str ] ]:
        self.events = []
        sessions.look( self.store , NOW + timedelta( minutes=at ) , self.tell )
        return self.events

    def test_it_starts_after_ten_seconds_and_once( self ) -> None:
        self.assertEqual( self.play( 0 , 5 ) , [] )
        self.assertEqual( self.play( 0.1 , 11 ) , [ ( "started" , "Sleep Mix" ) ] )
        self.assertEqual( self.play( 1 , 60 ) , [] )
        self.assertEqual( self.play( 2 , 30 , run="run-2" ) , [] )

    def test_two_short_ones_count_together( self ) -> None:
        self.assertEqual( self.play( 0 , 6 ) , [] )
        self.assertEqual( self.play( 0.1 , 6 , run="run-2" ) , [ ( "started" , "Sleep Mix" ) ] )

    def test_a_pause_is_not_told_and_a_stop_is( self ) -> None:
        self.play( 0 , 600 )
        self.assertEqual( self.look( 9 ) , [] )
        # On again within the wait, on another device.
        self.assertEqual( self.play( 9.5 , 60 , run="run-2" , title="The last" ) , [] )
        self.assertEqual( self.look( 19 ) , [] )
        self.assertEqual( self.look( 20 ) , [ ( "stopped" , "Sleep Mix" ) ] )
        assert self.last is not None
        self.assertEqual( ( self.last.seconds , self.last.title ) , ( 660 , "The last" ) )
        self.assertEqual( self.look( 21 ) , [] )

    def test_the_wait_is_the_persons_own( self ) -> None:
        notices.set_choices( self.store , self.uid , None , None , None , 1 )
        self.play( 0 , 600 )
        self.assertEqual( self.look( 1 ) , [ ( "stopped" , "Sleep Mix" ) ] )

    def test_the_same_playing_goes_on_after_a_stop( self ) -> None:
        self.play( 0 , 600 )
        self.look( 11 )
        self.assertEqual( self.play( 30 , 605 ) , [] )
        self.assertEqual( self.play( 30.2 , 615 ) , [ ( "started" , "Sleep Mix" ) ] )
        assert self.last is not None
        self.assertEqual( self.last.seconds , 15 )

    def test_too_short_to_start_is_never_told( self ) -> None:
        self.play( 0 , 4 )
        self.assertEqual( self.look( 60 ) , [] )

    def test_the_end_is_told_at_once_and_what_comes_after_it_begins_nothing( self ) -> None:
        self.play( 0 , 600 )
        self.assertEqual( self.play( 1 , 660 , over=True ) , [ ( "finished" , "Sleep Mix" ) ] )
        # The one sent just before it arrives after it, or it is sent twice.
        self.assertEqual( self.play( 1 , 658 ) , [] )
        self.assertEqual( self.play( 1 , 660 , over=True ) , [] )
        self.assertEqual( self.look( 30 ) , [] )
        self.assertEqual( self.play( 40 , 20 , run="run-2" ) , [ ( "started" , "Sleep Mix" ) ] )

    def test_what_was_played_offline_begins_nothing( self ) -> None:
        self.assertEqual( self.play( 0 , 3000 , sent=300 ) , [] )
        self.assertEqual( self.play( 0 , 3000 , sent=300 , over=True ) , [] )
        # Playing on from there counts from there.
        self.assertEqual( self.play( 301 , 3005 ) , [] )
        self.assertEqual( self.play( 301.2 , 3012 ) , [ ( "started" , "Sleep Mix" ) ] )

    def test_playlists_are_told_apart( self ) -> None:
        self.play( 0 , 600 )
        self.assertEqual( self.play( 1 , 20 , run="run-2" , playlist=self.other.id ) , [ ( "started" , "Morning" ) ] )
        self.assertEqual( self.look( 10.5 ) , [ ( "stopped" , "Sleep Mix" ) ] )
        self.assertEqual( self.play( 1 , 20 , playlist="nobody's" ) , [] )

    def test_many_videos_are_added_up( self ) -> None:
        for n in range( 60 ):
            self.play( n * 2 , 100 , run=f"run-{n}" )
        self.look( 200 )
        assert self.last is not None
        self.assertEqual( self.last.kind , "started" )
        self.play( 201 , 100 , run="again" )
        for n in range( 60 ):
            self.play( 201 + n , 100 , run=f"more-{n}" )
        self.look( 271 )
        self.assertEqual( ( self.last.kind , self.last.seconds ) , ( "stopped" , 6100 ) )

    def test_what_each_wants( self ) -> None:
        notices.set_choices( self.store , self.uid , False , None , None , None )
        self.assertEqual( self.play( 0 , 60 ) , [] )
        self.ask( f"/api/lists/{self.mix.id}/edit" , { "player": { "notices": "off" } } )
        self.assertEqual( self.look( 11 ) , [] )
        # Off for all but one.
        notices.set_choices( self.store , self.uid , True , None , None , None )
        self.ask( "/api/player" , { "notices": "off" } )
        self.assertEqual( self.play( 20 , 60 , run="b" , playlist=self.other.id ) , [] )
        self.ask( f"/api/lists/{self.mix.id}/edit" , { "player": { "notices": "on" } } )
        self.assertEqual( self.play( 20 , 60 , run="c" ) , [ ( "started" , "Sleep Mix" ) ] )

    def test_long_after_it_is_no_news_and_then_forgotten( self ) -> None:
        self.play( 0 , 600 )
        self.assertEqual( self.look( 500 ) , [] )
        self.look( 5000 )
        self.assertEqual( list( self.store.all( BUCKET_PLAYING ) ) , [] )


class SendingTest( NoticesTestCase ):
    def setUp( self ) -> None:
        super().setUp()
        self.receiver = Receiver()
        self.addCleanup( self.receiver.close )
        self.sender = self.app.state.notices
        allowed = mock.patch.object( self.sender.settings.get().webhooks , "allow_private_targets" , True )
        try:
            allowed.start()
            self.addCleanup( allowed.stop )
        except AttributeError:
            # The settings are frozen.
            object.__setattr__( self.sender.settings.get().webhooks , "allow_private_targets" , True )
        pushover = mock.patch.object( notices , "PUSHOVER_URL" , self.receiver.url + "/pushover" )
        pushover.start()
        self.addCleanup( pushover.stop )

    def set_up( self ) -> None:
        self.ask( "/api/notices/keys/pushover" , { "user": USER , "token": TOKEN } )

    def report( self , seconds: float = 60 , **more: Any ) -> None:
        at = datetime.now( UTC ).timestamp()
        self.ask( "/api/places" , { "reports": [ {
            "video_id": "v1" , "run": "run-00001" , "duration": 1000 , "seconds": seconds , "device": "iPad" , "day": "2026-12-30" , "title": "A video" , "playlist": self.mix.id ,
            "stretches": [ { "n": 0 , "start": 0 , "end": seconds , "at": at - seconds , "until": at } ] , **more ,
        } ] } )

    def waiting( self ) -> list[ dict[ str , Any ] ]:
        return [ record for _ , record in self.store.all( BUCKET_NOTICE_OUTBOX ) ]

    def test_nothing_is_kept_or_sent_without_a_key( self ) -> None:
        self.report()
        self.assertEqual( ( self.waiting() , list( self.store.all( BUCKET_PLAYING ) ) ) , ( [] , [] ) )
        self.assertEqual( self.ask( "/api/notices/test" , {} )[ "sent" ] , [] )

    def test_from_the_player_to_the_phone( self ) -> None:
        self.set_up()
        self.report()
        self.assertEqual( self.sender.run() , ( "sent 1, failed 0" , "" ) )
        self.assertEqual( self.receiver.got , [ { "path": "/pushover" , "token": TOKEN , "user": USER , "title": "Sleep Mix started" , "message": "On iPad.\nNow: A video" } ] )
        self.report( 125 , over=True )
        self.sender.run()
        self.assertEqual( ( self.receiver.got[ 1 ][ "title" ] , self.receiver.got[ 1 ][ "message" ] ) , ( "Sleep Mix finished" , "Played for 2 min.\nLast video: A video" ) )
        self.assertEqual( self.waiting() , [] )

    def test_a_failure_is_tried_again_for_an_hour( self ) -> None:
        self.set_up()
        self.receiver.status = 500
        self.report()
        start = datetime.now( UTC )
        self.sender.run()
        self.assertEqual( self.waiting()[ 0 ][ "tries" ] , 1 )
        self.assertEqual( self.ask( "/api/notices" )[ "services" ][ 0 ][ "error" ] , "status 500" )
        for minutes in range( 1 , 70 ):
            with mock.patch( "app.core.notices.utc_now" , return_value=start + timedelta( minutes=minutes ) ) , mock.patch.object( sessions , "look" ):
                self.sender.run()
        self.assertEqual( self.waiting() , [] )
        self.assertEqual( len( self.receiver.got ) , 7 )

    def test_a_refusal_is_final_and_says_why( self ) -> None:
        self.set_up()
        self.receiver.status , self.receiver.reply = 400 , json.dumps( { "errors": [ "user identifier is invalid" ] } )
        self.report()
        self.sender.run()
        self.assertEqual( self.waiting() , [] )
        self.assertEqual( self.ask( "/api/notices/test" , {} )[ "sent" ] , [ { "service": "pushover" , "error": "user identifier is invalid" } ] )
        self.assertEqual( self.ask( "/api/notices" )[ "services" ][ 0 ][ "error" ] , "user identifier is invalid" )
        self.receiver.status = 200
        self.ask( "/api/notices/test" , {} )
        self.assertEqual( self.ask( "/api/notices" )[ "services" ][ 0 ][ "error" ] , "" )

    def test_long_texts_are_cut( self ) -> None:
        self.set_up()
        with self.store.transaction() as tx:
            notices.queue( tx , self.uid , [ "pushover" ] , "t" * 900 , "x" * 5000 )
        self.sender.run()
        self.assertEqual( ( len( self.receiver.got[ 0 ][ "title" ] ) , len( self.receiver.got[ 0 ][ "message" ] ) ) , ( 250 , 1024 ) )

    def test_the_owners_token_goes_only_to_the_owners_address( self ) -> None:
        notices.set_owner( self.control , "ipb" , "owner-token-1" , self.receiver.url )
        self.ask( "/api/notices/keys/ipb" , { "user": USER } )
        self.ask( "/api/notices/test" , {} )
        self.assertEqual( ( self.receiver.got[ 0 ][ "path" ] , self.receiver.got[ 0 ][ "token" ] ) , ( "/api/v1/messages" , "owner-token-1" ) )
        self.ask( "/api/notices/keys/ipb" , { "url": self.receiver.url + "/mine" } , expect=400 )
        self.ask( "/api/notices/keys/ipb" , { "url": self.receiver.url + "/mine" , "token": TOKEN } )
        self.ask( "/api/notices/test" , {} )
        self.assertEqual( ( self.receiver.got[ 1 ][ "path" ] , self.receiver.got[ 1 ][ "token" ] ) , ( "/mine/api/v1/messages" , TOKEN ) )
        # Without the token of their own, nothing goes to their address.
        self.ask( "/api/notices/keys/ipb" , { "token": "" } )
        self.assertFalse( self.ask( "/api/notices" )[ "services" ][ 1 ][ "ready" ] )
        self.assertEqual( self.ask( "/api/notices/test" , {} )[ "sent" ] , [] )

    def test_a_private_address_is_refused( self ) -> None:
        object.__setattr__( self.sender.settings.get().webhooks , "allow_private_targets" , False )
        for url in ( "http://ipb.example.com" , "https://127.0.0.1" , "https://localhost" , "https://10.0.0.5" ):
            self.ask( "/api/notices/keys/ipb" , { "user": USER , "token": TOKEN , "url": url } , expect=400 )
        # One that got there earlier is not dialled either.
        notices.set_keys( self.store , self.uid , "ipb" , USER , TOKEN , self.receiver.url )
        self.assertNotEqual( self.ask( "/api/notices/test" , {} )[ "sent" ][ 0 ][ "error" ] , "" )
        self.assertEqual( self.receiver.got , [] )

    def test_keys_are_sealed_and_never_shown( self ) -> None:
        self.ask( "/api/notices/keys/ipb" , { "user": USER , "token": TOKEN , "url": self.receiver.url } )
        self.set_up()
        notices.set_owner( self.control , "pushover" , "owner-token-1" , None )
        record = self.store.get( BUCKET_NOTICES , self.uid )
        self.assertTrue( all( record[ name ] for name in SEALED_FIELDS[ BUCKET_NOTICES ] ) )
        for shown in ( json.dumps( record ) , json.dumps( self.control.get( BUCKET_NOTICES , notices.OWNER ) ) , json.dumps( self.ask( "/api/notices" ) ) ):
            for secret in ( USER , TOKEN , "owner-token-1" ):
                self.assertNotIn( secret , shown )
        # And they come along to a new secret key.
        new = secrets.token_hex( 32 )
        rekey_record( self.store.root , new )( BUCKET_NOTICES , record )
        self.assertEqual( encryption.xchacha_decrypt_string( encryption.subkey( new , encryption.PURPOSE_NOTICES ) , record[ "ipb_token" ] ) , TOKEN )

    def test_the_owners_screen( self ) -> None:
        self.assertEqual( self.call( "GET" , "/api/owner/notices" , cookie=self.user_cookie )[ 0 ] , 404 )
        status , reply = self.call( "POST" , "/api/owner/notices/pushover" , cookie=self.control_cookie , body={ "token": "owner-token-1" , "csrf_token": self.csrf( self.control_cookie ) } )
        self.assertEqual( ( status , reply[ "pushover_set" ] , reply[ "ipb_set" ] ) , ( 200 , True , False ) )
        self.assertTrue( self.ask( "/api/notices" )[ "services" ][ 0 ][ "shared" ] )
        self.ask( "/api/notices/keys/pushover" , { "user": USER } )
        self.assertTrue( self.ask( "/api/notices" )[ "services" ][ 0 ][ "ready" ] )

    def test_a_copy_has_the_choices_and_not_the_keys( self ) -> None:
        self.set_up()
        self.ask( "/api/notices" , { "started": False , "wait": 25 } )
        self.ask( "/api/notices" , { "wait": 500 } , expect=400 )
        with self.store.transaction() as tx:
            parts._copy_by_export( parts.export_notices , parts.import_notices )( tx , self.user , self.admin , IDMap() , CopyOptions() )
        copied = notices.of_person( self.store , self.admin.id )
        self.assertEqual( ( copied[ "started" ] , copied[ "stopped" ] , copied[ "wait" ] , copied[ "pushover_user" ] ) , ( False , True , 25 , "" ) )


if __name__ == "__main__":
    unittest.main()

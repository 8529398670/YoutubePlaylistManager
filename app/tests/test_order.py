"""Finding the order a playlist is in, and putting a video where it belongs,
on YouTube and in the app's own playlists."""
from __future__ import annotations

import unittest
from unittest import mock

from app.library import owned , sync
from app.library.catalog import Catalog
from app.playlists import order , rules
from app.tests.test_edits import EditsCase


def entries( **values: list[ object ] ) -> list[ order.Entry ]:
    count = len( next( iter( values.values() ) ) )
    return [ ( { "added": values[ "added" ][ n ] } if "added" in values else {} , { name: each[ n ] for name , each in values.items() if name != "added" } ) for n in range( count ) ]


class OrderTest( unittest.TestCase ):
    def test_finds_the_order( self ) -> None:
        self.assertEqual( order.find( entries( duration=[ 1 , 2 , 3 , 4 , 5 ] ) ) , order.Order( "duration" ) )
        self.assertEqual( order.find( entries( title=[ "e" , "D" , "c" , "B" , "a" ] ) ) , order.Order( "title" , True ) )
        self.assertIsNone( order.find( entries( duration=[ 1 , 2 , 3 , 4 ] ) ) )
        self.assertIsNone( order.find( entries( duration=[ 3 , 1 , 5 , 2 , 4 ] ) ) )
        self.assertIsNone( order.find( entries( channel_title=[ "x" ] * 6 ) ) )
        # When they were added is always in order, so it counts last.
        self.assertEqual( order.find( entries( added=[ "1" , "2" , "3" , "4" , "5" ] , duration=[ 5 , 4 , 3 , 2 , 1 ] ) ) , order.Order( "duration" , True ) )
        # One in ten may be out of place.
        self.assertEqual( order.find( entries( duration=[ 1 , 2 , 3 , 99 , 4 , 5 , 6 , 7 , 8 , 9 ] ) ) , order.Order( "duration" ) )

    def test_finds_the_place( self ) -> None:
        up , down = order.Order( "duration" ) , order.Order( "duration" , True )
        for numbers , by , new , wanted in (
            ( [ 1 , 3 , 5 ] , up , 4 , 2 ) , ( [ 1 , 3 , 5 ] , up , 0 , 0 ) , ( [ 1 , 3 , 5 ] , up , 9 , 3 ) , ( [ 5 , 3 , 1 ] , down , 4 , 1 ) ,
            ( [ 1 , 3 , 3 , 5 ] , up , 3 , 3 ) , ( [ 1 , 99 , 3 , 4 , 6 ] , up , 5 , 4 ) , ( [ 1 , 3 , None ] , up , 9 , 2 ) , ( [ 1 , 3 ] , up , None , None ) ,
        ):
            self.assertEqual( order.place( entries( duration=numbers ) , by , ( {} , { "duration": new } ) ) , wanted , ( numbers , new ) )


class SortedAddTest( EditsCase ):
    def setUp( self ) -> None:
        super().setUp()
        mock.patch( "app.routes.editing.of_person" , lambda control: self.api ).start()
        names = [ "q1" , "q3" , "q5" , "q7" , "q9" ]
        self.fake.add_playlist( "PL3" , "Three" , *names )
        sync.sync_person( self.store , Catalog( self.store ) , self.api( self.store , self.uid ) , self.uid )
        # T q1 to T q9: by title.
        self.set_titles( names )

    def set_titles( self , names: list[ str ] ) -> None:
        Catalog( self.store ).save_videos( names , list( self.api( self.store , self.uid ).by_id( "videos" , "snippet,contentDetails" , names ) ) )

    def places( self , video: str ) -> dict[ str , dict[ str , object ] ]:
        status , answer = self.call( "GET" , f"/api/videos/{video}/playlists" , cookie=self.user_cookie )
        self.assertEqual( status , 200 , answer )
        return { each[ "title" ]: each for each in answer[ "playlists" ] }

    def test_on_youtube( self ) -> None:
        self.assertEqual( self.places( "q3" )[ "Three" ][ "sorted_by" ] , { "by": "title" , "dir": "asc" } )
        self.assertEqual( len( self.places( "q3" )[ "Three" ][ "entries" ] ) , 1 )
        self.assertEqual( self.places( "q4" )[ "Three" ][ "entries" ] , [] )
        # None of these is in the library yet; two go to the same spot.
        self.edit( "/api/playlists/PL3/videos/add" , videos=[ "q6a" , "q0" , "q6" , "q99" , "q3" ] , where="sorted" )
        self.assertEqual( self.fake.videos( "PL3" ) , [ "q0" , "q1" , "q3" , "q5" , "q6" , "q6a" , "q7" , "q9" , "q99" ] )
        self.in_step()

    def test_below_the_pinned_and_without_an_order( self ) -> None:
        rules.switch( self.store , self.uid , "PL3" , True , pinned=[ "q1" ] )
        self.fake.playlists[ "PL3" ][ "items" ].extend( { "item": "x" + name , "video": name } for name in ( "r1" , "r2" ) )
        owned._touched.clear()
        sync.sync_person( self.store , Catalog( self.store ) , self.api( self.store , self.uid ) , self.uid )
        self.set_titles( [ "r1" , "r2" ] )
        self.edit( "/api/playlists/PL3/videos/add" , videos=[ "q0" ] , where="sorted" )
        self.assertEqual( self.fake.videos( "PL3" )[ :3 ] , [ "q1" , "q0" , "q3" ] )
        self.edit( "/api/playlists/PL2/videos/add" , videos=[ "a" ] , where="sorted" )
        self.assertEqual( self.fake.videos( "PL2" ) , [ "c" , "x" , "a" ] )

    def test_in_the_app( self ) -> None:
        made = self.post( "/api/lists" , name="Mine" )[ 1 ][ "playlist" ][ "id" ]
        ids = [ letter * 11 for letter in "aceg" ] + [ "i" * 11 ]
        add = f"/api/lists/{made}/items/add"
        self.assertEqual( self.post( add , videos=[ { "link": each , "title": "T " + each } for each in ids ] )[ 0 ] , 200 )
        self.assertEqual( self.places( ids[ 0 ] )[ "Mine" ][ "sorted_by" ] , { "by": "title" , "dir": "asc" } )
        status , answer = self.post( add , videos=[ { "link": letter * 11 , "title": "T " + letter * 11 } for letter in "dfz" ] , where="sorted" )
        self.assertEqual( status , 200 , answer )
        found = self.call( "GET" , f"/api/lists/{made}" , cookie=self.user_cookie )[ 1 ]
        self.assertEqual( "".join( each[ "video" ][ "id" ][ 0 ] for each in found[ "items" ] ) , "acdefgiz" )


if __name__ == "__main__":
    unittest.main()

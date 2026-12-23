"""Leanings learned from what a person adds and leaves out: what counts, how
much, and that they only ever move a video a little."""
from __future__ import annotations

import unittest
from datetime import UTC , datetime , timedelta
from unittest import mock

from app.library import suggestions
from app.playlists import apply , rules , runs , scoring , trends
from app.playlists.trends import CHANNEL , LENGTH , NUDGE , WORD , Seen
from app.tests import test_playlists

NOW = datetime( 2026 , 12 , 23 , 12 , tzinfo=UTC )


def seen( n: int , took: bool , title: str = "" , channel: str = "" , ago: float = 1 , duration: int = 600 , strength: float = 1.0 , said: bool = False ) -> Seen:
    return Seen( f"v{n}" , title , channel or f"UC{n}" , channel or f"Name{n}" , duration , took , NOW - timedelta( days=ago ) , strength , said )


class LearnTest( unittest.TestCase ):
    def test_words_shared_by_added_videos_lean_up_and_by_the_others_down( self ) -> None:
        made = trends.learn( [ seen( n , n < 6 , "Sourdough bread" if n < 6 else "Football highlights" ) for n in range( 12 ) ] , NOW )
        self.assertEqual( ( made.added , made.not_added ) , ( 6 , 6 ) )
        self.assertGreater( made.lean( WORD , "sourdough" ) , 0.2 )
        self.assertLess( made.lean( WORD , "football" ) , -0.2 )
        self.assertGreater( made.nudge( "UCx" , 0 , "My sourdough" ) , 0 )
        self.assertLess( made.nudge( "UCx" , 0 , "Football tonight" ) , 0 )
        self.assertEqual( made.nudge( "UCx" , 0 , "Chess openings" ) , 0 )
        # As many of this length were added as not.
        self.assertAlmostEqual( made.lean( LENGTH , "5_to_20" ) , 0 )

    def test_a_couple_of_videos_or_one_channels_words_are_no_trend( self ) -> None:
        few = trends.learn( [ seen( 1 , True , "Sourdough" ) , seen( 2 , True , "Sourdough" ) , seen( 3 , False , "Football" ) ] , NOW )
        self.assertEqual( few.lean( WORD , "sourdough" ) , 0 )
        single = trends.learn( [ seen( n , n < 5 , "Sourdough" if n < 5 else "Football" , "UCa" if n < 5 else "UCb" ) for n in range( 10 ) ] , NOW )
        self.assertEqual( single.lean( WORD , "sourdough" ) , 0 )
        self.assertGreater( single.lean( CHANNEL , "UCa" ) , 0 )
        self.assertEqual( trends.Trends().nudge( "UCa" , 600 , "Anything" ) , 0 )

    def test_only_added_videos_say_nothing_much( self ) -> None:
        made = trends.learn( [ seen( n , True , "Sourdough" ) for n in range( 100 ) ] , NOW )
        self.assertLess( abs( made.nudge( "UCx" , 600 , "Sourdough" ) ) , 0.01 )

    def test_it_never_moves_a_video_far( self ) -> None:
        made = trends.learn( [ seen( n , n < 500 , "Sourdough bread" if n < 500 else "Football" , "UCa" if n % 2 else "UCb" ) for n in range( 1000 ) ] , NOW )
        for title in ( "Sourdough bread" , "Football" ):
            self.assertLessEqual( abs( made.nudge( "UCa" , 600 , title ) ) , NUDGE )

    def test_old_and_passed_over_ones_count_for_less( self ) -> None:
        def lean( ago: float , strength: float ) -> float:
            return trends.learn( [ seen( n , n < 5 , "Sourdough" if n < 5 else "Football" , ago=1 if n < 5 else ago , strength=1 if n < 5 else strength ) for n in range( 10 ) ] , NOW ).lean( WORD , "football" )

        self.assertLess( lean( 1 , 1 ) , lean( 200 , 1 ) )
        self.assertLess( lean( 1 , 1 ) , lean( 1 , trends.PASSED ) )

    def test_a_yes_or_no_is_not_counted_twice_for_its_channel( self ) -> None:
        made = trends.learn( [ seen( n , n < 5 , "" , "UCa" if n < 5 else "UCb" , duration=0 , said=True ) for n in range( 10 ) ] , NOW )
        self.assertGreater( made.lean( CHANNEL , "UCa" ) , 0 )
        self.assertEqual( made.nudge( "UCa" , 0 , "" ) , 0 )

    def test_words_leave_out_the_channels_name_and_common_ones( self ) -> None:
        self.assertEqual( trends.words_of( "The BEST Sourdough of 2026 | Bread Lab" , "Bread Lab" ) , { "best" , "sourdough" } )


class EvidenceTest( test_playlists.RefreshTest ):
    """On the same person and playlist as the refresh tests."""

    def found( self , later: float = 0 ) -> dict[ str , tuple[ bool , float ] ]:
        now = test_playlists.NOW + timedelta( days=later )
        watching = scoring.read( self.store , self.uid , [] , () , now )
        return { each.video: ( each.took , each.strength ) for each in trends.evidence( self.store , self.uid , rules.of_person( self.store , self.uid ) , suggestions.everything( self.store , self.uid ) , watching.played , now ) }

    def test_what_a_person_did_is_learned_and_what_a_refresh_did_is_not( self ) -> None:
        self.manage()
        by_hand = { "done" , "left" , "keep" , "again" , "e1" , "e2" }
        # The pinned cover is nothing to learn from.
        self.assertEqual( self.found() , { video: ( True , 1.0 ) for video in by_hand } )
        self.approve()
        self.run_job()
        self.assertIn( "a0" , self.fake.videos )
        # Its own picks are not evidence, and what it removed was still added by hand.
        self.assertEqual( set( self.found() ) , by_hand )
        # One of its picks taken out unwatched is; taken out after watching is not.
        self.fake.items = [ each for each in self.fake.items if each[ "video" ] not in ( "a0" , "b0" ) ]
        self.watch( "b0" , 0 , 100 )
        self.again()
        self.run_job()
        self.assertEqual( { video: how for video , how in self.found().items() if video not in by_hand } , { "a0": ( False , 1.0 ) } )

    def test_undoing_a_refresh_is_not_a_no_to_each_video( self ) -> None:
        self.manage()
        self.approve()
        self.run_job()
        runs.update( self.store , runs.of_person( self.store , self.uid )[ 0 ].id , lambda run: setattr( run , "undo_wanted" , True ) )
        self.run_job()
        self.assertNotIn( "a0" , self.fake.videos )
        self.assertFalse( any( not took for took , _ in self.found().values() ) )

    def test_answers_and_ones_passed_over( self ) -> None:
        self.manage()
        videos = [ { "video_id": name , "title": name , "channel_id": "UCz" , "duration": 600 } for name in ( "h1" , "h2" , "h3" , "h4" ) ]
        self.post( "/api/suggestions/homepage" , videos=videos )
        # Someone else's video among them is ignored.
        self.assertEqual( self.post( "/api/suggestions/answer" , video_id="h3" , yes=False , passed=[ "h1" , "h2" , "a0" , "stranger" ] )[ 0 ] , 200 )
        self.assertIsNone( suggestions.get( self.store , self.uid , "stranger" ) )
        self.assertEqual( self.found()[ "h3" ] , ( False , 1.0 ) )
        # Still being decided on today, and still offered.
        self.assertNotIn( "h1" , self.found() )
        _ , today = self.call( "GET" , "/api/suggestions" , cookie=self.user_cookie )
        self.assertLessEqual( { "h1" , "h2" , "h4" } , { each[ "id" ] for each in today[ "homepage" ] } )
        self.assertIn( "a0" , { each[ "id" ] for each in today[ "uploads" ] } )
        later = self.found( 2 )
        self.assertEqual( ( later[ "h1" ] , later[ "a0" ] ) , ( ( False , trends.PASSED ) , ( False , trends.PASSED ) ) )
        self.assertNotIn( "h4" , later )
        # A yes after all is what counts.
        self.post( "/api/suggestions/answer" , video_id="h1" , yes=True )
        self.assertEqual( self.found( 2 )[ "h1" ] , ( True , 1.0 ) )
        # Kept to learn from after it is no longer offered, then forgotten.
        with mock.patch.object( suggestions , "utc_now" , return_value=test_playlists.NOW + timedelta( days=10 ) ):
            suggestions.sweep( self.store )
            self.assertFalse( suggestions.is_offered( suggestions.get( self.store , self.uid , "h2" ) ) )
        self.assertIsNone( suggestions.get( self.store , self.uid , "h4" ) )
        with mock.patch.object( suggestions , "utc_now" , return_value=test_playlists.NOW + timedelta( days=92 ) ):
            suggestions.sweep( self.store )
        self.assertIsNone( suggestions.get( self.store , self.uid , "h2" ) )

    def test_a_leaning_reorders_but_never_adds_or_removes( self ) -> None:
        self.manage()
        now = test_playlists.NOW
        plain = apply.watching_of( self.store , self.uid , now )
        plain.taste.trends = trends.Trends()
        before = apply.candidates( self.store , self.uid , plain , now )
        first , last = before[ 0 ] , before[ -1 ]
        leaning = apply.watching_of( self.store , self.uid , now )
        leaning.taste.trends = trends.learn( [ seen( n , n < 50 , "" , last.channel if n < 50 else first.channel , duration=0 ) for n in range( 100 ) ] , NOW )
        after = apply.candidates( self.store , self.uid , leaning , now )
        self.assertEqual( { ( each.video , each.likely ) for each in before } , { ( each.video , each.likely ) for each in after } )
        reasons = { each.video: each.reason.get( "trend" ) for each in after }
        self.assertEqual( ( reasons[ first.video ] , reasons[ last.video ] ) , ( "less" , "more" ) )
        for old , new in zip( sorted( before , key=lambda each: each.video ) , sorted( after , key=lambda each: each.video ) ):
            self.assertLessEqual( abs( old.score - new.score ) , NUDGE + 1e-9 )

    def test_the_trends_can_be_read_by_their_owner_only( self ) -> None:
        self.manage()
        for n in range( 8 ):
            self.video( f"n{n}" , f"UC{n}" , 9 )
        with mock.patch.object( trends , "evidence" , return_value=[ seen( n , n < 4 , "Sourdough" if n < 4 else "Football" ) for n in range( 8 ) ] ):
            status , reply = self.call( "GET" , "/api/suggestions/trends" , cookie=self.user_cookie )
        self.assertEqual( ( status , reply[ "added" ] , reply[ "not_added" ] ) , ( 200 , 4 , 4 ) )
        self.assertEqual( { ( each[ "value" ] , each[ "lean" ] > 0 , each[ "added" ] , each[ "not_added" ] ) for each in reply[ "trends" ] } , { ( "sourdough" , True , 4 , 0 ) , ( "football" , False , 0 , 4 ) } )
        self.assertEqual( self.call( "GET" , "/api/suggestions/trends" , cookie=self.admin_cookie )[ 1 ] , { "added": 0 , "not_added": 0 , "trends": [] } )


# Inherited to reuse the set-up; its own tests run in test_playlists.
for _name in [ each for each in dir( test_playlists.RefreshTest ) if each.startswith( "test_" ) ]:
    setattr( EvidenceTest , _name , None )
del _name


if __name__ == "__main__":
    unittest.main()

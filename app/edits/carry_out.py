"""Making the changes in the queue on YouTube, one step at a time, and working
out the steps that undo them.

Every step is saved as sent before the call and as made after it. One that got
no clear answer is looked up, or safely made again, before anything else is.

    create       title , description , privacy         -> playlist's new id
    update       playlist , changes                    -> before
    delete       playlist                              -> was
    add          playlist , video , after or position , twice -> item
    remove       playlist , item , video               -> position , before_it
    move         playlist , item , video , after       -> position , before_it
    subscribe    channel , title , thumbnail           -> id
    unsubscribe  channel , title , thumbnail
    rate         video , rating                        -> before

playlist is an id, or the number of the step that creates it. after is the
entry a video goes below, "" for the top, None for the end.
"""
from __future__ import annotations

from datetime import datetime , timedelta
from typing import Any

from app.core.db import Store
from app.edits import queue
from app.edits.queue import Edit , Step
from app.library import owned
from app.library.catalog import Catalog
from app.models import utc_now
from app.playlists import apply , rules
from app.youtube import oauth , quota , web
from app.youtube.client import ApiError , NotConnectedError , YouTube

# One turn, so everyone with changes waiting gets one.
BATCH = 20
# A longer request leaves this many of the day's units for the hourly sync, the
# daily refreshes and small changes.
LONG = 20
RESERVE = 1_500
SOON = timedelta( minutes=5 )
LATER = timedelta( hours=1 )
MAX_TRIES = 10
# YouTube refusing this many in a row is not about the videos.
MAX_REFUSED = 5
# Reasons that are the same for every other step.
HOPELESS = frozenset( { "manualSortRequired" , "playlistOperationUnsupported" } )

RESERVE_WORDS = "most of today's YouTube units are used; the rest is made after midnight Pacific time"


class Refusal( Exception ):
    """This one step cannot be made. The message is YouTube's reason, or ours."""


def playlist_id( edit: Edit , step: Step ) -> str:
    wanted = step[ "playlist" ]
    return edit.steps[ wanted ][ "id" ] if isinstance( wanted , int ) else wanted


def _held( store: Store , edit: Edit , step: Step ) -> owned.Playlist:
    found = owned.playlist( store , edit.user_id , playlist_id( edit , step ) )
    if found is None:
        raise Refusal( "playlistNotFound" )
    return found


def _index( playlist: owned.Playlist , item: str ) -> int | None:
    return next( ( n for n , each in enumerate( playlist.items ) if each[ "item" ] == item ) , None )


def _place( playlist: owned.Playlist , step: Step ) -> int | None:
    """Where after says, in the list as it is now. An entry that has left
    since falls back on the position noted with it."""
    after = step.get( "after" )
    if after == "":
        return 0
    at = _index( playlist , after ) if after else None
    if at is not None:
        return at + 1
    return min( step[ "position" ] , len( playlist.items ) ) if step.get( "position" ) is not None else None


def _saved( store: Store , playlist: owned.Playlist ) -> None:
    owned.save_playlist( store , playlist )
    owned.touch( store , playlist.user_id , playlist.id )


class Maker:
    def __init__( self , store: Store , api: YouTube , edit: Edit ) -> None:
        self.store , self.api , self.edit = store , api , edit
        self.read: set[ str ] = set()

    def fresh( self , step: Step ) -> None:
        """Read a playlist once before its videos are changed: it may have
        been changed on YouTube since the last sync."""
        if step[ "do" ] not in ( "add" , "remove" , "move" , "delete" ) or isinstance( step[ "playlist" ] , int ):
            return
        wanted = step[ "playlist" ]
        if wanted in self.read or owned.playlist( self.store , self.edit.user_id , wanted ) is None:
            return
        # A step nobody knows the fate of needs the list as it is now.
        if step[ "state" ] == queue.SENT or not owned.recently( self.store , self.edit.user_id , wanted ):
            apply.read_again( self.store , self.api , self.edit.user_id , wanted )
        self.read.add( wanted )

    def make( self , step: Step ) -> str:
        """The step's new state: made, or same when nothing had to change."""
        again = step[ "state" ] == queue.SENT
        return getattr( self , "_" + step[ "do" ] )( step , again )

    def sent( self , step: Step ) -> None:
        step[ "state" ] = queue.SENT
        queue.save( self.store , self.edit )

    # -- playlists ---------------------------------------------------------

    def _create( self , step: Step , again: bool ) -> str:
        if again:
            for row in self.api.items( "playlists" , { "part": "snippet,status" , "mine": "true" } ):
                if row[ "id" ] not in step[ "known" ] and row[ "snippet" ].get( "title" ) == step[ "title" ]:
                    return self._created( step , row )
        step[ "known" ] = [ each.id for each in owned.playlists( self.store , self.edit.user_id ) ]
        self.sent( step )
        return self._created( step , self.api.create_playlist( step[ "title" ] , step[ "description" ] , step[ "privacy" ] ) )

    def _created( self , step: Step , row: dict[ str , Any ] ) -> str:
        step[ "id" ] = row[ "id" ]
        step.pop( "known" , None )
        _saved( self.store , owned.Playlist( row[ "id" ] , self.edit.user_id , step[ "title" ] , step[ "description" ] , step[ "privacy" ] , synced_at=utc_now() ) )
        return queue.MADE

    def _update( self , step: Step , again: bool ) -> str:
        playlist = _held( self.store , self.edit , step )
        held = { "title": playlist.title , "description": playlist.description , "privacy": playlist.privacy }
        # Noted before it is sent, so a second try does not take its own
        # change for what was there before.
        step.setdefault( "before" , { name: held[ name ] for name in step[ "changes" ] } )
        self.sent( step )
        before = self.api.update_playlist( playlist.id , step[ "changes" ] )
        if not again:
            step[ "before" ] = before
        for name , value in step[ "changes" ].items():
            setattr( playlist , name , value )
        _saved( self.store , playlist )
        return queue.MADE

    def _delete( self , step: Step , again: bool ) -> str:
        playlist = _held( self.store , self.edit , step )
        step[ "was" ] = { "title": playlist.title , "description": playlist.description , "privacy": playlist.privacy , "videos": [ each[ "video" ] for each in playlist.items ] }
        self.sent( step )
        try:
            self.api.delete_playlist( playlist.id )
        except ApiError as error:
            if error.status != 404:
                raise
        managed = rules.get( self.store , self.edit.user_id , playlist.id )
        if managed is not None and managed.on:
            rules.switch( self.store , self.edit.user_id , playlist.id , False )
        owned.drop_playlist( self.store , self.edit.user_id , playlist.id )
        owned.touch( self.store , self.edit.user_id , playlist.id )
        return queue.MADE

    # -- a playlist's videos -----------------------------------------------

    def _add( self , step: Step , again: bool ) -> str:
        playlist = _held( self.store , self.edit , step )
        there = [ each[ "item" ] for each in playlist.items if each[ "video" ] == step[ "video" ] ]
        if again:
            new = [ item for item in there if item not in step[ "had" ] ]
            if new:
                step[ "item" ] = new[ 0 ]
                step.pop( "had" , None )
                return queue.MADE
        if there and not step.get( "twice" ):
            return queue.SAME
        step[ "had" ] = there
        self.sent( step )
        place = _place( playlist , step )
        item , placed = apply.insert( self.api , playlist.id , step[ "video" ] , place )
        at = ( item.get( "snippet" ) or {} ).get( "position" , place if place is not None else len( playlist.items ) )
        playlist.items.insert( at , apply.entry( item , step[ "video" ] ) )
        step[ "item" ] = item[ "id" ]
        step.pop( "had" , None )
        # Its playlist's page lists only what the catalog has.
        snippet = item.get( "snippet" ) or {}
        Catalog( self.store ).note_videos( [ ( step[ "video" ] , snippet.get( "videoOwnerChannelId" , "" ) , snippet.get( "title" , "" ) , "" ) ] )
        _saved( self.store , playlist )
        return queue.MADE

    def _note_place( self , step: Step , playlist: owned.Playlist , at: int ) -> None:
        step.setdefault( "position" , at )
        step.setdefault( "before_it" , playlist.items[ at - 1 ][ "item" ] if at else "" )

    def _remove( self , step: Step , again: bool ) -> str:
        playlist = _held( self.store , self.edit , step )
        at = _index( playlist , step[ "item" ] )
        if at is None:
            return queue.MADE if again else queue.SAME
        self._note_place( step , playlist , at )
        self.sent( step )
        found = queue.MADE
        try:
            self.api.remove_from_playlist( step[ "item" ] )
        except ApiError as error:
            if error.status != 404:
                raise
            # Taken out on YouTube a moment ago, unless the last try did it.
            found = queue.MADE if again else queue.SAME
        del playlist.items[ at ]
        _saved( self.store , playlist )
        return found

    def _move( self , step: Step , again: bool ) -> str:
        playlist = _held( self.store , self.edit , step )
        at = _index( playlist , step[ "item" ] )
        if at is None:
            raise Refusal( "playlistItemNotFound" )
        # A second try finds it where the first may have put it.
        self._note_place( step , playlist , at )
        if step[ "after" ] and step.get( "to" ) is None and _index( playlist , step[ "after" ] ) is None:
            raise Refusal( "playlistItemNotFound" )
        moved = playlist.items.pop( at )
        place = _place( playlist , { "after": step[ "after" ] , "position": step.get( "to" ) } )
        place = len( playlist.items ) if place is None else place
        if place == at and not again:
            return queue.SAME
        self.sent( step )
        self.api.move_in_playlist( playlist.id , step[ "item" ] , step[ "video" ] , place )
        playlist.items.insert( place , moved )
        _saved( self.store , playlist )
        return queue.MADE

    # -- channels and ratings ----------------------------------------------

    def _subscribe( self , step: Step , again: bool ) -> str:
        subscribed = owned.subscriptions( self.store , self.edit.user_id )
        if step[ "channel" ] in subscribed:
            return queue.SAME
        self.sent( step )
        try:
            row = self.api.subscribe( step[ "channel" ] )
        except ApiError as error:
            if error.reason != "subscriptionDuplicate":
                raise
            found = self.api.call( "GET" , "subscriptions" , { "part": "snippet" , "mine": "true" , "forChannelId": step[ "channel" ] } ).get( "items" , [] )
            if not found:
                raise
            row = found[ 0 ]
        step[ "id" ] = row[ "id" ]
        Catalog( self.store ).note_channels( [ ( step[ "channel" ] , step[ "title" ] , step[ "thumbnail" ] ) ] )
        subscribed[ step[ "channel" ] ] = { "id": row[ "id" ] , "since": ( row.get( "snippet" ) or {} ).get( "publishedAt" , "" ) }
        self._keep_subscriptions( subscribed )
        return queue.MADE

    def _unsubscribe( self , step: Step , again: bool ) -> str:
        subscribed = owned.subscriptions( self.store , self.edit.user_id )
        held = subscribed.get( step[ "channel" ] )
        if held is None:
            return queue.MADE if again else queue.SAME
        self.sent( step )
        try:
            self.api.unsubscribe( held[ "id" ] )
        except ApiError as error:
            if error.status != 404:
                raise
        del subscribed[ step[ "channel" ] ]
        self._keep_subscriptions( subscribed )
        return queue.MADE

    def _keep_subscriptions( self , channels: dict[ str , dict[ str , Any ] ] ) -> None:
        owned.set_subscriptions( self.store , self.edit.user_id , channels )
        owned.touch( self.store , self.edit.user_id , owned.SUBSCRIPTIONS )

    def _rate( self , step: Step , again: bool ) -> str:
        if "before" not in step:
            step[ "before" ] = self.api.ratings( [ step[ "video" ] ] ).get( step[ "video" ] , "none" )
            if step[ "before" ] == step[ "rating" ]:
                return queue.SAME
        self.sent( step )
        self.api.rate( step[ "video" ] , step[ "rating" ] )
        return queue.MADE


def _ready( edit: Edit , number: int ) -> bool:
    needs = edit.steps[ number ].get( "needs" )
    if needs is None:
        return True
    wanted = edit.steps[ :number ] if needs == "all" else [ edit.steps[ needs ] ]
    return all( step[ "state" ] in queue.GOOD for step in wanted )


def carry_out( store: Store , api: YouTube , edit: Edit , now: datetime | None = None ) -> int:
    """Up to BATCH steps, and how many were made. The edit is left waiting,
    with when to go on, or finished."""
    now = now or utc_now()
    maker = Maker( store , api , edit )
    made = tried = refused = 0
    long = len( edit.steps ) > LONG
    edit.error , edit.retry_at = "" , None

    def pause( problem: str , after: timedelta ) -> int:
        edit.error = problem
        edit.retry_at = min( now + after , quota.resets_at( now ) )
        queue.save( store , edit )
        return made

    for number , step in enumerate( edit.steps ):
        if step[ "state" ] not in queue.OPEN:
            continue
        if not queue.save( store , edit ):
            return made
        # One already sent is settled first, so the log says what happened.
        if edit.stop_wanted and step[ "state" ] != queue.SENT:
            break
        if tried >= BATCH:
            return made
        if not _ready( edit , number ):
            step[ "state" ] , step[ "error" ] = queue.SKIPPED , "needsEarlier"
            continue
        if long and quota.today( api.control ).left() < RESERVE:
            return pause( RESERVE_WORDS , LATER )
        tried += 1
        before = step[ "state" ]
        try:
            with owned.changing( store , edit.user_id ):
                maker.fresh( step )
                step[ "state" ] = maker.make( step )
            step[ "error" ] , edit.tries , refused = "" , 0 , 0
            made += step[ "state" ] == queue.MADE
        except ( quota.QuotaError , oauth.SignInError , NotConnectedError ) as error:
            # Raised before anything is sent, so this step was not made now.
            step[ "state" ] = before
            return pause( str( error ) , LATER )
        except ( web.WebError , ApiError , apply.ApplyError , Refusal ) as error:
            unclear = isinstance( error , web.WebError ) or ( isinstance( error , ApiError ) and error.status >= 500 )
            slow = isinstance( error , ApiError ) and ( error.reason in apply.SLOW_DOWN or error.status in ( 409 , 429 ) )
            if unclear or slow:
                step[ "state" ] = before if slow else step[ "state" ]
                edit.tries += 1
                if edit.tries < MAX_TRIES:
                    return pause( str( error ) , SOON )
                edit.tries = 0
            step[ "state" ] = queue.REFUSED
            step[ "error" ] = error.reason if isinstance( error , ApiError ) else str( error )
            refused += 1
            if step[ "error" ] in HOPELESS and edit.left():
                edit.error = step[ "error" ]
                break
            if refused >= MAX_REFUSED and edit.left():
                edit.error = f"YouTube refused {MAX_REFUSED} changes in a row, so the rest was not tried"
                break

    for step in edit.steps:
        if step[ "state" ] in queue.OPEN:
            step[ "state" ] , step[ "error" ] = queue.SKIPPED , "stopped"
            edit.state = queue.STOPPED
    if edit.state == queue.WAITING:
        edit.state = queue.DONE
    queue.save( store , edit )
    return made


def undoing( store: Store , edit: Edit ) -> list[ Step ]:
    """The steps that put back what an edit made, the last first."""
    made = [ step for step in edit.steps if step[ "state" ] == queue.MADE ]
    created = { step[ "id" ] for step in made if step[ "do" ] == "create" }
    steps: list[ Step ] = []
    for step in reversed( made ):
        do = step[ "do" ]
        where = playlist_id( edit , step ) if "playlist" in step else ""
        # A playlist it created goes whole, not video by video.
        if where in created:
            continue
        if do == "create":
            steps.append( { "do": "delete" , "playlist": step[ "id" ] } )
        elif do == "update":
            steps.append( { "do": "update" , "playlist": where , "changes": step[ "before" ] } )
        elif do == "delete":
            was = step[ "was" ]
            number = len( steps )
            steps.append( { "do": "create" , "title": was[ "title" ] , "description": was[ "description" ] , "privacy": was[ "privacy" ] } )
            known = Catalog( store ).videos( was[ "videos" ] )
            steps.extend( { "do": "add" , "playlist": number , "video": video , "twice": True , "needs": number } for video in was[ "videos" ] if not ( known.get( video ) or {} ).get( "gone_at" ) )
        elif do == "add":
            steps.append( { "do": "remove" , "playlist": where , "item": step[ "item" ] , "video": step[ "video" ] } )
        elif do == "remove":
            steps.append( { "do": "add" , "playlist": where , "video": step[ "video" ] , "after": step[ "before_it" ] , "position": step[ "position" ] , "twice": True } )
        elif do == "move":
            steps.append( { "do": "move" , "playlist": where , "item": step[ "item" ] , "video": step[ "video" ] , "after": step[ "before_it" ] , "to": step[ "position" ] } )
        elif do == "subscribe":
            steps.append( { "do": "unsubscribe" , **{ name: step[ name ] for name in ( "channel" , "title" , "thumbnail" ) } } )
        elif do == "unsubscribe":
            steps.append( { "do": "subscribe" , **{ name: step[ name ] for name in ( "channel" , "title" , "thumbnail" ) } } )
        elif do == "rate":
            steps.append( { "do": "rate" , "video": step[ "video" ] , "rating": step[ "before" ] } )
    return steps

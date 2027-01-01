"""Carrying out a refresh on YouTube, adding one video, and undoing either.

Every change is noted before it is sent and logged once YouTube has made it.
One that was cut short (no answer, a restart) is settled by the next reading of
the playlist, which every run starts with: nothing is added twice or lost.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime , timedelta
from typing import Any , Callable

from app.core.db import Store
from app.library import history , owned , suggestions
from app.library.catalog import DETAIL_PARTS , Catalog , Filter
from app.library.sync import read_items
from app.models import utc_now
from app.playlists import planner , rules , runs , scoring , trends
from app.playlists.planner import Pick , Plan
from app.playlists.rules import Managed
from app.youtube import oauth , quota , web
from app.youtube.client import ApiError , NotConnectedError , YouTube

# New uploads are offered for this long after they come out.
NEW_FOR = timedelta( days=3 )
# The history is out of date once the extension has said nothing for this long.
SILENT_AFTER = timedelta( days=2 )
# Changes to one playlist in a day, so a mistake in its rules stays small and
# leaves units for everything else.
MAX_CHANGES = 100
RETRY_AFTER = timedelta( hours=1 )
MAX_CANDIDATES = 1000
# YouTube refusing this many in a row is not about the videos.
MAX_REFUSED = 3
# YouTube's reasons when it is the video that is gone, not the playlist.
GONE = frozenset( { "videoNotFound" } )
SLOW_DOWN = frozenset( { "rateLimitExceeded" , "userRateLimitExceeded" } )

STOPS = ( quota.QuotaError , oauth.SignInError , NotConnectedError , web.WebError )


class ApplyError( Exception ):
    """The message is safe to show."""


@dataclass
class Looked:
    managed: Managed
    playlist: owned.Playlist
    plan: Plan
    fresh: bool


def candidates( store: Store , user_id: int , watching: scoring.Watching , now: datetime , want: rules.Rules | None = None , dropped: set[ str ] | None = None , place: str = "" ) -> list[ Pick ]:
    """New uploads nobody has watched, answered or taken out, best first."""
    want = want or rules.Rules()
    subscribed = owned.subscriptions( store , user_id )
    channels = [ channel for channel in subscribed if not want.channels or channel in want.channels ]
    rows , _ = Catalog( store ).search( Filter(
        channels=channels , kinds=( "video" , ) , shortest=want.shortest or None , longest=want.longest or None , since=( now - NEW_FOR ).strftime( "%Y-%m-%dT%H:%M:%SZ" ) , limit=MAX_CANDIDATES ,
    ) )
    out = set( watching.played ) | ( dropped or set() )
    out |= { record[ "video" ] for record in suggestions.everything( store , user_id ) if record[ "answer" ] }
    for each in rules.of_person( store , user_id ):
        found = owned.playlist( store , user_id , each.playlist_id )
        out |= { item[ "video" ] for item in found.items } if found else set()
    words = [ word.lower() for word in want.words ]
    picks = []
    for row in rows:
        # Without its details, or its Shorts check, it is not known what it is.
        if row[ "id" ] in out or not row[ "duration" ] or ( row[ "duration" ] <= 180 and not row[ "kind_checked" ] ):
            continue
        if words and not any( word in row[ "title" ].lower() for word in words ):
            continue
        channel = row[ "channel_id" ]
        traits = ( channel , row[ "duration" ] , row[ "title" ] , row[ "channel_title" ] or "" )
        picks.append( Pick( row[ "id" ] , channel , row[ "title" ] , row[ "duration" ] , watching.taste.reason( *traits ) , watching.taste.score( *traits , place=place ) , bool( want.channels ) or watching.taste.rate( channel ) >= scoring.LIKELY ) )
    return sorted( picks , key=lambda pick: pick.score , reverse=True )


def watching_of( store: Store , user_id: int , now: datetime ) -> scoring.Watching:
    offers = suggestions.everything( store , user_id )
    watching = scoring.read( store , user_id , owned.subscriptions( store , user_id ) , [ record for record in offers if record[ "answer" ] ] , now )
    watching.taste.trends = trends.learn( trends.evidence( store , user_id , rules.of_person( store , user_id ) , offers , watching.played , now ) , now )
    return watching


def is_fresh( store: Store , user_id: int , now: datetime ) -> bool:
    heard = history.heard_at( store , user_id )
    return heard is not None and now - heard < SILENT_AFTER


def look( store: Store , managed: Managed , now: datetime | None = None ) -> Looked | None:
    """What a refresh would do to the playlist as it was last read. None when
    YouTube no longer lists it."""
    now = now or utc_now()
    user_id = managed.user_id
    playlist = owned.playlist( store , user_id , managed.playlist_id )
    if playlist is None:
        return None
    today = managed.rules.now( now ).strftime( "%Y-%m-%d" )
    here = { item[ "video" ] for item in playlist.items }
    dropped = set( managed.dropped ) | ( set( managed.left_with ) - here )
    watching = watching_of( store , user_id , now )
    picks = candidates( store , user_id , watching , now , managed.rules , dropped , managed.playlist_id ) if managed.rules.subscriptions else []
    fresh = is_fresh( store , user_id , now )
    added = managed.adds if managed.counted == today else 0
    made = planner.plan( playlist.items , managed.rules , set( managed.pinned ) , watching.played , watching.percents , picks , today , fresh , max( 0 , managed.rules.adds - added ) , managed.restored )
    return Looked( managed , playlist , made , fresh )


def read_again( store: Store , api: YouTube , user_id: int , playlist_id: str ) -> owned.Playlist:
    playlist = owned.playlist( store , user_id , playlist_id )
    if playlist is None:
        raise ApplyError( "that playlist is no longer on YouTube" )
    playlist.items , videos = read_items( api , playlist_id )
    playlist.synced_at = utc_now()
    Catalog( store ).note_videos( videos )
    owned.save_playlist( store , playlist )
    for run in runs.of_person( store , user_id , playlist_id ):
        if run.pending is not None:
            _settle_pending( store , playlist , run )
    return playlist


def _settle_pending( store: Store , playlist: owned.Playlist , run: runs.Run ) -> None:
    """Log a change that got no answer if the playlist shows it was made."""
    change = run.pending or {}
    if change[ "do" ] == "remove":
        if all( item[ "item" ] != change[ "item" ] for item in playlist.items ):
            run.changes.append( change )
    else:
        at = next( ( n for n , item in enumerate( playlist.items ) if item[ "video" ] == change[ "video" ] ) , None )
        if at is not None:
            run.changes.append( { **change , "item": playlist.items[ at ][ "item" ] , "position": at } )
    run.pending = None
    runs.save( store , run )


def insert( api: YouTube , playlist_id: str , video: str , position: int | None ) -> tuple[ dict[ str , Any ] , bool ]:
    """YouTube answers 409 now and then when changes come fast, and has not
    made that one."""
    try:
        return api.add_to_playlist( playlist_id , video , position )
    except ApiError as error:
        if error.status != 409:
            raise
    time.sleep( 1 )
    return api.add_to_playlist( playlist_id , video , position )


def entry( item: dict[ str , Any ] , video: str ) -> dict[ str , Any ]:
    return { "item": item[ "id" ] , "video": video , "added": ( item.get( "snippet" ) or {} ).get( "publishedAt" , utc_now().strftime( "%Y-%m-%dT%H:%M:%SZ" ) ) }


class _Writer:
    """Makes changes one at a time, keeping the playlist here and the run's
    log in step with YouTube. A change is logged as pending before it is sent."""

    def __init__( self , store: Store , api: YouTube , playlist: owned.Playlist , run: runs.Run , today: str = "" ) -> None:
        self.store , self.api , self.playlist , self.run = store , api , playlist , run
        # The day a refresh's changes count toward; one made by hand has none.
        self.today = today
        self.sorted_by_youtube = False
        self._refused = 0

    def _send( self , change: dict[ str , Any ] , call: Callable[ [] , Any ] ) -> Any:
        self.run.pending = change
        runs.save( self.store , self.run )
        try:
            found = call()
        except Exception as error:
            # Without a clear answer it may have happened: it stays pending.
            if not isinstance( error , web.WebError ) and not ( isinstance( error , ApiError ) and error.status >= 500 ):
                self.run.pending = None
                runs.save( self.store , self.run )
            raise
        return found

    def _done( self , change: dict[ str , Any ] ) -> None:
        self._refused = 0
        self.run.pending = None
        self.run.changes.append( change )
        owned.save_playlist( self.store , self.playlist )
        runs.save( self.store , self.run )
        if self.today:
            rules.update( self.store , self.run.user_id , self.run.playlist_id , lambda found: found.count( self.today , int( change[ "do" ] == "add" ) , 1 ) )

    def _no( self , change: dict[ str , Any ] , error: ApiError ) -> None:
        """About this one video, so the rest goes on; anything else ends the
        run."""
        self._refused += 1
        if error.status >= 500 or error.reason in SLOW_DOWN or self._refused >= MAX_REFUSED:
            raise error
        self.run.refused.append( { **change , "error": error.reason } )
        runs.save( self.store , self.run )

    def add( self , video: str , title: str , position: int | None , reason: dict[ str , Any ] ) -> bool:
        change = { "do": "add" , "video": video , "title": title , "reason": reason }
        try:
            item , placed = self._send( change , lambda: insert( self.api , self.playlist.id , video , position ) )
        except ApiError as error:
            self._no( change , error )
            return False
        self.sorted_by_youtube = self.sorted_by_youtube or not placed
        at = ( item.get( "snippet" ) or {} ).get( "position" , position if position is not None else len( self.playlist.items ) )
        self.playlist.items.insert( at , entry( item , video ) )
        self._done( { **change , "item": item[ "id" ] , "position": at } )
        return True

    def remove( self , item_id: str , title: str , reason: dict[ str , Any ] ) -> bool:
        at = next( ( n for n , item in enumerate( self.playlist.items ) if item[ "item" ] == item_id ) , None )
        if at is None:
            return False
        change = { "do": "remove" , "video": self.playlist.items[ at ][ "video" ] , "title": title , "item": item_id , "position": at , "reason": reason }
        try:
            self._send( change , lambda: self.api.remove_from_playlist( item_id ) )
        except ApiError as error:
            if error.status != 404:
                self._no( change , error )
                return False
            # Someone took it out a moment ago, so it is not this run's change.
            del self.playlist.items[ at ]
            owned.save_playlist( self.store , self.playlist )
            return False
        del self.playlist.items[ at ]
        self._done( change )
        return True


def _titles( store: Store , user_id: int , videos: list[ str ] ) -> dict[ str , str ]:
    return { video: row[ "title" ] for video , row in Catalog( store ).videos( videos ).items() }


def refresh( store: Store , api: YouTube , user_id: int , playlist_id: str , now: datetime | None = None ) -> runs.Run | None:
    """One refresh of one managed playlist, as far as it can go today. None
    when it is off, or waits for a person."""
    now = now or utc_now()
    with owned.changing( store , user_id ):
        # Asked for from here on is asked for again.
        managed = rules.update( store , user_id , playlist_id , lambda found: setattr( found , "wanted" , False ) )
        if managed is None or not managed.on or not managed.approved or managed.waiting:
            return None
        today = managed.rules.now( now ).strftime( "%Y-%m-%d" )
        run = runs.new( user_id , playlist_id , runs.KIND_REFRESH )
        writer = None
        problem , later , waiting = "" , False , ""
        dropped = managed.dropped

        def current() -> Managed | None:
            """The rules as they are now: Stop, a pin or a changed rule counts
            for what this refresh has not done yet."""
            found = rules.get( store , user_id , playlist_id )
            return found if found is not None and found.on and found.approved else None

        try:
            playlist = read_again( store , api , user_id , playlist_id )
            writer = _Writer( store , api , playlist , run , today )
            here = { item[ "video" ] for item in playlist.items }
            dropped = [ *managed.dropped , *( video for video in managed.left_with if video not in here and video not in managed.dropped ) ][ -rules.MAX_DROPPED: ]
            looked = look( store , managed , now )
            made = looked.plan if looked else Plan()
            remove , add = made.remove , made.add
            if managed.allowed is not None:
                # What was approved, and nothing that came up since.
                allowed = set( managed.allowed )
                remove = [ each for each in remove if each[ "video" ] in allowed ]
            elif made.many:
                # Adding now would make the same removals less than half.
                waiting , remove , add = rules.WAIT_MANY , [] , []
            room = max( 0 , MAX_CHANGES - ( managed.changes if managed.counted == today else 0 ) )
            titles = _titles( store , user_id , [ each[ "video" ] for each in remove ] )
            run.left = len( remove ) + len( add )
            for each in remove[ :room ]:
                wanted = current()
                if wanted is None:
                    break
                if wanted.rules.removals and each[ "video" ] not in wanted.pinned:
                    writer.remove( each[ "item" ] , titles.get( each[ "video" ] , "" ) , each[ "reason" ] )
                run.left -= 1
            place = planner.top( playlist.items , set( managed.pinned ) )
            for pick in add[ : max( 0 , room - len( remove ) ) ]:
                wanted = current()
                if wanted is None:
                    break
                if wanted.rules.subscriptions and writer.add( pick.video , pick.title , None if writer.sorted_by_youtube else place , pick.reason ):
                    place += 1
                run.left -= 1
        except ( ApplyError , quota.QuotaError , oauth.SignInError , NotConnectedError ) as error:
            problem = str( error )
        except ( ApiError , web.WebError ) as error:
            problem , later = str( error ) , True
        if run.changes or run.refused or run.pending:
            runs.save( store , run )

        def settle( found: Managed ) -> None:
            # Stopped meanwhile, and perhaps handed over again: that is a new start.
            if not found.on or not found.approved:
                return
            found.error , found.waiting = problem , waiting
            # An approval covers what is left of it, so nothing else is removed
            # until it is done. One given meanwhile is not this refresh's.
            if found.allowed == managed.allowed and not found.wanted and not problem and not run.left:
                found.allowed = None
            found.retry_at = now + RETRY_AFTER if later else None
            if not later:
                found.day = max( found.day , found.slot( now ) )
            if writer is not None:
                found.refreshed_at = now
                found.left_with = [ item[ "video" ] for item in writer.playlist.items ]
                found.restored = { video: day for video , day in found.restored.items() if video in found.left_with }
                found.sorted_by_youtube = writer.sorted_by_youtube
            # A video that is not on YouTube any more is not tried again every day.
            gone = [ each[ "video" ] for each in run.refused if each[ "do" ] == "add" and each[ "error" ] in GONE ]
            found.dropped = [ *dropped , *( video for video in gone if video not in dropped ) ]

        rules.update( store , user_id , playlist_id , settle )
        return run


def _learn( store: Store , api: YouTube , video: str ) -> None:
    """A homepage video can be new to the catalog, and its playlist's page
    lists only what is there. Failing is harmless: the next sync asks again."""
    catalog = Catalog( store )
    if catalog.videos( [ video ] ):
        return
    try:
        catalog.save_videos( [ video ] , list( api.by_id( "videos" , DETAIL_PARTS , [ video ] ) ) )
    except ( ApiError , *STOPS ):
        pass


def add_one( store: Store , api: YouTube , managed: Managed , video: str , title: str , reason: dict[ str , Any ] , top: bool = True ) -> bool:
    """A video someone asked for, right now: below the pinned ones, or at the
    end. False when it is there already."""
    user_id , playlist_id = managed.user_id , managed.playlist_id
    with owned.changing( store , user_id ):
        playlist = owned.playlist( store , user_id , playlist_id )
        if playlist is None:
            raise ApplyError( "that playlist is no longer on YouTube" )
        there = api.call( "GET" , "playlistItems" , { "part": "id" , "playlistId": playlist_id , "videoId": video , "maxResults": 1 } )
        if there.get( "items" ):
            return False
        run = runs.new( user_id , playlist_id , runs.KIND_HAND )
        writer = _Writer( store , api , playlist , run )
        place = None if managed.sorted_by_youtube or not top else planner.top( playlist.items , set( managed.pinned ) )
        if not writer.add( video , title , place , reason ):
            raise ApplyError( f"YouTube did not take that video: {run.refused[ -1 ][ 'error' ]}" )

        def note( found: Managed ) -> None:
            found.sorted_by_youtube = writer.sorted_by_youtube or found.sorted_by_youtube
            if found.left_with:
                found.left_with = [ *found.left_with , video ]
            found.dropped = [ each for each in found.dropped if each != video ]

        rules.update( store , user_id , playlist_id , note )
    _learn( store , api , video )
    return True


def undo( store: Store , api: YouTube , run: runs.Run ) -> str:
    """Put a run's changes back, the last first, and answer what went wrong.
    What could not be undone stays marked so, and asking again goes on."""
    user_id , playlist_id , run_id = run.user_id , run.playlist_id , run.id
    problem = ""
    playlist: owned.Playlist | None = None
    before: set[ str ] = set()
    restored: list[ str ] = []
    with owned.changing( store , user_id ):
        managed = rules.get( store , user_id , playlist_id )
        pinned = set( managed.pinned ) if managed else set()
        try:
            playlist = read_again( store , api , user_id , playlist_id )
            before = { item[ "video" ] for item in playlist.items }
            # Reading it may have settled this run's last change.
            run = runs.get( store , user_id , playlist_id , run_id ) or run
            failed = 0
            for change in reversed( run.changes ):
                if change.get( "undone" ) or change.get( "lost" ) or ( change[ "do" ] == "add" and change[ "video" ] in pinned ):
                    continue
                try:
                    if change[ "do" ] == "add":
                        _take_out( api , playlist , change[ "item" ] )
                    else:
                        # The very entry that was removed can still be listed.
                        playlist.items = [ item for item in playlist.items if item[ "item" ] != change[ "item" ] ]
                        if all( item[ "video" ] != change[ "video" ] for item in playlist.items ):
                            _put_back( api , playlist , change )
                            restored.append( change[ "video" ] )
                    change[ "undone" ] = True
                    failed = 0
                except ApiError as error:
                    if change[ "do" ] == "remove" and error.reason in GONE:
                        change[ "lost" ] = error.reason
                    else:
                        failed += 1
                        problem = str( error )
                        if error.status >= 500 or error.reason in SLOW_DOWN or failed >= MAX_REFUSED:
                            raise
                owned.save_playlist( store , playlist )
                runs.save( store , run )
            if not problem:
                run.undone_at = utc_now()
        except ( ApplyError , ApiError , *STOPS ) as error:
            problem = str( error )
        runs.save( store , run )
        runs.update( store , run_id , lambda found: setattr( found , "undo_wanted" , False ) )
        taken = [ change[ "video" ] for change in run.changes if change[ "do" ] == "add" and change.get( "undone" ) ]

        def note( found: Managed ) -> None:
            found.error = problem
            if playlist is None:
                return
            # Taken out by hand since the last refresh, before this undo hides it.
            taken.extend( video for video in found.left_with if video not in before and video not in restored )
            if found.left_with:
                found.left_with = [ item[ "video" ] for item in playlist.items ]
            found.dropped = [ *found.dropped , *( video for video in dict.fromkeys( taken ) if video not in found.dropped ) ][ -rules.MAX_DROPPED: ]
            found.restored = { **found.restored , **dict.fromkeys( restored , found.rules.now().strftime( "%Y-%m-%d" ) ) }

        rules.update( store , user_id , playlist_id , note )
    return problem


def _take_out( api: YouTube , playlist: owned.Playlist , item_id: str ) -> None:
    """The entry that was added, and not a copy someone has added since. It is
    asked for even when it is not listed: YouTube's list can be some seconds
    behind its own changes."""
    try:
        api.remove_from_playlist( item_id )
    except ApiError as error:
        if error.status != 404:
            raise
    playlist.items = [ item for item in playlist.items if item[ "item" ] != item_id ]


def _put_back( api: YouTube , playlist: owned.Playlist , change: dict[ str , Any ] ) -> None:
    at = min( change[ "position" ] , len( playlist.items ) )
    item , _ = insert( api , playlist.id , change[ "video" ] , at )
    playlist.items.insert( ( item.get( "snippet" ) or {} ).get( "position" , at ) , entry( item , change[ "video" ] ) )

"""The background job that finds real titles for the videos in people's
playlists, a few at a time, and sends finished films to MediaTracker.

The free checks run on everything. The comments and the AI come after them,
when there is a key, and the AI only as often as the owner allows. A step that
could not be taken yet is taken once it can be.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass , field
from datetime import timedelta
from typing import Any

from app.core import instances , jobs
from app.core.changes import Notifier
from app.core.config_live import Holder
from app.core.db import BUCKET_TITLE_PEOPLE , Record , Store
from app.library import owned , watched
from app.library.catalog import Catalog
from app.lists import store as lists
from app.mixes import kinds
from app.models import from_iso , to_iso , users , utc_now
from app.titles import agent , ai , apple_tv , clean , comments , find , media_tracker , net , store
from app.titles import setup as setups
from app.titles.lookup import EPISODE , SHOW , Databases

JOB_NAME = "titles"
JOB_SECONDS = 60
TOPIC = "titles"
# One run stops starting new videos after this long.
RUN_SECONDS = 45.0
# Changing how names are read or judged gives every video that is not sure
# another go.
RULES = 3
# How long to wait after a database could not be asked, times the tries so far.
# After a database could not be asked: soon once, since most refusals are for
# asking too much at a time, and then by the hour. The AI waits for the first.
SOON = timedelta( minutes=10 )
RETRY = timedelta( hours=1 )
MOST_TRIES = 6
# How many pairs of database keys have their answers remembered.
MOST_DATABASES = 20
# Seconds until Wikidata is asked again: after an answer, and after a refusal.
APPLE_EVERY = 90.0
APPLE_WAIT = 1200.0


@dataclass
class Want:
    """A video somebody has in a playlist where real titles are on."""

    video: str
    people: set[ int ] = field( default_factory=set )


def wanted_by( db: Store , user_id: int ) -> set[ str ]:
    """The videos one person gets real titles for: all of a playlist set to
    every video, and the films and TV of the others."""
    modes = store.person( db , user_id )[ "modes" ]
    everything: set[ str ] = set()
    usual: set[ str ] = set()
    held = [ ( each.id , [ item[ "video" ] for item in each.items if not item[ "url" ] ] ) for each in lists.of_person( db , user_id ) ]
    held += [ ( each.id , [ item[ "video" ] for item in each.items ] ) for each in owned.playlists( db , user_id ) ]
    for playlist , videos in held:
        mode = modes.get( playlist , "" )
        if mode != store.MODE_OFF:
            ( everything if mode == store.MODE_ALL else usual ).update( videos )
    rows = Catalog( db ).traits( usual - everything )
    sorter = kinds.Sorter( kinds.said_by( db , user_id ) )
    sorter.learn( rows.values() )
    return everything | { video for video , row in rows.items() if sorter.of( { "id": video , **row } )[ 0 ] in ( kinds.MOVIE , kinds.TV ) }


def wanted( db: Store ) -> dict[ str , Want ]:
    """Every video to know the title of, and who has it."""
    out: dict[ str , Want ] = {}
    for user in users.list_users( db ):
        for video in () if user.disabled else wanted_by( db , user.id ):
            out.setdefault( video , Want( video ) ).people.add( user.id )
    return out


def film_fields( answer: find.Answer ) -> Record:
    film = answer.film
    if film is None:
        return { "name": "" , "year": 0 , "kind": "" , "imdb_id": "" , "wiki": "" , "season": 0 , "number": 0 , "episode_name": "" }
    return {
        "name": film.name , "year": film.year , "kind": { SHOW: "show" , EPISODE: "episode" }.get( film.kind , "movie" ) , "imdb_id": film.imdb_id , "wiki": film.ref if film.source == "wikipedia" else "" ,
        "season": answer.season , "number": answer.number , "episode_name": answer.episode_name ,
    }


def outdated( record: Record ) -> bool:
    """Whether an older version's rules gave this answer and it is worth
    another look: one that is not sure, or an episode read from the text, or a film the AI named."""
    return record[ "rules" ] != RULES and ( record[ "status" ] != store.SURE or record[ "by" ] == ( "text" if record[ "season" ] or record[ "number" ] else "ai" ) )


class Finder:
    """app.state.titles. The databases' answers are remembered between runs,
    and shared with a person who looks a title up by hand."""

    def __init__( self , manager: instances.Manager , settings: Holder , notifier: Notifier ) -> None:
        self.instances = manager
        self.settings = settings
        self.notifier = notifier
        self.registry: jobs.Registry | None = None
        self._databases: dict[ tuple[ str , str ] , Databases ] = {}
        self._lock = threading.Lock()
        # Wikidata refuses who asks too often: not before this moment again.
        self._apple_after = 0.0

    @property
    def control( self ) -> Store:
        return self.instances.control

    def databases( self , setup: setups.Setup ) -> Databases:
        """The film databases, asked with the keys in force. Nearly everybody
        has the owner's, and so shares what was answered."""
        keys = ( setup.key( "tmdb" ) , setup.key( "omdb" ) )
        with self._lock:
            if keys not in self._databases:
                if len( self._databases ) >= MOST_DATABASES:
                    self._databases.clear()
                self._databases[ keys ] = Databases( *keys )
            return self._databases[ keys ]

    # -- one video ------------------------------------------------------------

    def _comments( self , setup: setups.Setup , record: Record ) -> list[ str ]:
        """The comments, asked for once, or [] when there is no key. The
        record keeps that they were read, not what they said."""
        key = setup.key( "youtube" )
        if not key:
            return []
        try:
            said = comments.fetch( key , record[ "video" ] )
        except comments.NoComments:
            said = []
        except net.NetError as error:
            setup.failed( "youtube" , str( error ) )
            return []
        setup.failed( "youtube" , "" )
        record[ "read_comments" ] = True
        return said

    def look( self , setup: setups.Setup , row: dict[ str , Any ] , before: Record | None , may_ask_ai: bool , words: list[ str ] | None = None ) -> Record:
        """Take the steps that are left for one video, and answer its new
        record. Stops at the first sure answer."""
        title , description , seconds = row[ "title" ] or "" , row[ "description" ] or "" , int( row[ "duration" ] or 0 )
        seal = store.print_of( title , description )
        fresh = before is None or before[ "print" ] != seal or outdated( before )
        record: Record = dict( before ) if before is not None and not fresh else {
            "video": row[ "id" ] , "print": seal , "rules": RULES , "status": store.NONE , "by": "" , "why": [] , "reason": "" , "read_comments": False , "asked_ai": False , "databases": [] , "tries": 0 , "next_at": "" , "apple": "" , "asked_apple": False , **film_fields( find.Answer() ) ,
        }
        databases = self.databases( setup )

        def take( answer: find.Answer , by: str , reason: str = "" ) -> None:
            if answer.film is not None and ( answer.sure or record[ "status" ] == store.NONE or by == "ai" ):
                record.update( film_fields( answer ) , status=store.SURE if answer.sure else store.UNSURE , by=by , why=answer.why , reason=reason )

        if fresh or record[ "next_at" ] or ( record[ "status" ] != store.SURE and set( setup.databases ) - set( record[ "databases" ] ) ):
            answer = find.find( title , description , seconds , databases )
            take( answer , "text" )
            # A database that was down may still know.
            waits = bool( answer.trouble ) and not answer.sure and record[ "tries" ] < MOST_TRIES
            record.update( databases=sorted( { *record[ "databases" ] , *setup.databases } ) , tries=record[ "tries" ] + 1 if waits else 0 , next_at=to_iso( utc_now() + ( record[ "tries" ] * RETRY if record[ "tries" ] else SOON ) ) if waits else "" )
        said: list[ str ] = []
        if record[ "status" ] != store.SURE and not record[ "read_comments" ]:
            said = self._comments( setup , record )
            guesses = comments.guesses( said )
            if guesses:
                take( find.find( title , description , seconds , databases , guesses ) , "comments" )
        helper = setup.helper( words or [] ) if record[ "status" ] != store.SURE and not record[ "asked_ai" ] and ( not record[ "next_at" ] or record[ "tries" ] > 1 ) and may_ask_ai else None
        if helper is not None and setup.take_lookup():
            try:
                told = agent.ask( helper , databases , title , description , row.get( "channel_title" ) or "" , seconds , said )
            except ai.AiError as error:
                setup.failed( helper.service , str( error ) )
                if error.status in ( 400 , 404 ):
                    setup.pass_over( helper.service , helper.model )
                record[ "asked_ai" ] = not error.waits and error.status == 0
            else:
                setup.failed( helper.service , "" )
                setup.note_tokens( told.spent )
                record[ "asked_ai" ] = True
                if told.title or told.show:
                    take( self._checked( told , title , description , seconds , databases ) , "ai" , told.reason )
        return record

    def _checked( self , told: agent.Said , title: str , description: str , seconds: int , databases: Databases ) -> find.Answer:
        """What the AI said, held against the databases. Without their yes it
        is a suggestion for a person to look at."""
        if told.show and told.season and told.episode:
            found = databases.episode( told.show , told.season , told.episode )
            if found is not None:
                named = bool( found.name ) and f" {clean.names.fold( found.name )} " in f" {clean.read( title , description ).text} "
                return find.Answer( found.show , named , [ "name" , "episode" ] , told.season , told.episode , found.name )
        answer = find.find( title , description , seconds , databases , [ told.guess() ] , told.guess() )
        if answer.film is not None and clean.names.alike( answer.film.name , told.show or told.title ):
            answer.sure = answer.sure and told.confident and bool( told.show or told.year )
            return answer
        film = find.Film( told.show or told.title , 0 if told.show else told.year , SHOW if told.show else find.MOVIE , "ai" )
        return find.Answer( film , False , [ "ai" ] , told.season , told.episode , told.title if told.show else "" )

    def _refresh_models( self , db: Store ) -> None:
        """The lists of people's own AI keys that are a day old."""
        for user_id in [ key for key , record in db.all( BUCKET_TITLE_PEOPLE ) if any( record.get( service + "_key" ) for service in ai.SERVICES ) ]:
            setups.refresh_due( setups.of_person( self.control , db , user_id ) )

    # -- a run ----------------------------------------------------------------

    def _finished( self , db: Store , user_id: int , video: str ) -> bool:
        progress = watched.of_videos( db , user_id , [ video ] ).get( video )
        return progress is not None and ( progress.percent or 0 ) >= media_tracker.FINISHED_PERCENT

    def _pick( self , db: Store , want: Want , people: dict[ int , setups.Setup ] , asking: set[ int ] ) -> tuple[ setups.Setup , bool ]:
        """Whose settings a video is looked up with, of the people who have
        it, and whether the AI may be asked. What is found is for all of them.
        Somebody with an AI key of their own comes first, as it is their
        video too; nobody's key is used for a video they do not have."""
        mine = [ people[ user_id ] for user_id in sorted( want.people ) ]
        for setup in sorted( ( each for each in mine if each.who in asking ) , key=lambda each: not each.payer( each.service ) ):
            if setup.value( "ai_when" ) == store.AI_ALL or self._finished( db , setup.who , want.video ):
                return setup , True
        return max( mine , key=lambda each: len( each.databases ) + each.has( "youtube" ) ) , False

    def _left( self , setup: setups.Setup , row: dict[ str , Any ] , record: Record | None , may_ask_ai: bool ) -> bool:
        """Whether there is a step to take for a video now."""
        if record is None or record[ "print" ] != store.print_of( row[ "title" ] or "" , row[ "description" ] or "" ):
            return True
        if outdated( record ):
            return True
        if record[ "status" ] == store.SURE:
            return False
        if record[ "next_at" ]:
            return ( from_iso( record[ "next_at" ] ) or utc_now() ) <= utc_now()
        return bool( set( setup.databases ) - set( record[ "databases" ] ) ) or ( setup.has( "youtube" ) and not record[ "read_comments" ] ) or ( may_ask_ai and not record[ "asked_ai" ] )

    def run_instance( self , db: Store , until: float ) -> int:
        """How many videos were looked at."""
        wants = wanted( db )
        people = { user_id: setups.of_person( self.control , db , user_id ) for user_id in set().union( *( want.people for want in wants.values() ) ) }
        rows = Catalog( db ).videos( wants )
        records = store.found_for( db , wants )
        asking = { user_id for user_id , setup in people.items() if setup.asks and setup.has_room() }
        count = 0
        # What was never looked at comes before another step for the rest.
        for video in sorted( rows , key=lambda video: ( video in records , video ) ):
            if time.monotonic() >= until:
                break
            row , want = rows[ video ] , wants[ video ]
            # Nothing to go by until YouTube's details are in.
            if row[ "duration" ] is None or not row[ "title" ]:
                continue
            setup , may = self._pick( db , want , people , asking )
            if not self._left( setup , row , records.get( video ) , may ):
                continue
            # What people wrote goes only to an account they use themselves.
            payer = setup.payer( setup.service ) if may else 0
            words = [ people[ user_id ].instructions for user_id in sorted( want.people ) if may and people[ user_id ].payer( people[ user_id ].service ) == payer ]
            store.save_found( db , self.look( setup , row , records.get( video ) , may , words ) )
            count += 1
        return count + self._apple( db , store.found_for( db , wants ) )

    def _apple( self , db: Store , records: dict[ str , Record ] ) -> int:
        """Apple TV's and Wikipedia's own pages for what is sure and for what
        people typed, many in one question. Answers how many were asked for."""
        if time.monotonic() < self._apple_after:
            return 0
        asked = [ record for record in records.values() if record[ "status" ] == store.SURE and record[ "imdb_id" ] and not record[ "asked_apple" ] ]
        typed = store.own_unplaced( db )
        idents = list( dict.fromkeys( [ *typed , *( record[ "imdb_id" ] for record in asked ) ] ) )[ :apple_tv.MOST ]
        if not idents:
            return 0
        try:
            found = apple_tv.lookup( idents )
        except net.NetError:
            self._apple_after = time.monotonic() + APPLE_WAIT
            return 0
        self._apple_after = time.monotonic() + APPLE_EVERY
        places = { ident: found.get( ident , apple_tv.Places() ) for ident in idents }
        for record in asked:
            place = places.get( record[ "imdb_id" ] )
            if place is not None:
                store.save_found( db , { **record , "asked_apple": True , "apple": place.apple , "wiki": place.wiki or record[ "wiki" ] } )
        store.place_own( db , { ident: ( place.apple , place.wiki ) for ident , place in places.items() } )
        return len( idents )

    def run( self ) -> tuple[ str , str ]:
        looked = sent = 0
        until = time.monotonic() + RUN_SECONDS
        setups.refresh_due( setups.of_owner( self.control ) )
        private = self.settings.get().webhooks.allow_private_targets

        def visit( instance: instances.Instance , db: Store ) -> None:
            nonlocal looked , sent
            self._refresh_models( db )
            count = self.run_instance( db , until )
            told = media_tracker.send_due( db , private )
            looked , sent = looked + count , sent + told
            if count or told:
                self.notifier.tell( instance.iid , TOPIC )

        failures = self.instances.each( visit )
        error = "; ".join( f"{iid}: {failures[ iid ] or type( failures[ iid ] ).__name__}" for iid in sorted( failures ) )
        return ( f"looked at {looked} videos" if looked or sent else "nothing to look up" ) + ( f", {sent} for MediaTracker" if sent else "" ) , error


def finished_now( db: Store , user_id: int , videos: set[ str ] ) -> None:
    """After a playing was noted: what is now watched to the end goes to the
    person's MediaTracker."""
    if not media_tracker.is_ready( media_tracker.connection( db , user_id ) ):
        return
    over = { video: progress for video , progress in watched.of_videos( db , user_id , videos ).items() if ( progress.percent or 0 ) >= media_tracker.FINISHED_PERCENT }
    if over:
        known = Catalog( db ).traits( over )
        media_tracker.finished( db , user_id , [ ( video , ( known.get( video ) or {} ).get( "title" ) or "" , round( progress.duration ) ) for video , progress in over.items() ] )

"""Whether a video is censored for a person, and what to listen to ahead of
time. The first of these that says so counts: the video, the playlist it plays
in, its channel, and then everything the person plays. Usually it is not."""
from __future__ import annotations

from collections.abc import Callable , Iterable , Mapping
from dataclasses import dataclass
from typing import Any

from app.censor import store
from app.core import instances
from app.core.db import Store
from app.library import player
from app.library.catalog import Catalog
from app.lists import store as lists
from app.models import users

JOB_NAME = "censor ahead"
JOB_SECONDS = 120
# How far ahead in each playlist, from the video that plays.
AHEAD = 50
# The most that wait at once in an instance. Nobody waits for these, and a
# long line would say nothing about what is likely to play.
MOST_WAITING = 200


@dataclass( frozen=True )
class Rule:
    on: bool
    # video, playlist, channel, all or usual.
    because: str


@dataclass( frozen=True )
class Rules:
    videos: Mapping[ str , Mapping[ str , str ] ]
    channels: Mapping[ str , str ]
    everything: str

    def of( self , video: str , channel: str , playlist: str = "" ) -> Rule:
        """playlist is what the playlist says: on, off or nothing."""
        for because , said in ( ( "video" , self.videos.get( video , {} ).get( "on" , "" ) ) , ( "playlist" , playlist ) , ( "channel" , self.channels.get( channel , "" ) ) , ( "all" , self.everything ) ):
            if said:
                return Rule( said == "on" , because )
        return Rule( False , "usual" )

    @property
    def any( self ) -> bool:
        return self.everything == "on" or "on" in self.channels.values() or any( each.get( "on" ) == "on" for each in self.videos.values() )


def of_person( db: Store , user_id: int ) -> Rules:
    said = store.person( db , user_id )
    return Rules( said[ "videos" ] , said[ "channels" ] , player.of_person( db , user_id ).get( "censor" , "" ) )


def of_playlist( db: Store , user_id: int , playlist: str ) -> str:
    found = lists.called( db , user_id , playlist ) if playlist else None
    return found.player.get( "censor" , "" ) if found is not None else ""


def _next( found: lists.OwnList ) -> list[ str ]:
    """Its videos from the one that plays on. What is no video on YouTube
    cannot be listened to."""
    at = next( ( at for at , item in enumerate( found.items ) if item[ "id" ] == found.current ) , 0 )
    return [ item[ "video" ] for item in found.items[ at : at + AHEAD ] if not item[ "url" ] ]


def wanted( db: Store , user_id: int ) -> list[ str ]:
    """The videos this person is likely to play that are to be censored, the
    first ones of each playlist first."""
    rules = of_person( db , user_id )
    held = [ each for each in lists.of_person( db , user_id ) if each.items ]
    if not rules.any and not any( each.player.get( "censor" ) == "on" for each in held ):
        return []
    rows = [ ( each.player.get( "censor" , "" ) , _next( each ) ) for each in held ]
    known = Catalog( db ).traits( { video for _ , videos in rows for video in videos } )
    out: dict[ tuple[ int , int ] , str ] = {}
    for which , ( said , videos ) in enumerate( rows ):
        for at , video in enumerate( videos ):
            if rules.of( video , ( known.get( video ) or {} ).get( "channel_id" ) or "" , said ).on:
                out[ at , which ] = video
    return list( dict.fromkeys( video for _ , video in sorted( out.items() ) ) )


def ahead( db: Store , ask: Callable[ [ str , int ] , Any ] ) -> int:
    """Asks for what was not listened to yet. Answers how many."""
    room = MOST_WAITING - len( store.waiting( db ) )
    asked = 0
    for user in users.list_users( db ) if room > 0 else ():
        videos = [] if user.disabled else wanted( db , user.id )
        known = store.scans_of( db , videos )
        for video in _unheard( videos , known ):
            if asked >= room:
                return asked
            ask( video , user.id )
            asked += 1
    return asked


def _unheard( videos: Iterable[ str ] , known: Mapping[ str , Any ] ) -> list[ str ]:
    return [ video for video in videos if video not in known ]


def job( manager: instances.Manager , scanner: Any ) -> Callable[ [] , tuple[ str , str ] ]:
    def run() -> tuple[ str , str ]:
        if not scanner.link.is_up():
            return "no worker" , ""
        asked , errors = 0 , []
        for instance in manager.active():
            try:
                with manager.borrow( instance.iid ) as db:
                    more = ahead( db , lambda video , who , db=db , scope=instance.iid: scanner.ask( scope , db , video , who , ahead=True ) )
                if more:
                    scanner.tell( instance.iid )
                asked += more
            except Exception as error:  # noqa: BLE001 -- the other instances still get theirs
                errors.append( f"{instance.iid}: {error}" )
        return f"{asked} to listen to" , "; ".join( errors )

    return run

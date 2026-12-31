"""Keeps one of the app's own playlists in sync with one on YouTube: both ways,
or only what changes on one side is carried to the other.

Both sides are compared with what they last agreed on (OwnList.link, base), so
an added video, a removed one and a moved one can be told apart. Where both
sides moved the same video, YouTube's order wins.

    both   what changes on either side is made on the other
    in     what changes on YouTube is made here, and never the other way
    out    what changes here is made on YouTube, and never the other way

What changed on YouTube is known from the hourly sync, or from Sync now, and is
made here at once. What changed here goes to YouTube through the queue of edits
(app/edits/), so it keeps to the day's units, goes on the next day, and can be
undone on the Edits screen. Changes are gathered for GATHER first, and while an
edit of that playlist waits nothing is compared.

Direct links, videos that are gone and those YouTube refused stay where they
are and are not compared. A second copy of a video is left alone.

The first time, nothing is compared either: what one side has and the other has
not is added, and nothing is removed.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass , field
from datetime import timedelta
from typing import Any , Callable , Collection , Iterable , Sequence

from app.core.db import Store , Transaction
from app.edits import carry_out , plans , queue
from app.library import owned
from app.lists import keeping
from app.lists import store as lists
from app.models import from_iso , to_iso , utc_now
from app.playlists import rules

BOTH , IN , OUT = "both" , "in" , "out"
WAYS = ( BOTH , IN , OUT )
GATHER = timedelta( minutes=2 )
# Removing more than this many and over half at once waits for a yes.
MANY = 20
# So does removing all of this many or more: a playlist that was emptied.
WHOLE = 5

# Why a link waits. These go away by themselves:
MISSING = "missing"
MANAGED = "managed"
MIXED = "mixed"
# And these need Sync now:
MANY_HERE = "many_here"
MANY_THERE = "many_there"
SORTED = "sorted"
STOPPED = "stopped"
REFUSED = "refused"
FULL = "full"
PASSING = frozenset( { MISSING , MANAGED , MIXED } )

# What left by itself, so removing it on YouTube too is no surprise.
BY_ITSELF = frozenset( { lists.GONE_BATCH , lists.GONE_WATCHED , lists.GONE_DAY , lists.GONE_YOUTUBE } )

_running = threading.Lock()
# What was compared last, by list, so that a minute without changes costs
# nothing.
_compared: dict[ tuple[ str , str ] , int ] = {}


def new( playlist: owned.Playlist , way: str ) -> dict[ str , Any ]:
    """A link that has not joined the two yet. base: the videos both had, in
    order. since: when something for YouTube was first seen. edit: the last one
    it made. refused: videos YouTube would not take. removing: how many it
    asks about."""
    return { "playlist": playlist.id , "title": playlist.title , "way": way , "joined": False , "base": [] , "since": "" , "edit": "" , "refused": [] , "paused": "" , "removing": 0 , "checked_at": "" }


# -- comparing ----------------------------------------------------------------


def moved( base: Sequence[ str ] , now: Sequence[ str ] ) -> set[ str ]:
    """The fewest videos whose move turns one order into the other."""
    was = { video: n for n , video in enumerate( base ) }
    common = [ video for video in now if video in was ]
    stays = plans.staying( [ was[ video ] for video in common ] )
    return { video for n , video in enumerate( common ) if n not in stays }


def _behind( order: Iterable[ str ] , source: Iterable[ str ] , going: Collection[ str ] ) -> list[ str ]:
    """order with those of source that are going put in, each behind what it
    stands behind there."""
    order = list( order )
    here , last = set( order ) , ""
    after: dict[ str , list[ str ] ] = { "": [] }
    for video in source:
        if video in going:
            after.setdefault( last , [] ).append( video )
        elif video in here:
            last = video
    return [ *after[ "" ] , *( each for video in order for each in ( video , *after.get( video , () ) ) ) ]


def carry( base: Sequence[ str ] , source: Sequence[ str ] , target: Sequence[ str ] , keep: Collection[ str ] = () ) -> list[ str ]:
    """target with what changed in source since base: what it added, removed
    and moved. keep: videos that stay where target has them."""
    before , theirs , mine = set( base ) , set( source ) , set( target )
    going = { video for video in moved( base , source ) if video in mine and video not in keep }
    going |= theirs - mine - before
    return _behind( ( video for video in target if video not in going and ( video in theirs or video not in before ) ) , source , going )


def _once( videos: Iterable[ str ] , ignored: Collection[ str ] ) -> list[ str ]:
    return [ video for video in dict.fromkeys( videos ) if video not in ignored ]


def arranged( entries: Sequence[ Any ] , wanted: Sequence[ str ] ) -> list[ Any ]:
    """Entries with the first copy of each wanted video in that order. The rest
    stay behind what they stood behind, but a second copy never comes before
    the first: that would be another order."""
    rank = set( wanted )
    first: dict[ str , Any ] = {}
    after: dict[ str , list[ Any ] ] = { "": [] }
    last = ""
    for each in entries:
        if each[ "video" ] in rank and each[ "video" ] not in first:
            last = each[ "video" ]
            first[ last ] = each
        else:
            after.setdefault( last , [] ).append( each )
    order = [ *after[ "" ] , *( each for video in wanted if video in first for each in ( first[ video ] , *after.get( video , () ) ) ) ]
    seen: set[ str ] = set()
    early: dict[ str , list[ Any ] ] = {}
    out: list[ Any ] = []
    for each in order:
        video = each[ "video" ]
        if video in first and video not in seen and each is not first[ video ]:
            early.setdefault( video , [] ).append( each )
            continue
        out.append( each )
        if each is first.get( video ):
            seen.add( video )
            out.extend( early.get( video , () ) )
    return out


def steps_to( playlist: owned.Playlist , wanted: Sequence[ str ] , ignored: Collection[ str ] ) -> list[ queue.Step ]:
    """What to change on YouTube so that it has these, in this order."""
    asked = set( wanted )
    leaving = [ each for each in playlist.items if each[ "video" ] not in asked and each[ "video" ] not in ignored ]
    gone = { each[ "item" ] for each in leaving }
    left = [ each for each in playlist.items if each[ "item" ] not in gone ]
    order = arranged( left , wanted )
    steps = plans.remove( playlist , list( gone ) )
    steps += plans.arrange( owned.Playlist( playlist.id , playlist.user_id , playlist.title , items=left ) , order , 0 )
    entry = { each[ "video" ]: each[ "item" ] for each in reversed( order ) }
    groups: list[ tuple[ str , list[ str ] ] ] = [ ( "" , [] ) ]
    for video in wanted:
        if video in entry:
            groups.append( ( entry[ video ] , [] ) )
        else:
            groups[ -1 ][ 1 ].append( video )
    end = order[ -1 ][ "item" ] if order else ""
    for after , videos in groups:
        if after == end:
            steps += [ { "do": "add" , "playlist": playlist.id , "video": video } for video in videos ]
        else:
            # The last goes in first, so that each one after it lands above.
            steps += [ { "do": "add" , "playlist": playlist.id , "video": video , "after": after } for video in reversed( videos ) ]
    return steps


# -- one playlist -------------------------------------------------------------


@dataclass
class Result:
    # Whether the playlist here changed, or what is shown of its link.
    changed: bool = False
    steps: list[ queue.Step ] = field( default_factory=list )
    edit: queue.Edit | None = None


@dataclass( frozen=True )
class Sides:
    """Both sides as far as they are compared."""

    here: list[ str ]
    there: list[ str ]
    ignored: set[ str ]
    # New ones from YouTube, ready to go in, by video.
    items: dict[ str , lists.Item ]


def _here( found: lists.OwnList , ignored: Collection[ str ] ) -> list[ str ]:
    return _once( ( each[ "video" ] for each in found.items if not each[ "url" ] ) , ignored )


def look( store: Store , found: lists.OwnList , playlist: owned.Playlist , refused: Iterable[ str ] ) -> Sides:
    mine = { each[ "video" ] for each in found.items }
    fresh = [ each for each in playlist.items if each[ "video" ] not in mine ]
    items = { each[ "video" ]: each for each in keeping.from_youtube( store , keeping.replace_items( playlist , fresh ) , utc_now() , None ) }
    ignored = plans.gone( store , found.user_id , mine | { each[ "video" ] for each in playlist.items } ) | set( refused )
    ignored |= { each[ "video" ] for each in found.items if each[ "url" ] }
    # What cannot go in here must not look as if it had been removed.
    ignored |= { each[ "video" ] for each in fresh } - set( items )
    return Sides( _here( found , ignored ) , _once( ( each[ "video" ] for each in playlist.items ) , ignored ) , ignored , items )


def _too_many( removed: int , of: int ) -> bool:
    return removed > MANY and removed * 2 > of


def _take_in( tx: Transaction , found: lists.OwnList , wanted: list[ str ] , sides: Sides ) -> bool:
    """Makes the playlist here hold these, in this order."""
    asked , mine = set( wanted ) , set( sides.here )
    found.take_out( [ each[ "id" ] for each in found.items if each[ "video" ] in mine - asked ] , lists.GONE_YOUTUBE )
    found.items = arranged( found.items , [ video for video in wanted if video in mine ] )
    new = [ sides.items[ video ] for video in wanted if video not in mine ]
    if not new:
        return wanted != sides.here
    if found.kind == lists.KIND_DAILY and found.link[ "joined" ]:
        # They are the day's batch, which has its own place.
        keeping.add_tx( tx , found , new )
        return True
    today = lists.today_tx( tx , found.user_id )
    for each in new:
        each[ "day" ] = today
    found.put_in( new )
    found.items = arranged( found.items , wanted )
    return True


def _settled( store: Store , link: dict[ str , Any ] , user_id: int ) -> str:
    """What came of the last edit, once it is over: why to stop, or ""."""
    edit = queue.get( store , user_id , link[ "edit" ] ) if link[ "edit" ] else None
    if edit is None:
        link[ "edit" ] = ""
        return ""
    if edit.state == queue.WAITING:
        return ""
    link[ "edit" ] = ""
    refused = [ step for step in edit.steps if step[ "state" ] == queue.REFUSED ]
    link[ "refused" ] = sorted( { *link[ "refused" ] , *( step[ "video" ] for step in refused if step[ "do" ] == "add" ) } )
    if edit.error in carry_out.HOPELESS or any( step[ "error" ] in carry_out.HOPELESS for step in refused ):
        return SORTED
    if edit.stop_wanted:
        return STOPPED
    return REFUSED if any( step[ "do" ] != "add" for step in refused ) else ""


def _blocked( store: Store , found: lists.OwnList , playlist: owned.Playlist | None ) -> str:
    if playlist is None:
        return MISSING
    managed = rules.get( store , found.user_id , playlist.id )
    if found.link[ "way" ] != IN and managed is not None and managed.on:
        return MANAGED
    return MIXED if found.link[ "way" ] == IN and found.mix else ""


def _signature( found: lists.OwnList , playlist: owned.Playlist | None , blocked: str ) -> int:
    link = found.link
    there = tuple( each[ "item" ] for each in playlist.items ) if playlist else ()
    return hash( ( tuple( each[ "id" ] for each in found.items ) , there , link[ "playlist" ] , link[ "way" ] , link[ "joined" ] , link[ "paused" ] , blocked ) )


def _compare( store: Store , found: lists.OwnList , playlist: owned.Playlist , sides: Sides , anyway: bool , now: bool ) -> Callable[ [ Transaction , lists.OwnList ] , Result ]:
    def work( tx: Transaction , fresh: lists.OwnList ) -> Result:
        link , out = fresh.link , Result()
        # Another one was chosen, or it changed, since: the next look sees it.
        if not link or link[ "playlist" ] != playlist.id or link[ "way" ] != found.link[ "way" ] or [ each[ "id" ] for each in fresh.items ] != [ each[ "id" ] for each in found.items ]:
            return out
        link.update( found.link , checked_at=to_iso( utc_now() ) , title=playlist.title )
        here , there , base , way = sides.here , sides.there , _once( link[ "base" ] , sides.ignored ) , link[ "way" ]
        if way != OUT:
            wanted = carry( base , here , there , moved( base , there ) ) if way == BOTH else carry( base , there , here )
            removed = len( set( here ) - set( wanted ) )
            if not anyway and ( _too_many( removed , len( here ) ) or ( not there and removed >= WHOLE ) ):
                link.update( paused=MANY_HERE , removing=removed )
                return out
            out.changed = _take_in( tx , fresh , wanted , sides )
            link.update( base=there , joined=True )
            here = _here( fresh , sides.ignored )
        if way != IN:
            out.steps = steps_to( playlist , here if way == BOTH else carry( base , here , there ) , sides.ignored )
            why = { note[ "item" ][ "video" ]: note[ "why" ] for note in fresh.gone }
            removed = len( { step[ "video" ] for step in out.steps if step[ "do" ] == "remove" and why.get( step[ "video" ] ) not in BY_ITSELF } )
            if not anyway and _too_many( removed , len( there ) ):
                link.update( paused=MANY_THERE , removing=removed )
                out.steps = []
                return out
            link[ "since" ] = ( link[ "since" ] or to_iso( utc_now() ) ) if out.steps else ""
            since = from_iso( link[ "since" ] or None )
            if out.steps and not now and since is not None and utc_now() - since < GATHER:
                out.steps = []
            elif not out.steps and way == OUT:
                link.update( base=here , joined=True )
        return out

    return work


def run( store: Store , user_id: int , list_id: str , anyway: bool = False , now: bool = False ) -> Result:
    """Compares the two sides once. now: Sync now was pressed, so a link that
    paused goes on, and nothing is gathered. anyway: also when much would be
    removed."""
    with _running:
        found = lists.called( store , user_id , list_id )
        if found is None or not found.link:
            return Result()
        link = found.link
        playlist = owned.playlist( store , user_id , link[ "playlist" ] )
        if any( link[ "playlist" ] in edit.playlists() for edit in queue.waiting( store , user_id ) ):
            return Result()
        sent = link[ "edit" ]
        stop = _settled( store , link , user_id )
        blocked = _blocked( store , found , playlist )
        paused = blocked or stop or ( "" if link[ "paused" ] in PASSING or now else link[ "paused" ] )
        key , signature = ( store.scope , f"{user_id}:{found.id}" ) , _signature( found , playlist , blocked )
        if not now and not sent and paused == link[ "paused" ] and not link[ "since" ] and _compared.get( key ) == signature:
            return Result()
        was , link[ "paused" ] = link[ "paused" ] , paused
        if paused or playlist is None:
            def hold( _: Transaction , fresh: lists.OwnList ) -> None:
                if fresh.link and fresh.link[ "playlist" ] == link[ "playlist" ]:
                    fresh.link.update( paused=paused , edit=link[ "edit" ] , refused=link[ "refused" ] )

            if paused != was or sent:
                lists.change( store , user_id , found.id , hold )
            _compared[ key ] = _signature( found , playlist , blocked )
            return Result( changed=paused != was )
        link[ "removing" ] = 0
        sides = look( store , found , playlist , link[ "refused" ] )
        try:
            done = lists.change( store , user_id , found.id , _compare( store , found , playlist , sides , anyway , now ) )
        except lists.ListError:
            lists.change( store , user_id , found.id , lambda _ , fresh: fresh.link.update( paused=FULL ) if fresh.link else None )
            return Result( changed=True )
        if done is None:
            return Result()
        after , result = done
        result.changed |= after.link.get( "paused" , "" ) != was
        _compared[ key ] = _signature( after , playlist , blocked )
        if result.steps:
            _send( store , after , playlist , sides , result )
        return result


def _send( store: Store , found: lists.OwnList , playlist: owned.Playlist , sides: Sides , result: Result ) -> None:
    result.edit = queue.add( store , found.user_id , "sync" , playlist.title , result.steps[ :queue.MAX_STEPS ] )
    result.changed = True

    def work( _: Transaction , fresh: lists.OwnList ) -> None:
        if not fresh.link or fresh.link[ "playlist" ] != playlist.id:
            return
        fresh.link.update( since="" , edit=result.edit.id if result.edit else "" )
        # What was cut off is found again by comparing with the same base.
        if fresh.link[ "way" ] == OUT and len( result.steps ) <= queue.MAX_STEPS:
            fresh.link.update( base=_here( found , sides.ignored ) , joined=True )

    lists.change( store , found.user_id , found.id , work )


@dataclass( frozen=True )
class Joined:
    """What linking two playlists would do."""

    here: int
    moves: int
    steps: list[ queue.Step ]


def preview( store: Store , found: lists.OwnList , playlist: owned.Playlist , way: str ) -> Joined:
    sides = look( store , found , playlist , () )
    wanted = carry( [] , sides.here , sides.there )
    if way == IN:
        return Joined( len( set( sides.there ) - set( sides.here ) ) , 0 , [] )
    steps = steps_to( playlist , wanted , sides.ignored )
    return Joined( len( set( sides.there ) - set( sides.here ) ) if way == BOTH else 0 , sum( step[ "do" ] == "move" for step in steps ) , steps )


def check( store: Store , found: lists.OwnList , playlist: owned.Playlist , way: str ) -> None:
    """Whether the two can be linked, or why not (ListError)."""
    managed = rules.get( store , found.user_id , playlist.id )
    if way != IN and managed is not None and managed.on:
        raise lists.ListError( "the app refreshes that YouTube playlist every day; switch that off first, or only take in its changes" )
    if way == IN and found.mix:
        raise lists.ListError( "the app fills this playlist by itself; switch its mix off first, or choose another way" )
    if any( other.id != found.id and other.link and other.link[ "playlist" ] == playlist.id for other in lists.of_person( store , found.user_id ) ):
        raise lists.ListError( "another of your playlists is in sync with that one" )

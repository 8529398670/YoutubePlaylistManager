"""What changes the lists by itself: videos that were watched or whose day is
over leave, new ones of a followed YouTube playlist come in, those in sync with
one are compared with it (linking.py), and Now Playing is brought in from
YouTube the first time."""
from __future__ import annotations

from datetime import datetime , timedelta
from typing import Any , Callable , Iterable , Mapping

from app.core import instances
from app.core.changes import Notifier
from app.core.db import Store , Transaction
from app.library import owned , places , watched
from app.library.catalog import Catalog
from app.lists import store as lists
from app.models import from_iso , utc_now
from app.playlists import order

JOB_NAME = "own-playlists"
JOB_SECONDS = 60
TOPIC = "lists"
SORTED = "sorted"

# The playlist that is brought in, by its title on YouTube.
FIRST_LIST = "now playing"
# What was added this lately is the first batch; the rest are keepers.
FIRST_BATCH = timedelta( days=2 )


def _added( item: lists.Item ) -> float:
    return moment.timestamp() if ( moment := from_iso( item[ "added_at" ] ) ) else 0.0


def is_watched( share: places.Share | None , progress: watched.Progress | None , added: float , percent: int ) -> bool:
    """Whether it was watched since it went in. What was seen before does not
    count, or an old favorite would leave as soon as it is added."""
    if share is not None and share.percent >= percent:
        return True
    # Played on YouTube itself, as the browser extension or the history page
    # tells it.
    return progress is not None and progress.first_at.timestamp() >= added and max( progress.percent or 0 , progress.estimate or 0 ) >= percent


def settle( store: Store , user_id: int , videos: Iterable[ str ] | None = None ) -> int:
    """Takes out what is due to leave, and says how many. videos narrows the
    look to those just played."""
    only = None if videos is None else set( videos )
    found = [ each for each in lists.of_person( store , user_id ) if each.items ]
    looked = [ ( each , item ) for each in found for item in each.items if only is None or item[ "video" ] in only ]
    since: dict[ str , float ] = {}
    for _ , item in looked:
        since[ item[ "video" ] ] = min( _added( item ) , since.get( item[ "video" ] , float( "inf" ) ) )
    if not since:
        return 0
    progress = watched.of_videos( store , user_id , since )
    count = 0
    with store.reading() as tx:
        today = lists.today_tx( tx , user_id )
    for each in found:
        done: list[ str ] = []
        over: list[ str ] = []
        for item in each.items:
            leaves = each.leaves( item )
            if leaves == lists.STAYS_KEEP or ( only is not None and item[ "video" ] not in only ):
                continue
            share = places.share_since( store , user_id , item[ "video" ] , _added( item ) , item[ "start_at" ] , item[ "end_at" ] )
            # What is on now goes only when it is over.
            if item[ "id" ] == each.current and not ( share and share.finished ):
                continue
            if ( leaves == lists.STAYS_WATCHED or each.clear_watched ) and is_watched( share , progress.get( item[ "video" ] ) , _added( item ) , each.percent ):
                done.append( item[ "id" ] )
            # One of a batch waits for the next batch instead.
            elif leaves == lists.STAYS_TODAY and not ( item[ "batch" ] and each.kind == lists.KIND_DAILY ) and item[ "day" ] < today:
                over.append( item[ "id" ] )
        if done or over:
            def work( _: Transaction , now: lists.OwnList , done: list[ str ] = done , over: list[ str ] = over ) -> int:
                return len( now.take_out( done , lists.GONE_WATCHED ) ) + len( now.take_out( over , lists.GONE_DAY ) )

            changed = lists.change( store , user_id , each.id , work )
            count += changed[ 1 ] if changed else 0
    return count


def entry_of( item: lists.Item , known: Mapping[ str , Mapping[ str , Any ] ] ) -> order.Entry:
    """An item for app/playlists/order.py. It carries the facts of a video the
    catalog does not have."""
    own = { "title": item[ "title" ] , "channel_title": item[ "channel" ] , "duration": item[ "duration" ] or None }
    return { "added": item[ "added_at" ] } , { **own , **{ name: value for name , value in known.get( item[ "video" ] , {} ).items() if value is not None } }


def add_sorted_tx( tx: Transaction , found: lists.OwnList , items: list[ lists.Item ] , known: Mapping[ str , Mapping[ str , Any ] ] ) -> list[ lists.Item ]:
    """As add_tx, with each item where it belongs in the order the list is in.
    What has no such place goes where new ones usually go."""
    entries = [ entry_of( each , known ) for each in found.items ]
    sorts = order.find( entries )
    placed = [ each for each in items if sorts and order.place( entries , sorts , entry_of( each , known ) ) is not None ]
    others = [ each for each in items if each not in placed ]
    left = add_tx( tx , found , others ) if others else []
    for each in placed:
        left += add_tx( tx , found , [ each ] , "end" )
        rest = [ one for one in found.items if one[ "id" ] != each[ "id" ] ]
        at = order.place( [ entry_of( one , known ) for one in rest ] , sorts , entry_of( each , known ) ) if sorts else None
        found.move( [ each[ "id" ] ] , rest[ at - 1 ][ "id" ] if at else "" )
    return left


def add_tx( tx: Transaction , found: lists.OwnList , items: list[ lists.Item ] , where: str = "" ) -> list[ lists.Item ]:
    """Puts items in. In a daily list the first of a new day sends the batch
    before away, and today's go on top; not what is only queued by hand.
    Answers what left."""
    today = lists.today_tx( tx , found.user_id )
    left: list[ lists.Item ] = []
    batch = [ each for each in items if found.kind == lists.KIND_DAILY and each[ "stays" ] != lists.STAYS_KEEP and not each[ "queued" ] ]
    for each in items:
        each[ "day" ] = today
    if batch:
        left = found.take_out( found.old_batch( today ) , lists.GONE_BATCH )
        for each in batch:
            each[ "batch" ] = True
        if not where:
            # After what came today already, and before the keepers.
            at = max( ( n + 1 for n , each in enumerate( found.items ) if each[ "batch" ] and each[ "day" ] == today ) , default=0 )
            rest = [ each for each in items if each not in batch ]
            found.put_in( rest )
            found.items[ at:at ] = batch
            return left
    found.put_in( items , where )
    return left


def from_youtube( store: Store , playlist: owned.Playlist , now: datetime , batch_after: timedelta | None ) -> list[ lists.Item ]:
    """A YouTube playlist's videos as items, without those that are gone."""
    known = Catalog( store ).videos( each[ "video" ] for each in playlist.items )
    items = []
    for each in playlist.items:
        row = known.get( each[ "video" ] )
        if row is not None and row[ "gone_at" ] is not None:
            continue
        added = from_iso( each.get( "added" ) )
        fresh = batch_after is not None and added is not None and now - added <= batch_after
        items.append( lists.new_item( each[ "video" ] , title=row[ "title" ] if row else "" , channel=( row[ "channel_title" ] or "" ) if row else "" , duration=( row[ "duration" ] or 0 ) if row else 0 , batch=fresh ) )
    return items


def copy_youtube( store: Store , user_id: int , playlist: owned.Playlist , name: str , kind: str , **more: Any ) -> lists.OwnList:
    items = from_youtube( store , playlist , utc_now() , FIRST_BATCH if kind == lists.KIND_DAILY else None )
    with store.transaction() as tx:
        today = lists.today_tx( tx , user_id )
        for each in items:
            each[ "day" ] = today
        return lists.create_tx( tx , user_id , name , kind , items , **more )


def start( store: Store , user_id: int ) -> bool:
    """Brings Now Playing in, once for each person who has it on YouTube."""
    with store.reading() as tx:
        if lists.state_tx( tx , user_id ).started:
            return False
    first = next( ( each for each in owned.playlists( store , user_id ) if each.title.strip().lower() == FIRST_LIST and each.items ) , None )
    if first is None:
        return False
    copy_youtube( store , user_id , first , first.title.strip() , lists.KIND_DAILY )
    with store.transaction() as tx:
        state = lists.state_tx( tx , user_id )
        state.started = True
        lists.save_state_tx( tx , state )
    return True


def follow( store: Store , found: lists.OwnList ) -> int:
    """Takes in what is new in the YouTube playlist this list follows."""
    playlist = owned.playlist( store , found.user_id , found.follow )
    if playlist is None:
        return 0
    seen = set( found.followed )
    entries = [ each[ "item" ] for each in playlist.items ]
    if not set( entries ) - seen:
        return 0
    fresh = replace_items( playlist , [ each for each in playlist.items if each[ "item" ] not in seen ] )
    items = from_youtube( store , fresh , utc_now() , None )

    def work( tx: Transaction , now: lists.OwnList ) -> int:
        have = { each[ "video" ] for each in now.items }
        new = [ each for each in items if each[ "video" ] not in have ]
        add_tx( tx , now , new )
        now.followed = entries
        return len( new )

    changed = lists.change( store , found.user_id , found.id , work )
    return changed[ 1 ] if changed else 0


def replace_items( playlist: owned.Playlist , items: list[ dict[ str , Any ] ] ) -> owned.Playlist:
    return owned.Playlist( id=playlist.id , user_id=playlist.user_id , title=playlist.title , items=items )


def run_instance( store: Store ) -> tuple[ int , list[ str ] ]:
    """(how much changed, what went wrong)."""
    from app.lists import linking
    from app.models import users

    count = 0
    errors: list[ str ] = []
    people = { user.id for user in users.list_users( store ) if not user.disabled }
    for user_id in sorted( people ):
        try:
            count += int( start( store , user_id ) )
        except lists.ListError as error:
            errors.append( f"user {user_id}: {error}" )
    having: set[ int ] = set()
    for each in list( lists.everyone( store ) ):
        if each.user_id not in people:
            continue
        having.add( each.user_id )
        if each.follow:
            try:
                count += follow( store , each )
            except lists.ListError as error:
                errors.append( f"user {each.user_id}: {error}" )
    for user_id in sorted( having ):
        count += settle( store , user_id )
    # Last, so that what has just left is known.
    for each in list( lists.everyone( store ) ):
        if each.link and each.user_id in people:
            try:
                count += linking.run( store , each.user_id , each.id ).changed
            except Exception as error:  # noqa: BLE001 -- one that fails must not hold up the rest
                errors.append( f"user {each.user_id}: sync: {error or type( error ).__name__}" )
    return count , errors


def job( manager: instances.Manager , notifier: Notifier ) -> Callable[ [] , tuple[ str , str ] ]:
    def run() -> tuple[ str , str ]:
        count = 0
        errors: list[ str ] = []

        def visit( instance: instances.Instance , store: Store ) -> None:
            nonlocal count
            made , wrong = run_instance( store )
            count += made
            errors.extend( f"{instance.iid}: {each}" for each in wrong )
            if made:
                notifier.tell( instance.iid , TOPIC )

        for iid , failure in manager.each( visit ).items():
            errors.append( f"{iid}: {failure or type( failure ).__name__}" )
        return f"{count} changes" , "; ".join( errors )

    return run

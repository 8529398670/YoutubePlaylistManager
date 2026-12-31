"""Choosing the videos of a mix and putting them in its playlist.

They come from: new uploads of the channels a person subscribes to or
watches, older ones of theirs not played yet, the next episode of a show, what
was begun and not finished, YouTube's own homepage as the browser extension
reads it, and, for kinds the person watches again, what they liked before.

The ranking is the one the YouTube playlists are refreshed by
(app/playlists/scoring.py), with what skips say taken off. Every video says
why it was chosen, in the item's why:

    { code , kind , plays , finishes , trend , percent , season , episode }

code is new, older, episode, unfinished, homepage or again.
"""
from __future__ import annotations

import hashlib
from collections import Counter , defaultdict
from dataclasses import dataclass , field , replace
from datetime import date , datetime , timedelta
from math import ceil , log10
from typing import Any , Iterable , Mapping , Sequence
from zoneinfo import ZoneInfo

from app.core.db import Store , Transaction
from app.library import history , owned , places , suggestions
from app.library.catalog import KIND_SHORT , KIND_VIDEO , Catalog
from app.lists import keeping , skips
from app.lists import store as lists
from app.mixes import kinds , learn , recipe
from app.models import from_iso , utc_now
from app.playlists import apply , rules , scoring

NEW , OLDER , EPISODE , UNFINISHED , HOMEPAGE , AGAIN = "new" , "older" , "episode" , "unfinished" , "homepage" , "again"

NEW_FOR = timedelta( days=4 )
# How many videos of each channel are looked at: its newest, and a draw of the
# older ones that is another every day.
NEWEST , DRAWN = 40 , 30
SHORTEST = 60

# What each source adds to the ranking.
BONUS = { NEW: 0.25 , OLDER: 0.0 , EPISODE: 0.7 , UNFINISHED: 0.6 , HOMEPAGE: 0.1 , AGAIN: -0.35 }
# A little luck, so two days are not alike.
LUCK = 0.15
PREFERRED = 0.5

BEGUN = range( 10 , scoring.FINISHED )
BEGUN_DAYS = 45
BEGUN_SECONDS = 15 * 60
SHOW_DAYS = 60
EPISODES = 3
# A kind is offered again once this much of it is watched again by itself.
AGAIN_FROM = 0.08
AGAIN_AFTER , AGAIN_WITHIN = 14 , 400

# How long what left stays away, in days, by how it left. A batch nobody
# watched says little: only that it was not today's.
AWAY = { lists.GONE_HAND: 60 , lists.GONE_BATCH: 10 , lists.GONE_DAY: 10 , lists.GONE_SKIPPED: 30 }
NOT_NOW_DAYS = 3
SKIP_DAYS = 30
NEVER = frozenset( { "never" , "seen" , "dull" } )
HAND_AGAINST , BATCH_AGAINST , MOST_BATCH = 0.3 , 0.03 , 0.15

# A list that empties by itself is filled again below this.
LOW = 3
TRY_EVERY = 3600.0
# Nothing is changed under someone who is watching.
WATCHING = timedelta( minutes=10 )


@dataclass( frozen=True )
class Candidate:
    video: str
    title: str
    channel: str
    channel_title: str
    duration: int
    kind: str
    code: str
    score: float
    more: dict[ str , Any ] = field( default_factory=dict )


@dataclass
class World:
    """All that is known of a person, read once for all their mixes."""

    user_id: int
    now: datetime
    today: date
    watching: scoring.Watching
    learned: learn.Learned
    sorter: kinds.Sorter
    # Videos the person has history with, by id, as rows of the catalog.
    known: dict[ str , dict[ str , Any ] ]
    pool: list[ dict[ str , Any ] ]
    episodes: list[ dict[ str , Any ] ]
    offers: list[ dict[ str , Any ] ]
    skips: list[ dict[ str , Any ] ]
    mine: list[ lists.OwnList ]


def _row( entry: history.Entry , known: Mapping[ str , Any ] | None ) -> dict[ str , Any ]:
    found = known or {}
    return {
        "id": entry[ "video" ] , "title": found.get( "title" ) or entry[ "title" ] , "channel_id": found.get( "channel_id" ) or entry[ "channel_id" ] , "channel_title": found.get( "channel_title" ) or entry[ "channel" ] ,
        "duration": found.get( "duration" ) or entry[ "duration" ] or 0 , "category": found.get( "category" ) or "" , "topics": found.get( "topics" ) or "" , "views": found.get( "views" ) ,
        "kind": KIND_SHORT if KIND_SHORT in ( entry[ "kind" ] , found.get( "kind" ) ) else found.get( "kind" ) or KIND_VIDEO , "gone_at": found.get( "gone_at" ) , "embeddable": found.get( "embeddable" , 1 ) ,
    }


def _full( row: Mapping[ str , Any ] ) -> bool:
    """A whole video that says something about taste: no Short, no trailer."""
    return row[ "kind" ] != KIND_SHORT and not 0 < row[ "duration" ] < SHORTEST and not kinds.is_trailer( row[ "title" ] )


def read( store: Store , user_id: int , now: datetime , today: date ) -> World:
    watching = apply.watching_of( store , user_id , now )
    entries = history.entries( store , user_id , ( today - timedelta( days=AGAIN_WITHIN ) ).isoformat() )
    skipped = skips.of_person( store , user_id )
    catalog = Catalog( store )
    details = catalog.videos( { entry[ "video" ] for _ , entry in entries } | { each[ "video" ] for each in skipped } )
    known: dict[ str , dict[ str , Any ] ] = {}
    for _ , entry in entries:
        known.setdefault( entry[ "video" ] , _row( entry , details.get( entry[ "video" ] ) ) )
    for each in skipped:
        known.setdefault( each[ "video" ] , _row( { **history.EMPTY , **{ name: each[ name ] for name in ( "video" , "title" , "channel" , "duration" ) } } , details.get( each[ "video" ] ) ) )

    channels = set( owned.subscriptions( store , user_id ) ) | { channel for channel , found in watching.taste.channels.items() if found.plays }
    pool = catalog.pool( channels , NEWEST , DRAWN , today.toordinal() * 104_729 )
    sorter = kinds.Sorter( kinds.said_by( store , user_id ) )
    sorter.learn( { row[ "id" ]: row for row in [ *known.values() , *pool ] }.values() )

    kind_of = { video: sorter.of( row )[ 0 ] for video , row in known.items() }
    since = ( today - timedelta( days=learn.DAYS ) ).isoformat()
    seen = [
        learn.Seen( day , entry[ "video" ] , kind_of[ entry[ "video" ] ] , known[ entry[ "video" ] ][ "channel_id" ] , known[ entry[ "video" ] ][ "channel_title" ] , watching.percents.get( entry[ "video" ] , 0 ) )
        for day , entry in entries if day >= since and _full( known[ entry[ "video" ] ] )
    ]
    learned = learn.learn( seen , skipped , kind_of , { video: row[ "channel_id" ] for video , row in known.items() } , today )
    shows = { known[ each.video ][ "channel_id" ] for each in seen if each.kind == kinds.TV }
    return World(
        user_id , now , today , watching , learned , sorter , known , pool , catalog.episodes( shows - { "" } ) , suggestions.everything( store , user_id ) , skipped , lists.of_person( store , user_id ) ,
    )


def _days( world: World , stamp: str ) -> float:
    at = from_iso( stamp )
    return ( world.now - at ).total_seconds() / 86400 if at else 1e9


def blocked( world: World , found: lists.OwnList ) -> set[ str ]:
    out = { each[ "video" ] for each in found.items }
    out |= { each[ "video" ] for other in world.mine if other.id != found.id for each in other.items if each[ "why" ] }
    out |= { record[ "video" ] for record in world.offers if record[ "answer" ] == suggestions.NO }
    for record in world.skips:
        why = record[ "why" ]
        if why in NEVER or _days( world , record[ "at" ] ) < ( NOT_NOW_DAYS if why == "not_now" else SKIP_DAYS ):
            out.add( record[ "video" ] )
    for note in found.gone:
        if _days( world , note[ "at" ] ) < AWAY.get( note[ "why" ] , 0 ):
            out.add( note[ "item" ][ "video" ] )
    return out


def against( world: World , found: lists.OwnList ) -> dict[ str , float ]:
    """What speaks against each channel: skips, and what the mix put in that
    was taken out by hand or left alone."""
    out: Counter[ str ] = Counter( world.learned.against )
    alone: Counter[ str ] = Counter()
    for note in found.gone:
        channel = note[ "item" ][ "why" ].get( "channel" , "" )
        if not channel or note[ "item" ][ "video" ] in world.watching.played:
            continue
        if note[ "why" ] == lists.GONE_HAND:
            out[ channel ] += HAND_AGAINST
        elif note[ "why" ] == lists.GONE_BATCH:
            alone[ channel ] += BATCH_AGAINST
    for channel , value in alone.items():
        out[ channel ] += min( MOST_BATCH , value )
    return { channel: min( learn.MOST_AGAINST , value ) for channel , value in out.items() }


def _luck( world: World , found: lists.OwnList , video: str , turn: int ) -> float:
    seed = f"{found.id}:{world.today}:{turn}:{video}"
    return LUCK * int.from_bytes( hashlib.blake2b( seed.encode() , digest_size=4 ).digest() , "big" ) / 2 ** 32


def next_episodes( world: World ) -> dict[ str , tuple[ int , int , int ] ]:
    """{ video: (season, episode, how many before it are still to watch) } for
    the shows watched lately."""
    shows: dict[ tuple[ str , str ] , dict[ tuple[ int , int ] , str ] ] = defaultdict( dict )
    reached: dict[ tuple[ str , str ] , tuple[ str , tuple[ int , int ] ] ] = {}
    since = ( world.today - timedelta( days=SHOW_DAYS ) ).isoformat()
    for row in world.episodes:
        named = kinds.episode_of( row[ "title" ] )
        if named is None:
            continue
        show , at = ( row[ "channel_id" ] , named[ 0 ] ) , ( named[ 1 ] , named[ 2 ] )
        last = world.watching.played.get( row[ "id" ] )
        if last is not None and last.day >= since:
            reached[ show ] = max( reached.get( show , ( "" , ( 0 , 0 ) ) ) , ( last.day , at ) )
        elif last is None:
            shows[ show ].setdefault( at , row[ "id" ] )
    out = {}
    for show , ( _ , at ) in reached.items():
        for wait , episode in enumerate( sorted( each for each in shows[ show ] if each > at )[ :EPISODES ] ):
            out[ shows[ show ][ episode ] ] = ( *episode , wait )
    return out


def candidates( world: World , found: lists.OwnList , turn: int = 0 ) -> dict[ str , list[ Candidate ] ]:
    """What could go in, by kind, best first."""
    out , cost , learned = blocked( world , found ) , against( world , found ) , world.learned
    taste = world.watching.taste
    made: dict[ str , Candidate ] = {}

    def offer( row: Mapping[ str , Any ] , code: str , **more: Any ) -> None:
        video , duration = row[ "id" ] , int( row.get( "duration" ) or 0 )
        if video in out or video in made or duration < SHORTEST or lists.is_link( video ) or kinds.is_trailer( row[ "title" ] ):
            return
        channel , channel_title = row[ "channel_id" ] or "" , row[ "channel_title" ] or ""
        kind = world.sorter.of( row )[ 0 ]
        score = taste.score( channel , duration , row[ "title" ] , channel_title , found.id , kind ) + BONUS[ code ] - cost.get( channel , 0.0 ) - learned.length_cost( kind , duration )
        score += _luck( world , found , video , turn ) + min( 0.1 , log10( 1 + ( row.get( "views" ) or 0 ) ) / 70 ) - 0.15 * more.get( "wait" , 0 )
        if code == AGAIN:
            score += 0.5 * learned.again[ kind ]
        reason = taste.reason( channel , duration , row[ "title" ] , channel_title )
        said = { "code": code , "kind": kind , "channel": channel , "plays": reason[ "plays" ] , "finishes": reason[ "finishes" ] , **( { "trend": reason[ "trend" ] } if "trend" in reason else {} ) }
        made[ video ] = Candidate( video , row[ "title" ] , channel , channel_title , duration , kind , code , score , { **said , **{ name: value for name , value in more.items() if name != "wait" } } )

    episodes = next_episodes( world )
    for row in world.episodes:
        if row[ "id" ] in episodes:
            season , episode , wait = episodes[ row[ "id" ] ]
            offer( row , EPISODE , season=season , episode=episode , wait=wait )
    for video , last in world.watching.played.items():
        row = world.known.get( video )
        if row is None or not _full( row ) or row[ "gone_at" ] or not row[ "embeddable" ]:
            continue
        percent , age = world.watching.percents.get( video , 0 ) , ( world.today - date.fromisoformat( last.day ) ).days
        kind = world.sorter.of( row )[ 0 ]
        if percent in BEGUN and age <= BEGUN_DAYS and row[ "duration" ] >= BEGUN_SECONDS and kind not in ( kinds.ASMR , kinds.MUSIC ):
            offer( row , UNFINISHED , percent=percent )
        elif learned.again[ kind ] >= AGAIN_FROM and age >= AGAIN_AFTER and ( percent == 0 or percent >= 50 ):
            offer( row , AGAIN )
    fresh = ( world.now - NEW_FOR ).strftime( "%Y-%m-%d" )
    for row in world.pool:
        if row[ "id" ] not in world.watching.played:
            offer( row , NEW if row[ "published_at" ] >= fresh else OLDER )
    for record in world.offers:
        if suggestions.is_offered( record ) and record[ "video" ] not in world.watching.played:
            offer( { "id": record[ "video" ] , "title": record[ "title" ] , "channel_id": record[ "channel_id" ] , "channel_title": record[ "channel" ] , "duration": record[ "duration" ] } , HOMEPAGE )

    by_kind: dict[ str , list[ Candidate ] ] = defaultdict( list )
    for each in sorted( made.values() , key=lambda one: ( -one.score , one.video ) ):
        by_kind[ each.kind ].append( each )
    return by_kind


def take( by_kind: Mapping[ str , Sequence[ Candidate ] ] , names: Iterable[ str ] , count: int , used: set[ str ] , per_channel: int = 0 , prefer: str = "" , only: bool = False ) -> list[ Candidate ]:
    """The best count of these kinds, not too many of one channel or watched
    before. prefer is a channel to favor, or with only, to keep to while it
    has any."""
    found = [ each for name in names for each in by_kind.get( name , () ) if each.video not in used ]
    if prefer:
        found = [ replace( each , score=each.score + ( 100 if only else PREFERRED ) ) if each.channel == prefer else each for each in found ]
    found.sort( key=lambda one: ( -one.score , one.video ) )
    per_channel = per_channel or max( 1 , ceil( count / 3 ) )
    channels: Counter[ str ] = Counter()
    again , out , rest = 0 , [] , []
    for each in found:
        if len( out ) == count:
            break
        if channels[ each.channel ] >= per_channel and not ( only and each.channel == prefer ) or each.code == AGAIN and again >= ceil( count / 3 ):
            rest.append( each )
            continue
        channels[ each.channel ] += 1
        again += each.code == AGAIN
        out.append( each )
    # Better more of one channel than too few.
    out += rest[ :count - len( out ) ]
    used |= { each.video for each in out }
    return out


def spread( found: Sequence[ Candidate ] ) -> list[ Candidate ]:
    """The same, with no channel twice in a row while another is left."""
    left , out = list( found ) , []
    while left:
        count = Counter( each.channel for each in left )
        last = out[ -1 ].channel if out else None
        choices = [ each for each in left if each.channel != last ] or left
        most = max( choices , key=lambda one: count[ one.channel ] )
        pick = most if count[ most.channel ] > len( left ) / 2 else choices[ 0 ]
        left.remove( pick )
        out.append( pick )
    return out


def shares( names: Sequence[ str ] , count: int , learned: learn.Learned , by_kind: Mapping[ str , Sequence[ Candidate ] ] , used: set[ str ] ) -> dict[ str , int ]:
    """count shared out among these kinds as they were learned, as far as
    there are videos of each."""
    room = { name: sum( each.video not in used for each in by_kind.get( name , () ) ) for name in names }
    out = { name: 0 for name in names }
    for _ in range( count ):
        open_ = [ name for name in names if out[ name ] < room[ name ] ]
        if not open_:
            break
        # Whoever is furthest behind their share.
        out[ max( open_ , key=lambda name: learned.share[ name ] / ( out[ name ] + 1 ) ) ] += 1
    return out


def counts( mix: recipe.Recipe , learned: learn.Learned , size: int ) -> list[ int ]:
    """How many each step has. The last step left open takes what remains."""
    steps = mix[ "steps" ]
    # What has its number set takes no part in the sharing.
    among = { name for each in steps if not each[ "count" ] for name in each[ "kinds" ] }
    left = max( 1 , size - sum( each[ "count" ] for each in steps ) )
    out = [ each[ "count" ] or learned.count( each[ "kinds" ] , among , left ) for each in steps ]
    open_ = [ n for n , each in enumerate( steps ) if not each[ "count" ] ]
    if open_:
        out[ open_[ -1 ] ] = max( 0 , size - sum( out ) + out[ open_[ -1 ] ] )
    return out


def favorite( step: Mapping[ str , Any ] , learned: learn.Learned ) -> str:
    """The channel a step of a single video leans to."""
    if step[ "channel" ] or step[ "count" ] != 1 or len( step[ "kinds" ] ) != 1:
        return str( step[ "channel" ] )
    found = learned.channels.get( step[ "kinds" ][ 0 ] )
    return found[ 0 ][ 0 ] if found else ""


def choose( world: World , found: lists.OwnList , size: int , turn: int = 0 ) -> list[ Candidate ]:
    mix , learned = found.mix , world.learned
    by_kind = candidates( world , found , turn )
    used: set[ str ] = set()
    out: list[ Candidate ] = []
    style = mix[ "style" ]
    for step , count in zip( mix[ "steps" ] , counts( mix , learned , size ) , strict=True ):
        prefer , only = favorite( step , learned ) , bool( step[ "channel" ] )
        if style == recipe.MIXED and len( step[ "kinds" ] ) > 1:
            wanted = shares( step[ "kinds" ] , count , learned , by_kind , used )
            chosen = { name: take( by_kind , [ name ] , many , used , prefer=prefer , only=only ) for name , many in wanted.items() }
            order = learn.arrange( { name: len( each ) for name , each in chosen.items() } , learned , out[ -1 ].kind if out else "" , len( out ) , size )
            out += [ chosen[ name ].pop( 0 ) for name in order ]
        else:
            out += take( by_kind , step[ "kinds" ] , count , used , prefer=prefer , only=only )
    if style == recipe.CALM:
        out.sort( key=lambda each: each.duration )
    elif style == recipe.SPREAD:
        out = spread( out )
    elif style == recipe.SHOWS:
        rank = { UNFINISHED: 0 , EPISODE: 1 }
        # Films last, whatever the source; episodes of one show in order.
        out.sort( key=lambda each: ( rank.get( each.code , 2 ) , each.kind == kinds.MOVIE , each.more.get( "season" , 0 ) , each.more.get( "episode" , 0 ) ) )
    return out


def weave( found: lists.OwnList , count: int , today: str , world: World ) -> None:
    """Brings a few keepers up between today's videos: the longest at the
    bottom first, and none that was watched since it went in."""
    fresh = [ n for n , each in enumerate( found.items ) if each[ "batch" ] and each[ "day" ] == today ]
    if not fresh or count <= 0:
        return
    keepers = [
        each for each in found.items
        if not each[ "batch" ] and not each[ "queued" ] and found.leaves( each ) == lists.STAYS_KEEP and each[ "id" ] != found.current and world.watching.percents.get( each[ "video" ] , 0 ) < scoring.FINISHED
        and not 0 < each[ "duration" ] < SHORTEST
    ][ ::-1 ][ :count ]
    step = max( 1 , len( fresh ) // ( len( keepers ) + 1 ) )
    for n , keeper in enumerate( keepers ):
        found.items.remove( keeper )
        found.items.insert( fresh[ 0 ] + ( n + 1 ) * step + n , keeper )


def size_of( mix: recipe.Recipe , learned: learn.Learned ) -> int:
    return mix[ "size" ] or learned.size


def fill( store: Store , world: World , list_id: str , again: bool = False ) -> int | None:
    """Fills one list, and answers how many videos went in. again makes
    today's anew."""
    found = lists.called( store , world.user_id , list_id )
    if found is None or not found.mix:
        return None
    daily = found.kind == lists.KIND_DAILY
    today = world.today.isoformat()
    size = size_of( found.mix , world.learned )
    if not daily:
        # What the mix put in and is still there; what was put in by hand does
        # not take its room.
        size -= sum( bool( each[ "why" ] ) for each in found.items ) if not again else 0
    turn = sum( note[ "why" ] == lists.GONE_BATCH and note[ "item" ][ "day" ] == today for note in found.gone )
    chosen = choose( world , found , size , turn ) if size > 0 else []

    def work( tx: Transaction , now: lists.OwnList ) -> int:
        made = now.mix.get( "made_day" )
        now.mix = { **now.mix , "made_day": today , "tried_at": world.now.timestamp() } if now.mix else {}
        if not now.mix or not chosen:
            return 0
        if daily and not again and made == today:
            # Made meanwhile, by the job or by hand.
            return 0
        if again:
            now.take_out( [ each[ "id" ] for each in now.items if each[ "why" ] and not each[ "stays" ] and ( not daily or each[ "batch" ] ) ] , lists.GONE_BATCH )
        have = { each[ "video" ] for each in now.items }
        items = [
            { **lists.new_item( each.video , title=each.title , channel=each.channel_title , duration=each.duration ) , "why": each.more } for each in chosen if each.video not in have
        ]
        left = keeping.add_tx( tx , now , items )
        if daily:
            weave( now , now.mix[ "keepers" ] , today , world )
            if left or again:
                # A new day begins at its first video.
                now.current = ""
        return len( items )

    done = lists.change( store , world.user_id , found.id , work )
    return done[ 1 ] if done else None


# ---------------------------------------------------------------------------
# When
# ---------------------------------------------------------------------------


def local( store: Store , user_id: int , now: datetime ) -> datetime:
    with store.reading() as tx:
        return now.astimezone( ZoneInfo( lists.state_tx( tx , user_id ).timezone ) )


def is_due( store: Store , found: lists.OwnList , here: datetime ) -> bool:
    mix = found.mix
    if not mix or here.timestamp() - mix[ "tried_at" ] < 60:
        return False
    new_day = here.hour >= mix[ "hour" ] and mix[ "made_day" ] < here.strftime( "%Y-%m-%d" )
    if found.kind != lists.KIND_DAILY:
        low = len( found.items ) < LOW and here.timestamp() - mix[ "tried_at" ] >= TRY_EVERY
        return new_day or low
    if not new_day:
        return False
    current = found.items[ max( 0 , found.index( found.current ) ) ][ "video" ] if found.items else ""
    place = places.of_video( store , found.user_id , current ) if current else None
    return place is None or here - place.last_at >= WATCHING


def begin( store: Store , user_id: int ) -> bool:
    """Makes the playlists every person starts with, once, as soon as there is
    something to choose from."""
    with store.reading() as tx:
        state = lists.state_tx( tx , user_id )
    if state.mixed or not ( owned.subscriptions( store , user_id ) or history.count_days( store , user_id ) >= 3 ):
        return False
    if not state.started and any( each.title.strip().lower() == keeping.FIRST_LIST and each.items for each in owned.playlists( store , user_id ) ):
        # It is brought in from YouTube first (keeping.start).
        return False
    with store.transaction() as tx:
        state = lists.state_tx( tx , user_id )
        state.mixed = state.started = True
        if state.timezone == "UTC":
            # Not said by the player yet, but maybe with a managed playlist.
            state.timezone = next( ( each.rules.timezone for each in rules.of_person( store , user_id ) ) , "UTC" )
        lists.save_state_tx( tx , state )
        mine = [ each for each in map( lists.OwnList.from_record , ( record for _ , record in tx.all( lists.BUCKET_LISTS ) ) ) if each.user_id == user_id and each.deleted_at is None ]
        taken = { each.slug for each in mine } | { each.name.strip().lower() for each in mine }
        first = next( ( each for each in mine if each.name.strip().lower() == keeping.FIRST_LIST ) , None )
        if first is None:
            lists.create_tx( tx , user_id , "Now Playing" , lists.KIND_DAILY , mix=recipe.now_playing() )
        elif first.kind == lists.KIND_DAILY and not first.mix:
            first.mix = recipe.now_playing()
            lists.save_tx( tx , first )
        for name , slug , kind , make in recipe.MODES:
            if slug not in taken and name.lower() not in taken:
                lists.create_tx( tx , user_id , name , kind , slug=slug , mix=make() )
    return True


def run_person( store: Store , user_id: int , now: datetime | None = None ) -> int:
    """Fills what is due, and answers how many videos went in."""
    now = now or utc_now()
    count = int( begin( store , user_id ) )
    here = local( store , user_id , now )
    due = [ each for each in lists.of_person( store , user_id ) if is_due( store , each , here ) ]
    if not due:
        return count
    # Now Playing first: a video is in one mix at a time.
    world = read( store , user_id , now , here.date() )
    for each in sorted( due , key=lambda one: ( one.slug != "now-playing" , one.name ) ):
        count += fill( store , replace( world , mine=lists.of_person( store , user_id ) ) , each.id ) or 0
    return count

"""Working out the steps of a request. Nothing here changes anything, so a
preview and the request itself are the same call."""
from __future__ import annotations

import hashlib
import json
import random
from bisect import bisect_left
from collections import Counter
from datetime import timedelta
from typing import Any , Callable , Iterable , Mapping , Sequence

from app.core.db import Store
from app.edits.queue import Step
from app.library import owned , watched
from app.library.catalog import KIND_SHORT , Catalog
from app.models import utc_now , youtube_accounts
from app.playlists import order , planner , rules
from app.playlists.scoring import percent_of

Item = Mapping[ str , Any ]
# YouTube's own names for a video that is no longer there.
GONE_TITLES = frozenset( { "Deleted video" , "Private video" } )
SORTS = ( "title" , "channel" , "published" , "added" , "duration" , "views" , "watched" , "random" , "reverse" )


def token( steps: Sequence[ Step ] ) -> str:
    """Names a plan, so that what is confirmed is what was shown."""
    return hashlib.sha256( json.dumps( steps , sort_keys=True ).encode( "utf-8" ) ).hexdigest()[ :24 ]


def pinned_of( store: Store , playlist: owned.Playlist ) -> set[ str ]:
    managed = rules.get( store , playlist.user_id , playlist.id )
    return set( managed.pinned ) if managed is not None and managed.on else set()


def gone( store: Store , user_id: int , videos: Iterable[ str ] ) -> set[ str ]:
    """Videos that were deleted or made private. A private one on the
    person's own channel is still theirs to see."""
    account = youtube_accounts.get_account( store , user_id )
    own = account.channel_id if account else ""
    return { video for video , row in Catalog( store ).videos( videos ).items() if ( row[ "gone_at" ] or row[ "title" ] in GONE_TITLES ) and ( not own or row[ "channel_id" ] != own ) }


def _remove( playlist: owned.Playlist , items: Iterable[ Item ] ) -> list[ Step ]:
    return [ { "do": "remove" , "playlist": playlist.id , "item": item[ "item" ] , "video": item[ "video" ] } for item in items ]


def picked( playlist: owned.Playlist , entries: Sequence[ str ] ) -> list[ Item ]:
    """The entries asked for, in the playlist's order."""
    wanted = set( entries )
    return [ item for item in playlist.items if item[ "item" ] in wanted ]


def add( store: Store , playlist: owned.Playlist , videos: Sequence[ str ] , top: bool ) -> list[ Step ]:
    here = { item[ "video" ] for item in playlist.items }
    wanted = [ video for video in dict.fromkeys( videos ) if video not in here ]
    if not top:
        return [ { "do": "add" , "playlist": playlist.id , "video": video } for video in wanted ]
    # Below what a refresh keeps on top. The last goes in first, so that each
    # one after it lands above.
    at = planner.top( playlist.items , pinned_of( store , playlist ) )
    after = playlist.items[ at - 1 ][ "item" ] if at else ""
    return [ { "do": "add" , "playlist": playlist.id , "video": video , "after": after } for video in reversed( wanted ) ]


def in_order( store: Store , playlist: owned.Playlist , videos: Sequence[ str ] ) -> tuple[ list[ Step ] , list[ str ] ]:
    """Each video where it belongs in the order the playlist is in, and those
    with no such place. What a refresh keeps on top stays there."""
    here = { item[ "video" ] for item in playlist.items }
    wanted = [ video for video in dict.fromkeys( videos ) if video not in here ]
    start = planner.top( playlist.items , pinned_of( store , playlist ) )
    known = Catalog( store ).videos( [ *here , *wanted ] )
    entries = [ ( item , known.get( item[ "video" ] ) or {} ) for item in playlist.items[ start: ] ]
    found = order.find( entries )
    if found is None:
        return [] , wanted
    now = { "added": utc_now().strftime( "%Y-%m-%dT%H:%M:%SZ" ) }
    places = { video: order.place( entries , found , ( now , known.get( video ) or {} ) ) for video in wanted }
    key = order.KEYS[ found.by ]
    placed = sorted( ( video for video in wanted if places[ video ] is not None ) , key=lambda video: key( now , known[ video ] if video in known else {} ) , reverse=found.descending )
    steps: list[ Step ] = []
    # Those for the same spot: the last goes in first, as in add.
    for video in reversed( placed ):
        at = start + ( places[ video ] or 0 )
        steps.append( { "do": "add" , "playlist": playlist.id , "video": video , "after": playlist.items[ at - 1 ][ "item" ] if at else "" } )
    return steps , [ video for video in wanted if places[ video ] is None ]


def remove( playlist: owned.Playlist , entries: Sequence[ str ] ) -> list[ Step ]:
    return _remove( playlist , picked( playlist , entries ) )


def staying( places: Sequence[ int ] ) -> set[ int ]:
    """Which of these are in the longest run that is in order already."""
    tails: list[ int ] = []
    holders: list[ int ] = []
    before = [ -1 ] * len( places )
    for n , place in enumerate( places ):
        at = bisect_left( tails , place )
        before[ n ] = holders[ at - 1 ] if at else -1
        if at == len( tails ):
            tails.append( place )
            holders.append( n )
        else:
            tails[ at ] , holders[ at ] = place , n
    stays: set[ int ] = set()
    n = holders[ -1 ] if holders else -1
    while n >= 0:
        stays.add( n )
        n = before[ n ]
    return stays


def arrange( playlist: owned.Playlist , wanted: Sequence[ Item ] , start: int ) -> list[ Step ]:
    """The fewest moves that put the entries from start on in this order: the
    longest run already in order stays, and the others go into it."""
    now = { item[ "item" ]: n for n , item in enumerate( playlist.items ) }
    places = [ now[ item[ "item" ] ] for item in wanted ]
    stays = staying( places )
    steps: list[ Step ] = []
    after = playlist.items[ start - 1 ][ "item" ] if start else ""
    for n , item in enumerate( wanted ):
        if n not in stays:
            steps.append( { "do": "move" , "playlist": playlist.id , "item": item[ "item" ] , "video": item[ "video" ] , "after": after } )
        after = item[ "item" ]
    return steps


def move( playlist: owned.Playlist , entries: Sequence[ str ] , after: str ) -> list[ Step ]:
    """These entries together, below after ("" is the top)."""
    moving = picked( playlist , entries )
    ids = { item[ "item" ] for item in moving }
    rest = [ item for item in playlist.items if item[ "item" ] not in ids ]
    at = 0 if after == "" else next( n for n , item in enumerate( rest ) if item[ "item" ] == after ) + 1
    return arrange( playlist , [ *rest[ :at ] , *moving , *rest[ at: ] ] , 0 )


def sort( store: Store , playlist: owned.Playlist , by: str , descending: bool , seed: int = 0 ) -> list[ Step ]:
    """What a refresh keeps on top stays there."""
    start = planner.top( playlist.items , pinned_of( store , playlist ) )
    items = playlist.items[ start: ]
    if by == "random":
        wanted = list( items )
        random.Random( seed ).shuffle( wanted )
        return arrange( playlist , wanted , start )
    if by == "reverse":
        return arrange( playlist , items[ ::-1 ] , start )
    known = Catalog( store ).videos( item[ "video" ] for item in items )
    seen = watched.of_videos( store , playlist.user_id , [ item[ "video" ] for item in items ] ) if by == "watched" else {}
    keys: dict[ str , Callable[ [ Item , Mapping[ str , Any ] ] , Any ] ] = {
        **order.KEYS ,
        "watched": lambda item , _: percent_of( seen.get( item[ "video" ] ) ) ,
    }
    keyed = [ ( keys[ by ]( item , known.get( item[ "video" ] ) or {} ) , item ) for item in items ]
    # What has no value to sort by goes last, whichever way it runs.
    known_ones = sorted( ( pair for pair in keyed if pair[ 0 ] is not None ) , key=lambda pair: pair[ 0 ] , reverse=descending )
    return arrange( playlist , [ *( item for _ , item in known_ones ) , *( item for key , item in keyed if key is None ) ] , start )


def tidy( store: Store , playlist: owned.Playlist , what: Sequence[ str ] , percent: int , days: int ) -> tuple[ list[ Step ] , dict[ str , str ] ]:
    """What to take out, and why, by entry. Pinned videos stay, but a second
    copy of one goes."""
    pinned = pinned_of( store , playlist )
    videos = [ item[ "video" ] for item in playlist.items ]
    known = Catalog( store ).videos( videos )
    missing = gone( store , playlist.user_id , videos ) if "gone" in what else set()
    seen = watched.of_videos( store , playlist.user_id , videos ) if "watched" in what else {}
    oldest = ( utc_now() - timedelta( days=days ) ).strftime( "%Y-%m-%dT%H:%M:%SZ" )
    why: dict[ str , str ] = {}
    had: set[ str ] = set()
    for item in playlist.items:
        video , copy = item[ "video" ] , item[ "video" ] in had
        had.add( video )
        if "duplicates" in what and copy:
            why[ item[ "item" ] ] = "duplicates"
        elif video in pinned:
            continue
        elif video in missing:
            why[ item[ "item" ] ] = "gone"
        elif "watched" in what and percent_of( seen.get( video ) ) >= percent:
            why[ item[ "item" ] ] = "watched"
        elif "shorts" in what and ( known.get( video ) or {} ).get( "kind" ) == KIND_SHORT:
            why[ item[ "item" ] ] = "shorts"
        elif "old" in what and item.get( "added" ) and item[ "added" ] < oldest:
            why[ item[ "item" ] ] = "old"
    return _remove( playlist , picked( playlist , list( why ) ) ) , why


def create( title: str , description: str , privacy: str , videos: Sequence[ str ] = () ) -> list[ Step ]:
    return [
        { "do": "create" , "title": title , "description": description , "privacy": privacy } ,
        *( { "do": "add" , "playlist": 0 , "video": video , "needs": 0 } for video in dict.fromkeys( videos ) ) ,
    ]


def send( source: owned.Playlist , items: Sequence[ Item ] , target: owned.Playlist | None , title: str , keep: bool , privacy: str = "private" , start: int = 0 , have: set[ str ] | None = None ) -> list[ Step ]:
    """Copy entries to another playlist, or move them (keep off): each leaves
    only once it is in the other. No target makes a new one, called title.
    start is how many steps come before these; have is what the target holds,
    and grows."""
    have = have if have is not None else { item[ "video" ] for item in target.items } if target else set()
    steps: list[ Step ] = []
    first = start
    where: str | int = target.id if target else start
    if target is None:
        steps.extend( create( title , "" , privacy ) )
    for item in items:
        needs = first if target is None else None
        if item[ "video" ] not in have:
            have.add( item[ "video" ] )
            steps.append( { "do": "add" , "playlist": where , "video": item[ "video" ] , **( { "needs": needs } if needs is not None else {} ) } )
            needs = start + len( steps ) - 1
        if not keep:
            steps.extend( { **step , **( { "needs": needs } if needs is not None else {} ) } for step in _remove( source , [ item ] ) )
    return steps


def merge( store: Store , sources: Sequence[ owned.Playlist ] , target: owned.Playlist | None , title: str , privacy: str , delete: bool ) -> list[ Step ]:
    """Everything in sources, once each. A video that is gone is left behind.
    A source is deleted only after every video has arrived."""
    steps: list[ Step ] = [] if target else create( title , "" , privacy )
    where: str | int = target.id if target else 0
    have = { item[ "video" ] for item in target.items } if target else set()
    missing = gone( store , sources[ 0 ].user_id , { item[ "video" ] for source in sources for item in source.items } )
    for source in sources:
        for item in source.items:
            if item[ "video" ] not in have and item[ "video" ] not in missing:
                have.add( item[ "video" ] )
                steps.append( { "do": "add" , "playlist": where , "video": item[ "video" ] , **( {} if target else { "needs": 0 } ) } )
    if delete:
        steps.extend( { "do": "delete" , "playlist": source.id , "needs": "all" } for source in sources )
    return steps


def split( store: Store , playlist: owned.Playlist , by: str , size: int , keep: bool ) -> list[ Step ]:
    """Into new playlists: parts of size videos in order, or one for every
    channel with at least size videos."""
    missing = gone( store , playlist.user_id , [ item[ "video" ] for item in playlist.items ] )
    items = [ item for item in playlist.items if item[ "video" ] not in missing ]
    groups: list[ tuple[ str , list[ Item ] ] ] = []
    if by == "size":
        # Taken out of the playlist, the first part can stay where it is.
        parts = [ items[ start:start + size ] for start in range( 0 , len( items ) , size ) ]
        groups = [ ( f"{playlist.title} {n}" , part ) for n , part in enumerate( parts , 1 ) if keep or n > 1 ]
    else:
        known = Catalog( store ).videos( item[ "video" ] for item in items )
        name = { item[ "item" ]: ( known.get( item[ "video" ] ) or {} ).get( "channel_title" ) or "" for item in items }
        counts = Counter( name.values() )
        groups = [ ( f"{playlist.title} - {channel}" , [ item for item in items if name[ item[ "item" ] ] == channel ] ) for channel , count in counts.most_common() if channel and count >= size ]
    steps: list[ Step ] = []
    for title , part in groups:
        steps.extend( send( playlist , part , None , title[ :150 ] , keep , playlist.privacy , start=len( steps ) ) )
    return steps

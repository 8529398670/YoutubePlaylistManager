"""The app's own playlists, one encrypted record per list with its items in
order. An item is a YouTube video or a direct https link to a sound or video
file.

What leaves a list by itself is set by the list's kind, and by an item's own
stays where that is set:

- daily: a batch goes in each day, and the one before leaves then. What is not
  part of a batch is a keeper.
- watch: each item leaves once it was watched.
- keep: nothing leaves.

What left stays in the record for a while (gone), so it can be put back. A
video that leaves keeps its history and its place (app/library/places.py).
"""
from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass , field , fields , replace
from datetime import datetime , timedelta
from typing import Any , Callable , Iterable , Iterator , Sequence
from urllib.parse import unquote , urlsplit
from zoneinfo import ZoneInfo , available_timezones

from app.core.db import BUCKET_LISTS , BUCKET_LISTS_STATE , BUCKET_SCHEDULES , BUCKET_USERS , Record , Store , Transaction
from app.models import from_iso , to_iso , utc_now

KIND_DAILY = "daily"
KIND_WATCH = "watch"
KIND_KEEP = "keep"
KINDS = ( KIND_DAILY , KIND_WATCH , KIND_KEEP )

# How long an item stays. "" is whatever its list's kind says.
STAYS_KEEP = "keep"
STAYS_WATCHED = "watched"
STAYS_TODAY = "today"
STAYS = ( "" , STAYS_KEEP , STAYS_WATCHED , STAYS_TODAY )

GONE_BATCH = "batch"
GONE_WATCHED = "watched"
GONE_DAY = "day"
GONE_HAND = "hand"
GONE_SKIPPED = "skipped"
# Removed on YouTube, from a playlist kept in sync.
GONE_YOUTUBE = "youtube"

MAX_LISTS = 200
MAX_SCHEDULES = 50
MAX_ITEMS = 5000
MAX_GONE = 300
KEEP_DELETED = timedelta( days=30 )

SLUG = re.compile( r"^[a-z0-9]+(?:-[a-z0-9]+)*$" )
MAX_SLUG = 60
VIDEO_ID = re.compile( r"^[A-Za-z0-9_-]{11}$" )
YOUTUBE_HOSTS = frozenset( { "youtube.com" , "www.youtube.com" , "m.youtube.com" , "music.youtube.com" , "youtu.be" , "www.youtube-nocookie.com" } )
YOUTUBE_LINK = re.compile( r"(?:[?&]v=|youtu\.be/|/shorts/|/live/|/embed/)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])" )
# A direct link's id: it goes wherever a YouTube id does, so a link has a
# place, a history and progress like any video. The same link is the same id.
LINK_ID = re.compile( r"^f-[0-9a-f]{16}$" )

Item = dict[ str , Any ]

# How an item plays: limit is how many seconds it plays before the next one is
# on, start_at where it begins the first time, and it is played only from
# from_time to to_time ("21:00"), when those are set. With an end_at only that
# part of it plays, from start_at every time.
TIMING: dict[ str , Any ] = { "limit": 0 , "start_at": 0 , "end_at": 0 , "from_time": "" , "to_time": "" }
# What an item from before has none of. queued: put in by hand to play soon.
# why: the reason a mix chose it, {} when no mix did (app/mixes/build.py).
LATER: dict[ str , Any ] = { **TIMING , "queued": False , "why": {} }


class ListError( ValueError ):
    """What was asked cannot be done, in words for the person."""


@dataclass
class OwnList:
    id: str
    user_id: int
    name: str
    slug: str
    kind: str = KIND_KEEP
    # In order: { id , video , url , title , channel , duration , stays ,
    # batch , day , added_at , and LATER }. day is the person's own day it went
    # in, and batch whether it came as part of that day's batch.
    items: list[ Item ] = field( default_factory=list )
    # The item playing, or played last. "" is the first.
    current: str = ""
    # How much has to be played for it to count as watched, in percent.
    percent: int = 90
    # In a daily list: whether today's videos also leave once watched.
    clear_watched: bool = False
    # Whether the player locks once this list plays, against a slip of the
    # finger.
    lock: bool = False
    # The player's settings while this list plays, where they are not the
    # person's own (app/library/player.py).
    player: dict[ str , str ] = field( default_factory=dict )
    # A YouTube playlist whose new videos go in here too, and its entries that
    # were seen already.
    follow: str = ""
    followed: list[ str ] = field( default_factory=list )
    # The YouTube playlist it is kept in sync with, {} for none. It is that or
    # follow, not both. See app/lists/linking.py.
    link: dict[ str , Any ] = field( default_factory=dict )
    # How the app fills this list by itself, {} when it does not. See
    # app/mixes/recipe.py.
    mix: dict[ str , Any ] = field( default_factory=dict )
    # Newest last: { item , why , at , before }.
    gone: list[ dict[ str , Any ] ] = field( default_factory=list )
    # Playlists queued behind this one, { id , list }, and the one of them that
    # plays now in its place, { id , list , touched , last }, or {}. See
    # app/lists/schedules.py.
    waiting: list[ dict[ str , str ] ] = field( default_factory=list )
    away: dict[ str , Any ] = field( default_factory=dict )
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def to_record( self ) -> Record:
        return { **{ each.name: getattr( self , each.name ) for each in fields( self ) } , **{ name: to_iso( getattr( self , name ) ) for name in TIMES } }

    @classmethod
    def from_record( cls , record: Record ) -> "OwnList":
        known = { each.name for each in fields( cls ) }
        found = cls( **{ **{ name: value for name , value in record.items() if name in known } , **{ name: from_iso( record.get( name ) ) for name in TIMES } } )
        found.items = [ { **LATER , **each } for each in found.items ]
        found.gone = [ { **each , "item": { **LATER , **each[ "item" ] } } for each in found.gone ]
        return found

    def index( self , item_id: str ) -> int:
        return next( ( at for at , each in enumerate( self.items ) if each[ "id" ] == item_id ) , -1 )

    def leaves( self , item: Item ) -> str:
        """STAYS_KEEP, STAYS_WATCHED or STAYS_TODAY."""
        if item[ "stays" ]:
            return str( item[ "stays" ] )
        if self.kind == KIND_WATCH:
            return STAYS_WATCHED
        return STAYS_TODAY if self.kind == KIND_DAILY and item[ "batch" ] else STAYS_KEEP

    def take_out( self , ids: Iterable[ str ] , why: str ) -> list[ Item ]:
        """What was taken out. The current item passes to the next one left."""
        wanted = set( ids )
        taken = [ each for each in self.items if each[ "id" ] in wanted ]
        if not taken:
            return []
        at , now = self.index( self.current ) , to_iso( utc_now() )
        if self.current in wanted:
            self.current = next( ( each[ "id" ] for each in self.items[ at + 1: ] if each[ "id" ] not in wanted ) , "" )
        # Each remembers what came after it, to go back to the same spot.
        following = ""
        notes = []
        for each in reversed( self.items ):
            if each[ "id" ] in wanted:
                notes.append( { "item": each , "why": why , "at": now , "before": following } )
            following = each[ "id" ]
        self.gone = [ *self.gone , *reversed( notes ) ][ -MAX_GONE: ]
        self.items = [ each for each in self.items if each[ "id" ] not in wanted ]
        return taken

    def put_back( self , ids: Iterable[ str ] ) -> int:
        wanted = set( ids )
        # The last one first, so the one it stood before is there again.
        back = [ each for each in reversed( self.gone ) if each[ "item" ][ "id" ] in wanted and self.index( each[ "item" ][ "id" ] ) < 0 ]
        for each in back:
            at = self.index( each[ "before" ] )
            self.items.insert( at if at >= 0 else len( self.items ) , each[ "item" ] )
        self.gone = [ each for each in self.gone if each[ "item" ][ "id" ] not in wanted ]
        return len( back )

    def put_in( self , items: Sequence[ Item ] , where: str = "" ) -> None:
        """where: "top", "next" (after the current one), "queue" (after what is
        queued behind the current one), or the end."""
        if len( self.items ) + len( items ) > MAX_ITEMS:
            raise ListError( f"a playlist holds at most {MAX_ITEMS} videos" )
        after = self.index( self.current ) + 1
        # Where nothing has played yet, the first is the one that is on.
        if not self.current and self.items:
            after = 1
        at = { "top": 0 , "next": after , "queue": after }.get( where , len( self.items ) )
        while where == "queue" and at < len( self.items ) and self.items[ at ][ "queued" ]:
            at += 1
        self.items[ at:at ] = items

    def move( self , ids: Sequence[ str ] , after: str ) -> None:
        moving = [ each for each in self.items if each[ "id" ] in set( ids ) ]
        rest = [ each for each in self.items if each not in moving ]
        at = next( ( n + 1 for n , each in enumerate( rest ) if each[ "id" ] == after ) , 0 )
        self.items = [ *rest[ :at ] , *moving , *rest[ at: ] ]

    def old_batch( self , today: str ) -> list[ str ]:
        """What leaves when today's batch goes in."""
        return [ each[ "id" ] for each in self.items if each[ "batch" ] and each[ "day" ] < today and self.leaves( each ) == STAYS_TODAY ]


TIMES = ( "created_at" , "updated_at" , "deleted_at" )


@dataclass
class State:
    """What the app keeps for a person's lists as a whole."""

    user_id: int
    # Whether Now Playing was brought in from YouTube, which happens once.
    started: bool = False
    # Whether the mixes were made, which happens once too.
    mixed: bool = False
    timezone: str = "UTC"


def state_tx( tx: Transaction , user_id: int ) -> State:
    record = tx.get( BUCKET_LISTS_STATE , user_id ) or {}
    known = { each.name for each in fields( State ) }
    return State( **{ "user_id": user_id , **{ name: value for name , value in record.items() if name in known } } )


def save_state_tx( tx: Transaction , state: State ) -> None:
    tx.put( BUCKET_LISTS_STATE , state.user_id , { each.name: getattr( state , each.name ) for each in fields( state ) } )


def set_timezone( store: Store , user_id: int , timezone: str ) -> None:
    if timezone not in available_timezones():
        raise ListError( "timezone must be one like America/New_York" )
    with store.transaction() as tx:
        state = state_tx( tx , user_id )
        if state.timezone != timezone:
            save_state_tx( tx , replace( state , timezone=timezone ) )


def today_tx( tx: Transaction , user_id: int , now: datetime | None = None ) -> str:
    """The person's own day, as 2026-12-31."""
    return ( now or utc_now() ).astimezone( ZoneInfo( state_tx( tx , user_id ).timezone ) ).strftime( "%Y-%m-%d" )


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------


def link_id( url: str ) -> str:
    return "f-" + hashlib.blake2b( url.encode() , digest_size=8 ).hexdigest()


def is_link( video_id: str ) -> bool:
    return bool( LINK_ID.match( video_id ) )


def read_link( link: str ) -> tuple[ str , str , str ]:
    """(video id, url, title) of a pasted link or a bare YouTube id. url is ""
    for YouTube, and the title is only a guess from the address."""
    link = link.strip()
    if VIDEO_ID.match( link ):
        return link , "" , ""
    try:
        parts = urlsplit( link )
        host , _ = ( parts.hostname or "" ).lower() , parts.port
    except ValueError:
        raise ListError( f"that is not a link: {link[ :200 ]}" ) from None
    if host in YOUTUBE_HOSTS:
        found = YOUTUBE_LINK.search( link )
        if found is None:
            raise ListError( f"that is not a link to a YouTube video: {link[ :200 ]}" )
        return found.group( 1 ) , "" , ""
    if parts.scheme == "http" and host:
        raise ListError( f"the link must start with https, or browsers will not play it here: {link[ :200 ]}" )
    if parts.scheme != "https" or not host or len( link ) > 2000 or re.search( r"[\s\x00-\x1f]" , link ):
        raise ListError( f"that is not a link: {link[ :200 ]}" )
    if parts.username is not None or parts.password is not None:
        raise ListError( "a link must not hold a name and password" )
    return link_id( link ) , link , unquote( parts.path.rstrip( "/" ).rpartition( "/" )[ 2 ] )[ :300 ] or host


def new_item( video: str , url: str = "" , title: str = "" , channel: str = "" , duration: int = 0 , stays: str = "" , batch: bool = False , day: str = "" ) -> Item:
    return {
        "id": secrets.token_hex( 6 ) , "video": video , "url": url , "title": title[ :300 ] , "channel": channel[ :300 ] , "duration": duration ,
        "stays": stays , "batch": batch , "day": day , "added_at": to_iso( utc_now() ) , **LATER ,
    }


# ---------------------------------------------------------------------------
# Lists
# ---------------------------------------------------------------------------


def _key( user_id: int , list_id: str ) -> str:
    return f"{user_id}:{list_id}"


def _mine( rows: Iterable[ tuple[ Any , Record ] ] , user_id: int ) -> list[ OwnList ]:
    return [ OwnList.from_record( record ) for _ , record in rows if record[ "user_id" ] == user_id and not record.get( "deleted_at" ) ]


def mine_tx( tx: Transaction , user_id: int ) -> list[ OwnList ]:
    return _mine( tx.all( BUCKET_LISTS ) , user_id )


def slugs_tx( tx: Transaction , user_id: int , but: str = "" ) -> list[ str ]:
    """The addresses a person's playlists and schedules have. but: the id of
    one to leave out."""
    return [ record[ "slug" ] for bucket in ( BUCKET_LISTS , BUCKET_SCHEDULES ) for _ , record in tx.all( bucket ) if record[ "user_id" ] == user_id and not record.get( "deleted_at" ) and record[ "id" ] != but ]


def of_person( store: Store , user_id: int ) -> list[ OwnList ]:
    return sorted( _mine( store.all( BUCKET_LISTS ) , user_id ) , key=lambda each: each.name.lower() )


def links( store: Store , user_id: int , videos: Iterable[ str ] ) -> dict[ str , str ]:
    """The addresses of those that are direct links, as far as a playlist
    remembers them."""
    wanted = { each for each in videos if is_link( each ) }
    if not wanted:
        return {}
    return { item[ "video" ]: item[ "url" ] for found in of_person( store , user_id ) for item in [ *( each[ "item" ] for each in found.gone ) , *found.items ] if item[ "video" ] in wanted }


def _pick( found: list[ OwnList ] , name: str ) -> OwnList | None:
    return next( ( each for each in found if each.id == name ) , None ) or next( ( each for each in found if each.slug == name ) , None )


def called( store: Store , user_id: int , name: str ) -> OwnList | None:
    """The list with this id or address."""
    return _pick( of_person( store , user_id ) , name )


def save_tx( tx: Transaction , found: OwnList ) -> None:
    found.updated_at = utc_now()
    tx.put( BUCKET_LISTS , _key( found.user_id , found.id ) , found.to_record() )


def change( store: Store , user_id: int , name: str , work: Callable[ [ Transaction , OwnList ] , Any ] ) -> tuple[ OwnList , Any ] | None:
    """Runs work on the list in one transaction and saves it. None when there
    is no such list."""
    with store.transaction() as tx:
        found = _pick( _mine( tx.all( BUCKET_LISTS ) , user_id ) , name )
        if found is None:
            return None
        answer = work( tx , found )
        save_tx( tx , found )
        return found , answer


def slug_of( name: str ) -> str:
    return re.sub( r"[^a-z0-9]+" , "-" , name.lower() ).strip( "-" )[ :MAX_SLUG ].strip( "-" ) or "list"


def free_slug( taken: Iterable[ str ] , name: str ) -> str:
    slug , used = slug_of( name ) , set( taken )
    if slug not in used:
        return slug
    return next( each for each in ( f"{slug}-{n}" for n in range( 2 , MAX_LISTS + MAX_SCHEDULES + 3 ) ) if each not in used )


def check_slug( slug: str , taken: Iterable[ str ] ) -> None:
    if len( slug ) > MAX_SLUG or not SLUG.match( slug ):
        raise ListError( "an address has only small letters, numbers and single dashes, like sleep-mix" )
    if slug in taken:
        raise ListError( "another playlist or schedule has that address" )


def set_slug_tx( tx: Transaction , found: OwnList , slug: str ) -> None:
    check_slug( slug , slugs_tx( tx , found.user_id , but=found.id ) )
    found.slug = slug


def create_tx( tx: Transaction , user_id: int , name: str , kind: str , items: Sequence[ Item ] = () , slug: str = "" , **more: Any ) -> OwnList:
    mine = _mine( tx.all( BUCKET_LISTS ) , user_id )
    if len( mine ) >= MAX_LISTS:
        raise ListError( f"at most {MAX_LISTS} playlists" )
    made = OwnList( id=secrets.token_hex( 6 ) , user_id=user_id , name=name , slug=free_slug( slugs_tx( tx , user_id ) , name ) , kind=kind , created_at=utc_now() , **more )
    if slug:
        set_slug_tx( tx , made , slug )
    made.put_in( items )
    save_tx( tx , made )
    return made


def delete( store: Store , user_id: int , name: str ) -> OwnList | None:
    """Kept for KEEP_DELETED, so it can be brought back."""
    def work( _: Transaction , found: OwnList ) -> None:
        found.deleted_at = utc_now()

    done = change( store , user_id , name , work )
    return done[ 0 ] if done else None


def undelete( store: Store , user_id: int , list_id: str ) -> OwnList | None:
    with store.transaction() as tx:
        record = tx.get( BUCKET_LISTS , _key( user_id , list_id ) )
        if record is None:
            return None
        found = OwnList.from_record( record )
        found.deleted_at = None
        # Its address may have been given to another one meanwhile.
        others = slugs_tx( tx , user_id , but=list_id )
        if found.slug in others:
            found.slug = free_slug( others , found.slug )
        save_tx( tx , found )
        return found


def everyone( store: Store ) -> Iterator[ OwnList ]:
    for _ , record in store.all( BUCKET_LISTS ):
        if not record.get( "deleted_at" ):
            yield OwnList.from_record( record )


def sweep( store: Store ) -> int:
    """Drop lists deleted long ago, and what belongs to accounts that no
    longer exist."""
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    before = to_iso( utc_now() - KEEP_DELETED ) or ""

    def over( record: Record ) -> bool:
        return record[ "user_id" ] not in people or bool( record.get( "deleted_at" ) and record[ "deleted_at" ] < before )

    removed = 0
    if any( over( record ) for _ , record in store.all( BUCKET_LISTS ) ):
        removed += store.delete_where( BUCKET_LISTS , lambda _ , record: over( record ) )
    if any( record[ "user_id" ] not in people for _ , record in store.all( BUCKET_LISTS_STATE ) ):
        removed += store.delete_where( BUCKET_LISTS_STATE , lambda _ , record: record[ "user_id" ] not in people )
    return removed

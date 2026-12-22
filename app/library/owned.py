"""What belongs to one person: their subscriptions (one record per account)
and their playlists (one record each, its videos in order). Private, so it is
in the encrypted store rather than the catalog."""
from __future__ import annotations

import re
import threading
import time
from collections import Counter
from dataclasses import dataclass , field
from datetime import datetime
from typing import Any

from app.core.db import BUCKET_YT_PLAYLISTS , BUCKET_YT_SUBSCRIPTIONS , Record , Store , Transaction
from app.models import from_iso , to_iso , utc_now


# A sync reads a playlist from YouTube and then saves it; a refresh changes it
# in both places. Each holds this while it does, so neither undoes the other.
_changing: dict[ tuple[ str , int ] , threading.Lock ] = {}
_changing_lock = threading.Lock()


def changing( store: Store , user_id: int ) -> threading.Lock:
    with _changing_lock:
        return _changing.setdefault( ( store.scope , user_id ) , threading.Lock() )


# What the app has just changed on YouTube, by playlist id (or SUBSCRIPTIONS).
# YouTube's lists can be some seconds behind its own changes, so a sync that
# started before one, or right after, leaves that part for next time.
SUBSCRIPTIONS = "subscriptions"
SETTLE_SECONDS = 120.0
_touched: dict[ tuple[ str , int , str ] , float ] = {}


def touch( store: Store , user_id: int , what: str ) -> None:
    with _changing_lock:
        _touched[ ( store.scope , user_id , what ) ] = time.monotonic()


def touched( store: Store , user_id: int , since: float ) -> set[ str ]:
    """What was changed after since (time.monotonic), or shortly before it."""
    with _changing_lock:
        return { what for ( scope , person , what ) , at in _touched.items() if ( scope , person ) == ( store.scope , user_id ) and at > since - SETTLE_SECONDS }


def recently( store: Store , user_id: int , what: str , seconds: float = 30.0 ) -> bool:
    """The app changed it a moment ago, so what is held here is newer than
    what YouTube may answer."""
    with _changing_lock:
        at = _touched.get( ( store.scope , user_id , what ) )
    return at is not None and time.monotonic() - at < seconds


def subscriptions( store: Store , user_id: int ) -> dict[ str , dict[ str , Any ] ]:
    """By channel id: {"id": the subscription's own id, "since": when}."""
    return ( store.get( BUCKET_YT_SUBSCRIPTIONS , user_id ) or {} ).get( "channels" , {} )


def set_subscriptions( store: Store , user_id: int , channels: dict[ str , dict[ str , Any ] ] ) -> None:
    store.put( BUCKET_YT_SUBSCRIPTIONS , user_id , { "user_id": user_id , "channels": channels , "synced_at": to_iso( utc_now() ) } )


@dataclass
class Playlist:
    id: str
    user_id: int
    title: str
    description: str = ""
    privacy: str = "private"
    thumbnail: str = ""
    # In order: {"item": the entry's own id, "video": id, "added": when}.
    items: list[ dict[ str , Any ] ] = field( default_factory=list )
    synced_at: datetime | None = None

    def to_record( self ) -> Record:
        return {
            "id": self.id , "user_id": self.user_id , "title": self.title , "description": self.description ,
            "privacy": self.privacy , "thumbnail": self.thumbnail , "items": self.items , "synced_at": to_iso( self.synced_at ) ,
        }

    @classmethod
    def from_record( cls , record: Record ) -> "Playlist":
        return cls(
            id=record[ "id" ] , user_id=record[ "user_id" ] , title=record.get( "title" , "" ) , description=record.get( "description" , "" ) ,
            privacy=record.get( "privacy" , "private" ) , thumbnail=record.get( "thumbnail" , "" ) , items=record.get( "items" , [] ) ,
            synced_at=from_iso( record.get( "synced_at" ) ) ,
        )


def _key( user_id: int , playlist_id: str ) -> str:
    return f"{user_id}:{playlist_id}"


def playlists( store: Store , user_id: int ) -> list[ Playlist ]:
    found = [ Playlist.from_record( record ) for _ , record in store.all( BUCKET_YT_PLAYLISTS ) if record[ "user_id" ] == user_id ]
    return sorted( found , key=lambda playlist: playlist.title.lower() )


def playlist( store: Store , user_id: int , playlist_id: str ) -> Playlist | None:
    record = store.get( BUCKET_YT_PLAYLISTS , _key( user_id , playlist_id ) )
    return None if record is None else Playlist.from_record( record )


def slugs( found: list[ Playlist ] ) -> dict[ str , str ]:
    """Each playlist's name in a web address, by its id: "Road Trip!" is
    road-trip. Two that would share one both get their id on the end, so an
    address never opens the wrong one, and a title with no letters or digits
    is its id alone."""
    plain = { each.id: re.sub( r"[\W_]+" , "-" , each.title.lower() ).strip( "-" ) for each in found }
    shared = Counter( plain.values() )
    return { key: slug if slug and shared[ slug ] == 1 else f"{slug}-{key}".lstrip( "-" ) for key , slug in plain.items() }


def playlist_called( store: Store , user_id: int , name: str ) -> tuple[ Playlist , str ] | None:
    """The playlist with this id or slug, and its slug."""
    found = playlists( store , user_id )
    by_id = slugs( found )
    for wanted in ( lambda each: each.id == name , lambda each: by_id[ each.id ] == name ):
        for each in found:
            if wanted( each ):
                return each , by_id[ each.id ]
    return None


def save_playlist( store: Store , found: Playlist ) -> None:
    store.put( BUCKET_YT_PLAYLISTS , _key( found.user_id , found.id ) , found.to_record() )


def drop_playlist( store: Store , user_id: int , playlist_id: str ) -> None:
    store.delete( BUCKET_YT_PLAYLISTS , _key( user_id , playlist_id ) )


def keep_only( store: Store , user_id: int , ids: set[ str ] ) -> int:
    """Drop the playlists YouTube no longer lists."""
    return store.delete_where( BUCKET_YT_PLAYLISTS , lambda _ , record: record[ "user_id" ] == user_id and record[ "id" ] not in ids )


def forget_tx( tx: Transaction , user_id: int ) -> None:
    tx.delete( BUCKET_YT_SUBSCRIPTIONS , user_id )
    tx.delete_where( BUCKET_YT_PLAYLISTS , lambda _ , record: record[ "user_id" ] == user_id )

"""What belongs to one person: their subscriptions (one record per account)
and their playlists (one record each, its videos in order). Private, so it is
in the encrypted store rather than the catalog."""
from __future__ import annotations

from dataclasses import dataclass , field
from datetime import datetime
from typing import Any

from app.core.db import BUCKET_YT_PLAYLISTS , BUCKET_YT_SUBSCRIPTIONS , Record , Store , Transaction
from app.models import from_iso , to_iso , utc_now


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


def save_playlist( store: Store , found: Playlist ) -> None:
    store.put( BUCKET_YT_PLAYLISTS , _key( found.user_id , found.id ) , found.to_record() )


def keep_only( store: Store , user_id: int , ids: set[ str ] ) -> int:
    """Drop the playlists YouTube no longer lists."""
    return store.delete_where( BUCKET_YT_PLAYLISTS , lambda _ , record: record[ "user_id" ] == user_id and record[ "id" ] not in ids )


def forget_tx( tx: Transaction , user_id: int ) -> None:
    tx.delete( BUCKET_YT_SUBSCRIPTIONS , user_id )
    tx.delete_where( BUCKET_YT_PLAYLISTS , lambda _ , record: record[ "user_id" ] == user_id )

"""The log of what the app changed in a playlist: one record per refresh, or
per video added by hand, with enough in it to put everything back."""
from __future__ import annotations

from dataclasses import dataclass , field
from datetime import datetime , timedelta
from typing import Any , Callable

from app.core import encryption
from app.core.db import BUCKET_YT_RUNS , Record , Store , Transaction
from app.models import from_iso , to_iso , utc_now

KIND_REFRESH = "refresh"
KIND_HAND = "hand"
KEEP = timedelta( days=90 )


@dataclass
class Run:
    id: str
    user_id: int
    playlist_id: str
    kind: str
    at: datetime
    # In the order made: { do: "add" | "remove" , video , title , item , position , reason , undone }.
    # lost is why YouTube would not take one back when it was undone.
    # Titles are kept, since a homepage video is not in the shared catalog.
    changes: list[ dict[ str , Any ] ] = field( default_factory=list )
    # Changes YouTube refused, and how many were left for another day.
    refused: list[ dict[ str , Any ] ] = field( default_factory=list )
    left: int = 0
    # The change being made: kept when YouTube gave no answer or the server
    # stopped, until the playlist is read again and shows whether it happened.
    pending: dict[ str , Any ] | None = None
    undo_wanted: bool = False
    undone_at: datetime | None = None

    def to_record( self ) -> Record:
        return { **self.__dict__ , "at": to_iso( self.at ) , "undone_at": to_iso( self.undone_at ) }

    @classmethod
    def from_record( cls , record: Record ) -> "Run":
        return cls( **{ **record , "at": from_iso( record[ "at" ] ) , "undone_at": from_iso( record.get( "undone_at" ) ) } )


def new( user_id: int , playlist_id: str , kind: str ) -> Run:
    return Run( encryption.url_token( 12 ) , user_id , playlist_id , kind , utc_now() )


def save( store: Store , run: Run ) -> None:
    """All but undo_wanted, which someone can set while a refresh still writes
    its log: only update changes that."""
    with store.transaction() as tx:
        before = tx.get( BUCKET_YT_RUNS , run.id )
        if before is not None:
            run.undo_wanted = bool( before.get( "undo_wanted" ) )
        tx.put( BUCKET_YT_RUNS , run.id , run.to_record() )


def update( store: Store , run_id: str , change: Callable[ [ Run ] , Any ] ) -> None:
    with store.transaction() as tx:
        record = tx.get( BUCKET_YT_RUNS , run_id )
        if record is not None:
            run = Run.from_record( record )
            change( run )
            tx.put( BUCKET_YT_RUNS , run_id , run.to_record() )


def get( store: Store , user_id: int , playlist_id: str , run_id: str ) -> Run | None:
    record = store.get( BUCKET_YT_RUNS , run_id )
    return Run.from_record( record ) if record and record[ "user_id" ] == user_id and record[ "playlist_id" ] == playlist_id else None


def of_person( store: Store , user_id: int , playlist_id: str = "" ) -> list[ Run ]:
    """Newest first."""
    found = [ Run.from_record( record ) for _ , record in store.all( BUCKET_YT_RUNS ) if record[ "user_id" ] == user_id and playlist_id in ( "" , record[ "playlist_id" ] ) ]
    return sorted( found , key=lambda run: run.at , reverse=True )


def wanting_undo( store: Store ) -> list[ Run ]:
    return [ Run.from_record( record ) for _ , record in store.all( BUCKET_YT_RUNS ) if record.get( "undo_wanted" ) ]


def purge( store: Store ) -> int:
    oldest = to_iso( utc_now() - KEEP ) or ""
    if all( record[ "at" ] >= oldest for _ , record in store.all( BUCKET_YT_RUNS ) ):
        return 0
    return store.delete_where( BUCKET_YT_RUNS , lambda _ , record: record[ "at" ] < oldest )


def forget_tx( tx: Transaction , user_id: int ) -> None:
    tx.delete_where( BUCKET_YT_RUNS , lambda _ , record: record[ "user_id" ] == user_id )

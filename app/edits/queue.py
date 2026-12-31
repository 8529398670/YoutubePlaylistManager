"""The queue and log of changes a person asked for: one record per request,
with its steps in order. A step is one write on YouTube.

What does not fit in a day's units waits here for the next, and what was made
stays for 90 days with enough in it to be undone.
"""
from __future__ import annotations

from dataclasses import dataclass , field
from datetime import datetime , timedelta
from typing import Any , Callable

from app.core import encryption
from app.core.db import BUCKET_YT_EDITS , Record , Store , Transaction
from app.models import from_iso , to_iso , utc_now

KEEP = timedelta( days=90 )
MAX_STEPS = 5000

WAITING = "waiting"
DONE = "done"
STOPPED = "stopped"

# A step's state. SENT is one YouTube has not clearly answered; SAME needed no
# change (the video was there already, say).
TODO = ""
SENT = "sent"
MADE = "made"
SAME = "same"
REFUSED = "refused"
SKIPPED = "skipped"
GOOD = frozenset( { MADE , SAME } )
OPEN = frozenset( { TODO , SENT } )

Step = dict[ str , Any ]


@dataclass
class Edit:
    id: str
    user_id: int
    # What was asked for: create, edit, delete, add, remove, move, copy, send,
    # tidy, sort, split, merge, subscribe, unsubscribe, rate, undo or sync.
    kind: str
    # What it is about, to show: a playlist's title, a channel's, a video's.
    about: str
    at: datetime
    # { do , state , error , needs , ... }: see app/edits/carry_out.py. needs is the
    # step that has to have worked first; "all" is every one before it.
    steps: list[ Step ] = field( default_factory=list )
    state: str = WAITING
    error: str = ""
    retry_at: datetime | None = None
    # Times in a row YouTube gave no clear answer.
    tries: int = 0
    # Someone pressed Stop. Only ask_stop sets it: save keeps what is stored.
    stop_wanted: bool = False
    undo_of: str = ""
    undone_by: str = ""

    def to_record( self ) -> Record:
        return { **self.__dict__ , "at": to_iso( self.at ) , "retry_at": to_iso( self.retry_at ) }

    @classmethod
    def from_record( cls , record: Record ) -> "Edit":
        return cls( **{ **record , "at": from_iso( record[ "at" ] ) , "retry_at": from_iso( record.get( "retry_at" ) ) } )

    def left( self ) -> int:
        return sum( step[ "state" ] in OPEN for step in self.steps )

    def playlists( self ) -> set[ str ]:
        """The playlists it changes, by id."""
        return { step[ "playlist" ] for step in self.steps if isinstance( step.get( "playlist" ) , str ) }


def add( store: Store , user_id: int , kind: str , about: str , steps: list[ Step ] , undo_of: str = "" ) -> Edit:
    edit = Edit( encryption.url_token( 12 ) , user_id , kind , about , utc_now() , [ { "state": TODO , "error": "" , **step } for step in steps ] , undo_of=undo_of )
    with store.transaction() as tx:
        tx.put( BUCKET_YT_EDITS , edit.id , edit.to_record() )
        before = tx.get( BUCKET_YT_EDITS , undo_of ) if undo_of else None
        if before is not None:
            tx.put( BUCKET_YT_EDITS , undo_of , { **before , "undone_by": edit.id } )
    return edit


def save( store: Store , edit: Edit ) -> bool:
    """All but what others set. False when it was forgotten meanwhile."""
    with store.transaction() as tx:
        before = tx.get( BUCKET_YT_EDITS , edit.id )
        if before is None:
            return False
        edit.stop_wanted , edit.undone_by = bool( before.get( "stop_wanted" ) ) , before.get( "undone_by" , "" )
        tx.put( BUCKET_YT_EDITS , edit.id , edit.to_record() )
    return True


def ask_stop( store: Store , edit_id: str ) -> None:
    store.update_value( BUCKET_YT_EDITS , edit_id , lambda record: record.update( stop_wanted=True , retry_at=None ) )


def get( store: Store , user_id: int , edit_id: str ) -> Edit | None:
    record = store.get( BUCKET_YT_EDITS , edit_id )
    return Edit.from_record( record ) if record and record[ "user_id" ] == user_id else None


def _find( store: Store , wanted: Callable[ [ Record ] , bool ] ) -> list[ Edit ]:
    found = [ Edit.from_record( record ) for _ , record in store.all( BUCKET_YT_EDITS ) if wanted( record ) ]
    return sorted( found , key=lambda edit: edit.at )


def of_person( store: Store , user_id: int ) -> list[ Edit ]:
    """Newest first."""
    return _find( store , lambda record: record[ "user_id" ] == user_id )[ ::-1 ]


def waiting( store: Store , user_id: int | None = None ) -> list[ Edit ]:
    """Oldest first."""
    return _find( store , lambda record: record[ "state" ] == WAITING and user_id in ( None , record[ "user_id" ] ) )


def ready( store: Store , user_id: int , now: datetime ) -> Edit | None:
    """The next to work on: the shortest, so one small change does not wait
    days behind a big one, but never ahead of an older one about the same
    playlist."""
    busy: set[ str ] = set()
    found = []
    for edit in waiting( store , user_id ):
        mine = edit.playlists()
        if not mine & busy and ( edit.retry_at is None or edit.retry_at <= now ):
            found.append( edit )
        busy |= mine
    return min( found , key=lambda edit: edit.left() , default=None )


def purge( store: Store ) -> int:
    oldest = to_iso( utc_now() - KEEP ) or ""

    def old( _: Any , record: Record ) -> bool:
        return record[ "at" ] < oldest and record[ "state" ] != WAITING

    return store.delete_where( BUCKET_YT_EDITS , old ) if any( old( key , record ) for key , record in store.all( BUCKET_YT_EDITS ) ) else 0


def forget_tx( tx: Transaction , user_id: int ) -> None:
    tx.delete_where( BUCKET_YT_EDITS , lambda _ , record: record[ "user_id" ] == user_id )

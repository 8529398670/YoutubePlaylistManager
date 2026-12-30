"""Videos someone skipped, one encrypted record per person and video: when,
from which list, how far in, and why if they said so. They are kept together
so any can be put back, and app/mixes learns from them."""
from __future__ import annotations

from typing import Any

from app.core.db import BUCKET_SKIPS , BUCKET_USERS , Record , Store
from app.models import to_iso , utc_now

# not_now: another time. mood: does not fit here. seen: knows it already.
# long: too long. dull: lost interest. never: nothing like this again.
REASONS = ( "" , "not_now" , "mood" , "seen" , "long" , "dull" , "never" )


def _key( user_id: int , video_id: str ) -> str:
    return f"{user_id}:{video_id}"


def add( store: Store , user_id: int , item: dict[ str , Any ] , list_id: str , list_name: str , at: float , why: str , left: bool ) -> None:
    """left: whether it went out of the list."""
    with store.transaction() as tx:
        old = tx.get( BUCKET_SKIPS , _key( user_id , item[ "video" ] ) )
        tx.put( BUCKET_SKIPS , _key( user_id , item[ "video" ] ) , {
            "user_id": user_id , "video": item[ "video" ] , "url": item[ "url" ] , "title": item[ "title" ] , "channel": item[ "channel" ] , "duration": item[ "duration" ] ,
            "item": item[ "id" ] , "list_id": list_id , "list_name": list_name , "left": left , "place": at , "why": why ,
            "times": ( old[ "times" ] if old else 0 ) + 1 , "at": to_iso( utc_now() ) ,
        } )


def of_person( store: Store , user_id: int ) -> list[ Record ]:
    """Newest first."""
    return sorted( ( record for _ , record in store.all( BUCKET_SKIPS ) if record[ "user_id" ] == user_id ) , key=lambda record: record[ "at" ] , reverse=True )


def get( store: Store , user_id: int , video_id: str ) -> Record | None:
    return store.get( BUCKET_SKIPS , _key( user_id , video_id ) )


def explain( store: Store , user_id: int , video_id: str , why: str ) -> bool:
    with store.transaction() as tx:
        record = tx.get( BUCKET_SKIPS , _key( user_id , video_id ) )
        if record is None:
            return False
        tx.put( BUCKET_SKIPS , _key( user_id , video_id ) , { **record , "why": why } )
        return True


def forget( store: Store , user_id: int , video_id: str ) -> None:
    store.delete( BUCKET_SKIPS , _key( user_id , video_id ) )


def sweep( store: Store ) -> int:
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    if all( record[ "user_id" ] in people for _ , record in store.all( BUCKET_SKIPS ) ):
        return 0
    return store.delete_where( BUCKET_SKIPS , lambda _ , record: record[ "user_id" ] not in people )

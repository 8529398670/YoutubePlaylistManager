"""Videos offered to a person, one encrypted record per person and video: what
the browser extension read from their YouTube homepage, and their yes or no to
any video offered, from the homepage or a subscription.

A title from the homepage stays here and never goes in the shared catalog,
which would otherwise tell everyone using the app what YouTube thinks someone
likes. An unanswered one is offered for a week after it was last on the
homepage. An answer is kept, since a no is for good and both teach the ranking.
One passed over (left unanswered while another below it was answered) is kept
for KEEP_PASSED: app/playlists/trends.py learns from those too.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any , Iterable , Mapping

from app.core.db import BUCKET_USERS , BUCKET_YT_OFFERS , Record , Store
from app.models import to_iso , utc_now

KEEP = timedelta( days=7 )
KEEP_PASSED = timedelta( days=90 )
YES = "yes"
NO = "no"


def _key( user_id: int , video_id: str ) -> str:
    return f"{user_id}:{video_id}"


def _new( user_id: int , video: Mapping[ str , Any ] , now: str ) -> Record:
    return {
        "user_id": user_id , "video": video[ "video" ] , "title": video.get( "title" , "" ) , "channel": video.get( "channel" , "" ) , "channel_id": video.get( "channel_id" , "" ) ,
        "duration": video.get( "duration" , 0 ) , "homepage": False , "times": 0 , "first_at": now , "last_at": now , "answer": "" , "answered_at": "" , "passed_at": "" ,
    }


def read_homepage( store: Store , user_id: int , videos: Iterable[ Mapping[ str , Any ] ] ) -> int:
    """Keep what the homepage shows now, and answer how many are new."""
    now = to_iso( utc_now() ) or ""
    new = 0
    with store.transaction() as tx:
        for video in videos:
            key = _key( user_id , video[ "video" ] )
            record = tx.get( BUCKET_YT_OFFERS , key )
            if record is None:
                record = _new( user_id , video , now )
                new += 1
            known = { name: video[ name ] for name in ( "title" , "channel" , "channel_id" , "duration" ) if video.get( name ) }
            tx.put( BUCKET_YT_OFFERS , key , { **record , **known , "homepage": True , "times": record[ "times" ] + 1 , "last_at": now } )
    return new


def answer( store: Store , user_id: int , video: Mapping[ str , Any ] , yes: bool ) -> None:
    now = to_iso( utc_now() ) or ""
    with store.transaction() as tx:
        key = _key( user_id , video[ "video" ] )
        record = tx.get( BUCKET_YT_OFFERS , key ) or _new( user_id , video , now )
        tx.put( BUCKET_YT_OFFERS , key , { **record , "answer": YES if yes else NO , "answered_at": now } )


def pass_over( store: Store , user_id: int , videos: Iterable[ Mapping[ str , Any ] ] ) -> None:
    """Note videos the person saw and left to answer another."""
    now = to_iso( utc_now() ) or ""
    with store.transaction() as tx:
        for video in videos:
            key = _key( user_id , video[ "video" ] )
            record = tx.get( BUCKET_YT_OFFERS , key ) or _new( user_id , video , now )
            if not record[ "answer" ]:
                tx.put( BUCKET_YT_OFFERS , key , { **record , "passed_at": now } )


def is_offered( record: Record ) -> bool:
    """It was on the homepage in the last week and has no answer."""
    return record[ "homepage" ] and not record[ "answer" ] and record[ "last_at" ] >= ( to_iso( utc_now() - KEEP ) or "" )


def take_back( store: Store , user_id: int , video_id: str ) -> bool:
    """Unanswered again."""
    return store.update_value( BUCKET_YT_OFFERS , _key( user_id , video_id ) , lambda record: record.update( answer="" , answered_at="" , last_at=to_iso( utc_now() ) ) ) is not None


def get( store: Store , user_id: int , video_id: str ) -> Record | None:
    return store.get( BUCKET_YT_OFFERS , _key( user_id , video_id ) )


def everything( store: Store , user_id: int ) -> list[ Record ]:
    return [ record for _ , record in store.all( BUCKET_YT_OFFERS ) if record[ "user_id" ] == user_id ]


def sweep( store: Store ) -> int:
    """Drop the unanswered ones that are old, later if they were passed over,
    and those of accounts that no longer exist."""
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    oldest = to_iso( utc_now() - KEEP ) or ""
    oldest_passed = to_iso( utc_now() - KEEP_PASSED ) or ""

    def done( _: Any , record: Record ) -> bool:
        return record[ "user_id" ] not in people or ( not record[ "answer" ] and record[ "last_at" ] < oldest and ( record.get( "passed_at" ) or "" ) < oldest_passed )

    if not any( done( key , record ) for key , record in store.all( BUCKET_YT_OFFERS ) ):
        return 0
    return store.delete_where( BUCKET_YT_OFFERS , done )

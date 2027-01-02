"""The Google client everyone signs in with, and each person's connected
YouTube channel.

There is one Google client for the whole server, set by the owner and kept in
control.db; the functions about it take that store. Everything else here is in
the person's own instance.

Both secrets (the client secret and each refresh token) are sealed with their
own subkey on top of the record's encryption, so they stay sealed with
server.encrypt_at_rest off. Neither is ever answered by a route: only whether
it is set.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime , timedelta

from app.core import encryption
from app.core.db import BUCKET_NOTICES , BUCKET_USERS , BUCKET_YT_ACCOUNTS , BUCKET_YT_CLIENT , BUCKET_YT_STATES , Record , Store
from app.models import from_iso , to_iso , utc_now
from app.models.user_data import register_user_data_not_copied

CLIENT_KEY = "google"
STATE_TTL = timedelta( minutes=15 )

STATUS_OK = "ok"
# Google refused the refresh token: the person has to connect again.
STATUS_REVOKED = "revoked"

register_user_data_not_copied( "youtube" , "a YouTube sign-in belongs to one Google account; connect it again on the other account" )


def _seal( store: Store , value: str ) -> str:
    return encryption.xchacha_encrypt_string( encryption.subkey( store.root , encryption.PURPOSE_YOUTUBE ) , value )


def _open( store: Store , sealed: str ) -> str:
    return encryption.xchacha_decrypt_string( encryption.subkey( store.root , encryption.PURPOSE_YOUTUBE ) , sealed )


@dataclass( frozen=True )
class Client:
    client_id: str
    client_secret: str


def get_client( control: Store ) -> Client | None:
    record = control.get( BUCKET_YT_CLIENT , CLIENT_KEY )
    if record is None:
        return None
    return Client( record[ "client_id" ] , _open( control , record[ "secret" ] ) )


def client_id( control: Store ) -> str:
    return ( control.get( BUCKET_YT_CLIENT , CLIENT_KEY ) or {} ).get( "client_id" , "" )


def set_client( control: Store , client_id: str , client_secret: str ) -> None:
    control.put( BUCKET_YT_CLIENT , CLIENT_KEY , { "client_id": client_id , "secret": _seal( control , client_secret ) , "set_at": to_iso( utc_now() ) } )


# -- sign-ins under way -----------------------------------------------------


def start_state( store: Store , user_id: int , verifier: str ) -> str:
    """One use, and only for the account that started it: the page posts the
    code back with that person's own session."""
    state = encryption.url_token( 32 )
    store.put( BUCKET_YT_STATES , encryption.sha256_hex( state ) , {
        "user_id": user_id , "verifier": verifier , "expires_at": to_iso( utc_now() + STATE_TTL ) ,
    } )
    return state


def take_state( store: Store , user_id: int , state: str ) -> str | None:
    """The PKCE verifier, or None. Someone else's state is left alone."""
    key = encryption.sha256_hex( state )
    with store.transaction() as tx:
        record = tx.get( BUCKET_YT_STATES , key )
        if record is None or record[ "user_id" ] != user_id:
            return None
        tx.delete( BUCKET_YT_STATES , key )
    return record[ "verifier" ] if from_iso( record[ "expires_at" ] ) > utc_now() else None


# -- connected channels -----------------------------------------------------


@dataclass
class Account:
    user_id: int
    channel_id: str
    title: str
    thumbnail: str = ""
    sealed_token: str = ""
    status: str = STATUS_OK
    connected_at: datetime | None = None
    # When the last sync started and ended, and how it went.
    synced_at: datetime | None = None
    sync_error: str = ""
    sync_wanted: bool = False
    # Google was asked for comments too, and the person agreed.
    comments: bool = False

    def to_record( self ) -> Record:
        return {
            "user_id": self.user_id ,
            "channel_id": self.channel_id ,
            "title": self.title ,
            "thumbnail": self.thumbnail ,
            "token": self.sealed_token ,
            "status": self.status ,
            "connected_at": to_iso( self.connected_at ) ,
            "synced_at": to_iso( self.synced_at ) ,
            "sync_error": self.sync_error ,
            "sync_wanted": self.sync_wanted ,
            "comments": self.comments ,
        }

    @classmethod
    def from_record( cls , record: Record ) -> "Account":
        return cls(
            user_id=record[ "user_id" ] ,
            channel_id=record[ "channel_id" ] ,
            title=record.get( "title" , "" ) ,
            thumbnail=record.get( "thumbnail" , "" ) ,
            sealed_token=record.get( "token" , "" ) ,
            status=record.get( "status" , STATUS_OK ) ,
            connected_at=from_iso( record.get( "connected_at" ) ) ,
            synced_at=from_iso( record.get( "synced_at" ) ) ,
            sync_error=record.get( "sync_error" , "" ) ,
            sync_wanted=bool( record.get( "sync_wanted" ) ) ,
            comments=bool( record.get( "comments" ) ) ,
        )


def get_account( store: Store , user_id: int ) -> Account | None:
    record = store.get( BUCKET_YT_ACCOUNTS , user_id )
    return None if record is None else Account.from_record( record )


def list_accounts( store: Store ) -> list[ Account ]:
    return [ Account.from_record( record ) for _ , record in store.all( BUCKET_YT_ACCOUNTS ) ]


def connect( store: Store , user_id: int , channel_id: str , title: str , thumbnail: str , refresh_token: str , comments: bool = False ) -> Account:
    account = Account(
        user_id=user_id , channel_id=channel_id , title=title , thumbnail=thumbnail ,
        sealed_token=_seal( store , refresh_token ) , connected_at=utc_now() , sync_wanted=True , comments=comments ,
    )
    store.put( BUCKET_YT_ACCOUNTS , user_id , account.to_record() )
    return account


def refresh_token( store: Store , account: Account ) -> str:
    return _open( store , account.sealed_token )


def want_sync( store: Store , user_id: int ) -> bool:
    return store.update_value( BUCKET_YT_ACCOUNTS , user_id , lambda record: record.update( sync_wanted=True ) ) is not None


def mark_revoked( store: Store , user_id: int ) -> None:
    store.update_value( BUCKET_YT_ACCOUNTS , user_id , lambda record: record.update( status=STATUS_REVOKED , sync_wanted=False ) )


def mark_synced( store: Store , user_id: int , error: str ) -> None:
    store.update_value( BUCKET_YT_ACCOUNTS , user_id , lambda record: record.update( synced_at=to_iso( utc_now() ) , sync_error=error , sync_wanted=False ) )


def disconnect( store: Store , user_id: int ) -> None:
    """Forget the sign-in and everything read with it."""
    from app.library import owned  # here: they import this module's neighbours
    from app.edits import queue
    from app.playlists import rules , runs

    with store.transaction() as tx:
        tx.delete( BUCKET_YT_ACCOUNTS , user_id )
        owned.forget_tx( tx , user_id )
        rules.forget_tx( tx , user_id )
        runs.forget_tx( tx , user_id )
        queue.forget_tx( tx , user_id )


def sweep( store: Store ) -> int:
    """Drop expired sign-ins under way, and the YouTube data, watch
    history and progress of accounts that no longer exist."""
    from app.library import history , places , suggestions , volumes , watched  # here: they import this module's neighbours
    from app.lists import schedules , sessions , skips
    from app.lists import store as lists
    from app.mixes import kinds
    from app.models import notices
    from app.censor import store as censor
    from app.titles import media_tracker
    from app.titles import store as titles

    now = utc_now()
    removed = store.delete_where( BUCKET_YT_STATES , lambda _ , record: from_iso( record[ "expires_at" ] ) <= now )
    for account in list_accounts( store ):
        if store.get( BUCKET_USERS , account.user_id ) is None:
            disconnect( store , account.user_id )
            removed += 1
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    for user_id in { record[ "user_id" ] for _ , record in store.all( BUCKET_NOTICES ) if "user_id" in record } - people:
        with store.transaction() as tx:
            notices.forget_tx( tx , user_id )
            sessions.forget_tx( tx , user_id )
        removed += 1
    removed += watched.sweep( store ) + places.sweep( store ) + history.sweep( store ) + suggestions.sweep( store ) + lists.sweep( store ) + schedules.sweep( store ) + skips.sweep( store ) + kinds.sweep( store ) + volumes.sweep( store ) + titles.sweep( store ) + media_tracker.sweep( store ) + censor.sweep( store )
    return removed

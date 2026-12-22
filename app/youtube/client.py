"""The YouTube Data API, as one person. Every call is paid for in the ledger
(app/youtube/quota.py) before it is made."""
from __future__ import annotations

import threading
import time
from typing import Any , Callable , Iterable , Iterator

from app.core.db import Store
from app.models import youtube_accounts
from app.youtube import oauth , quota , web

API = "https://www.googleapis.com/youtube/v3/"
PAGE = 50
MANUAL_SORT = "manualSortRequired"
QUOTA_REASONS = frozenset( { "quotaExceeded" , "dailyLimitExceeded" } )


class ApiError( Exception ):
    """YouTube said no. The message is safe to show."""

    def __init__( self , status: int , reason: str ) -> None:
        super().__init__( f"YouTube answered {status}: {reason}" )
        self.status , self.reason = status , reason


class NotConnectedError( Exception ):
    def __init__( self ) -> None:
        super().__init__( "connect YouTube on the Connections screen first" )


# Access tokens last an hour and live only in memory, by scope and user.
_tokens: dict[ tuple[ str , int ] , tuple[ str , float ] ] = {}
_tokens_lock = threading.Lock()


def remember_token( scope: str , user_id: int , token: str , seconds: int ) -> None:
    with _tokens_lock:
        _tokens[ ( scope , user_id ) ] = ( token , time.monotonic() + seconds - 60 )


def forget_token( scope: str , user_id: int ) -> None:
    with _tokens_lock:
        _tokens.pop( ( scope , user_id ) , None )


class YouTube:
    """control holds the Google client and the ledger, which every instance
    shares; store is the person's own instance."""

    def __init__( self , control: Store , store: Store , user_id: int , background: bool = False , send: Callable[ ... , web.Reply ] = web.request ) -> None:
        self.control , self.store , self.user_id , self.background = control , store , user_id , background
        self._send = send

    def _token( self ) -> str:
        with _tokens_lock:
            held = _tokens.get( ( self.store.scope , self.user_id ) )
        if held is not None and held[ 1 ] > time.monotonic():
            return held[ 0 ]
        account = youtube_accounts.get_account( self.store , self.user_id )
        client = youtube_accounts.get_client( self.control )
        if account is None or client is None:
            raise NotConnectedError()
        try:
            token , seconds = oauth.refresh( client , youtube_accounts.refresh_token( self.store , account ) )
        except oauth.RevokedError:
            youtube_accounts.mark_revoked( self.store , self.user_id )
            raise
        remember_token( self.store.scope , self.user_id , token , seconds )
        return token

    def call( self , method: str , path: str , query: dict[ str , Any ] , body: dict[ str , Any ] | None = None , units: int = quota.READ ) -> dict[ str , Any ]:
        for attempt in ( 1 , 2 ):
            token = self._token()
            if path == "search":
                quota.charge_search( self.control )
            else:
                quota.charge( self.control , quota.person_key( self.store.scope , self.user_id ) , units , self.background )
            reply = self._send( method , API + path , query=query , body=body , token=token )
            if reply.status in ( 200 , 204 ):
                return reply.json()
            if reply.status == 401 and attempt == 1:
                forget_token( self.store.scope , self.user_id )
                continue
            if reply.reason() in QUOTA_REASONS:
                if path != "search":
                    quota.mark_exhausted( self.control )
                raise quota.GoogleLimitError()
            raise ApiError( reply.status , reply.reason() )
        raise ApiError( 401 , "unauthorized" )

    def pages( self , path: str , query: dict[ str , Any ] , most: int = 0 ) -> Iterator[ dict[ str , Any ] ]:
        """Each page of a list; most stops after that many."""
        token = ""
        count = 0
        while True:
            page = self.call( "GET" , path , { **query , "maxResults": PAGE , **( { "pageToken": token } if token else {} ) } )
            yield page
            count += 1
            token = page.get( "nextPageToken" , "" )
            if not token or count == most:
                return

    def items( self , path: str , query: dict[ str , Any ] ) -> Iterator[ dict[ str , Any ] ]:
        for page in self.pages( path , query ):
            yield from page.get( "items" , [] )

    def by_id( self , path: str , part: str , ids: Iterable[ str ] ) -> Iterator[ dict[ str , Any ] ]:
        """Details of many videos or channels, 50 to a unit."""
        wanted = list( dict.fromkeys( ids ) )
        for start in range( 0 , len( wanted ) , PAGE ):
            yield from self.call( "GET" , path , { "part": part , "id": ",".join( wanted[ start:start + PAGE ] ) , "maxResults": PAGE } ).get( "items" , [] )

    def add_to_playlist( self , playlist_id: str , video_id: str , position: int | None = None ) -> tuple[ dict[ str , Any ] , bool ]:
        """The new entry, and whether it went where it was asked to. YouTube
        takes a position only in a playlist sorted by hand."""
        snippet: dict[ str , Any ] = { "playlistId": playlist_id , "resourceId": { "kind": "youtube#video" , "videoId": video_id } }
        if position is not None:
            try:
                return self.call( "POST" , "playlistItems" , { "part": "snippet" } , { "snippet": { **snippet , "position": position } } , quota.WRITE ) , True
            except ApiError as error:
                if error.reason != MANUAL_SORT:
                    raise
        return self.call( "POST" , "playlistItems" , { "part": "snippet" } , { "snippet": snippet } , quota.WRITE ) , position is None

    def remove_from_playlist( self , item_id: str ) -> None:
        """item_id is the entry's own id, not the video's."""
        self.call( "DELETE" , "playlistItems" , { "id": item_id } , units=quota.WRITE )

    def me( self ) -> dict[ str , Any ] | None:
        found = self.call( "GET" , "channels" , { "part": "snippet,contentDetails" , "mine": "true" } ).get( "items" , [] )
        return found[ 0 ] if found else None

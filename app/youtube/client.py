"""The YouTube Data API, as one person. Every call is paid for in the ledger
(app/youtube/quota.py) before it is made."""
from __future__ import annotations

import json
import secrets
import threading
import time
from typing import Any , Callable , Iterable , Iterator

from app.core.db import Store
from app.models import youtube_accounts
from app.youtube import oauth , quota , web

API = "https://www.googleapis.com/youtube/v3/"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/"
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
        return self._paid( method , API + path , units , path , query=query , body=body ).json()

    def _paid( self , method: str , url: str , units: int , path: str = "" , **sent: Any ) -> web.Reply:
        for attempt in ( 1 , 2 ):
            token = self._token()
            if path == "search":
                quota.charge_search( self.control )
            elif path == "upload":
                quota.charge_upload( self.control )
            else:
                quota.charge( self.control , quota.person_key( self.store.scope , self.user_id ) , units , self.background )
            reply = self._send( method , url , token=token , **sent )
            if reply.status in ( 200 , 201 , 204 ):
                return reply
            if reply.status == 401 and attempt == 1:
                forget_token( self.store.scope , self.user_id )
                continue
            if reply.reason() in QUOTA_REASONS:
                if path not in ( "search" , "upload" ):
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

    def move_in_playlist( self , playlist_id: str , item_id: str , video_id: str , position: int ) -> None:
        self.call( "PUT" , "playlistItems" , { "part": "snippet" } , { "id": item_id , "snippet": {
            "playlistId": playlist_id , "resourceId": { "kind": "youtube#video" , "videoId": video_id } , "position": position ,
        } } , quota.WRITE )

    def create_playlist( self , title: str , description: str , privacy: str ) -> dict[ str , Any ]:
        return self.call( "POST" , "playlists" , { "part": "snippet,status" } , { "snippet": { "title": title , "description": description } , "status": { "privacyStatus": privacy } } , quota.WRITE )

    def update_playlist( self , playlist_id: str , changes: dict[ str , str ] ) -> dict[ str , str ]:
        """Change title, description or privacy, and answer what they were.
        YouTube clears what a change leaves out, so the rest is read first."""
        found = self.call( "GET" , "playlists" , { "part": "snippet,status,localizations" , "id": playlist_id } ).get( "items" , [] )
        if not found:
            raise ApiError( 404 , "playlistNotFound" )
        old , parts = found[ 0 ][ "snippet" ] , [ "snippet" , "status" ]
        before = { "title": old.get( "title" , "" ) , "description": old.get( "description" , "" ) , "privacy": ( found[ 0 ].get( "status" ) or {} ).get( "privacyStatus" , "private" ) }
        after = { **before , **changes }
        body: dict[ str , Any ] = { "id": playlist_id , "snippet": { "title": after[ "title" ] , "description": after[ "description" ] } , "status": { "privacyStatus": after[ "privacy" ] } }
        if old.get( "defaultLanguage" ):
            body[ "snippet" ][ "defaultLanguage" ] = old[ "defaultLanguage" ]
            if found[ 0 ].get( "localizations" ):
                parts.append( "localizations" )
                words = dict( found[ 0 ][ "localizations" ] )
                # The default language's own entry would put the old title back.
                if old[ "defaultLanguage" ] in words:
                    words[ old[ "defaultLanguage" ] ] = { "title": after[ "title" ] , "description": after[ "description" ] }
                body[ "localizations" ] = words
        self.call( "PUT" , "playlists" , { "part": ",".join( parts ) } , body , quota.WRITE )
        return { name: before[ name ] for name in changes }

    def delete_playlist( self , playlist_id: str ) -> None:
        self.call( "DELETE" , "playlists" , { "id": playlist_id } , units=quota.WRITE )

    def subscribe( self , channel_id: str ) -> dict[ str , Any ]:
        return self.call( "POST" , "subscriptions" , { "part": "snippet" } , { "snippet": { "resourceId": { "kind": "youtube#channel" , "channelId": channel_id } } } , quota.WRITE )

    def unsubscribe( self , subscription_id: str ) -> None:
        self.call( "DELETE" , "subscriptions" , { "id": subscription_id } , units=quota.WRITE )

    def ratings( self , video_ids: Iterable[ str ] ) -> dict[ str , str ]:
        wanted = list( dict.fromkeys( video_ids ) )
        found: dict[ str , str ] = {}
        for start in range( 0 , len( wanted ) , PAGE ):
            rows = self.call( "GET" , "videos/getRating" , { "id": ",".join( wanted[ start:start + PAGE ] ) } ).get( "items" , [] )
            found.update( { row[ "videoId" ]: row.get( "rating" , "none" ) for row in rows } )
        return found

    def rate( self , video_id: str , rating: str ) -> None:
        self.call( "POST" , "videos/rate" , { "id": video_id , "rating": rating } , units=quota.WRITE )

    def upload( self , method: str , path: str , query: dict[ str , Any ] , kind: str , data: bytes ) -> dict[ str , Any ]:
        """A picture, sent as it is."""
        return self._paid( method , UPLOAD + path , quota.WRITE , query=query , raw=( kind , data ) ).json()

    def send_cover( self , playlist_id: str , image_id: str , kind: str , data: bytes ) -> None:
        """A playlist's picture: its details and the file in one body. image_id
        is the one it has, which YouTube wants replaced rather than added to."""
        details = { **( { "id": image_id } if image_id else {} ) , "snippet": { "playlistId": playlist_id , "type": "hero" } }
        edge = secrets.token_hex( 16 )
        body = b"".join( (
            f"--{edge}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps( details )}\r\n--{edge}\r\nContent-Type: {kind}\r\n\r\n".encode( "ascii" ) ,
            data , f"\r\n--{edge}--\r\n".encode( "ascii" ) ,
        ) )
        self.upload( "PUT" if image_id else "POST" , "playlistImages" , { "part": "snippet" , "uploadType": "multipart" } , f"multipart/related; boundary={edge}" , body )

    def start_video_upload( self , body: dict[ str , Any ] , notify: bool , size: int , kind: str , origin: str ) -> str:
        """Google's address for one new video. The browser sends the file
        there itself: origin is what lets it."""
        reply = self._paid( "POST" , UPLOAD + "videos" , 0 , "upload" , query={ "uploadType": "resumable" , "part": "snippet,status" , "notifySubscribers": str( notify ).lower() } , body=body ,
            more_headers={ "X-Upload-Content-Length": str( size ) , "X-Upload-Content-Type": kind , "Origin": origin } )
        return reply.headers.get( "location" , "" )

    def me( self ) -> dict[ str , Any ] | None:
        found = self.call( "GET" , "channels" , { "part": "snippet,contentDetails" , "mine": "true" } ).get( "items" , [] )
        return found[ 0 ] if found else None

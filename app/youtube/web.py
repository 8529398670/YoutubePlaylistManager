"""HTTPS requests to a short, fixed list of Google hosts. Nothing here takes an
address from a person, so there is nothing to point somewhere else; redirects
are refused for the same reason."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass , field
from typing import Any
from urllib.parse import urlencode , urlsplit

HOSTS = frozenset( { "www.googleapis.com" , "oauth2.googleapis.com" , "www.youtube.com" } )
TIMEOUT_SECONDS = 30
MAX_BYTES = 16 * 1024 * 1024
RETRY_STATUSES = frozenset( { 429 , 500 , 502 , 503 , 504 } )


class WebError( Exception ):
    """No answer at all. The message is safe to show."""


@dataclass
class Reply:
    status: int
    body: bytes
    headers: dict[ str , str ] = field( default_factory=dict )

    def json( self ) -> dict[ str , Any ]:
        try:
            found = json.loads( self.body )
        except ValueError:
            return {}
        return found if isinstance( found , dict ) else {}

    def reason( self ) -> str:
        """Google's one-word reason: OAuth's error, or the Data API's
        error.errors[0].reason."""
        error = self.json().get( "error" )
        if isinstance( error , str ):
            return error
        if isinstance( error , dict ):
            details = error.get( "errors" ) or []
            if details and isinstance( details[ 0 ] , dict ) and details[ 0 ].get( "reason" ):
                return str( details[ 0 ][ "reason" ] )
            return str( error.get( "status" ) or error.get( "message" ) or self.status )
        return f"status {self.status}"


class _NoRedirects( urllib.request.HTTPRedirectHandler ):
    def redirect_request( self , *_: Any , **__: Any ) -> None:
        return None


_opener = urllib.request.build_opener( _NoRedirects )


def request(
    method: str , url: str , * , query: dict[ str , Any ] | None = None , form: dict[ str , str ] | None = None ,
    body: dict[ str , Any ] | None = None , token: str = "" , tries: int = 3 ,
    raw: tuple[ str , bytes ] | None = None , more_headers: dict[ str , str ] | None = None ,
) -> Reply:
    """raw is a body sent as it is, with its content type."""
    parts = urlsplit( url )
    if parts.scheme != "https" or parts.hostname not in HOSTS:
        raise ValueError( f"not a YouTube or Google address: {url}" )
    if query:
        url = f"{url}?{urlencode(query)}"
    headers = { "Accept": "*/*" , **( more_headers or {} ) }
    data = None
    if form is not None:
        data = urlencode( form ).encode( "ascii" )
        headers[ "Content-Type" ] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps( body ).encode( "utf-8" )
        headers[ "Content-Type" ] = "application/json"
    elif raw is not None:
        headers[ "Content-Type" ] , data = raw
    if token:
        headers[ "Authorization" ] = f"Bearer {token}"
    # Only a read is tried again: a write that timed out may have happened.
    tries = tries if method == "GET" else 1
    for attempt in range( 1 , tries + 1 ):
        try:
            with _opener.open( urllib.request.Request( url , data=data , headers=headers , method=method ) , timeout=TIMEOUT_SECONDS ) as answer:
                return Reply( answer.status , answer.read( MAX_BYTES ) , { name.lower(): value for name , value in answer.headers.items() } )
        except urllib.error.HTTPError as error:
            reply = Reply( error.code , error.read( MAX_BYTES ) )
            if error.code not in RETRY_STATUSES or attempt == tries:
                return reply
        except ( urllib.error.URLError , TimeoutError , OSError ) as error:
            if attempt == tries:
                raise WebError( f"could not reach {parts.hostname}: {getattr( error , 'reason' , error )}" ) from None
        time.sleep( attempt )
    raise WebError( f"could not reach {parts.hostname}" )

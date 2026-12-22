"""Signing in to YouTube with Google: OAuth 2.0 for web servers, with PKCE.

Google sends the person back to the Connections screen, not to an API route.
The session cookie is SameSite=Strict, so a request that starts on Google's
site carries no session; the page that loads can then post the code itself,
with the person's own session and csrf token. So there is no route here that
works signed out, and a sign-in can only finish for whoever started it.
"""
from __future__ import annotations

import base64
import hashlib
from urllib.parse import urlencode

from app.core import encryption
from app.models.youtube_accounts import Client
from app.youtube import web

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
# Manage the account: reading private playlists and changing any of them.
SCOPE = "https://www.googleapis.com/auth/youtube"
# Reading and answering comments, which Google asks about separately. Only for
# someone who switches that on.
COMMENTS_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
RETURN_PATH = "/connections"


class SignInError( Exception ):
    """The message is safe to show."""


class RevokedError( SignInError ):
    def __init__( self ) -> None:
        super().__init__( "Google no longer accepts this sign-in; connect YouTube again" )


def new_verifier() -> str:
    return encryption.url_token( 48 )


def challenge_of( verifier: str ) -> str:
    return base64.urlsafe_b64encode( hashlib.sha256( verifier.encode( "ascii" ) ).digest() ).rstrip( b"=" ).decode( "ascii" )


def redirect_uri( public_url: str ) -> str:
    return public_url.rstrip( "/" ) + RETURN_PATH


def consent_url( client_id: str , public_url: str , state: str , verifier: str , comments: bool = False ) -> str:
    return AUTHORIZE_URL + "?" + urlencode( {
        "client_id": client_id ,
        "redirect_uri": redirect_uri( public_url ) ,
        "response_type": "code" ,
        "scope": f"{SCOPE} {COMMENTS_SCOPE}" if comments else SCOPE ,
        "access_type": "offline" ,
        # Google only sends a refresh token with a fresh consent.
        "prompt": "consent select_account" ,
        "state": state ,
        "code_challenge": challenge_of( verifier ) ,
        "code_challenge_method": "S256" ,
    } )


def exchange( client: Client , public_url: str , code: str , verifier: str ) -> tuple[ str , str , int , bool ]:
    """(refresh token, access token, seconds it lasts, whether comments are
    allowed)."""
    reply = web.request( "POST" , TOKEN_URL , form={
        "client_id": client.client_id , "client_secret": client.client_secret , "code": code ,
        "code_verifier": verifier , "grant_type": "authorization_code" , "redirect_uri": redirect_uri( public_url ) ,
    } )
    if reply.status != 200:
        raise SignInError( f"Google refused the sign-in: {reply.reason()}" )
    body = reply.json()
    allowed = body.get( "scope" , "" ).split()
    if SCOPE not in allowed:
        raise SignInError( "YouTube access was not ticked on Google's page; connect again and allow it" )
    if not body.get( "refresh_token" ):
        raise SignInError( "Google sent no lasting sign-in; connect again" )
    return body[ "refresh_token" ] , body[ "access_token" ] , int( body.get( "expires_in" , 0 ) ) , COMMENTS_SCOPE in allowed


def refresh( client: Client , refresh_token: str ) -> tuple[ str , int ]:
    reply = web.request( "POST" , TOKEN_URL , form={
        "client_id": client.client_id , "client_secret": client.client_secret ,
        "refresh_token": refresh_token , "grant_type": "refresh_token" ,
    } )
    if reply.status == 200:
        body = reply.json()
        return body[ "access_token" ] , int( body.get( "expires_in" , 0 ) )
    if reply.reason() == "invalid_grant":
        raise RevokedError()
    raise SignInError( f"Google refused to renew the sign-in: {reply.reason()}" )


def revoke( refresh_token: str ) -> None:
    web.request( "POST" , REVOKE_URL , form={ "token": refresh_token } )

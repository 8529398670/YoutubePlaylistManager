"""What viewers say a video is called.

YouTube gives a video's most relevant comments, which is where somebody has
usually answered "what is this film?". It does not say which one is pinned.
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlencode

from app.titles import clean , net

ADDRESS = "https://www.googleapis.com/youtube/v3/commentThreads?"
MOST = 20
LONGEST = 500
DISABLED = b"commentsDisabled"
NAMED = re.compile( r"\b(?:title|movie|film|name|called|it'?s|this is|original(?:ly)?|known as|aka)\b" , re.IGNORECASE )


class NoComments( Exception ):
    """They are switched off for the video, or it is gone: do not ask again."""


def fetch( key: str , video: str ) -> list[ str ]:
    """The top comments, newest API order "relevance". One unit of the key's
    quota."""
    asked = urlencode( { "part": "snippet" , "videoId": video , "order": "relevance" , "textFormat": "plainText" , "maxResults": MOST } )
    try:
        answer: Any = net.get_json( ADDRESS + asked , { "X-Goog-Api-Key": key } , refusal=DISABLED )
    except net.NetError as error:
        if error.status == 404 or DISABLED in error.body:
            raise NoComments() from None
        raise
    out = []
    for row in ( answer or {} ).get( "items" ) or []:
        said = ( ( ( row.get( "snippet" ) or {} ).get( "topLevelComment" ) or {} ).get( "snippet" ) or {} ).get( "textDisplay" )
        if said:
            out.append( str( said )[ :LONGEST ] )
    return out


def guesses( comments: list[ str ] ) -> list[ clean.Guess ]:
    """The names in the comments that talk about what the film is called."""
    found: dict[ str , clean.Guess ] = {}
    for comment in comments:
        year = clean.YEAR.search( comment )
        if not year and not NAMED.search( comment ):
            continue
        for guess in clean.read( "" , comment ).guesses[ :3 ]:
            held = found.get( guess.name.lower() )
            if held is None or ( guess.year and not held.year ):
                found[ guess.name.lower() ] = clean.Guess( guess.name , min( guess.weight , clean.IN_TEXT ) , guess.year , own=False )
    return list( found.values() )[ :6 ]

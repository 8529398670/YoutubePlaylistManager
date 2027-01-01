"""Which models each AI service has, kept current by themselves.

Services rename and replace their models every few months, so the list comes
from the service, once a day and when a key is set. A service lists everything
it runs, most of it for pictures or sound: only what can look up a title is
kept. With no model chosen, the newest of the usual family is asked, and one
that turns out not to take our questions is passed over from then on.
"""
from __future__ import annotations

import re
from collections.abc import Iterable , Mapping
from datetime import timedelta
from typing import Any

from app.core.db import Record
from app.models import from_iso , to_iso , utc_now
from app.titles import ai

EVERY = timedelta( days=1 )
RETRY = timedelta( hours=1 )
MOST = 200

# The family that is asked when nobody chose: its newest one.
FAMILY = {
    ai.CLAUDE: re.compile( r"^claude-opus-(\d{1,2})(?:-(\d{1,2}))?$" ) ,
    ai.OPENAI: re.compile( r"^gpt-(\d+)(?:\.(\d+))?-sol$" ) ,
    ai.GEMINI: re.compile( r"^gemini-(\d+)(?:\.(\d+))?-flash$" ) ,
    ai.MUSE: re.compile( r"^muse-spark-(\d+)(?:\.(\d+))?$" ) ,
}
# What can read text and use our tools.
FITS = {
    ai.CLAUDE: re.compile( r"^claude-" ) ,
    ai.OPENAI: re.compile( r"^gpt-(?:[5-9]|[1-9]\d)(?![\d])" ) ,
    ai.GEMINI: re.compile( r"^gemini-" ) ,
    ai.MUSE: re.compile( r"^muse-(?:spark|wonder|ember)-" ) ,
}
OTHER_JOBS = re.compile( r"image|banana|audio|realtime|transcribe|translate|tts|live|search|embedding|moderation|codex|healthcare|omni|robotics|computer|customtools|latest|\d{4}-\d{2}-\d{2}$" )
VERSION = re.compile( r"-(\d+)(?:\.(\d+))?" )

USUAL_EFFORTS = ( "low" , "medium" , "high" )
# From https://aistudio.google.com/docs/thinking: Gemini's list does not say.
GEMINI_EFFORTS = {
    "gemini-4-neon": ( "low" , "medium" , "high" , "xhigh" ) , "gemini-4-hydrogen": ( "low" , "medium" , "high" , "xhigh" ) ,
    "gemini-helium": ( "minimal" , "low" , "medium" , "high" , "xhigh" ) , "gemini-3.6-flash": ( "minimal" , "low" , "medium" , "high" ) ,
    "gemini-3.5-flash-lite": ( "minimal" , "low" , "medium" , "high" ) , "gemini-3.1-flash-lite": ( "minimal" , "low" , "medium" , "high" ) ,
}


def _version( name: str ) -> tuple[ int , int ]:
    found = VERSION.search( name )
    return ( int( found[ 1 ] ) , int( found[ 2 ] or 0 ) ) if found else ( 0 , 0 )


def _efforts( service: str , name: str , row: Mapping[ str , Any ] ) -> list[ str ]:
    """How hard it can be told to think. None for a model that cannot be told."""
    if service == ai.CLAUDE:
        said = ( row.get( "capabilities" ) or {} ).get( "effort" )
        if not isinstance( said , dict ):
            return list( USUAL_EFFORTS )
        return [ each for each in ai.EFFORTS if isinstance( said.get( each ) , dict ) and said[ each ].get( "supported" ) ]
    if service == ai.GEMINI:
        return list( GEMINI_EFFORTS.get( name , USUAL_EFFORTS if _version( name ) >= ( 3 , 0 ) else () ) )
    if service == ai.MUSE or _version( name ) >= ( 6 , 0 ):
        without = service == ai.OPENAI and name.endswith( ( "-terra" , "-luna" ) )
        return [ *( [ "none" ] if without else [] ) , *USUAL_EFFORTS , "xhigh" , "max" ]
    return list( USUAL_EFFORTS )


def _made( row: Mapping[ str , Any ] ) -> float:
    if isinstance( row.get( "created" ) , int | float ):
        return float( row[ "created" ] )
    try:
        when = from_iso( str( row.get( "created_at" ) or "" ) )
    except ValueError:
        when = None
    return when.timestamp() if when is not None else 0.0


def read( service: str , rows: Iterable[ Any ] ) -> list[ Record ]:
    """The fitting models of a service's own list, newest first."""
    found = []
    for row in rows:
        if not isinstance( row , dict ):
            continue
        name = str( row.get( "id" ) or row.get( "name" ) or "" ).removeprefix( "models/" )
        if not ai.MODEL_NAME.match( name ) or not FITS[ service ].match( name ) or OTHER_JOBS.search( name if service != ai.CLAUDE else "" ):
            continue
        if service == ai.GEMINI and ( "generateContent" not in ( row.get( "supportedGenerationMethods" ) or [] ) or not row.get( "thinking" ) ):
            continue
        label = str( row.get( "display_name" ) or row.get( "displayName" ) or name )[ :100 ]
        found.append( ( _made( row ) , _version( name ) , { "id": name , "label": label , "efforts": _efforts( service , name , row ) } ) )
    found.sort( key=lambda each: each[ :2 ] , reverse=True )
    return [ each[ 2 ] for each in found[ :MOST ] ]


def automatic( service: str , held: Mapping[ str , Any ] | None ) -> str:
    """The newest of the usual family in a list, or the one that came with
    the app."""
    held = held or {}
    known = [ ( ( int( found[ 1 ] ) , int( found[ 2 ] or 0 ) ) , each[ "id" ] ) for each in held.get( "list" ) or [] if each[ "id" ] not in ( held.get( "bad" ) or [] ) and ( found := FAMILY[ service ].match( each[ "id" ] ) ) ]
    return max( known )[ 1 ] if known else ai.MODELS[ service ]


def is_due( held: Mapping[ str , Any ] | None ) -> bool:
    if not held or not held.get( "tried" ):
        return True
    return ( from_iso( held[ "tried" ] ) or utc_now() ) + ( RETRY if held.get( "error" ) else EVERY ) <= utc_now()


def fetch( service: str , key: str , before: Mapping[ str , Any ] | None ) -> Record:
    """A new list to keep. When the service does not answer, the old one
    stays, with the reason."""
    now , old = to_iso( utc_now() ) , { "list": [] , "at": "" , "bad": [] , **( before or {} ) }
    try:
        return { **old , "list": read( service , ai.listing( service , key ) ) , "at": now , "tried": now , "error": "" }
    except ( ai.AiError , ValueError , KeyError , TypeError , AttributeError ) as error:
        return { **old , "tried": now , "error": str( error ) or type( error ).__name__ }

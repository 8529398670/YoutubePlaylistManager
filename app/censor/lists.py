"""Which words are censored for one person, and what is said instead.

Three layers: config/censor.yaml, then the owner's changes, then the person's.
A layer holds only what was changed, so all else follows the one below it:

    sound     voice, silence or bleep
    voice     who says it: woman or man
    groups    group name: whether it is on
    instead   a word: what is said in its place, "" for silence
    off       words that are not censored after all
    add       rules of their own, as in the file
    allow     words that are never censored
"""
from __future__ import annotations

import functools
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass , field , replace
from pathlib import Path
from typing import Any

import yaml

from app.core import assets

FILE_NAME = "censor.yaml"
BUNDLED = assets.CODE_ROOT / "config" / FILE_NAME
SOUNDS = ( "voice" , "silence" , "bleep" )
VOICES = ( "woman" , "man" )
# The group of the words people add themselves.
OWN = "own"
MOST_WORDS = 500
# The most letters of a word, and of what is said instead.
LONGEST = 60
LAYER: dict[ str , Any ] = { "sound": "" , "voice": "" , "groups": {} , "instead": {} , "off": [] , "add": [] , "allow": [] }

# What the voice can be given to say.
SAID = re.compile( r"^[\w' ,.!-]{0,60}$" )
_LETTERS = re.compile( r"[^\w'*]+|_" )


def plain( text: str ) -> str:
    """A word as it is compared: small letters, digits, and apostrophes
    within it. "He'll" must not become "hell"."""
    return _LETTERS.sub( "" , text.lower().replace( "’" , "'" ).replace( "‘" , "'" ) ).strip( "'" )


def key_of( words: str ) -> str:
    """Several words are found together or apart, so they are compared
    without what is between them."""
    return "".join( plain( word ) for word in words.split() )


@dataclass( frozen=True )
class Rule:
    words: str
    group: str
    instead: str = ""
    name_ok: bool = False
    alone: bool = False

    @property
    def apart( self ) -> bool:
        """Whether it is written as several words."""
        return " " in self.words.strip()


@dataclass( frozen=True )
class Lists:
    """What is in force."""

    sound: str
    voice: str
    before: int
    after: int
    # Whether the words YouTube hides in its captions are censored.
    hidden: bool
    rules: Mapping[ str , Rule ] = field( default_factory=dict )
    inside: Mapping[ str , Rule ] = field( default_factory=dict )
    allow: frozenset[ str ] = frozenset()

    def says( self , text: str ) -> bool:
        """Whether the voice has this to say."""
        return any( rule.instead == text for rule in ( *self.rules.values() , *self.inside.values() ) )


class File:
    """censor.yaml, read and checked."""

    def __init__( self , raw: bytes , source: str ) -> None:
        self.source = source
        try:
            found = yaml.safe_load( raw )
        except yaml.YAMLError as error:
            raise RuntimeError( f"could not parse {source}: {error}" ) from None
        if not isinstance( found , dict ) or not isinstance( found.get( "groups" ) , dict ):
            raise RuntimeError( f"{source} has no groups of words" )
        self.sound = str( found.get( "sound" ) or SOUNDS[ 0 ] )
        if self.sound not in SOUNDS:
            raise RuntimeError( f"{source}: sound is one of {', '.join( SOUNDS )}" )
        self.voice = str( found.get( "voice" ) or VOICES[ 0 ] )
        if self.voice not in VOICES:
            raise RuntimeError( f"{source}: voice is one of {', '.join( VOICES )}" )
        padding = found.get( "padding" ) or {}
        self.before , self.after = ( self._milliseconds( padding.get( side , 0 ) ) for side in ( "before" , "after" ) )
        self.hidden = [ str( name ) for name in found.get( "hidden" ) or [] ]
        self.allow = [ str( words ) for words in found.get( "allow" ) or [] ]
        self.on: dict[ str , bool ] = {}
        self.words: dict[ str , list[ Rule ] ] = {}
        self.inside: dict[ str , list[ Rule ] ] = {}
        for name , group in found[ "groups" ].items():
            if not isinstance( group , dict ):
                raise RuntimeError( f"{source}: group {name} has no words" )
            self.on[ name ] = bool( group.get( "on" , True ) )
            self.words[ name ] = [ rule for entry in group.get( "words" ) or [] for rule in self._rules( name , entry ) ]
            self.inside[ name ] = [ rule for entry in group.get( "inside" ) or [] for rule in self._rules( name , entry ) ]

    def _milliseconds( self , value: Any ) -> int:
        if not isinstance( value , int ) or not 0 <= value <= 1000:
            raise RuntimeError( f"{self.source}: padding is 0 to 1000 milliseconds" )
        return value

    def _rules( self , group: str , entry: Any ) -> list[ Rule ]:
        if not isinstance( entry , dict ) or not isinstance( entry.get( "words" ) , list ) or not entry[ "words" ]:
            raise RuntimeError( f"{self.source}: a rule in {group} has no list of words: {entry!r}" )
        return rules_of( group , entry )


def rules_of( group: str , entry: Mapping[ str , Any ] ) -> list[ Rule ]:
    said = { "instead": str( entry.get( "instead" ) or "" ) , "name_ok": bool( entry.get( "name_ok" ) ) , "alone": bool( entry.get( "alone" ) ) }
    return [ Rule( str( words ) , group , **said ) for words in entry[ "words" ] if key_of( str( words ) ) ]


def load( config_dir: Path | str | None = None ) -> File:
    """The server's own copy, or else the one that ships with the app."""
    own = Path( config_dir ) / FILE_NAME if config_dir else None
    path = own if own is not None and own.is_file() else BUNDLED
    try:
        return File( path.read_bytes() , str( path ) )
    except OSError as error:
        raise RuntimeError( f"could not read {path}: {error.strerror}" ) from None


def layer( found: Mapping[ str , Any ] | None ) -> dict[ str , Any ]:
    return { **LAYER , **{ name: value for name , value in ( found or {} ).items() if name in LAYER } }


def _word( value: Any ) -> bool:
    return isinstance( value , str ) and 0 < len( value ) <= LONGEST and bool( key_of( value ) )


def _saying_ok( value: Any ) -> bool:
    return isinstance( value , str ) and bool( SAID.match( value ) )


def clean( found: Any ) -> dict[ str , Any ]:
    """Only what a layer can hold, for one that comes from a file."""
    given = found if isinstance( found , dict ) else {}
    groups , instead = ( given[ name ] if isinstance( given.get( name ) , dict ) else {} for name in ( "groups" , "instead" ) )
    off , add , allow = ( given[ name ][ :MOST_WORDS ] if isinstance( given.get( name ) , list ) else [] for name in ( "off" , "add" , "allow" ) )
    entries = [ { "words": [ word for word in each[ "words" ] if _word( word ) ] , "instead": each.get( "instead" ) or "" } for each in add if isinstance( each , dict ) and isinstance( each.get( "words" ) , list ) ]
    return {
        "sound": given.get( "sound" ) if given.get( "sound" ) in SOUNDS else "" , "voice": given.get( "voice" ) if given.get( "voice" ) in VOICES else "" ,
        "groups": { str( name )[ :LONGEST ]: on for name , on in list( groups.items() )[ :20 ] if isinstance( on , bool ) } ,
        "instead": { word: said for word , said in list( instead.items() )[ :MOST_WORDS ] if _word( word ) and _saying_ok( said ) } ,
        "off": [ word for word in off if _word( word ) ] , "allow": [ word for word in allow if _word( word ) ] ,
        "add": [ each for each in entries if each[ "words" ] and _saying_ok( each[ "instead" ] ) ] ,
    }


def merge( file: File , *layers: Mapping[ str , Any ] ) -> Lists:
    """Later layers come first. Changing nothing costs nothing: the result is
    kept for as long as the layers stay the same."""
    return _merged( file , json.dumps( [ layer( each ) for each in layers ] , sort_keys=True ) )


@functools.lru_cache( maxsize=64 )
def _merged( file: File , packed: str ) -> Lists:
    layers = json.loads( packed )
    sound , voice , on , allow = file.sound , file.voice , dict( file.on ) , { key_of( words ) for words in file.allow }
    off: set[ str ] = set()
    instead: dict[ str , str ] = {}
    added: dict[ str , Rule ] = {}
    for each in layers:
        sound , voice = each[ "sound" ] or sound , each[ "voice" ] or voice
        on.update( { name: value for name , value in each[ "groups" ].items() if name in file.on } )
        instead.update( { key_of( word ): said for word , said in each[ "instead" ].items() } )
        mine = { key_of( rule.words ): rule for entry in each[ "add" ] for rule in rules_of( OWN , entry ) }
        # What a later layer adds is censored there, whatever an earlier one
        # said about it, and what it takes off is off.
        off = ( off - mine.keys() ) | { key_of( word ) for word in each[ "off" ] }
        allow = ( allow - mine.keys() ) | { key_of( word ) for word in each[ "allow" ] }
        added = { **added , **mine }
    rules: dict[ str , Rule ] = {}
    inside: dict[ str , Rule ] = {}
    for name , wanted in on.items():
        if wanted:
            for into , found in ( ( rules , file.words[ name ] ) , ( inside , file.inside[ name ] ) ):
                for rule in found:
                    key = key_of( rule.words )
                    # The first counts. Written both ways, it is also found in
                    # several words.
                    if key not in into or ( rule.apart and not into[ key ].apart ):
                        into[ key ] = replace( into.get( key , rule ) , words=rule.words )
    rules.update( added )
    kept = { key: _saying( rule , instead.get( key ) ) for key , rule in rules.items() if key not in off and key not in allow }
    return Lists(
        sound=sound , voice=voice , before=file.before , after=file.after , hidden=any( on.get( name ) for name in file.hidden ) ,
        rules=kept , inside={ key: rule for key , rule in inside.items() if key not in off } , allow=frozenset( allow | off ) ,
    )


def _saying( rule: Rule , text: str | None ) -> Rule:
    return rule if text is None else replace( rule , instead=text )


"""Where the words of a list are in what was heard.

A video's words are kept as they were heard, and compared with a person's list
only when they are asked for, so changing a list never needs another scan.
Nothing is guessed: a word is on the list or it is not.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.censor.lists import Lists , Rule , key_of , plain

# What YouTube's captions show in place of a word.
HIDDEN = "[__]"
# The most words that make up one entry of a list, such as "for god's sake".
MOST_WORDS = 7
# Words further apart than this, in milliseconds, do not belong together.
PAUSE = 1200
# A word YouTube hides is the same as one that was heard this close to it.
SAME = 700
# A caption says when a word starts, and not when it ends.
CAPTION_LENGTH = 450
# No single word takes longer. Whisper's ends sometimes run into a silence.
LONGEST = 1500
_ENDS = re.compile( r"[.?!,;:…—]['\")\]]*$" )
_SENTENCE_ENDS = re.compile( r"[.?!…]['\")\]]*$" )
_MASKED = re.compile( r"^[\w']*\*[\w'*]*$" )


@dataclass( frozen=True )
class Word:
    """One word that was heard, in milliseconds from the start."""

    start: int
    end: int
    text: str


@dataclass( frozen=True )
class Cut:
    """What to censor. said is empty where it was not made out."""

    start: int
    end: int
    said: str
    instead: str
    group: str


@dataclass( frozen=True )
class _Found:
    first: int
    last: int
    rule: Rule


def _parts( word: str ) -> list[ str ]:
    """A word with a dash is also its parts: "half-assed"."""
    return [ part for part in re.split( r"[-‐‑–—/]" , word ) if plain( part ) ]


def _spread( words: Sequence[ Word ] ) -> list[ Word ]:
    """Words with a dash as several, each with its share of the time."""
    out = []
    for word in words:
        parts = _parts( word.text )
        if len( parts ) < 2:
            out.append( word )
            continue
        step = ( word.end - word.start ) / len( parts )
        # Only the last one ends with what the whole ended with.
        out.extend( Word( round( word.start + at * step ) , round( word.start + ( at + 1 ) * step ) , part ) for at , part in enumerate( parts ) )
    return out


def _forms( key: str ) -> tuple[ str , ... ]:
    """Somebody's: the word with an 's is the word."""
    return ( key , key[ :-2 ] ) if key.endswith( "'s" ) else ( key , )


class _Matcher:
    def __init__( self , lists: Lists , words: Sequence[ Word ] ) -> None:
        self.lists = lists
        self.words = words
        self.keys = [ plain( word.text ) for word in words ]
        # What every entry begins with. Most words begin none, and then there is
        # no need to put them together with the next ones.
        self.begun = { key[ :end ] for entries in ( lists.rules , lists.allow ) for key in entries for end in range( 1 , len( key ) + 1 ) }

    def starts_sentence( self , at: int ) -> bool:
        return at == 0 or bool( _SENTENCE_ENDS.search( self.words[ at - 1 ].text ) ) or self.words[ at ].start - self.words[ at - 1 ].end > PAUSE

    def stands_alone( self , first: int , last: int ) -> bool:
        before = first == 0 or bool( _ENDS.search( self.words[ first - 1 ].text ) ) or self.words[ first ].start - self.words[ first - 1 ].end > PAUSE
        after = last + 1 == len( self.words ) or bool( _ENDS.search( self.words[ last ].text ) ) or self.words[ last + 1 ].start - self.words[ last ].end > PAUSE
        return before and after

    def fits( self , rule: Rule , first: int , last: int ) -> bool:
        if rule.alone and not self.stands_alone( first , last ):
            return False
        # A name has a capital where a sentence does not start. One said as
        # the first word is taken for the other meaning.
        return not ( rule.name_ok and self.words[ first ].text[ :1 ].isupper() and not self.words[ first ].text.isupper() and not self.starts_sentence( first ) )

    def runs( self , at: int ) -> list[ tuple[ int , str ] ]:
        """The words from here on put together, longest first."""
        out , joined = [] , ""
        for last in range( at , min( at + MOST_WORDS , len( self.words ) ) ):
            if last > at and self.words[ last ].start - self.words[ last - 1 ].end > PAUSE:
                break
            joined += self.keys[ last ]
            out.append( ( last , joined ) )
            if joined not in self.begun:
                break
        return out[ ::-1 ]

    def rule_at( self , first: int , last: int , key: str ) -> Rule | None:
        for form in _forms( key ):
            rule = self.lists.rules.get( form )
            # A word written in one piece is not made of two: "as" and "s".
            if rule is not None and ( first == last or rule.apart ) and self.fits( rule , first , last ):
                return rule
        return None

    def within( self , at: int ) -> Rule | None:
        key = self.keys[ at ]
        return next( ( rule for part , rule in self.lists.inside.items() if part in key and self.fits( rule , at , at ) ) , None )

    def masked( self , at: int ) -> Rule | None:
        """One that was written with stars, such as f***."""
        text = self.keys[ at ]
        if not _MASKED.match( text ) or not text.strip( "*'" ):
            return None
        # A star is a letter, and a single one may be all that is missing.
        pattern = re.compile( "".join( r"[\w']+" if part.startswith( "*" ) else re.escape( part ) for part in re.findall( r"\*+|[^*]+" , text ) ) )
        return next( ( rule for key , rule in self.lists.rules.items() if not rule.apart and pattern.fullmatch( key ) ) , None )

    def find( self ) -> list[ _Found ]:
        out , at = [] , 0
        while at < len( self.words ):
            runs = self.runs( at ) if self.keys[ at ] else []
            allowed = next( ( last for last , key in runs if key in self.lists.allow ) , None )
            hit = next( ( ( last , rule ) for last , key in runs if ( rule := self.rule_at( at , last , key ) ) is not None ) , None )
            # Of both, the longer counts: "Dick Van Dyke" over "dick".
            if allowed is not None and ( hit is None or allowed >= hit[ 0 ] ):
                at = allowed + 1
                continue
            if hit is None and runs:
                rule = self.within( at ) or self.masked( at )
                hit = ( at , rule ) if rule is not None else None
            if hit is None:
                at += 1
                continue
            out.append( _Found( at , *hit ) )
            at = hit[ 0 ] + 1
        return out


def _cut( words: Sequence[ Word ] , found: _Found ) -> Cut:
    first , last = words[ found.first ] , words[ found.last ]
    end = min( last.end , last.start + LONGEST )
    said = " ".join( word.text.strip() for word in words[ found.first : found.last + 1 ] )
    return Cut( first.start , max( end , first.start + 1 ) , said , found.rule.instead , found.rule.group )


def _matches( lists: Lists , words: Sequence[ Word ] ) -> list[ Cut ]:
    spread = _spread( words )
    return [ _cut( spread , found ) for found in _Matcher( lists , spread ).find() ]


def is_hidden( text: str ) -> bool:
    return re.sub( r"\s" , "" , text ) == HIDDEN


def cuts( lists: Lists , heard: Sequence[ Sequence[ Word ] ] , captions: Sequence[ Word ] = () ) -> list[ Cut ]:
    """Everything to censor, in order and without overlaps.

    heard is what each model made of the same sound. A word counts when any of
    them heard it, since one often misses what another gets. captions are
    YouTube's own, with the words it hides.
    """
    found = [ cut for words in heard for cut in _matches( lists , words ) ]
    said = [ word for word in captions if not is_hidden( word.text ) ]
    found += [ Cut( cut.start , cut.start + CAPTION_LENGTH , cut.said , cut.instead , cut.group ) for cut in _matches( lists , said ) if not _near( found , cut.start ) ]
    if lists.hidden:
        found += [ Cut( word.start , word.start + CAPTION_LENGTH , "" , "" , "" ) for word in captions if is_hidden( word.text ) and not _near( found , word.start ) ]
    return _joined( sorted( found , key=lambda cut: ( cut.start , -cut.end ) ) , lists.before , lists.after )


def _near( found: Sequence[ Cut ] , at: int ) -> bool:
    return any( cut.start - SAME <= at <= cut.end + SAME // 2 for cut in found )


def _joined( found: list[ Cut ] , before: int , after: int ) -> list[ Cut ]:
    """With what is added around each, and those that touch as one."""
    out: list[ Cut ] = []
    for cut in found:
        start , end = max( cut.start - before , 0 ) , cut.end + after
        if out and start < out[ -1 ].end:
            last = out[ -1 ]
            # Two models on the same word say it once.
            same = key_of( last.said ) in key_of( cut.said ) or key_of( cut.said ) in key_of( last.said )
            longer = cut if len( key_of( cut.said ) ) > len( key_of( last.said ) ) else last
            if same:
                out[ -1 ] = Cut( last.start , max( last.end , end ) , longer.said , longer.instead or last.instead , longer.group or last.group )
                continue
            if cut.start >= last.end - after:
                # Two words in a row stay two, each with its own in place.
                out[ -1 ] = Cut( last.start , start , last.said , last.instead , last.group ) if start > last.start else last
                out.append( Cut( max( start , out[ -1 ].end ) , max( end , out[ -1 ].end + 1 ) , cut.said , cut.instead , cut.group ) )
                continue
            out[ -1 ] = Cut( last.start , max( last.end , end ) , last.said or cut.said , last.instead or cut.instead , last.group or cut.group )
            continue
        out.append( Cut( start , end , cut.said , cut.instead , cut.group ) )
    return out

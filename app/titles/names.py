"""Comparing names: whether two spellings are the same title, and whether a
person is named in a text."""
from __future__ import annotations

import re
import unicodedata

ARTICLES = { "the" , "a" , "an" }
ROMAN = { "ii": "2" , "iii": "3" , "iv": "4" , "vi": "6" , "vii": "7" , "viii": "8" , "ix": "9" }
NUMBERS = { "one": "1" , "two": "2" , "three": "3" , "four": "4" , "five": "5" , "six": "6" , "seven": "7" , "eight": "8" , "nine": "9" , "ten": "10" , "eleven": "11" , "twelve": "12" }
SHORT = { "pt": "part" , "vol": "volume" , "mr": "mister" , "dr": "doctor" , "st": "saint" }


def fold( value: object ) -> str:
    """What two spellings of a string have in common: no accents, case or
    punctuation, and & as "and"."""
    flat = unicodedata.normalize( "NFKD" , str( value or "" ).replace( "ı" , "i" ) )
    flat = "".join( letter for letter in flat if not unicodedata.combining( letter ) ).lower()
    flat = re.sub( r"['‘’ʼ`´]" , "" , flat.replace( "&" , " and " ) )
    return " ".join( re.sub( r"[^\w\s]+|_" , " " , flat ).split() )


def words( title: object ) -> list[ str ]:
    out = []
    for word in fold( title ).split():
        if word not in ARTICLES:
            word = SHORT.get( word , word )
            out.append( ROMAN.get( word ) or NUMBERS.get( word ) or word )
    return out


def key( title: object ) -> str:
    """The same for two titles that are the same."""
    return " ".join( words( title ) )


def _distance( a: str , b: str , limit: int ) -> int:
    if abs( len( a ) - len( b ) ) > limit:
        return limit + 1
    row = list( range( len( b ) + 1 ) )
    for i , one in enumerate( a , 1 ):
        above , row = row , [ i ]
        for j , other in enumerate( b , 1 ):
            row.append( min( above[ j ] + 1 , row[ j - 1 ] + 1 , above[ j - 1 ] + ( one != other ) ) )
        if min( row ) > limit:
            return limit + 1
    return row[ -1 ]


def alike( a: object , b: object ) -> str:
    """same, near (a letter or a small word off, or one is the other with a
    subtitle) or ""."""
    one , two = words( a ) , words( b )
    x , y = " ".join( one ) , " ".join( two )
    if not x or not y:
        return ""
    if x == y or x.replace( " " , "" ) == y.replace( " " , "" ):
        return "same"
    # Rocky 2 is not Rocky 3, however close the spelling.
    if sorted( word for word in one if word.isdigit() ) != sorted( word for word in two if word.isdigit() ):
        return ""
    limit = int( max( len( x ) , len( y ) ) * 0.12 )
    if limit and _distance( x , y , limit ) <= limit:
        return "near"
    for long , short in ( ( a , y ) , ( b , x ) ):
        main = re.split( r"\s*[:–—]\s+|\s+-\s+" , str( long ) , maxsplit=1 )
        if len( main ) == 2 and key( main[ 0 ] ) == short:
            return "near"
    return ""


def names_person( folded_text: str , person: str ) -> bool:
    """Whether a folded text has a person's full name. One word is not
    enough: too many people and too many words are called Grant."""
    name = fold( person )
    return " " in name and f" {name} " in f" {folded_text} "

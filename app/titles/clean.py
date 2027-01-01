"""Reading a YouTube title and description for what the film may be called.

Plain rules. They only make suggestions, best first: every one is checked
against the film databases before it is believed, so a wrong one costs a
lookup and nothing else.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass , field

from app.titles import names

YEAR = re.compile( r"(?<![\d$£€,.])(19[0-3]\d|19[4-9]\d|20[0-4]\d)(?![\d%]|s\b|p\b)" )
IMDB_ID = re.compile( r"imdb\.com/(?:[a-z]{2}/)?title/(tt\d{7,10})" , re.IGNORECASE )
EPISODE = re.compile( r"\bs(?:eason|eries)?\.?\s*0*(\d{1,3})\s*[,:.|/–-]*\s*(?:e|ep|episode)\.?\s*#?0*(\d{1,4})\b" , re.IGNORECASE )
QUOTED = re.compile( r"[\"“”„«]([^\"“”„«»]{2,80})[\"“”»]|(?:^|[\s:(♦])['‘]([^'‘’]{3,80})['’](?=[\s,.:)|♦-]|$)" )
SEGMENTS = re.compile( r"\s*[|•♦●★]+\s*|\s+(?:-|–|—|//|~)+\s+|—|\s+I\s+|\s*[\[\]]\s*" )
LABEL = re.compile( r"^\W*(original title|film title|movie title|full title|title|film|movie|movie name|film name|alternative title|alternate title|also known as|aka)\s*:\s*(.*)$" , re.IGNORECASE )
YEAR_LABEL = re.compile( r"^\W*(?:release year|release date|released?|year|initial release|first aired|air date)\s*:\s*(.*)$" , re.IGNORECASE )
SHOUT = re.compile( r"[^\w\s'’\"“”‘&:;,.!?()\[\]/|•♦●★#@$%*+=~—–-]+" )

# Words that sell a video. A part made only of these is not a title.
PROMO = re.compile(
    r"\b(?:free|exclusive|full|complete|entire|whole|classic|old|vintage|original|remastered|restored|refurbished|colou?ri[sz]ed|uncut|hd|uhd|fhd|4k|4kuhd|1080p|720p|blu-?ray|b&w|bw|black[ -]and[ -]white|english|in english|hollywood|american|british|length|"
    r"movies?|films?|flim|feature|cinema|noir|film-noir|pre-code|crime|drama|dramas|comedy|comedies|romance|romantic|romcom|mystery|thriller|suspense|western|westerns|horror|adventure|action|sci-fi|science fiction|musical|war|family|biography|history|fantasy|screwball|spy|detective|psychological|holiday|christmas|"
    r"subtitles?|subs|subtitled|legendado|dubbed|with|and|the|a|an|of|on|in|to|for|watch|online|now|best|top|great|ever|made|must see|public domain|tv|television|series|show|episode|pilot|unsold|unaired|rare|lost|retrospective|timeless|masterpiece|golden age|criterion|collection|lifetime|hallmark|youtube|based|true|story|love)\b" ,
    re.IGNORECASE ,
)
# Cut off the end of a part: "Hot Saturday Full Movie", "Impact Is Another Gem".
TAIL = re.compile(
    r"\s*(?:[-–—:,(]\s*)?(?:\b(?:free\s+)?(?:hd\s+)?(?:full|complete)\s+(?:length\s+)?(?:hd\s+)?(?:\w+\s+)?(?:movie|film|episode)s?\b.*|\bfree\s+(?:full\s+)?movie\b.*|\b(?:film|movie)\s+in\s+(?:english|hd|4k)\b.*|\bwatch\s+(?:for\s+)?free\b.*"
    r"|\b(?:starring|staring|feat\.?|ft\.?|directed by|remastered by)\s+(?=[A-Z]).*|\((?:ft|feat|starring|subtitles|clean|free|full|adventure|colou?r)[^)]*\)?.*|\bin full\b.*)$" ,
    re.IGNORECASE ,
)
# "Ginger in the Morning with Sissy Spacek", but also "My Life with Caroline".
WITH = re.compile( r"^(.*?\S)\s+[Ww](?:ith|ITH)\s+([A-Z].*)$" )
LEAD = re.compile( r"^\s*(?:(?:free|full|classic|complete)\s+(?:full\s+)?(?:movie|film)s?\s*[-:–]\s*|(?:unaired|unsold|rare|lost)\s+(?:tv\s+)?pilot(?:\s+(?:of|for))?\s+|presenting\s+|watch\s+|title:\s*|the film\s+)" , re.IGNORECASE )
SMALL = { "a" , "an" , "the" , "of" , "in" , "on" , "at" , "to" , "for" , "and" , "or" , "by" , "from" , "with" , "is" , "my" , "your" , "vs" , "vs." , "&" , "de" , "la" , "le" , "du" , "as" , "into" , "but" , "nor" }
# "Gidget is a lighthearted teen comedy", "Affair in Trinidad follows ...".
SAYS = re.compile( r"\s(?:is an?|is the|stars|starring|follows|tells|was an?|centers|blends|features|remains|captures|delivers)\s" )

LABELLED = 6
QUOTE = 5
WITH_YEAR = 5
WHOLE = 5
PART = 4
IN_TEXT = 3
HASHTAG = 2

MOST = 12


@dataclass
class Guess:
    """Something the film may be called. year is one written next to it. own is
    False for a name the video itself does not say, but a viewer or an AI
    does: that takes more to believe."""

    name: str
    weight: int
    year: int = 0
    own: bool = True


@dataclass
class Reading:
    guesses: list[ Guess ] = field( default_factory=list )
    # Years that belong to the film as far as anyone can tell: in the YouTube
    # title, or after "Release year:".
    years: set[ int ] = field( default_factory=set )
    imdb_ids: list[ str ] = field( default_factory=list )
    # (season, number), and what the episode's show may be called.
    episode: tuple[ int , int ] | None = None
    # What stands before the episode's numbers, folded: its show, as a rule.
    # The episode's own name comes after them.
    before: str = ""
    # Everything, folded, to look for people in.
    text: str = ""


def plain( text: str ) -> str:
    """No emojis or decoration, and letters written the usual way."""
    flat = unicodedata.normalize( "NFKC" , text or "" ).replace( "İ" , "I" ).replace( "ı" , "i" ).replace( "İ" , "I" )
    return re.sub( r"[ \t]+" , " " , SHOUT.sub( " " , flat ) ).strip()


def _trim( name: str ) -> str:
    name = LEAD.sub( "" , name.strip() )
    name = TAIL.sub( "" , name )
    name = re.sub( r"\([^)]*\)?|\[[^\]]*\]?" , " " , name )
    name = re.sub( r"#\w+|@\w+|https?://\S+" , " " , name )
    return re.sub( r"\s{2,}" , " " , name ).strip( " \t-–—:;,.|/\"“”'‘’*~=" )


def _is_promo( name: str ) -> bool:
    return not re.sub( r"[\W\d_]+" , "" , PROMO.sub( " " , name ) )


def _title_run( text: str ) -> str:
    """The capitalised words a piece of text ends with: "it stars him in
    Kisses for Breakfast" gives "Kisses for Breakfast"."""
    run: list[ str ] = []
    for word in reversed( text.split() ):
        bare = word.strip( "\"“”'‘’(,:!?" )
        if not bare or bare[ 0 ].isupper() or bare[ 0 ].isdigit() or bare.lower() in SMALL:
            run.append( word )
        else:
            break
    run.reverse()
    while run and run[ 0 ].lower() in SMALL and not run[ 0 ][ 0 ].isupper():
        run.pop( 0 )
    return " ".join( run )


class _Pile:
    def __init__( self ) -> None:
        self.found: dict[ tuple[ str , int ] , Guess ] = {}

    def add( self , name: str , weight: int , year: int = 0 , even_promo: bool = False ) -> None:
        name = _trim( name )
        cast = WITH.match( name )
        if cast is not None:
            # A few words may belong to the name. Then the whole comes first,
            # as what is left without them may be another film's name.
            if len( cast.group( 2 ).split() ) <= 4:
                self._add( name , weight , year , even_promo )
                weight = min( weight , IN_TEXT )
            name = _trim( cast.group( 1 ) )
        self._add( name , weight , year , even_promo )

    def _add( self , name: str , weight: int , year: int , even_promo: bool ) -> None:
        key = names.key( name )
        if not key or len( name ) > 90 or len( key.split() ) > 12:
            return
        if not even_promo and _is_promo( name ):
            return
        held = self.found.get( ( key , year ) )
        if held is None or held.weight < weight:
            self.found[ ( key , year ) ] = Guess( name , weight , year )


def _from_title( pile: _Pile , title: str ) -> None:
    years = [ int( year ) for year in YEAR.findall( title ) ]
    only = years[ 0 ] if len( set( years ) ) == 1 else 0
    # A whole title that is short is usually just the title: "Emma", "Holiday".
    pile.add( title , WHOLE , only , even_promo=not re.search( r"[|]" , title ) )
    for match in QUOTED.finditer( title ):
        pile.add( match.group( 1 ) or match.group( 2 ) , QUOTE , only , even_promo=True )
    for match in YEAR.finditer( title ):
        before = title[ :match.start() ].rstrip( " (-–—,|:[" )
        parts = [ part for part in SEGMENTS.split( before ) if part.strip() ]
        if parts:
            pile.add( parts[ -1 ] , WITH_YEAR , int( match.group() ) , even_promo=True )
            if len( parts ) > 1:
                pile.add( " - ".join( parts[ -2: ] ) , PART , int( match.group() ) )
            for lead in ( r"^.*?[!?]\s+(?=[A-Z])" , r"^.*:\s+" , r"^.*[\"”]\s+(?=[A-Z])" , r"^.*?\bin\s+(?=[A-Z\"“])" , r"^.*?\bof\s+(?=[A-Z])" ):
                cut = re.sub( lead , "" , parts[ -1 ] , count=1 )
                if cut != parts[ -1 ]:
                    pile.add( cut , PART , int( match.group() ) )
    # "Holiday" is a word that sells, and a film.
    pile.add( YEAR.sub( " " , SEGMENTS.split( title )[ 0 ] ) , IN_TEXT , only , even_promo=True )
    for part in SEGMENTS.split( title ):
        pile.add( YEAR.sub( " " , part ) , PART , only )
        inside = re.search( r"\bin\s+([A-Z].*)$" , part )
        if inside:
            pile.add( YEAR.sub( " " , inside.group( 1 ) ) , IN_TEXT , only )


def _from_description( pile: _Pile , reading: Reading , description: str ) -> None:
    lines = [ line.strip() for line in description.splitlines() ]
    for at , line in enumerate( lines ):
        for pattern in ( LABEL , YEAR_LABEL ):
            match = pattern.match( line )
            if match is None:
                continue
            value = match.group( match.lastindex or 1 ).strip() or next( ( other for other in lines[ at + 1:at + 4 ] if other ) , "" )
            year = YEAR.search( value )
            if pattern is YEAR_LABEL:
                if year:
                    reading.years.add( int( year.group() ) )
            else:
                pile.add( YEAR.split( value )[ 0 ] if year and year.start() > 2 else value , LABELLED , int( year.group() ) if year else 0 , even_promo=True )
    body = "\n".join( lines )
    for match in re.finditer( r"([^\n.|•()]{2,120}?)\s*[(\[,]\s*(19\d\d|20[0-4]\d)\b" , body ):
        run = _title_run( match.group( 1 ) )
        if run:
            pile.add( run , IN_TEXT , int( match.group( 2 ) ) )
    for match in SAYS.finditer( body[ :1500 ] ):
        before = re.split( r"[\n.!?]\s*|,\s+" , body[ :match.start() ] )[ -1 ]
        run = _title_run( before )
        if run:
            pile.add( run , IN_TEXT )
    for match in QUOTED.finditer( body[ :1500 ] ):
        pile.add( match.group( 1 ) or match.group( 2 ) , HASHTAG )
    first = next( ( line for line in lines if line ) , "" )
    if 2 < len( first ) < 120 and not first.startswith( "http" ):
        for part in SEGMENTS.split( first ):
            year = YEAR.search( part )
            pile.add( YEAR.split( part )[ 0 ] if year and year.start() > 2 else part , IN_TEXT , int( year.group() ) if year else 0 )
    for tag in re.findall( r"#(\w{4,40})" , description )[ :6 ]:
        spaced = re.sub( r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Za-z])(?=\d)" , " " , tag )
        year = YEAR.search( spaced )
        pile.add( YEAR.sub( " " , spaced ) , HASHTAG , int( year.group() ) if year else 0 )


def read( title: str , description: str ) -> Reading:
    title , body = plain( title ) , plain_lines( description )
    reading = Reading( text=names.fold( f"{title}\n{body}" ) )
    reading.years.update( int( year ) for year in YEAR.findall( title ) )
    reading.imdb_ids = list( dict.fromkeys( IMDB_ID.findall( description or "" ) ) )
    episode = EPISODE.search( title ) or EPISODE.search( body[ :1500 ] )
    if episode:
        reading.episode = ( int( episode.group( 1 ) ) , int( episode.group( 2 ) ) )
    pile = _Pile()
    _from_title( pile , title )
    _from_description( pile , reading , body )
    if episode:
        source = title if EPISODE.search( title ) else body
        around = EPISODE.search( source )
        if around:
            reading.before = names.fold( title if source is not title else source[ :around.start() ] )
            for piece in ( source[ :around.start() ] , source[ around.end(): ] ):
                for part in re.split( r"[\n|]|\s[-–—]\s" , piece )[ -3: ] if piece is not None else []:
                    pile.add( part , PART )
    reading.guesses = sorted( pile.found.values() , key=lambda guess: -guess.weight )[ :MOST ]
    return reading


def plain_lines( text: str ) -> str:
    return "\n".join( plain( line ) for line in ( text or "" ).splitlines() )

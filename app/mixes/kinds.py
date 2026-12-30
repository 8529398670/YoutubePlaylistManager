"""What kind of video each one is: music, vlog, podcast and so on.

In order: what the person said about the video or its channel, a clear sign in
the title, what most of the channel's videos are, and last YouTube's category
and the length. Plain patterns, no AI, so it can always be said why.

What a person said is one encrypted record each. Nothing about it goes in the
shared catalog.
"""
from __future__ import annotations

import re
from collections import Counter , defaultdict
from dataclasses import dataclass , field
from typing import Any , Iterable , Mapping

from app.core.db import BUCKET_KINDS , BUCKET_USERS , Store

MUSIC = "music"
VLOG = "vlog"
PODCAST = "podcast"
ASMR = "asmr"
TV = "tv"
MOVIE = "movie"
LEARNING = "learning"
OTHER = "other"
KINDS = ( MUSIC , VLOG , PODCAST , ASMR , TV , MOVIE , LEARNING , OTHER )

# How many of a channel's videos have to be of a kind, and what share of them,
# before the rest are taken for it as well.
FEWEST = 3
MOST = 0.6


def _any( *words: str ) -> re.Pattern[ str ]:
    return re.compile( "|".join( words ) , re.IGNORECASE )


ASMR_WORDS = _any( r"\basmr" , r"asmr\b" )
# "S1 E23", "Season 4, Episode 5", "SERIES 3, EPISODE 15".
EPISODE = re.compile( r"\bs(?:eason|eries)?\s*0*(\d{1,3})\s*[,:.|–-]*\s*(?:e|ep|episode)\.?\s*0*(\d{1,4})\b" , re.IGNORECASE )
TV_WORDS = _any( r"\bfull episodes?\b" , r"\(episode #" , r"\bgeneral hospital\b" , r"\bsitcom\b" , r"\bcomplete ep(?:isode)?\b" , r"\(short episode\)" )
FILM_WORDS = _any( r"\bfull[ -](?:length )?(?:\w+ )?(?:movie|film)s?\b" , r"\bfilm[ -]noir\b" , r"\bnoir\b" , r"\bmovies?\b" , r"\bfilms?\b" , r"\bwestern\b" , r"\bblack[ -]and[ -]white\b" , r"\bstarring\b" , r"\b(?:19[1-9]\d|20[0-2]\d)\b" )
SONG_WORDS = _any( r"\bed sullivan\b" , r"\bmidnight special\b" , r"\bofficial (?:music |lyric |hd |4k )*(?:video|audio)\b" , r"\bmusic video\b" , r"\blyrics?\b" , r"\bvisuali[sz]er\b" , r"\bkaraoke\b" , r"\bfull album\b" )
SONG_CHANNEL = _any( r"\bed sullivan\b" , r"\bmidnight special\b" , r"vevo$" , r" - topic$" , r"\brecords\b" )
MIX_WORDS = _any( r"\bplaylist\b" , r"\b(?:house|dj|jazz|lofi|lo-fi|chill|study|music|vibes?) (?:mix|set)\b" )
FILM_CHANNEL = _any( r"\bcinema\b" , r"\bfilms?\b" , r"\bmovies?\b" , r"\bcult hollywood\b" , r"\bclassic cult\b" )
# An advert for something else, which no mix takes.
TRAILER_WORDS = _any( r"\btrailer\b" , r"\bteaser\b" , r"\bblack screen\b" )
TALK_WORDS = _any( r"\bpodcast\b" , r"\bpdcst\b" , r"\bpod\b" , r"\bepisode \d+" , r"\bep\.? ?\d+\b" )
TALK_CHANNEL = _any( r"podcast" , r"pdcst" )
VLOG_WORDS = _any(
    r"vlog" , r"\bday in (?:my|the|our) life\b" , r"\b(?:day|week|weekend|month|morning|night) (?:in|with|of) (?:my|the|our|me|us)\b" , r"\bin (?:my|the) life\b" , r"\bget(?:ting)? (?:un)?ready\b" , r"\bgrwm\b" ,
    r"\bhaul\b" , r"\btry[ -]on\b" , r"\bwhat i (?:eat|do|wear)\b" , r"\bmorning routine\b" , r"\bnight routine\b" , r"\bday in the life\b" , r"\bcome with me\b" , r"\bapartment tour\b" , r"\bwhat'?s in my\b" , r"\bbts of\b" , r"\b(?:game ?day) (?:as|with|in)\b" ,
)
LEARN_WORDS = _any(
    r"\btutorial\b" , r"\bexplained\b" , r"\blecture\b" , r"\bdocumentary\b" , r"\bintroduction to\b" , r"\bhow to\b" , r"\bhow (?:does|do|is|are)\b" , r"\bcrash course\b" , r"\blesson\b" , r"\bfor beginners\b" , r"\bcourse\b" , r"\bscience\b" , r"\bphysics\b" ,
    r"\bbiology\b" , r"\bgeolog" , r"\bchemistry\b" , r"\bmath" , r"\bprogramming\b" , r"\belectronics\b" , r"\bengineering\b" , r"\bnclex\b" ,
)

# YouTube's categories: https://developers.google.com/youtube/v3/docs/videoCategories
CATEGORIES = { "10": MUSIC , "27": LEARNING , "28": LEARNING , "35": LEARNING , "43": TV , "30": MOVIE , "26": VLOG , "19": VLOG }
FILM_CATEGORY = "1"
PEOPLE_CATEGORY = "22"

MINUTE = 60


def episode_of( title: str ) -> tuple[ str , int , int ] | None:
    """(the show, season, episode) of a title that names them."""
    found = EPISODE.search( title )
    if found is None:
        return None
    # The show is named before its season, or right after it.
    before = re.split( r"[|]" , title[ :found.start() ] )
    show = next( ( part for part in reversed( before ) if re.search( r"\w" , part ) ) , "" ) if "|" not in title[ found.end(): ] else ""
    if not show:
        show = title[ :found.start() ]
    after = [ part for part in re.split( r"[|]" , title[ found.end(): ] ) if re.search( r"\w" , part ) ]
    # "Super Agent Much? - SERIES 3, EPISODE 15 | Totally Spies": what comes
    # last is the show, when something does.
    name = after[ -1 ] if after and "|" in title[ found.end(): ] else show
    return re.sub( r"[^a-z0-9]+" , " " , name.lower() ).strip() , int( found.group( 1 ) ) , int( found.group( 2 ) )


def is_trailer( title: str ) -> bool:
    return TRAILER_WORDS.search( title ) is not None


def by_title( title: str , channel: str , duration: int ) -> str:
    """The kind a title says outright, or ""."""
    minutes = duration / MINUTE
    if ASMR_WORDS.search( title ) or ASMR_WORDS.search( channel ):
        return ASMR
    if minutes < 100 and ( EPISODE.search( title ) or TV_WORDS.search( title ) ):
        return TV
    if minutes < 20 and ( SONG_WORDS.search( title ) or SONG_CHANNEL.search( channel ) ):
        return MUSIC
    if VLOG_WORDS.search( title ) and minutes < 75:
        return VLOG
    if minutes >= 20 and ( TALK_WORDS.search( title ) or TALK_CHANNEL.search( channel ) ):
        return PODCAST
    if minutes >= 20 and MIX_WORDS.search( title ):
        return MUSIC
    if minutes >= 50 and ( FILM_WORDS.search( title ) or FILM_CHANNEL.search( channel ) ) and not re.search( r"\bdocumentary\b" , title , re.IGNORECASE ):
        return MOVIE
    if LEARN_WORDS.search( title ):
        return LEARNING
    return ""


def by_category( category: str , topics: str , duration: int ) -> str:
    """The kind YouTube's own labels and the length point to."""
    minutes = duration / MINUTE
    said = topics.lower()
    if category == "10" or ( "music" in said and minutes < 12 ):
        return MUSIC
    if category in CATEGORIES and not ( category in ( "26" , "19" ) and minutes >= 40 ):
        return CATEGORIES[ category ]
    if category == FILM_CATEGORY and minutes >= 55:
        return MOVIE
    if "television" in said and 10 <= minutes < 65:
        return TV
    if minutes >= 40:
        return PODCAST
    return VLOG if category == PEOPLE_CATEGORY else OTHER


@dataclass
class Said:
    """What a person said about the kind of single videos and of channels."""

    videos: dict[ str , str ] = field( default_factory=dict )
    channels: dict[ str , str ] = field( default_factory=dict )


def said_by( store: Store , user_id: int ) -> Said:
    record = store.get( BUCKET_KINDS , user_id ) or {}
    return Said( dict( record.get( "videos" ) or {} ) , dict( record.get( "channels" ) or {} ) )


def say( store: Store , user_id: int , kind: str , video: str = "" , channel: str = "" ) -> None:
    """kind "" takes back what was said."""
    with store.transaction() as tx:
        record = tx.get( BUCKET_KINDS , user_id ) or { "user_id": user_id , "videos": {} , "channels": {} }
        for part , key in ( ( "videos" , video ) , ( "channels" , channel ) ):
            if key and kind:
                record[ part ][ key ] = kind
            elif key:
                record[ part ].pop( key , None )
        tx.put( BUCKET_KINDS , user_id , record )


def sweep( store: Store ) -> int:
    people = { key for key , _ in store.all( BUCKET_USERS ) }
    if all( key in people for key , _ in store.all( BUCKET_KINDS ) ):
        return 0
    return store.delete_where( BUCKET_KINDS , lambda key , _: key not in people )


class Sorter:
    """Tells kinds, once it has seen what there is of each channel."""

    def __init__( self , said: Said | None = None ) -> None:
        self.said = said or Said()
        self.seen: dict[ str , Counter[ str ] ] = defaultdict( Counter )
        self.known: dict[ str , str ] = {}

    def learn( self , rows: Iterable[ Mapping[ str , Any ] ] ) -> None:
        """rows have id, title, channel_id, channel_title, duration and, from
        the catalog, category and topics."""
        for row in rows:
            channel = row.get( "channel_id" ) or ""
            if not channel or not row.get( "duration" ):
                continue
            kind = self.plain( row )
            if kind != OTHER:
                self.seen[ channel ][ kind ] += 1

    def plain( self , row: Mapping[ str , Any ] ) -> str:
        title , channel , duration = row.get( "title" ) or "" , row.get( "channel_title" ) or "" , int( row.get( "duration" ) or 0 )
        return by_title( title , channel , duration ) or by_category( str( row.get( "category" ) or "" ) , row.get( "topics" ) or "" , duration )

    def usual( self , channel: str ) -> str:
        """What most of a channel's videos are, or ""."""
        found = self.seen.get( channel )
        if not found:
            return ""
        kind , count = found.most_common( 1 )[ 0 ]
        total = sum( found.values() )
        return kind if total >= FEWEST and count / total >= MOST else ""

    def of( self , row: Mapping[ str , Any ] ) -> tuple[ str , str ]:
        """(kind, why): why is said, title, channel or youtube."""
        video , channel = row.get( "id" ) or "" , row.get( "channel_id" ) or ""
        if video in self.said.videos:
            return self.said.videos[ video ] , "said"
        if channel in self.said.channels:
            return self.said.channels[ channel ] , "said"
        title , duration = row.get( "title" ) or "" , int( row.get( "duration" ) or 0 )
        kind = by_title( title , row.get( "channel_title" ) or "" , duration )
        if kind:
            return kind , "title"
        kind = self.usual( channel )
        # A film or an episode has its length; a clip of one does not.
        if kind and not ( kind == MOVIE and duration < 45 * MINUTE ) and not ( kind == TV and duration < 8 * MINUTE ) and not ( kind == PODCAST and duration < 12 * MINUTE ) and not ( kind == MUSIC and duration > 20 * MINUTE ):
            return kind , "channel"
        return by_category( str( row.get( "category" ) or "" ) , row.get( "topics" ) or "" , duration ) , "youtube"

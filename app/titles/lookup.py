"""Asking the film databases what they have under a name.

IMDb's own search box, Wikipedia and TVmaze need no key. TMDB and OMDb are
asked too when the owner has added a key. One that fails is left out: the
others may still know.
"""
from __future__ import annotations

import re
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass , field , replace
from typing import Any
from urllib.parse import quote , urlencode

from app.titles import names , net

MOVIE = "movie"
SHOW = "show"
EPISODE = "episode"

IMDB_KINDS = {
    "movie": MOVIE , "tvMovie": MOVIE , "tvSpecial": MOVIE , "video": MOVIE , "short": MOVIE , "tvShort": MOVIE ,
    "tvSeries": SHOW , "tvMiniSeries": SHOW , "tvEpisode": EPISODE ,
}
TITLE_ID = re.compile( r"^tt\d{7,10}$" )
APPLE_ID = re.compile( r"^umc\.c[a-z]{2}\.[a-z0-9]{10,40}$" )
WIKI_KIND = re.compile( r"\b(?:((?:18|19|20)\d\d)\s.*?)?\b(film|movie|television series|tv series|sitcom|miniseries)\b(?:.*?\b(?:directed )?by (.+))?" , re.IGNORECASE )
WIKI_NOT = re.compile( r"\b(?:director|actor|actress|genre|list|company|studio|festival|award|soundtrack|album|song|franchise|topics)\b" , re.IGNORECASE )
WIKI_NOTE = re.compile( r"\s*\([^)]*(?:film|movie|series|miniseries)[^)]*\)\s*$" , re.IGNORECASE )
REMEMBERED = 600


@dataclass( frozen=True )
class Film:
    """One title in a database. A field the database does not have is empty."""

    name: str
    year: int = 0
    kind: str = MOVIE
    source: str = ""
    imdb_id: str = ""
    cast: tuple[ str , ... ] = ()
    directors: tuple[ str , ... ] = ()
    minutes: int = 0
    other_names: tuple[ str , ... ] = ()
    ref: str = ""


@dataclass( frozen=True )
class Episode:
    show: Film
    season: int
    number: int
    name: str


@dataclass
class Keys:
    tmdb: str = ""
    omdb: str = ""
    # The last few answers, so one name is asked once for several videos.
    held: OrderedDict[ tuple[ str , ... ] , Any ] = field( default_factory=OrderedDict )
    lock: threading.Lock = field( default_factory=threading.Lock )


def _held( keys: Keys , what: tuple[ str , ... ] , ask: Callable[ [] , Any ] ) -> Any:
    with keys.lock:
        if what in keys.held:
            keys.held.move_to_end( what )
            return keys.held[ what ]
    answer = ask()
    with keys.lock:
        keys.held[ what ] = answer
        while len( keys.held ) > REMEMBERED:
            keys.held.popitem( last=False )
    return answer


def _year( value: object ) -> int:
    found = re.search( r"(?:18|19|20)\d\d" , str( value or "" ) )
    return int( found.group() ) if found else 0


def imdb( query: str ) -> list[ Film ]:
    asked = " ".join( re.sub( r"[^\w\s']+" , " " , query.lower() ).split() )[ :100 ]
    if not asked:
        return []
    answer = net.get_json( f"https://v3.sg.media-imdb.com/suggestion/x/{quote( asked , safe='' )}.json" )
    out = []
    for row in ( answer or {} ).get( "d" ) or []:
        kind , ident = IMDB_KINDS.get( str( row.get( "qid" ) or "" ) ) , str( row.get( "id" ) or "" )
        if kind and TITLE_ID.match( ident ) and row.get( "l" ):
            cast = tuple( name.strip() for name in str( row.get( "s" ) or "" ).split( "," ) if name.strip() )
            out.append( Film( str( row[ "l" ] ) , _year( row.get( "y" ) ) , kind , "imdb" , ident , cast , ref=ident ) )
    return out


def wikipedia( query: str ) -> list[ Film ]:
    """Its short descriptions read "1941 film by Preston Sturges"."""
    answer = net.get_json( "https://en.wikipedia.org/w/rest.php/v1/search/page?" + urlencode( { "q": query , "limit": 10 } ) )
    out = []
    for page in ( answer or {} ).get( "pages" ) or []:
        said = str( page.get( "description" ) or "" )
        match = WIKI_KIND.search( said )
        if match is None or WIKI_NOT.search( said ):
            continue
        kind = MOVIE if match.group( 2 ).lower() in ( "film" , "movie" ) else SHOW
        directors = tuple( name.strip() for name in re.split( r",| and " , match.group( 3 ) or "" ) if name.strip() )
        out.append( Film( WIKI_NOTE.sub( "" , str( page.get( "title" ) or "" ) ) , _year( said ) , kind , "wikipedia" , directors=directors , ref=str( page.get( "key" ) or "" ) ) )
    return out


def tmdb( key: str , query: str , year: int = 0 ) -> list[ Film ]:
    asked = { "api_key": key , "query": query , "include_adult": "false" }
    if year:
        asked[ "year" ] = str( year )
    answer = net.get_json( f"https://api.themoviedb.org/3/search/{'movie' if year else 'multi'}?" + urlencode( asked ) )
    out = []
    for row in ( ( answer or {} ).get( "results" ) or [] )[ :8 ]:
        media = row.get( "media_type" ) or "movie"
        if media in ( "movie" , "tv" ):
            name , first = str( row.get( "title" ) or row.get( "name" ) or "" ) , str( row.get( "original_title" ) or row.get( "original_name" ) or "" )
            out.append( Film( name , _year( row.get( "release_date" ) or row.get( "first_air_date" ) ) , MOVIE if media == "movie" else SHOW , "tmdb" , other_names=( first , ) if first and first != name else () , ref=f"{media}/{row.get( 'id' )}" ) )
    return out


def tmdb_details( key: str , ref: str ) -> Film | None:
    if not re.fullmatch( r"(?:movie|tv)/\d+" , ref ):
        return None
    row = net.get_json( f"https://api.themoviedb.org/3/{ref}?" + urlencode( { "api_key": key , "append_to_response": "credits,external_ids,alternative_titles" } ) )
    credits = row.get( "credits" ) or {}
    others = ( row.get( "alternative_titles" ) or {} ).get( "titles" ) or []
    ident = str( ( row.get( "external_ids" ) or {} ).get( "imdb_id" ) or row.get( "imdb_id" ) or "" )
    return Film(
        str( row.get( "title" ) or row.get( "name" ) or "" ) , _year( row.get( "release_date" ) or row.get( "first_air_date" ) ) , MOVIE if ref.startswith( "movie" ) else SHOW , "tmdb" ,
        ident if TITLE_ID.match( ident ) else "" ,
        tuple( str( person.get( "name" ) ) for person in ( credits.get( "cast" ) or [] )[ :15 ] ) ,
        tuple( str( person.get( "name" ) ) for person in credits.get( "crew" ) or [] if person.get( "job" ) == "Director" ) ,
        int( row.get( "runtime" ) or 0 ) , tuple( str( other.get( "title" ) ) for other in others ) , ref ,
    )


def omdb_details( key: str , ident: str ) -> Film | None:
    row = net.get_json( "https://www.omdbapi.com/?" + urlencode( { "apikey": key , "i": ident } ) )
    if not row or row.get( "Response" ) != "True":
        return None

    def people( part: str ) -> tuple[ str , ... ]:
        return tuple( name.strip() for name in str( row.get( part ) or "" ).split( "," ) if name.strip() and name.strip() != "N/A" )

    minutes = re.match( r"\d+" , str( row.get( "Runtime" ) or "" ) )
    kind = { "series": SHOW , "episode": EPISODE }.get( str( row.get( "Type" ) ) , MOVIE )
    return Film( str( row.get( "Title" ) or "" ) , _year( row.get( "Year" ) ) , kind , "omdb" , ident , people( "Actors" ) , people( "Director" ) , int( minutes.group() ) if minutes else 0 , ref=ident )


def tvmaze_shows( query: str ) -> list[ Film ]:
    out = []
    for row in net.get_json( "https://api.tvmaze.com/search/shows?" + urlencode( { "q": query } ) ) or []:
        show = row.get( "show" ) or {}
        ident = str( ( show.get( "externals" ) or {} ).get( "imdb" ) or "" )
        out.append( Film( str( show.get( "name" ) or "" ) , _year( show.get( "premiered" ) ) , SHOW , "tvmaze" , ident if TITLE_ID.match( ident ) else "" , ref=str( show.get( "id" ) or "" ) ) )
    return out


def tvmaze_episode( show: Film , season: int , number: int ) -> Episode | None:
    try:
        row = net.get_json( f"https://api.tvmaze.com/shows/{int( show.ref )}/episodebynumber?" + urlencode( { "season": season , "number": number } ) )
    except net.NetError as error:
        if error.status == 404:
            return None
        raise
    return Episode( show , season , number , str( row.get( "name" ) or "" ) )


class Databases:
    """Every database there is a way into, with what they said remembered."""

    def __init__( self , tmdb_key: str = "" , omdb_key: str = "" ) -> None:
        self.keys = Keys( tmdb_key , omdb_key )

    def _ask( self , what: tuple[ str , ... ] , ask: Callable[ [] , Any ] , nothing: Any , trouble: list[ str ] | None = None ) -> Any:
        try:
            return _held( self.keys , what , ask )
        except ( net.NetError , ValueError , TypeError , AttributeError , KeyError ) as error:
            if trouble is not None:
                trouble.append( f"{what[ 0 ]}: {error if isinstance( error , net.NetError ) else type( error ).__name__}" )
            return nothing

    def search( self , name: str , year: int = 0 , person: str = "" , trouble: list[ str ] | None = None ) -> list[ Film ]:
        """What there is under a name, nearest first by each database's own
        order. trouble collects what could not be asked."""
        found: list[ Film ] = []
        plain = names.fold( name )
        if self.keys.tmdb:
            found += self._ask( ( "tmdb" , plain , str( year ) ) , lambda: tmdb( self.keys.tmdb , name , year ) , [] , trouble )
        found += self._ask( ( "imdb" , plain ) , lambda: imdb( name ) , [] , trouble )
        for more in ( str( year ) if year else "" , person ):
            if more and not any( names.alike( film.name , name ) and ( not year or abs( film.year - year ) <= 1 ) for film in found ):
                found += self._ask( ( "imdb" , plain , more ) , lambda more=more: imdb( f"{name} {more}" ) , [] , trouble )
        return found

    def encyclopedia( self , name: str , year: int = 0 , trouble: list[ str ] | None = None ) -> list[ Film ]:
        asked = f"{name} {year or ''} film".replace( "  " , " " )
        return self._ask( ( "wikipedia" , names.fold( asked ) ) , lambda: wikipedia( asked ) , [] , trouble )

    def details( self , film: Film ) -> Film:
        """The same film with its cast, director and length, as far as the
        databases with a key can fill them in."""
        fuller: Film | None = None
        if self.keys.tmdb and film.source == "tmdb":
            fuller = self._ask( ( "tmdb-details" , film.ref ) , lambda: tmdb_details( self.keys.tmdb , film.ref ) , None )
        elif self.keys.omdb and film.imdb_id:
            fuller = self._ask( ( "omdb-details" , film.imdb_id ) , lambda: omdb_details( self.keys.omdb , film.imdb_id ) , None )
        if fuller is None:
            return film
        return replace(
            film , year=film.year or fuller.year , imdb_id=film.imdb_id or fuller.imdb_id , cast=tuple( dict.fromkeys( film.cast + fuller.cast ) ) ,
            directors=fuller.directors or film.directors , minutes=fuller.minutes , other_names=film.other_names + fuller.other_names ,
        )

    def identified( self , film: Film ) -> Film:
        """The same film with its IMDb id, for one from a database that does
        not say it in a search."""
        if film.imdb_id:
            return film
        fuller = self.details( film )
        if fuller.imdb_id or not film.year:
            return fuller
        found = self._ask( ( "imdb" , names.fold( film.name ) , str( film.year ) ) , lambda: imdb( f"{film.name} {film.year}" ) , [] )
        ident = next( ( each.imdb_id for each in found if each.year == film.year and each.kind == film.kind and names.alike( each.name , film.name ) == "same" ) , "" )
        return replace( fuller , imdb_id=ident )

    def by_id( self , ident: str ) -> Film | None:
        """The film with an IMDb id someone linked to."""
        for film in self._ask( ( "imdb" , ident ) , lambda: imdb( ident ) , [] ):
            if film.imdb_id == ident:
                return film
        return None

    def episode( self , show: str , season: int , number: int , trouble: list[ str ] | None = None ) -> Episode | None:
        for film in self._ask( ( "tvmaze" , names.fold( show ) ) , lambda: tvmaze_shows( show ) , [] , trouble )[ :5 ]:
            if names.alike( film.name , show ) == "same":
                found = self._ask( ( "tvmaze-episode" , film.ref , str( season ) , str( number ) ) , lambda film=film: tvmaze_episode( film , season , number ) , None , trouble )
                if found is not None:
                    return found
        return None

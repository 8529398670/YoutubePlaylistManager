"""A title a person types for a video: looked up again, so that it brings its
official name, year and links."""
from __future__ import annotations

import re
from dataclasses import dataclass , field

from app.core.db import Record
from app.titles import clean , names
from app.titles.lookup import EPISODE , SHOW , Databases , Film

MOST = 8
IDENT = re.compile( r"\btt\d{7,10}\b" )
YEAR_FIRST = re.compile( r"^((?:18|19|20)\d\d)\s+[-–—]\s+(.+)$" )
YEAR_AFTER = re.compile( r"^(.+?)(?:\s+[-–—]\s+|[\s,]*)[(\[]?\b((?:18|19|20)\d\d)\b[)\]]?\s*$" )


@dataclass
class Looked:
    """said is what to keep. None: several fit, and choices has them."""

    said: Record | None = None
    choices: list[ Record ] = field( default_factory=list )


def record_of( film: Film , season: int = 0 , number: int = 0 , episode_name: str = "" ) -> Record:
    return {
        "name": film.name , "year": film.year , "kind": { SHOW: "show" , EPISODE: "episode" }.get( film.kind , "movie" ) , "imdb_id": film.imdb_id ,
        "wiki": "" , "apple": "" , "season": season , "number": number , "episode_name": episode_name ,
    }


def typed( text: str ) -> Record:
    """Exactly what was typed, for a title no database has."""
    return { "name": text , "year": 0 , "kind": "" , "imdb_id": "" , "wiki": "" , "apple": "" , "season": 0 , "number": 0 , "episode_name": "" }


def look( text: str , databases: Databases ) -> Looked:
    """text is a title, with its year or an episode's numbers if known, or an
    IMDb link."""
    ident = IDENT.search( text )
    if ident:
        film = databases.by_id( ident.group( 0 ) )
        return Looked( record_of( film ) if film is not None else None )
    episode = clean.read( text , "" ).episode
    if episode is not None:
        for guess in clean.read( text , "" ).guesses:
            found = databases.episode( guess.name , *episode )
            if found is not None:
                return Looked( record_of( found.show , found.season , found.number , found.name ) )
    # "Holiday 1938" is a film and its year, but "1917" and "Blade Runner
    # 2049" are names, so the whole is looked for first.
    # "1938 - Holiday" is how the app itself writes one.
    first , after = YEAR_FIRST.match( text ) , YEAR_AFTER.match( text )
    parted = ( [ ( first.group( 2 ) , int( first.group( 1 ) ) ) ] if first else [] ) + ( [ ( after.group( 1 ) , int( after.group( 2 ) ) ) ] if after else [] )
    for name , year in [ ( text , 0 ) , *parted ]:
        films: dict[ str , Film ] = {}
        trouble: list[ str ] = []
        for film in databases.search( name , year , "" , trouble ) + databases.encyclopedia( name , year , trouble ):
            alike = names.alike( film.name , name ) == "same" or any( names.alike( other , name ) == "same" for other in film.other_names )
            if film.kind == EPISODE or not alike or ( year and abs( film.year - year ) > 1 ):
                continue
            same = next( ( key for key , held in films.items() if held.imdb_id == film.imdb_id or ( abs( held.year - film.year ) <= 1 and not ( held.imdb_id and film.imdb_id ) ) ) , None )
            if same is not None and film.imdb_id and not films[ same ].imdb_id:
                films[ same ] = film
            elif same is None:
                films[ film.imdb_id or f"{names.key( film.name )}:{film.year}" ] = film
        exact = [ film for film in films.values() if year and film.year == year ]
        # "Holiday" before "The Holiday".
        best = sorted( exact or films.values() , key=lambda film: film.name.casefold() != name.casefold() )[ :MOST ]
        best = [ databases.identified( film ) for film in best ]
        # With a database that did not answer there may be more of that name,
        # so the person says whether it is this one.
        if len( best ) == 1 and ( exact or not trouble ):
            return Looked( record_of( best[ 0 ] ) )
        if best:
            return Looked( None , [ record_of( film ) for film in best ] )
    return Looked( typed( text ) )

"""Deciding which film a video is, and whether that is sure.

Sure means a database has a film of that name, and something else in the
video's own words agrees: the year, somebody in the cast, or the director. The
length helps to choose but never rejects, since uploads are often cut or
padded. Two films that fit about as well as each other are never sure.
"""
from __future__ import annotations

import re
from dataclasses import dataclass , field

from app.titles import clean , names
from app.titles.lookup import EPISODE , MOVIE , SHOW , Databases , Episode , Film

# How many names are looked up for one video before giving up, and how far the
# best has to be ahead of a different film.
NAMES_TRIED = 7
WIKIPEDIA_TRIED = 3
AHEAD = 2.0
# A film this much longer or shorter than the video is not helped by it.
CLOSE_MINUTES = 4
LONGEST_EPISODE = 65
# This close, a video called exactly like one film alone is that film.
SAME_MINUTES = 2

STARS = re.compile( r"\b(?:starring|stars|staring|feat\.?|ft\.?|featuring|with|cast)\s*:?\s+((?:[A-Z][\w.'’-]+\s+){1,2}[A-Z][\w'’-]+)" )


@dataclass
class Match:
    film: Film
    score: float = 0.0
    sure: bool = False
    # What agreed: name, near_name, year, cast, director, length, link, episode.
    why: list[ str ] = field( default_factory=list )
    # The guess it came from: how much that said, and whether the video did.
    weight: int = 0
    own: bool = True


@dataclass
class Answer:
    """What a video is. film is None when nothing was found."""

    film: Film | None = None
    sure: bool = False
    why: list[ str ] = field( default_factory=list )
    season: int = 0
    number: int = 0
    episode_name: str = ""
    # Databases that could not be asked, so a miss may only be bad luck.
    trouble: list[ str ] = field( default_factory=list )


def _people( film: Film , text: str , people: tuple[ str , ... ] ) -> list[ str ]:
    """Who of a film's people the text names. A film called after a person
    does not get to count that person's name twice."""
    title = f" {names.fold( film.name )} "
    return [ person for person in people if names.names_person( text , person ) and f" {names.fold( person )} " not in title ]


def judge( film: Film , guess: clean.Guess , reading: clean.Reading , minutes: int ) -> Match | None:
    """How well a film fits a name read from the video, or None when it is not
    that name or is plainly another year's film."""
    spelled = names.alike( film.name , guess.name )
    if spelled != "same" and any( names.alike( other , guess.name ) == "same" for other in film.other_names ):
        spelled = "same"
    if not spelled:
        return None
    years = { guess.year } if guess.year else reading.years
    away = min( ( abs( film.year - year ) for year in years ) , default=99 ) if film.year else 99
    cast , directors = _people( film , reading.text , film.cast ) , _people( film , reading.text , film.directors )
    match = Match( film , guess.weight + ( 2.0 if spelled == "same" else 0.0 ) , why=[ "name" if spelled == "same" else "near_name" ] , weight=guess.weight , own=guess.own )
    if years and film.year and away > 1 and len( cast ) + len( directors ) < 2:
        return None
    if not guess.own:
        # The year came with the name, so it says nothing about the video.
        away = min( ( abs( film.year - year ) for year in reading.years ) , default=99 ) if film.year else 99
    if away <= 1:
        match.score += 3.0 if away == 0 else 2.0
        match.why.append( "year" )
    if cast:
        match.score += min( len( cast ) , 3 ) * 2.0
        match.why.append( "cast" )
    if directors:
        match.score += 2.0
        match.why.append( "director" )
    if film.minutes and minutes and abs( film.minutes - minutes ) <= CLOSE_MINUTES:
        match.score += 1.0
        match.why.append( "length" )
    backed = sum( part in match.why for part in ( "year" , "cast" , "director" ) )
    # A name that is only nearly right needs two things to agree with it, and
    # so does one that was only a hashtag.
    match.sure = backed >= ( 1 if spelled == "same" and guess.weight > clean.HASHTAG and guess.own else 2 ) or ( not guess.own and spelled == "same" and len( cast ) + len( directors ) >= 2 )
    # A show is not what the video is: it is one of its episodes.
    if film.kind == SHOW:
        match.sure = False
    # A film of an hour and a half is not a ten-minute short, nor an episode.
    if film.kind == EPISODE and minutes > LONGEST_EPISODE:
        return None
    return match


def _same_film( one: Film , two: Film ) -> bool:
    if one.imdb_id and two.imdb_id:
        return one.imdb_id == two.imdb_id
    return names.key( one.name ) == names.key( two.name ) and abs( one.year - two.year ) <= 1


def _episode( databases: Databases , reading: clean.Reading , answer: Answer ) -> bool:
    """A TV episode that says its season and number. The show has to exist and
    have that episode. An episode's own name can be the name of another show,
    so the one whose episode name is in the text wins, and is sure. Without
    that, the only show found is sure if it stands before the numbers."""
    if reading.episode is None:
        return False
    season , number = reading.episode
    shows: dict[ str , Episode ] = {}
    for guess in reading.guesses[ :NAMES_TRIED ]:
        found = databases.episode( guess.name , season , number , answer.trouble )
        if found is not None:
            shows.setdefault( names.key( found.show.name ) , found )
    if not shows:
        return False

    def named( found: Episode ) -> bool:
        return len( names.words( found.name ) ) > 0 and f" {names.fold( found.name )} " in f" {reading.text} "

    def leads( found: Episode ) -> bool:
        return f" {names.fold( found.show.name )} " in f" {reading.before} "

    best = max( shows.values() , key=lambda found: ( named( found ) , leads( found ) ) )
    answer.film , answer.season , answer.number , answer.episode_name = best.show , season , number , best.name
    answer.sure = sum( map( named , shows.values() ) ) == 1 or ( len( shows ) == 1 and leads( best ) )
    answer.why = [ "name" , "episode" ]
    return True


def find( title: str , description: str , seconds: int , databases: Databases , more: list[ clean.Guess ] | None = None , only: clean.Guess | None = None ) -> Answer:
    """What a video is, from its own words. more has names from elsewhere: a
    comment, or the AI. With only, no other film than the one of that name and
    year can be the answer."""
    reading = clean.read( title , description )
    if more:
        reading.guesses = more + reading.guesses
    answer = Answer()
    if _episode( databases , reading , answer ):
        return answer
    minutes = seconds // 60
    star = STARS.search( clean.plain( title ) ) or STARS.search( clean.plain_lines( description ) )
    person = star.group( 1 ) if star else ""
    matches: list[ Match ] = []

    def meant( film: Film ) -> bool:
        if only is None:
            return True
        alike = any( names.alike( name , only.name ) for name in ( film.name , *film.other_names ) )
        return alike and ( not only.year or not film.year or abs( film.year - only.year ) <= 1 )

    def consider( film: Film , guess: clean.Guess ) -> None:
        if not meant( film ):
            return
        match = judge( film , guess , reading , minutes )
        if match is None:
            return
        if not match.sure or "cast" not in match.why:
            fuller = databases.details( film )
            if fuller != film:
                match = judge( fuller , guess , reading , minutes ) or match
        for at , held in enumerate( matches ):
            if _same_film( held.film , match.film ):
                # Named by the AI and also the whole YouTube title.
                match.own = held.own = any( each.own and each.weight >= clean.WHOLE for each in ( held , match ) ) or ( held.own and match.own )
                if match.score > held.score:
                    matches[ at ] = match
                return
        matches.append( match )

    for ident in reading.imdb_ids[ :3 ]:
        film = databases.by_id( ident )
        if film is not None and meant( film ):
            linked = judge( film , clean.Guess( film.name , clean.LABELLED ) , reading , minutes )
            if linked is not None and f" {names.fold( film.name )} " in f" {reading.text} ":
                linked.sure = True
                linked.why.append( "link" )
                matches.append( linked )
    tried: set[ str ] = set()
    for guess in reading.guesses:
        if len( tried ) >= NAMES_TRIED or any( match.sure and match.score >= 12 for match in matches ):
            break
        year = guess.year or ( next( iter( reading.years ) ) if len( reading.years ) == 1 else 0 )
        tried.add( names.key( guess.name ) )
        found = databases.search( guess.name , year , person , answer.trouble )
        for film in found:
            consider( film , guess )
    # Wikipedia is slow to ask, so only when the others were not enough.
    if not any( match.sure for match in matches ):
        for guess in reading.guesses[ :WIKIPEDIA_TRIED ]:
            year = guess.year or ( next( iter( reading.years ) ) if len( reading.years ) == 1 else 0 )
            for film in databases.encyclopedia( guess.name , year , answer.trouble ):
                consider( film , guess )
            if any( match.sure for match in matches ):
                break
    # A name that only stood somewhere in the text says too little by itself.
    matches = [ match for match in matches if match.sure or match.weight >= clean.PART or len( match.why ) > 1 ]
    if not any( match.sure for match in matches ):
        alone = [ match for match in matches if match.weight >= clean.WHOLE and match.own and "name" in match.why and match.film.kind == MOVIE and match.film.minutes and abs( match.film.minutes - minutes ) <= SAME_MINUTES ]
        if len( alone ) == 1:
            alone[ 0 ].sure = True
    if not matches:
        return answer
    matches.sort( key=lambda match: ( match.sure , match.score ) , reverse=True )
    best = matches[ 0 ]
    rival = next( ( match for match in matches[ 1: ] if match.sure or not best.sure ) , None )
    answer.film , answer.why = best.film , best.why
    answer.sure = best.sure and ( rival is None or best.score - rival.score >= AHEAD )
    return answer


def shown( answer: Answer ) -> str:
    """The clean title: "1953 - Dangerous Crossing", or
    "Show S3 E14 – Episode name"."""
    if answer.film is None:
        return ""
    if answer.season or answer.number:
        return f"{answer.film.name} S{answer.season} E{answer.number}" + ( f" – {answer.episode_name}" if answer.episode_name else "" )
    return ( f"{answer.film.year} - " if answer.film.year and answer.film.kind != SHOW else "" ) + answer.film.name


__all__ = [ "Answer" , "Match" , "find" , "judge" , "shown" , "MOVIE" , "SHOW" , "EPISODE" ]

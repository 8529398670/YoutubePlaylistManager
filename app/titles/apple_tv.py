"""Where a title is on Apple TV and on Wikipedia, from Wikidata, which links
Apple TV's own ids for films (P9586) and shows (P9751), and the articles, to
IMDb ids (P345). One question covers many titles. What is not there simply has
no link.

Wikidata can refuse a second question soon after the first, and then asks to be
left alone for a quarter of an hour. So only the job asks (app/titles/job.py),
for everything at once, and never twice in a row."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import unquote , urlencode

from app.titles import net
from app.titles.lookup import APPLE_ID , TITLE_ID

ADDRESS = "https://query.wikidata.org/sparql?"
ARTICLE = "https://en.wikipedia.org/wiki/"
MOST = 150


@dataclass
class Places:
    apple: str = ""  # movie/<id> or show/<id>
    wiki: str = ""  # the article's name in its address


def lookup( imdb_ids: Iterable[ str ] ) -> dict[ str , Places ]:
    """By IMDb id. Raises net.NetError."""
    ids = [ ident for ident in dict.fromkeys( imdb_ids ) if TITLE_ID.match( ident ) ][ :MOST ]
    if not ids:
        return {}
    query = (
        "SELECT ?imdb ?movie ?show ?article WHERE { VALUES ?imdb { " + " ".join( f'"{ident}"' for ident in ids ) + " } ?item wdt:P345 ?imdb . "
        "OPTIONAL { ?item wdt:P9586 ?movie . } OPTIONAL { ?item wdt:P9751 ?show . } "
        "OPTIONAL { ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> . } }"
    )
    answer = net.get_json( ADDRESS + urlencode( { "format": "json" , "query": query } ) , timeout=40.0 , tries=1 )
    out: dict[ str , Places ] = {}
    for row in ( ( answer or {} ).get( "results" ) or {} ).get( "bindings" ) or []:
        value = { name: str( ( row.get( name ) or {} ).get( "value" ) or "" ) for name in ( "imdb" , "movie" , "show" , "article" ) }
        found = out.setdefault( value[ "imdb" ] , Places() )
        for kind in ( "movie" , "show" ):
            if not found.apple and APPLE_ID.match( value[ kind ] ):
                found.apple = f"{kind}/{value[ kind ]}"
        if not found.wiki and value[ "article" ].startswith( ARTICLE ):
            found.wiki = unquote( value[ "article" ][ len( ARTICLE ): ] )
    return out

"""A channel's public upload feed: its 15 newest videos, at no cost in units.
This is how new uploads are noticed; the Data API only fills in the details."""
from __future__ import annotations

import xml.etree.ElementTree as ElementTree
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Iterable

from app.youtube import web

FEED = "https://www.youtube.com/feeds/videos.xml"
AT_ONCE = 6
NAMES = { "atom": "http://www.w3.org/2005/Atom" , "yt": "http://www.youtube.com/xml/schemas/2015" }


@dataclass( frozen=True )
class Entry:
    video_id: str
    title: str
    published_at: str


def parse( body: bytes ) -> list[ Entry ]:
    # A document type is the way into entity tricks, and a feed has none.
    if b"<!DOCTYPE" in body[ :2000 ].upper():
        return []
    try:
        root = ElementTree.fromstring( body )
    except ElementTree.ParseError:
        return []
    entries = []
    for node in root.findall( "atom:entry" , NAMES ):
        video_id = node.findtext( "yt:videoId" , "" , NAMES )
        if video_id:
            entries.append( Entry( video_id , node.findtext( "atom:title" , "" , NAMES ) , node.findtext( "atom:published" , "" , NAMES ) ) )
    return entries


def newest( channel_id: str ) -> list[ Entry ] | None:
    """None when the feed could not be read, which is not the same as empty."""
    try:
        reply = web.request( "GET" , FEED , query={ "channel_id": channel_id } , tries=2 )
    except web.WebError:
        return None
    return parse( reply.body ) if reply.status == 200 else None


def newest_of( channel_ids: Iterable[ str ] ) -> dict[ str , list[ Entry ] | None ]:
    ids = list( channel_ids )
    with ThreadPoolExecutor( max_workers=AT_ONCE ) as pool:
        return dict( zip( ids , pool.map( newest , ids ) ) )

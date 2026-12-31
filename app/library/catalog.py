"""The catalog: every channel and video the app has seen, in a plain SQLite
file of its own, beside the encrypted database.

It is separate on purpose. It holds only what YouTube shows to anyone (titles,
lengths, dates), and it needs sorting, filtering and full-text search over many
thousands of rows, which the encrypted record store cannot do. What is private
(who is subscribed, what was watched, whose playlist) never goes in it.

It lives at <instance>/storage/library/catalog.db. Backups take a consistent
copy of it (app/core/backup.py).
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime , timedelta
from pathlib import Path
from typing import Any , Iterable , Iterator , Sequence

from app.core.db import BUSY_TIMEOUT_SECONDS , Store
from app.models import to_iso , utc_now

FOLDER = "library"
FILE_NAME = "catalog.db"

KIND_VIDEO = "video"
KIND_SHORT = "short"
KIND_LIVE = "live"
KIND_UPCOMING = "upcoming"
KINDS = ( KIND_VIDEO , KIND_SHORT , KIND_LIVE , KIND_UPCOMING )

# YouTube's terms: what the API said is fetched again, or deleted, within 30
# days. Starting at 25 leaves room for days without units.
REFRESH_AFTER = timedelta( days=25 )
# How long the title of a video that went private or was deleted is kept.
KEEP_GONE = timedelta( days=30 )

# Only a video this short can be a Short.
SHORT_MAX_SECONDS = 180

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels (
    id TEXT PRIMARY KEY NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    handle TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    thumbnail TEXT NOT NULL DEFAULT '',
    uploads TEXT NOT NULL DEFAULT '',
    subscribers INTEGER,
    video_count INTEGER,
    fetched_at TEXT,
    checked_at TEXT,
    backfill_token TEXT NOT NULL DEFAULT '',
    backfilled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS videos (
    n INTEGER PRIMARY KEY,
    id TEXT NOT NULL UNIQUE,
    channel_id TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    published_at TEXT NOT NULL DEFAULT '',
    duration INTEGER,
    kind TEXT NOT NULL DEFAULT 'video',
    kind_checked INTEGER NOT NULL DEFAULT 0,
    language TEXT NOT NULL DEFAULT '',
    views INTEGER,
    likes INTEGER,
    first_seen TEXT NOT NULL,
    fetched_at TEXT,
    gone_at TEXT,
    category TEXT,
    topics TEXT NOT NULL DEFAULT '',
    embeddable INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS videos_channel ON videos (channel_id, published_at);
CREATE INDEX IF NOT EXISTS videos_published ON videos (published_at);
CREATE INDEX IF NOT EXISTS videos_fetched ON videos (fetched_at);
CREATE VIRTUAL TABLE IF NOT EXISTS videos_text USING fts5 (title, description, content='videos', content_rowid='n');
CREATE TRIGGER IF NOT EXISTS videos_added AFTER INSERT ON videos BEGIN
    INSERT INTO videos_text (rowid, title, description) VALUES (new.n, new.title, new.description);
END;
CREATE TRIGGER IF NOT EXISTS videos_removed AFTER DELETE ON videos BEGIN
    INSERT INTO videos_text (videos_text, rowid, title, description) VALUES ('delete', old.n, old.title, old.description);
END;
CREATE TRIGGER IF NOT EXISTS videos_changed AFTER UPDATE OF title, description ON videos BEGIN
    INSERT INTO videos_text (videos_text, rowid, title, description) VALUES ('delete', old.n, old.title, old.description);
    INSERT INTO videos_text (rowid, title, description) VALUES (new.n, new.title, new.description);
END;
"""

# What videos.list is asked for, for save_videos.
DETAIL_PARTS = "snippet,contentDetails,statistics,status,topicDetails"
# Older videos from before categories were kept get theirs when their details
# are next fetched: asking for all at once would use up a day's units.
CATEGORY_FOR = timedelta( days=365 )

# A full video that can play here.
PLAYABLE = "kind = 'video' AND gone_at IS NULL AND duration >= 60 AND embeddable = 1"
# May be a Short, not looked at yet.
UNSURE = f"kind = 'video' AND kind_checked = 0 AND gone_at IS NULL AND duration BETWEEN 1 AND {SHORT_MAX_SECONDS}"
# From before categories were kept.
NO_CATEGORY = "category IS NULL AND fetched_at IS NOT NULL AND gone_at IS NULL"
# Answer from an index alone: the table is hundreds of megabytes, mostly
# descriptions, more than a small server keeps in memory.
INDEXES = f"""
CREATE INDEX IF NOT EXISTS videos_playable ON videos (channel_id, published_at) WHERE {PLAYABLE};
CREATE INDEX IF NOT EXISTS videos_listed ON videos (channel_id, published_at, kind, duration, fetched_at, views, title, gone_at) WHERE gone_at IS NULL;
CREATE INDEX IF NOT EXISTS videos_unsure ON videos (published_at) WHERE {UNSURE};
CREATE INDEX IF NOT EXISTS videos_no_category ON videos (published_at) WHERE {NO_CATEGORY};
CREATE INDEX IF NOT EXISTS videos_gone ON videos (gone_at) WHERE gone_at IS NOT NULL;
"""
# What the table got later. A category of NULL was never asked for.
ADDED = { "category": "TEXT" , "topics": "TEXT NOT NULL DEFAULT ''" , "embeddable": "INTEGER NOT NULL DEFAULT 1" }

DURATION = re.compile( r"^P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$" )


def seconds_of( text: str ) -> int | None:
    """YouTube's ISO 8601 length: "PT1H2M3S" is 3723."""
    found = DURATION.match( text or "" )
    if found is None:
        return None
    weeks , days , hours , minutes , seconds = ( int( part or 0 ) for part in found.groups() )
    return ( ( weeks * 7 + days ) * 24 + hours ) * 3600 + minutes * 60 + seconds


def _number( value: Any ) -> int | None:
    try:
        return int( value )
    except ( TypeError , ValueError ):
        return None


def _stamp( moment: datetime | None = None ) -> str:
    return to_iso( moment or utc_now() ) or ""


def thumbnail_of( snippet: dict[ str , Any ] ) -> str:
    sizes = snippet.get( "thumbnails" ) or {}
    for size in ( "medium" , "default" , "high" ):
        if ( sizes.get( size ) or {} ).get( "url" ):
            return sizes[ size ][ "url" ]
    return ""


def match_query( text: str ) -> str:
    """What a person typed, as an FTS5 query: every word, the last as a
    prefix. Quoted, so none of it is read as search syntax."""
    words = re.findall( r"\w+" , text , re.UNICODE )
    return " ".join( f'"{word}"' for word in words[ :-1 ] ) + ( f' "{words[-1]}"*' if words else "" )


@dataclass( frozen=True )
class Filter:
    """What the Library screen and an agent can ask for."""

    text: str = ""
    channels: Sequence[ str ] | None = None
    channel: str = ""
    kinds: Sequence[ str ] = ()
    shortest: int | None = None
    longest: int | None = None
    since: str = ""
    until: str = ""
    sort: str = "published_at"
    descending: bool = True
    limit: int = 50
    offset: int = 0


SORTS = { "published_at": "v.published_at" , "duration": "v.duration" , "title": "v.title COLLATE NOCASE" , "views": "v.views" }


class Catalog:
    _ready: set[ Path ] = set()
    # One at a time gets the file ready: a column can be added once.
    _readying = threading.Lock()

    def __init__( self , store: Store ) -> None:
        self.path = store.storage_dir / FOLDER / FILE_NAME

    def _connect( self ) -> sqlite3.Connection:
        if self.path not in self._ready or not self.path.exists():
            with self._readying:
                if self.path not in self._ready or not self.path.exists():
                    self._get_ready()
        connection = sqlite3.connect( self.path , timeout=BUSY_TIMEOUT_SECONDS , isolation_level=None )
        connection.row_factory = sqlite3.Row
        return connection

    def _get_ready( self ) -> None:
        self.path.parent.mkdir( mode=0o700 , parents=True , exist_ok=True )
        connection = sqlite3.connect( self.path , timeout=BUSY_TIMEOUT_SECONDS , isolation_level=None )
        try:
            connection.execute( "PRAGMA journal_mode = WAL" )
            connection.executescript( SCHEMA )
            have = { row[ 1 ] for row in connection.execute( "PRAGMA table_info(videos)" ) }
            for name , column in ADDED.items():
                if name not in have:
                    connection.execute( f"ALTER TABLE videos ADD COLUMN {name} {column}" )
            # Sorted in memory: a container's /tmp can be smaller than an index.
            connection.execute( "PRAGMA temp_store = MEMORY" )
            connection.executescript( INDEXES )
            self.path.chmod( 0o600 )
            self._ready.add( self.path )
        finally:
            connection.close()

    @contextmanager
    def reading( self ) -> Iterator[ sqlite3.Connection ]:
        connection = self._connect()
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def writing( self ) -> Iterator[ sqlite3.Connection ]:
        with self.reading() as connection:
            connection.execute( "BEGIN IMMEDIATE" )
            try:
                yield connection
            except BaseException:
                connection.execute( "ROLLBACK" )
                raise
            connection.execute( "COMMIT" )

    # -- channels ----------------------------------------------------------

    def note_channels( self , channels: Iterable[ tuple[ str , str , str ] ] ) -> None:
        """(id, title, thumbnail) as a subscription lists them."""
        with self.writing() as connection:
            connection.executemany(
                "INSERT INTO channels (id, title, thumbnail) VALUES (?, ?, ?) "
                "ON CONFLICT (id) DO UPDATE SET title = excluded.title, thumbnail = excluded.thumbnail" , list( channels ) ,
            )

    def save_channels( self , items: Iterable[ dict[ str , Any ] ] ) -> None:
        """channels.list, parts snippet, contentDetails and statistics."""
        rows = []
        for item in items:
            snippet , counts = item.get( "snippet" ) or {} , item.get( "statistics" ) or {}
            rows.append( (
                item[ "id" ] , snippet.get( "title" , "" ) , snippet.get( "customUrl" , "" ) , snippet.get( "description" , "" ) , thumbnail_of( snippet ) ,
                ( ( item.get( "contentDetails" ) or {} ).get( "relatedPlaylists" ) or {} ).get( "uploads" , "" ) ,
                None if counts.get( "hiddenSubscriberCount" ) else _number( counts.get( "subscriberCount" ) ) , _number( counts.get( "videoCount" ) ) , _stamp() ,
            ) )
        with self.writing() as connection:
            connection.executemany(
                "INSERT INTO channels (id, title, handle, description, thumbnail, uploads, subscribers, video_count, fetched_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (id) DO UPDATE SET title = excluded.title, handle = excluded.handle, description = excluded.description, thumbnail = excluded.thumbnail, "
                "uploads = excluded.uploads, subscribers = excluded.subscribers, video_count = excluded.video_count, fetched_at = excluded.fetched_at" , rows ,
            )

    def stale_channels( self , ids: Iterable[ str ] ) -> list[ str ]:
        with self.reading() as connection:
            rows = connection.execute(
                "SELECT value FROM json_each(?) LEFT JOIN channels c ON c.id = value WHERE c.fetched_at IS NULL OR c.fetched_at < ?" ,
                ( json.dumps( list( ids ) ) , _stamp( utc_now() - REFRESH_AFTER ) ) ,
            )
            return [ row[ 0 ] for row in rows ]

    def channels( self , ids: Iterable[ str ] ) -> dict[ str , dict[ str , Any ] ]:
        """With how many of its videos the catalog has, and the newest one."""
        with self.reading() as connection:
            rows = connection.execute(
                "SELECT c.*, count(v.n) AS known, max(v.published_at) AS newest FROM channels c LEFT JOIN videos v INDEXED BY videos_listed ON v.channel_id = c.id AND v.gone_at IS NULL "
                "WHERE c.id IN (SELECT value FROM json_each(?)) GROUP BY c.id" , ( json.dumps( list( ids ) ) , ) ,
            )
            return { row[ "id" ]: dict( row ) for row in rows }

    def mark_checked( self , ids: Iterable[ str ] ) -> None:
        with self.writing() as connection:
            connection.executemany( "UPDATE channels SET checked_at = ? WHERE id = ?" , [ ( _stamp() , channel ) for channel in ids ] )

    def to_check( self , ids: Iterable[ str ] , older_than: timedelta ) -> list[ str ]:
        with self.reading() as connection:
            rows = connection.execute(
                "SELECT id FROM channels WHERE id IN (SELECT value FROM json_each(?)) AND (checked_at IS NULL OR checked_at < ?) ORDER BY checked_at" ,
                ( json.dumps( list( ids ) ) , _stamp( utc_now() - older_than ) ) ,
            )
            return [ row[ 0 ] for row in rows ]

    def to_backfill( self , ids: Iterable[ str ] ) -> list[ tuple[ str , str , str ] ]:
        """(id, uploads playlist, where it left off) for channels whose older
        videos are not all in yet, the fewest videos first, so most channels
        are complete soon."""
        with self.reading() as connection:
            rows = connection.execute(
                "SELECT id, uploads, backfill_token FROM channels WHERE id IN (SELECT value FROM json_each(?)) AND backfilled = 0 AND uploads != '' "
                "ORDER BY coalesce(video_count, 0)" , ( json.dumps( list( ids ) ) , ) ,
            )
            return [ ( row[ 0 ] , row[ 1 ] , row[ 2 ] ) for row in rows ]

    def set_backfill( self , channel_id: str , token: str , done: bool ) -> None:
        with self.writing() as connection:
            connection.execute( "UPDATE channels SET backfill_token = ?, backfilled = ? WHERE id = ?" , ( token , int( done ) , channel_id ) )

    # -- videos ------------------------------------------------------------

    def note_videos( self , videos: Iterable[ tuple[ str , str , str , str ] ] ) -> int:
        """(id, channel id, title, published) from a feed or a playlist page;
        the details come later. Answers how many were new."""
        now = _stamp()
        rows = [ ( *video , now ) for video in videos ]
        ids = json.dumps( list( { row[ 0 ] for row in rows } ) )
        known = "SELECT count(*) FROM videos WHERE id IN (SELECT value FROM json_each(?))"
        with self.writing() as connection:
            before = connection.execute( known , ( ids , ) ).fetchone()[ 0 ]
            connection.executemany( "INSERT OR IGNORE INTO videos (id, channel_id, title, published_at, first_seen) VALUES (?, ?, ?, ?, ?)" , rows )
            # The text index's triggers count as changes too, so ask directly.
            return connection.execute( known , ( ids , ) ).fetchone()[ 0 ] - before

    def wanting_details( self , most: int ) -> list[ str ]:
        """Videos with no details yet, newest first, then those whose details
        are due to be fetched again, then those of the last year from
        before their category was kept."""
        with self.reading() as connection:
            rows = connection.execute( "SELECT id FROM videos WHERE fetched_at IS NULL ORDER BY published_at DESC LIMIT ?" , ( most , ) ).fetchall()
            if len( rows ) < most:
                rows += connection.execute(
                    "SELECT id FROM videos WHERE fetched_at < ? ORDER BY fetched_at LIMIT ?" , ( _stamp( utc_now() - REFRESH_AFTER ) , most - len( rows ) ) ,
                ).fetchall()
            if len( rows ) < most:
                have = { row[ 0 ] for row in rows }
                rows += [ row for row in connection.execute(
                    f"SELECT id FROM videos WHERE {NO_CATEGORY} AND published_at >= ? ORDER BY published_at DESC LIMIT ?" , ( _stamp( utc_now() - CATEGORY_FOR ) , most ) ,
                ) if row[ 0 ] not in have ][ : most - len( rows ) ]
            return [ row[ 0 ] for row in rows ]

    def save_videos( self , asked: Iterable[ str ] , items: Iterable[ dict[ str , Any ] ] ) -> None:
        """videos.list, with DETAIL_PARTS, for the ids asked. One YouTube leaves out is private or
        deleted: it is marked gone, and keeps its title for a while."""
        now = _stamp()
        rows = []
        for item in items:
            snippet , counts = item.get( "snippet" ) or {} , item.get( "statistics" ) or {}
            duration = seconds_of( ( item.get( "contentDetails" ) or {} ).get( "duration" , "" ) )
            live = snippet.get( "liveBroadcastContent" , "none" )
            kind = KIND_LIVE if live == "live" else KIND_UPCOMING if live == "upcoming" else KIND_VIDEO
            rows.append( (
                item[ "id" ] , snippet.get( "channelId" , "" ) , snippet.get( "title" , "" ) , snippet.get( "description" , "" ) , snippet.get( "publishedAt" , "" ) ,
                duration , kind , snippet.get( "defaultAudioLanguage" ) or snippet.get( "defaultLanguage" ) or "" ,
                _number( counts.get( "viewCount" ) ) , _number( counts.get( "likeCount" ) ) , now , now , snippet.get( "categoryId" , "" ) ,
                " ".join( str( each ).rpartition( "/" )[ 2 ] for each in ( item.get( "topicDetails" ) or {} ).get( "topicCategories" ) or [] ) ,
                int( ( item.get( "status" ) or {} ).get( "embeddable" , True ) ) ,
            ) )
        gone = set( asked ) - { row[ 0 ] for row in rows }
        with self.writing() as connection:
            connection.executemany(
                "INSERT INTO videos (id, channel_id, title, description, published_at, duration, kind, language, views, likes, first_seen, fetched_at, category, topics, embeddable) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET channel_id = excluded.channel_id, title = excluded.title, "
                "description = excluded.description, published_at = excluded.published_at, duration = excluded.duration, "
                # A Short, once found to be one, stays one.
                "kind = CASE WHEN videos.kind = 'short' AND excluded.kind = 'video' THEN 'short' ELSE excluded.kind END, "
                "category = excluded.category, topics = excluded.topics, embeddable = excluded.embeddable, "
                "language = excluded.language, views = excluded.views, likes = excluded.likes, fetched_at = excluded.fetched_at, gone_at = NULL" , rows ,
            )
            connection.executemany( "UPDATE videos SET gone_at = coalesce(gone_at, ?), fetched_at = ? WHERE id = ?" , [ ( now , now , video ) for video in gone ] )

    def maybe_shorts( self , most: int ) -> list[ str ]:
        with self.reading() as connection:
            rows = connection.execute(
                f"SELECT id FROM videos WHERE {UNSURE} ORDER BY published_at DESC LIMIT ?" , ( most , ) ,
            )
            return [ row[ 0 ] for row in rows ]

    def set_short( self , found: dict[ str , bool ] ) -> None:
        with self.writing() as connection:
            connection.executemany(
                "UPDATE videos SET kind = CASE WHEN ? THEN 'short' ELSE kind END, kind_checked = 1 WHERE id = ?" , [ ( int( short ) , video ) for video , short in found.items() ] ,
            )

    def purge_gone( self ) -> int:
        before = ( _stamp( utc_now() - KEEP_GONE ) , )
        # Every minute, and mostly there is nothing: no write lock for that.
        with self.reading() as connection:
            if connection.execute( "SELECT 1 FROM videos WHERE gone_at < ? LIMIT 1" , before ).fetchone() is None:
                return 0
        with self.writing() as connection:
            return connection.execute( "DELETE FROM videos WHERE gone_at < ?" , before ).rowcount

    def durations( self , ids: Iterable[ str ] ) -> dict[ str , int ]:
        """The lengths that are known, without reading the rest of the rows."""
        with self.reading() as connection:
            rows = connection.execute( "SELECT id, duration FROM videos WHERE duration > 0 AND id IN (SELECT value FROM json_each(?))" , ( json.dumps( list( ids ) ) , ) )
            return { row[ 0 ]: row[ 1 ] for row in rows }

    def traits( self , ids: Iterable[ str ] ) -> dict[ str , dict[ str , Any ] ]:
        """What ranking looks at, for many videos at once: no descriptions."""
        with self.reading() as connection:
            rows = connection.execute(
                "SELECT v.id, v.channel_id, v.title, v.kind, v.duration, c.title AS channel_title FROM videos v LEFT JOIN channels c ON c.id = v.channel_id WHERE v.id IN (SELECT value FROM json_each(?))" ,
                ( json.dumps( list( ids ) ) , ) ,
            )
            return { row[ "id" ]: dict( row ) for row in rows }

    def videos( self , ids: Iterable[ str ] ) -> dict[ str , dict[ str , Any ] ]:
        with self.reading() as connection:
            rows = connection.execute(
                "SELECT v.*, c.title AS channel_title FROM videos v LEFT JOIN channels c ON c.id = v.channel_id WHERE v.id IN (SELECT value FROM json_each(?))" ,
                ( json.dumps( list( ids ) ) , ) ,
            )
            return { row[ "id" ]: dict( row ) for row in rows }

    def search( self , wanted: Filter ) -> tuple[ list[ dict[ str , Any ] ] , int ]:
        """A page of videos, and how many there are in all."""
        where , values = [ "v.gone_at IS NULL" ] , []  # type: tuple[ list[ str ] , list[ Any ] ]
        if wanted.channels is not None:
            where.append( "v.channel_id IN (SELECT value FROM json_each(?))" )
            values.append( json.dumps( list( wanted.channels ) ) )
        if wanted.channel:
            where.append( "v.channel_id = ?" )
            values.append( wanted.channel )
        if wanted.kinds:
            where.append( "v.kind IN (SELECT value FROM json_each(?))" )
            values.append( json.dumps( list( wanted.kinds ) ) )
        if wanted.shortest is not None:
            where.append( "v.duration >= ?" )
            values.append( wanted.shortest )
        if wanted.longest is not None:
            where.append( "v.duration <= ?" )
            values.append( wanted.longest )
        if wanted.since:
            where.append( "v.published_at >= ?" )
            values.append( wanted.since )
        if wanted.until:
            # Published any time that day: before the start of the next.
            where.append( "v.published_at < ?" )
            values.append( ( datetime.strptime( wanted.until , "%Y-%m-%d" ) + timedelta( days=1 ) ).strftime( "%Y-%m-%d" ) )
        query = match_query( wanted.text )
        if query:
            where.append( "v.n IN (SELECT rowid FROM videos_text WHERE videos_text MATCH ?)" )
            values.append( query )
        elif wanted.text.strip():
            return [] , 0
        condition = " AND ".join( where )
        order = SORTS[ wanted.sort ] + ( " DESC" if wanted.descending else " ASC" )
        # The text index already names the few to look at.
        table = "videos v" if query else "videos v INDEXED BY videos_listed"
        with self.reading() as connection:
            total = connection.execute( f"SELECT count(*) FROM {table} WHERE {condition}" , values ).fetchone()[ 0 ]
            # Only the page's own videos are read whole.
            rows = connection.execute(
                "SELECT v.*, c.title AS channel_title FROM videos v LEFT JOIN channels c ON c.id = v.channel_id "
                f"WHERE v.n IN (SELECT v.n FROM {table} WHERE {condition} ORDER BY {order} NULLS LAST, v.n LIMIT ? OFFSET ?) "
                f"ORDER BY {order} NULLS LAST, v.n" , [ *values , wanted.limit , wanted.offset ] ,
            ).fetchall()
        return [ dict( row ) for row in rows ] , total

    def pool( self , channels: Iterable[ str ] , newest: int , more: int , seed: int ) -> list[ dict[ str , Any ] ]:
        """Full videos that can play here to choose from: of each channel the
        newest, and more of its older ones, others for another seed. Without
        their descriptions."""
        with self.reading() as connection:
            # The index answers which ones; only those are then read whole.
            rows = connection.execute(
                "SELECT v.id, v.channel_id, v.title, v.published_at, v.duration, v.kind, v.views, v.category, v.topics, c.title AS channel_title FROM ("
                "SELECT n, row_number() OVER (PARTITION BY channel_id ORDER BY published_at DESC) AS age, row_number() OVER (PARTITION BY channel_id ORDER BY (n * 7919 + ?) % 100003) AS lot "
                f"FROM videos INDEXED BY videos_playable WHERE channel_id IN (SELECT value FROM json_each(?)) AND {PLAYABLE}"
                ") picked JOIN videos v ON v.n = picked.n LEFT JOIN channels c ON c.id = v.channel_id WHERE picked.age <= ? OR picked.lot <= ?" ,
                ( seed % 100_003 , json.dumps( list( channels ) ) , newest , more ) ,
            )
            return [ dict( row ) for row in rows ]

    def episodes( self , channels: Iterable[ str ] ) -> list[ dict[ str , Any ] ]:
        """Every video of these channels whose title names a season or an
        episode."""
        with self.reading() as connection:
            rows = connection.execute(
                "SELECT v.id, v.channel_id, v.title, v.published_at, v.duration, v.kind, v.views, v.category, v.topics, c.title AS channel_title "
                "FROM videos v LEFT JOIN channels c ON c.id = v.channel_id WHERE v.channel_id IN (SELECT value FROM json_each(?)) "
                "AND v.kind = 'video' AND v.gone_at IS NULL AND v.duration >= 480 AND v.embeddable = 1 AND (v.title LIKE '%season%' OR v.title LIKE '%series%' OR v.title GLOB '*[sS][0-9]*[eE][0-9]*')" ,
                ( json.dumps( list( channels ) ) , ) ,
            )
            return [ dict( row ) for row in rows ]

    def uploads_since( self , channels: Iterable[ str ] , since: str ) -> list[ tuple[ str , str ] ]:
        """(channel id, published) of each full video from these channels."""
        with self.reading() as connection:
            rows = connection.execute(
                "SELECT channel_id, published_at FROM videos WHERE channel_id IN (SELECT value FROM json_each(?)) AND published_at >= ? AND kind = 'video' AND gone_at IS NULL" ,
                ( json.dumps( list( channels ) ) , since ) ,
            )
            return [ ( row[ 0 ] , row[ 1 ] ) for row in rows ]

    def counts( self , channels: Sequence[ str ] ) -> dict[ str , int ]:
        with self.reading() as connection:
            row = connection.execute(
                "SELECT count(*) AS videos, coalesce(sum(duration), 0) AS seconds, coalesce(sum(fetched_at IS NULL), 0) AS waiting "
                "FROM videos WHERE gone_at IS NULL AND channel_id IN (SELECT value FROM json_each(?))" , ( json.dumps( list( channels ) ) , ) ,
            ).fetchone()
            return dict( row )

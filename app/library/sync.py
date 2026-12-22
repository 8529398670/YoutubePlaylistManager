"""Keeping the library in step with YouTube: one background job.

For each connected person whose hour is up, or who asked: their subscriptions
and playlists, read whole. Then, once per instance: the free upload feeds of
every subscribed channel, older videos a page at a time, and the details of
whatever has none. Running out of units is not a failure; the next run goes on
from where this one stopped.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any , Callable

from app.core import config_live , instances
from app.core.changes import Notifier
from app.core.db import Store
from app.library import owned
from app.library.catalog import Catalog , thumbnail_of
from app.models import users , utc_now , youtube_accounts
from app.youtube import feeds , oauth , quota , web
from app.youtube.client import ApiError , NotConnectedError , YouTube

JOB_NAME = "youtube-sync"
JOB_SECONDS = 60
PERSON_EVERY = timedelta( hours=1 )
FEEDS_EVERY = timedelta( minutes=30 )
# Per run, so one run stays short and the screens fill in as it goes.
BACKFILL_PAGES = 40
DETAILS = 2_000
SHORTS = 120
TOPIC = "youtube"

Calls = Callable[ [ Store , int ] , YouTube ]


def background( control: Store ) -> Calls:
    def api( store: Store , user_id: int ) -> YouTube:
        return YouTube( control , store , user_id , background=True )

    return api


def sync_person( store: Store , catalog: Catalog , api: YouTube , user_id: int ) -> None:
    started = time.monotonic()
    channels: dict[ str , dict[ str , Any ] ] = {}
    names: list[ tuple[ str , str , str ] ] = []
    for item in api.items( "subscriptions" , { "part": "snippet" , "mine": "true" } ):
        snippet = item[ "snippet" ]
        channel = snippet[ "resourceId" ][ "channelId" ]
        channels[ channel ] = { "id": item[ "id" ] , "since": snippet.get( "publishedAt" , "" ) }
        names.append( ( channel , snippet.get( "title" , "" ) , thumbnail_of( snippet ) ) )
    catalog.note_channels( names )
    with owned.changing( store , user_id ):
        if owned.SUBSCRIPTIONS not in owned.touched( store , user_id , started ):
            owned.set_subscriptions( store , user_id , channels )

    seen: set[ str ] = set()
    for item in list( api.items( "playlists" , { "part": "snippet,status" , "mine": "true" } ) ):
        snippet = item[ "snippet" ]
        seen.add( item[ "id" ] )
        with owned.changing( store , user_id ):
            if item[ "id" ] in owned.touched( store , user_id , started ):
                continue
            entries , videos = read_items( api , item[ "id" ] )
            catalog.note_videos( videos )
            owned.save_playlist( store , owned.Playlist(
                id=item[ "id" ] , user_id=user_id , title=snippet.get( "title" , "" ) , description=snippet.get( "description" , "" ) ,
                privacy=( item.get( "status" ) or {} ).get( "privacyStatus" , "private" ) , thumbnail=thumbnail_of( snippet ) , items=entries , synced_at=utc_now() ,
            ) )
    with owned.changing( store , user_id ):
        owned.keep_only( store , user_id , seen | owned.touched( store , user_id , started ) )


def read_items( api: YouTube , playlist_id: str ) -> tuple[ list[ dict[ str , Any ] ] , list[ tuple[ str , str , str , str ] ] ]:
    """A playlist's entries in order, and its videos for the catalog."""
    entries , videos , rows = [] , [] , []
    for page in api.pages( "playlistItems" , { "part": "snippet,contentDetails" , "playlistId": playlist_id } ):
        # An answer cut short must not pass for a playlist someone emptied.
        if "items" not in page:
            raise web.WebError( "YouTube's answer could not be read" )
        rows.extend( page[ "items" ] )
    for item in rows:
        snippet , details = item[ "snippet" ] , item.get( "contentDetails" ) or {}
        video = details.get( "videoId" ) or snippet[ "resourceId" ][ "videoId" ]
        entries.append( { "item": item[ "id" ] , "video": video , "added": snippet.get( "publishedAt" , "" ) } )
        videos.append( ( video , snippet.get( "videoOwnerChannelId" , "" ) , snippet.get( "title" , "" ) , details.get( "videoPublishedAt" , "" ) ) )
    return entries , videos


def check_feeds( catalog: Catalog , channels: list[ str ] ) -> int:
    new = 0
    due = catalog.to_check( channels , FEEDS_EVERY )
    for channel , entries in feeds.newest_of( due ).items():
        if entries:
            new += catalog.note_videos( [ ( entry.video_id , channel , entry.title , entry.published_at ) for entry in entries ] )
    catalog.mark_checked( due )
    return new


def backfill( catalog: Catalog , api: YouTube , channels: list[ str ] ) -> int:
    """Each channel's whole back catalog, 50 videos to a unit."""
    pages = added = 0
    for channel , uploads , token in catalog.to_backfill( channels ):
        while pages < BACKFILL_PAGES and quota.today( api.control ).background < quota.BACKFILL_UNITS:
            query = { "part": "snippet,contentDetails" , "playlistId": uploads , "maxResults": 50 , **( { "pageToken": token } if token else {} ) }
            try:
                page = api.call( "GET" , "playlistItems" , query )
            except ApiError as error:
                # A channel with no public uploads has no such playlist.
                if error.status != 404:
                    raise
                page = {}
            pages += 1
            added += catalog.note_videos( [
                ( item[ "contentDetails" ][ "videoId" ] , channel , item[ "snippet" ].get( "title" , "" ) , item[ "contentDetails" ].get( "videoPublishedAt" , "" ) )
                for item in page.get( "items" , [] )
            ] )
            token = page.get( "nextPageToken" , "" )
            catalog.set_backfill( channel , token , done=not token )
            if not token:
                break
        if pages >= BACKFILL_PAGES or quota.today( api.control ).background >= quota.BACKFILL_UNITS:
            break
    return added


def fill_details( catalog: Catalog , api: YouTube ) -> int:
    wanted = catalog.wanting_details( DETAILS )
    for start in range( 0 , len( wanted ) , 50 ):
        ids = wanted[ start:start + 50 ]
        catalog.save_videos( ids , list( api.by_id( "videos" , "snippet,contentDetails,statistics" , ids ) ) )
    return len( wanted )


def is_short( video_id: str ) -> bool | None:
    """The API does not say which videos are Shorts. YouTube's own page does:
    /shorts/<id> answers for a Short and sends anything else elsewhere."""
    try:
        reply = web.request( "HEAD" , f"https://www.youtube.com/shorts/{video_id}" )
    except web.WebError:
        return None
    return True if reply.status == 200 else False if reply.status in ( 301 , 302 , 303 , 307 , 308 ) else None


def find_shorts( catalog: Catalog ) -> None:
    ids = catalog.maybe_shorts( SHORTS )
    with ThreadPoolExecutor( max_workers=4 ) as pool:
        answers = dict( zip( ids , pool.map( is_short , ids ) ) )
    catalog.set_short( { video: short for video , short in answers.items() if short is not None } )


def sync_instance( store: Store , calls: Calls ) -> tuple[ int , int , list[ str ] ]:
    """(people synced, new videos, what went wrong)."""
    youtube_accounts.sweep( store )
    catalog = Catalog( store )
    now = utc_now()
    active = { user.id for user in users.list_users( store ) if not user.disabled }
    accounts = [ each for each in youtube_accounts.list_accounts( store ) if each.user_id in active and each.status == youtube_accounts.STATUS_OK ]
    if not accounts:
        return 0 , 0 , []
    synced , errors = 0 , []
    for account in accounts:
        if not account.sync_wanted and account.synced_at is not None and now - account.synced_at < PERSON_EVERY:
            continue
        problem = ""
        try:
            sync_person( store , catalog , calls( store , account.user_id ) , account.user_id )
            synced += 1
        except ( quota.QuotaError , oauth.SignInError , ApiError , NotConnectedError , web.WebError ) as error:
            problem = str( error )
            if not isinstance( error , quota.QuotaError ):
                errors.append( f"user {account.user_id}: {problem}" )
        youtube_accounts.mark_synced( store , account.user_id , problem )

    channels = sorted( { channel for account in accounts for channel in owned.subscriptions( store , account.user_id ) } )
    new = check_feeds( catalog , channels )
    api = calls( store , accounts[ 0 ].user_id )
    try:
        stale = catalog.stale_channels( channels )
        catalog.save_channels( list( api.by_id( "channels" , "snippet,contentDetails,statistics" , stale ) ) )
        fill_details( catalog , api )
        if backfill( catalog , api , channels ):
            fill_details( catalog , api )
    except quota.QuotaError:
        pass  # The next run goes on from here.
    except ( oauth.SignInError , ApiError , NotConnectedError , web.WebError ) as error:
        errors.append( str( error ) )
    find_shorts( catalog )
    catalog.purge_gone()
    return synced , new , errors


def job( manager: instances.Manager , settings: config_live.Holder , notifier: Notifier ) -> Callable[ [] , tuple[ str , str ] ]:
    def run() -> tuple[ str , str ]:
        people = videos = 0
        errors: list[ str ] = []
        connected: list[ str ] = []
        calls = background( manager.control )
        quota.purge( manager.control )

        def visit( instance: instances.Instance , store: Store ) -> None:
            nonlocal people , videos
            synced , new , wrong = sync_instance( store , calls )
            people , videos = people + synced , videos + new
            errors.extend( f"{instance.iid}: {each}" for each in wrong )
            connected.extend( quota.person_key( instance.iid , account.user_id ) for account in youtube_accounts.list_accounts( store ) )
            if synced or new:
                notifier.tell( instance.iid , TOPIC )

        for iid , failure in manager.each( visit ).items():
            errors.append( f"{iid}: {failure or type( failure ).__name__}" )
        quota.set_people( manager.control , connected )
        return f"synced {people} people, {videos} new videos" , "; ".join( errors )

    return run

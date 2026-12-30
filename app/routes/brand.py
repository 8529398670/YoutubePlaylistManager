"""The icon files, the manifest and /js/brand.js (app/core/brand.py). Each
is made on first ask and kept until a setting or the app's own logo changes.
Go's twin is server/brand/handler.go."""
from __future__ import annotations

import threading
from pathlib import Path

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from app.core import brand
from app.lists.store import MAX_SLUG , SLUG
from app.core.static_files import etag , etag_matches

# The file an app puts in static/ to use its own logo: a square PNG, 512px or
# larger.
OWN_ICON = "icon.png"
# Beside it, optional: the same logo filling the whole square, 180px, for the
# iPhone home screen.
OWN_TOUCH_ICON = "apple-touch-icon.png"

# What routes() serves. Every page's <head> links them.
PATHS = (
    "/favicon.ico" , "/icon.svg" , "/icon-192.png" , "/icon-512.png" ,
    "/apple-touch-icon.png" , "/site.webmanifest" , "/js/brand.js" ,
)


class Icons:
    def __init__( self , static_dir: Path ) -> None:
        self.own_path = static_dir / OWN_ICON
        self.own_touch_path = static_dir / OWN_TOUCH_ICON
        self._lock = threading.Lock()
        self._key: tuple[ str , ... ] | None = None
        self._files: dict[ str , tuple[ bytes , str ] ] = {}

    def current( self , name: str , accent: str , initials: str , look: str = "" ) -> dict[ str , tuple[ bytes , str ] ]:
        """Every file for the settings as they are now. Drawing takes most of
        a second, so it runs once per change, off the event loop."""
        own = _read( self.own_path )
        own_touch = _read( self.own_touch_path )
        made = brand.from_settings( name , accent , initials , look )
        key = ( made.name , made.initials , made.accent , made.look , etag( own ) if own else "" , etag( own_touch ) if own_touch else "" )
        with self._lock:
            if self._key == key:
                return self._files
            self._files = brand.build( made , own or None , own_touch or None )
            self._key = key
            return self._files

    async def endpoint( self , request: Request ) -> Response:
        """Answered like a text asset (app/core/static_files.py): the browser
        keeps a copy but asks every load, so a new color or logo shows on the
        next page view rather than when a week-long cache runs out."""
        cfg = request.app.state.settings.get()
        files = await run_in_threadpool( self.current , cfg.project_name , cfg.accent , cfg.initials , cfg.look )
        body , kind = files[ request.url.path ]
        play = request.query_params.get( "play" , "" )
        # The name comes from the address alone: a browser asks for this
        # without its cookies, so nothing of an account may be in it.
        if request.url.path == "/site.webmanifest" and len( play ) <= MAX_SLUG and SLUG.match( play ):
            do = request.query_params.get( "do" , "" )
            under = request.query_params.get( "under" , "" )
            body = brand.manifest( brand.from_settings( cfg.project_name , cfg.accent , cfg.initials , cfg.look ) , play , do if do in ( "play" , "play-next" ) else "" , under if under in ( "playlists" , "youtube-playlists" ) else "play" )
        tag = etag( body )
        headers = { "cache-control": "private, no-cache" , "etag": tag }
        if etag_matches( request.headers.get( "if-none-match" , "" ) , tag ):
            return Response( status_code=304 , headers=headers )
        return Response( body , media_type=kind , headers=headers )


def _read( path: Path ) -> bytes:
    """The file's bytes, or empty when it is not there."""
    try:
        return path.read_bytes()
    except OSError:
        return b""


def routes( static_dir: Path ) -> list[ Route ]:
    """The routes. They go before the static catch-all."""
    icons = Icons( static_dir )
    return [ Route( path , icons.endpoint , methods=[ "GET" ] ) for path in PATHS ]

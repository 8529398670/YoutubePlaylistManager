"""Get the sound of a video and YouTube's captions of it, in a process of its
own: python -m worker.fetch <video id> <folder>

Writes sound.pcm (16 kHz, mono, 16 bits), which grows while the video is still
being downloaded, and, where there are any, captions.json3 before that. Its
output is JSON in two lines: what the video is, as soon as that is known, and
then why it could not be had, or an empty why once all of it is there."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import IO , Any

RATE = 16000
LONGEST = 8 * 3600
# What YouTube says, and the word the app knows it by. The rest is worth
# another try later.
REASONS = (
    ( "age" , r"confirm your age|age-restricted|inappropriate for some users" ) ,
    ( "private" , r"private video|members-only|join this channel|members on level" ) ,
    ( "blocked" , r"not a bot|HTTP Error 403|HTTP Error 429|rate-limited" ) ,
    ( "live" , r"live event will begin|premieres in|is live|not currently live" ) ,
    ( "gone" , r"video unavailable|has been removed|not available|no longer available|account associated" ) ,
)


def reason_of( text: str ) -> str:
    return next( ( name for name , pattern in REASONS if re.search( pattern , text , re.IGNORECASE ) ) , "download" )


def caption_url( info: dict[ str , Any ] ) -> str:
    """YouTube's own, written by its machine from the sound: those have a time
    for each word. People's captions have one for each line."""
    tracks = info.get( "automatic_captions" ) or {}
    for language in ( "en-orig" , "en" ):
        # Without -orig, English may be a translation of another language.
        if language == "en" and not str( info.get( "language" ) or "en" ).startswith( "en" ):
            continue
        for track in tracks.get( language ) or ():
            if track.get( "ext" ) == "json3" and track.get( "url" ):
                return str( track[ "url" ] )
    return ""


def _decode( source: str , out: Path ) -> list[ str ]:
    # Only what the file itself holds is read: no playlists, no other addresses.
    return [ "ffmpeg" , "-nostdin" , "-v" , "error" , "-protocol_whitelist" , "file,pipe" , "-i" , source , "-vn" , "-ac" , "1" , "-ar" , str( RATE ) , "-f" , "s16le" , "-flush_packets" , "1" , "-y" , str( out ) ]


def _sound( folder: Path ) -> Path | None:
    return next( ( each for each in folder.iterdir() if each.name.startswith( "sound." ) and each.suffix != ".pcm" ) , None )


def _feed( folder: Path , out: IO[ bytes ] , over: threading.Event ) -> None:
    """Hands the file to ffmpeg while it is still being written."""
    try:
        file = None
        while True:
            last = over.is_set()
            made = _sound( folder ) if file is None else None
            if made is not None:
                file = made.open( "rb" )
            part = file.read( 1 << 20 ) if file is not None else b""
            if part:
                out.write( part )
                out.flush()
            elif last:
                return
            else:
                over.wait( 0.2 )
    except OSError:
        # ffmpeg gave up on it. It gets the whole file in the end.
        pass
    finally:
        try:
            out.close()
        except OSError:
            pass


def fetch( video: str , folder: Path , tell: Callable[ [ dict[ str , Any ] ] , None ] = lambda _: None ) -> dict[ str , Any ]:
    import yt_dlp

    # The language it was made in comes first: YouTube adds dubbed tracks, and
    # those have other words. Then a small one, since speech needs no more.
    options = {
        "format": "bestaudio/best" , "format_sort": [ "lang" , "abr:64" ] , "outtmpl": str( folder / "sound.%(ext)s" ) , "noplaylist": True , "quiet": True , "no_warnings": True ,
        "noprogress": True , "nopart": True , "fixup": "never" , "cachedir": False , "socket_timeout": 30 , "retries": 5 , "fragment_retries": 5 ,
    }
    out = folder / "sound.pcm"
    decoder = None
    over = threading.Event()
    try:
        with yt_dlp.YoutubeDL( options ) as tool:
            info = tool.extract_info( f"https://www.youtube.com/watch?v={video}" , download=False ) or {}
            if info.get( "is_live" ) or info.get( "live_status" ) in ( "is_live" , "is_upcoming" , "post_live" ):
                return { "why": "live" }
            seconds = int( info.get( "duration" ) or 0 )
            if seconds > LONGEST:
                return { "why": "long" }
            url = caption_url( info )
            if url:
                try:
                    with tool.urlopen( url ) as reply:
                        ( folder / "captions.json3" ).write_bytes( reply.read( 30_000_000 ) )
                except Exception as error:  # noqa: BLE001 -- they only help
                    print( f"no captions: {error}" , file=sys.stderr )
            tell( { "seconds": seconds , "language": str( info.get( "language" ) or "" ) } )
            decoder = subprocess.Popen( _decode( "pipe:0" , out ) , stdin=subprocess.PIPE , stderr=subprocess.DEVNULL )
            assert decoder.stdin is not None
            threading.Thread( target=_feed , args=( folder , decoder.stdin , over ) , daemon=True ).start()
            tool.process_ie_result( info , download=True )
        over.set()
        if decoder.wait() == 0 and out.exists() and out.stat().st_size:
            return { "why": "" }
    except yt_dlp.utils.YoutubeDLError as error:
        text = re.sub( r"\x1b\[[\d;]*m" , "" , str( error ) )
        return { "why": reason_of( text ) , "said": text[ :300 ] }
    finally:
        over.set()
        if decoder is not None and decoder.poll() is None:
            decoder.kill()
    made = _sound( folder )
    if made is None:
        return { "why": "download" , "said": "nothing was downloaded" }
    # Some files can only be read from the end.
    done = subprocess.run( _decode( str( made ) , out ) , capture_output=True , text=True , check=False )
    return { "why": "download" , "said": done.stderr[ -300: ] } if done.returncode else { "why": "" }


def _say( line: dict[ str , Any ] ) -> None:
    print( json.dumps( line ) , flush=True )


if __name__ == "__main__":
    _say( fetch( sys.argv[ 1 ] , Path( sys.argv[ 2 ] ) , _say ) )

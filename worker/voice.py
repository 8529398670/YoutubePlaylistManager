"""The spoken replacements. Both voices were trained on recordings in the
public domain (Kristin and Norman, see their model cards)."""
from __future__ import annotations

import io
import subprocess
import threading
import urllib.request
import wave
from pathlib import Path
from typing import Any

SOURCE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US"
VOICES = { "woman": "kristin" , "man": "norman" }

_lock = threading.Lock()
_loaded: dict[ str , Any ] = {}


def _get( name: str , folder: Path ) -> Path:
    folder.mkdir( parents=True , exist_ok=True )
    model = folder / f"{name}.onnx"
    for path , ending in ( ( folder / f"{name}.onnx.json" , ".onnx.json" ) , ( model , ".onnx" ) ):
        if not path.exists():
            part = path.with_suffix( ".part" )
            urllib.request.urlretrieve( f"{SOURCE}/{name}/medium/en_US-{name}-medium{ending}" , part )
            part.replace( path )
    return model


def say( text: str , voice: str , folder: Path ) -> bytes:
    """As an MP3, without the silence around it, as loud as speech is."""
    from piper import PiperVoice

    with _lock:
        if voice not in _loaded:
            _loaded[ voice ] = PiperVoice.load( str( _get( VOICES[ voice ] , folder ) ) )
        made = io.BytesIO()
        with wave.open( made , "wb" ) as file:
            _loaded[ voice ].synthesize_wav( text , file )
    trim = "silenceremove=start_periods=1:start_threshold=-45dB"
    return subprocess.run(
        [ "ffmpeg" , "-nostdin" , "-v" , "error" , "-i" , "pipe:0" , "-af" , f"{trim},areverse,{trim},areverse,loudnorm=I=-16:TP=-1.5" , "-ar" , "44100" , "-ac" , "1" , "-b:a" , "64k" , "-f" , "mp3" , "pipe:1" ] ,
        input=made.getvalue() , capture_output=True , check=True ,
    ).stdout

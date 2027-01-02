"""What is said in a piece of sound, with the time of each word. This file is
also what runs on Modal, so it imports nothing of the worker's."""
from __future__ import annotations

from typing import Any

RATE = 16000
# On this machine: two small models, because one often has what the other
# missed. Together they had 15 of the 16 bad words that large-v3-turbo had in
# three videos, and take a quarter of the time a video plays.
HERE = ( "base.en" , "small.en" )
ABROAD = ( "base" , "small" )
# On Modal's graphics cards the large one is quick.
LARGE = ( "large-v3-turbo" , )

_loaded: dict[ tuple[ str , str ] , Any ] = {}


def load( name: str , device: str = "cpu" , threads: int = 4 ) -> Any:
    from faster_whisper import WhisperModel

    key = ( name , device )
    if key not in _loaded:
        _loaded[ key ] = WhisperModel( name , device=device , compute_type="int8" if device == "cpu" else "int8_float16" , cpu_threads=threads )
    return _loaded[ key ]


def hear( model: Any , sound: Any , offset: int , language: str | None ) -> list[ list[ Any ] ]:
    """sound is 16-bit samples, and offset where they start, in milliseconds."""
    import numpy as np

    samples = np.asarray( sound , np.float32 ) / 32768
    # Without the filter for speech (vad_filter), which takes singing for noise.
    # Two temperatures and no more: with all of them, a hard piece takes minutes.
    segments , _ = model.transcribe(
        samples , language=language , word_timestamps=True , beam_size=1 , vad_filter=False , condition_on_previous_text=False , temperature=( 0.0 , 0.4 ) ,
    )
    return [ [ offset + int( word.start * 1000 ) , offset + int( word.end * 1000 ) , word.word.strip() ] for segment in segments for word in segment.words or () if word.word.strip() ]

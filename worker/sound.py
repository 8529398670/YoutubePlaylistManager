"""The sound of a video as pieces that fit a model, and captions as words."""
from __future__ import annotations

import json
from collections.abc import Iterable , Sequence
from pathlib import Path
from typing import Any

import numpy as np

from worker.fetch import RATE

# Whisper listens to 30 seconds at a time. A piece is cut where it is quietest
# between these, so no word is cut in two.
SHORTEST , LONGEST = 21.0 , 29.5
FRAME = RATE // 20

# One word: start and end in milliseconds, and the text.
Heard = list[ Any ]


def read( path: Path ) -> Any:
    """What is there of it so far. Mapped and not loaded: an hour is 115 MB."""
    samples = path.stat().st_size // 2 if path.exists() else 0
    return np.memmap( path , dtype=np.int16 , mode="r" , shape=( samples , ) ) if samples else np.zeros( 0 , np.int16 )


def cut( sound: Any ) -> list[ tuple[ int , int ] ]:
    """Where each piece starts and ends, in samples."""
    out = []
    start , end = 0 , len( sound )
    while end - start > LONGEST * RATE:
        window = np.asarray( sound[ start + int( SHORTEST * RATE ) : start + int( LONGEST * RATE ) ] , np.float32 )
        frames = window[ : len( window ) // FRAME * FRAME ].reshape( -1 , FRAME )
        loud = np.sqrt( ( frames ** 2 ).mean( axis=1 ) )
        # The middle of the quietest fifth of a second.
        calm = np.convolve( loud , np.ones( 4 ) / 4 , "valid" )
        here = start + int( SHORTEST * RATE ) + ( int( calm.argmin() ) + 2 ) * FRAME
        out.append( ( start , here ) )
        start = here
    if end > start:
        out.append( ( start , end ) )
    return out


def milliseconds( samples: int ) -> int:
    return samples * 1000 // RATE


def order( pieces: Sequence[ tuple[ int , int ] ] , at: int , done: Iterable[ int ] ) -> list[ tuple[ int , int ] ]:
    """What is left, from at (in milliseconds) to the end, and then what is
    before it."""
    heard = set( done )
    left = [ piece for piece in pieces if milliseconds( piece[ 0 ] ) not in heard ]
    return sorted( left , key=lambda piece: ( milliseconds( piece[ 1 ] ) <= at , piece[ 0 ] ) )


def captions( path: Path ) -> list[ Heard ]:
    """The words of a json3 file, each from its start to the next one."""
    try:
        events = json.loads( path.read_text( "utf-8" ) ).get( "events" ) or []
    except ( OSError , ValueError , AttributeError ):
        return []
    found: list[ tuple[ int , str ] ] = []
    for event in events:
        for part in event.get( "segs" ) or ():
            text = str( part.get( "utf8" ) or "" ).strip()
            if text:
                found.append( ( int( event.get( "tStartMs" ) or 0 ) + int( part.get( "tOffsetMs" ) or 0 ) , text ) )
    found.sort()
    return [ [ start , min( found[ at + 1 ][ 0 ] if at + 1 < len( found ) else start + 450 , start + 1000 ) , text ] for at , ( start , text ) in enumerate( found ) ]

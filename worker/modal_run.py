"""Listens to what is left of a video on Modal, with the token in this
process's environment: python -m worker.modal_run <folder>

One line of JSON for each piece as it is done, or {"failed": "why"}. The app on
Modal exists only for as long as this runs. Modal keeps the image, so only the
first time takes minutes."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from worker import listen , sound

# The cheapest card that runs the large model many times faster than it plays.
GPU = "T4"
MOST_AT_ONCE = 4
# How many pieces one call listens to.
TOGETHER = 4


def remote( batch: list[ tuple[ int , bytes ] ] , language: str | None ) -> list[ list[ Any ] ]:
    import numpy as np

    from worker import listen

    models = [ listen.load( name , "cuda" ) for name in listen.LARGE ]
    return [ [ listen.hear( model , np.frombuffer( raw , np.int16 ) , offset , language ) for model in models ] for offset , raw in batch ]


def _keep_models() -> None:
    from faster_whisper.utils import download_model

    from worker import listen

    for name in listen.LARGE:
        download_model( name )


def run( folder: Path ) -> None:
    import modal

    given = json.loads( ( folder / "pieces.json" ).read_text() )
    samples , pieces = sound.read( folder / "sound.pcm" ) , given[ "pieces" ]
    image = (
        modal.Image.debian_slim( python_version="3.12" )
        .pip_install( "faster-whisper==1.2.1" , "ctranslate2==4.9.5" , "numpy==2.5.5" , "onnxruntime==1.32.0" , "nvidia-cublas-cu12" , "nvidia-cudnn-cu12==9.*" )
        .env( { "LD_LIBRARY_PATH": "/usr/local/lib/python3.12/site-packages/nvidia/cublas/lib:/usr/local/lib/python3.12/site-packages/nvidia/cudnn/lib" } )
        .add_local_python_source( "worker" , copy=True )
        .run_function( _keep_models )
    )
    app = modal.App( "youtube-playlist-manager-censor" , image=image , include_source=False )
    listener = app.function( gpu=GPU , timeout=600 , max_containers=MOST_AT_ONCE , serialized=False )( remote )
    groups = [ pieces[ at : at + TOGETHER ] for at in range( 0 , len( pieces ) , TOGETHER ) ]
    batches = ( [ ( sound.milliseconds( start ) , samples[ start:end ].tobytes() ) for start , end in group ] for group in groups )
    with app.run():
        for group , answers in zip( groups , listener.map( batches , kwargs={ "language": given[ "language" ] } ) , strict=True ):
            for ( start , end ) , heard in zip( group , answers , strict=True ):
                print( json.dumps( { "start": start , "end": end , "heard": heard } ) , flush=True )


if __name__ == "__main__":
    try:
        run( Path( sys.argv[ 1 ] ) )
    except Exception as error:  # noqa: BLE001 -- the scan goes on without Modal, and says why
        print( json.dumps( { "failed": f"{type( error ).__name__}: {error}"[ :300 ] } ) , flush=True )
        sys.exit( 1 )

"""A person's own data as one file: GET /api/account/export writes everything
they keep in the app (history, watch progress, playlists, subscriptions,
themes, shortcuts and files) as a transfer bundle (app/models/transfer.py),
and POST /api/account/import reads one back into their own account. The
Export and Import screens call them.

They are the admin move routes (app/routes/transfer.py) for one's own account.
Unlike a move, the owner may use them: nothing leaves or is deleted. An import
only adds: history and progress are joined with what is there, so the same
file read twice changes nothing.
"""
from __future__ import annotations

from datetime import date
from typing import Annotated , Any , ClassVar

from msgspec import Meta
from starlette.requests import Request
from starlette.responses import Response , StreamingResponse

from app.apidocs import QUERY , Reply , route
from app.apidocs import Request as RequestType
from app.core.db import BUCKET_USERS , Transaction
from app.core.logs import KIND_ADMIN
from app.core.security import actor_from , scope_from
from app.library import parts  # noqa: F401 - the library's parts must be registered for an export
from app.library.sync import TOPIC
from app.models import transfer , user_data
from app.models.transfer import NoSuchAccountError
from app.models.users import User
from app.routes.helpers import Refused , act_on_refusals , get_config , get_store , run
from app.routes.instance_limits import instance_rules
from app.routes.logs import audit
from app.routes.transfer import BodyReader , StreamedBody , TransferPart
from app.routes.user_data import UserDataNotCopied

TAG = "Your data"


def own_account( user_id: int ) -> Any:
    def account( tx: Transaction ) -> User:
        record = tx.get( BUCKET_USERS , user_id )
        if record is None:
            raise NoSuchAccountError()
        return User.from_record( record )

    return account


@route(
    "GET /api/account/export" , summary="Export your data" ,
    tag=TAG , reply_type=transfer.MEDIA_TYPE ,
    reply_description="The bundle: a gzip'd tar of manifest.json, files/<file id> and parts/<part>.jsonl" ,
    description="Everything you keep in the app, as one file: your watch history, how far you got in each "
    "video, your playlists and subscriptions as last synced, your themes, shortcuts and files. "
    "POST /api/account/import reads it back, here or on another copy of this app. Your sign-ins, "
    "keys and links are never in it. It holds your data in the clear, so keep it somewhere safe." ,
    mcp_http="the export is a binary stream" ,
)
async def export_own( request: Request ) -> Response:
    user_id = actor_from( request ).user.id
    stream = transfer.ExportStream( get_store( request ) , user_id , user_id , own_account( user_id ) )
    try:
        with act_on_refusals( "export" ):
            plan = await run( stream.first )
    except BaseException:
        stream.stop()
        raise
    audit( request , KIND_ADMIN , "own data exported" , { "parts": plan.part_counts() } )

    async def pieces() -> Any:
        try:
            while True:
                piece = await run( stream.next_piece )
                if piece is None:
                    break
                yield piece
        finally:
            stream.stop()

    headers = {
        "Content-Disposition": f'attachment; filename="youtube-playlist-manager-{date.today().isoformat()}.tar.gz"' ,
        "Cache-Control": "private, no-store" ,
    }
    return StreamingResponse( pieces() , media_type=transfer.MEDIA_TYPE , headers=headers )


class ImportOwn( RequestType ):
    dry_run: Annotated[ str , QUERY , Meta( description="true reads the whole file and says what would be imported, and writes nothing; false (the default) imports it." ) ] = ""


class ImportOwnReply( Reply ):
    api_name: ClassVar[ str ] = "ImportOwnReply"
    dry_run: bool
    exported_by: Annotated[ str , Meta( description="The name of the account the file was exported from." ) ]
    parts: Annotated[ list[ TransferPart ] , Meta( description="What each part imported. For history, imported counts days that gained something and skipped days that had it all; for watched, videos." ) ]
    not_transferred: Annotated[ list[ UserDataNotCopied ] , Meta( description="What a file never carries, and why." ) ]


@route(
    "POST /api/account/import" , summary="Import your data from an export" ,
    tag=TAG , errors=( 400 , 409 , 413 ) , body_type=transfer.MEDIA_TYPE , use=[ StreamedBody ] ,
    description="The body is a file from GET /api/account/export, sent as it is; it is capped at "
    "transfer.max_bytes. Your history and watch progress are joined with what you have, and nothing "
    "is removed, so the same file read twice changes nothing. Playlists, subscriptions, themes and "
    "shortcuts arrive only when you have none of your own; files arrive as new ones. All of it or none. "
    "400 bad_bundle for a file that is not one; 409 for one another app made. dry_run=true writes nothing." ,
    mcp_http="the import is a binary stream" ,
)
async def import_own( request: Request , body: ImportOwn ) -> ImportOwnReply:
    if body.dry_run not in ( "" , "true" , "false" ):
        raise Refused( 400 , "dry_run must be true or false" , field="dry_run" )
    user_id = actor_from( request ).user.id
    options = transfer.ImportOptions( on_name_clash=user_data.CLASH_SUFFIX , dry_run=body.dry_run == "true" )
    source = BodyReader( request , get_config( request ).transfer_max_bytes )

    def work() -> transfer.ImportReport:
        return transfer.import_user_data(
            get_store( request ) , user_id , user_id , source , options , get_config( request ).transfer_max_bytes ,
            instance_rules( request )[ 0 ].storage_bytes , into=own_account( user_id ) ,
        )

    with act_on_refusals( "import into" ):
        report = await run( work )
    reply = ImportOwnReply(
        dry_run=report.dry_run , exported_by=report.from_name ,
        parts=[ TransferPart( name=part.name , imported=part.copied , merged=part.merged , skipped=part.skipped , clashes=part.clashes ) for part in report.parts ] ,
        not_transferred=[ UserDataNotCopied( name=part.name , reason=part.reason ) for part in report.not_transferred ] ,
    )
    if not report.dry_run:
        audit( request , KIND_ADMIN , "own data imported" , { "parts": [ { "name": part.name , "imported": part.copied , "skipped": part.skipped } for part in report.parts ] } )
        request.app.state.changes.tell( scope_from( request ) or "" , TOPIC )
    return reply

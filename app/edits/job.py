"""The background job that makes the changes people asked for. A request starts
it at once; what has to wait is looked at every minute."""
from __future__ import annotations

from typing import Callable

from app.core import instances
from app.core.changes import Notifier
from app.core.db import Store
from app.edits import carry_out , queue
from app.models import users , utc_now , youtube_accounts
from app.playlists.job import Calls , of_person

JOB_NAME = "youtube-edits"
JOB_SECONDS = 60
TOPIC = "youtube"


def run_instance( store: Store , calls: Calls , told: Callable[ [] , None ] = lambda: None ) -> tuple[ int , list[ str ] ]:
    """Everyone's waiting changes in turns, as far as they can go now:
    (changes made, what went wrong)."""
    connected = { account.user_id for account in youtube_accounts.list_accounts( store ) if account.status == youtube_accounts.STATUS_OK }
    disabled = { user.id for user in users.list_users( store ) if user.disabled }
    people = sorted( ( { edit.user_id for edit in queue.waiting( store ) } & connected ) - disabled )
    made , errors = 0 , []
    while people:
        for user_id in list( people ):
            edit = queue.ready( store , user_id , utc_now() )
            if edit is None:
                people.remove( user_id )
                continue
            try:
                made += carry_out.carry_out( store , calls( store , user_id ) , edit )
            except Exception as error:  # noqa: BLE001 -- one bad request must not hold up the rest
                errors.append( f"user {user_id}: {edit.kind}: {error or type( error ).__name__}" )
                edit.error , edit.retry_at = "internal error" , utc_now() + carry_out.LATER
                queue.save( store , edit )
            told()
    queue.purge( store )
    return made , errors


def job( manager: instances.Manager , notifier: Notifier ) -> Callable[ [] , tuple[ str , str ] ]:
    def run() -> tuple[ str , str ]:
        made = 0
        errors: list[ str ] = []
        calls = of_person( manager.control )

        def visit( instance: instances.Instance , store: Store ) -> None:
            nonlocal made
            count , wrong = run_instance( store , calls , lambda: notifier.tell( instance.iid , TOPIC ) )
            made += count
            errors.extend( f"{instance.iid}: {each}" for each in wrong )

        for iid , failure in manager.each( visit ).items():
            errors.append( f"{iid}: {failure or type( failure ).__name__}" )
        return f"{made} changes" , "; ".join( errors )

    return run

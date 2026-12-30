"""The background job that fills each mix: once a day at its own hour, and
when one that empties by itself is running low."""
from __future__ import annotations

from typing import Callable

from app.core import instances
from app.core.changes import Notifier
from app.core.db import Store
from app.lists import store as lists
from app.lists.keeping import TOPIC
from app.mixes import build
from app.models import users

JOB_NAME = "mixes"
JOB_SECONDS = 60


def run_instance( store: Store ) -> tuple[ int , list[ str ] ]:
    """(videos put in, what went wrong)."""
    count = 0
    errors: list[ str ] = []
    for user in users.list_users( store ):
        if user.disabled:
            continue
        try:
            count += build.run_person( store , user.id )
        except lists.ListError as error:
            errors.append( f"user {user.id}: {error}" )
    return count , errors


def job( manager: instances.Manager , notifier: Notifier ) -> Callable[ [] , tuple[ str , str ] ]:
    def run() -> tuple[ str , str ]:
        count = 0
        errors: list[ str ] = []

        def visit( instance: instances.Instance , store: Store ) -> None:
            nonlocal count
            made , wrong = run_instance( store )
            count += made
            errors.extend( f"{instance.iid}: {each}" for each in wrong )
            if made:
                notifier.tell( instance.iid , TOPIC )

        for iid , failure in manager.each( visit ).items():
            errors.append( f"{iid}: {failure or type( failure ).__name__}" )
        return f"put in {count} videos" , "; ".join( errors )

    return run

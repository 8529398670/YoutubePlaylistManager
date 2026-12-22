"""The background job that refreshes each managed playlist once a day at its
own time, and carries out what someone asked for on the screen (refresh now,
undo), which can take longer than a request should."""
from __future__ import annotations

from typing import Callable

from app.core import instances
from app.core.changes import Notifier
from app.core.db import Store
from app.models import users , utc_now , youtube_accounts
from app.playlists import apply , rules , runs
from app.youtube.client import YouTube

JOB_NAME = "playlist-refresh"
JOB_SECONDS = 60
TOPIC = "youtube"

Calls = Callable[ [ Store , int ] , YouTube ]


def of_person( control: Store ) -> Calls:
    """Changes count toward the person's own allowance, not the syncing share."""

    def api( store: Store , user_id: int ) -> YouTube:
        return YouTube( control , store , user_id )

    return api


def run_instance( store: Store , calls: Calls ) -> tuple[ int , int , list[ str ] ]:
    """(playlists refreshed or put back, changes made, what went wrong)."""
    now = utc_now()
    connected = { account.user_id for account in youtube_accounts.list_accounts( store ) if account.status == youtube_accounts.STATUS_OK }
    active = connected & { user.id for user in users.list_users( store ) if not user.disabled }
    count = changes = 0
    errors: list[ str ] = []
    for run in runs.wanting_undo( store ):
        if run.user_id in active:
            problem = apply.undo( store , calls( store , run.user_id ) , run )
            count += 1
            if problem:
                errors.append( f"user {run.user_id}: undo: {problem}" )
    for managed in rules.everyone( store ):
        if managed.user_id not in active or not managed.due( now ):
            continue
        run = apply.refresh( store , calls( store , managed.user_id ) , managed.user_id , managed.playlist_id , now )
        if run is not None:
            count += 1
            changes += len( run.changes )
    runs.purge( store )
    return count , changes , errors


def job( manager: instances.Manager , notifier: Notifier ) -> Callable[ [] , tuple[ str , str ] ]:
    def run() -> tuple[ str , str ]:
        count = changes = 0
        errors: list[ str ] = []
        calls = of_person( manager.control )

        def visit( instance: instances.Instance , store: Store ) -> None:
            nonlocal count , changes
            done , made , wrong = run_instance( store , calls )
            count , changes = count + done , changes + made
            errors.extend( f"{instance.iid}: {each}" for each in wrong )
            if done:
                notifier.tell( instance.iid , TOPIC )

        for iid , failure in manager.each( visit ).items():
            errors.append( f"{iid}: {failure or type( failure ).__name__}" )
        return f"refreshed {count} playlists, {changes} changes" , "; ".join( errors )

    return run

"""Sends notifications to phones, by Pushover or iPB: app/models/notices.py has
who gets them, and app/lists/sessions.py when.

Like the webhooks, each one is written to an outbox first and sent by a job, so
a slow service holds up nobody and a restart loses nothing. One that fails is
tried again for an hour; after that it is no news. The address goes through the
same checks as a webhook's (app/core/webhooks.py), since a person can type
iPB's: it cannot reach a private network unless config.yaml allows it for
webhooks.
"""
from __future__ import annotations

import http.client
import json
import socket
from typing import Iterable
from urllib.parse import urlencode

from app.core import webhooks
from app.core.config import WebhooksConfig
from app.core.db import Store , Transaction
from app.core.language import Language
from app.lists import sessions
from app.models import notices , utc_now

JOB_NAME = "notifications"
JOB_SECONDS = 60
SENDS_PER_RUN = 50
# How much of a refusal is read, and how much of it is shown.
READ_BYTES = 4096
LONGEST_REASON = 200


def _reason( body: bytes ) -> str:
    """Both services say { "errors": [ "..." ] }."""
    try:
        errors = json.loads( body ).get( "errors" )
    except ( ValueError , AttributeError ):
        return ""
    return ", ".join( each for each in errors if isinstance( each , str ) )[ :LONGEST_REASON ] if isinstance( errors , list ) else ""


def send( target: notices.Target , title: str , text: str , settings: WebhooksConfig ) -> tuple[ str , bool ]:
    """(why it failed, or "" ; whether it may work later)."""
    refused = webhooks.check_url( target.url , settings.allow_private_targets )
    if refused:
        return refused , False
    body = urlencode( { "token": target.token , "user": target.user , "title": title , "message": text } )
    try:
        status , reply = webhooks.post( target.url , body , { "Content-Type": "application/x-www-form-urlencoded" , "User-Agent": "notifications" } , settings , read=READ_BYTES )
    except webhooks.PrivateTargetError as error:
        return str( error ) , False
    except socket.gaierror:
        return "that address was not found" , True
    except ( OSError , http.client.HTTPException ) as error:
        return str( error ) or type( error ).__name__ , True
    if 200 <= status <= 299:
        return "" , False
    return _reason( reply ) or f"status {status}" , status >= 500 or status in ( 408 , 429 )


class Sender( webhooks.Nudger ):
    """app.state.notices."""

    job_name = JOB_NAME
    language: Language

    def _length( self , seconds: float ) -> str:
        minutes = int( seconds // 60 )
        if minutes < 1:
            return self.language.get( "notices.under_a_minute" )
        name = "notices.minutes" if minutes < 60 else "notices.hours"
        return self.language.get( name ).replace( "{hours}" , str( minutes // 60 ) ).replace( "{minutes}" , str( minutes % 60 if minutes >= 60 else minutes ) )

    def _words( self , event: sessions.Event ) -> tuple[ str , str ]:
        told = [ self.language.get( "notices.on_device" ).replace( "{device}" , event.device ) ] if event.kind == notices.STARTED and event.device else []
        if event.kind != notices.STARTED:
            told.append( self.language.get( "notices.played_for" ).replace( "{length}" , self._length( event.seconds ) ) )
        if event.title:
            told.append( self.language.get( "notices.first" if event.kind == notices.STARTED else "notices.last" ).replace( "{title}" , event.title ) )
        title = self.language.get( "notices.title_" + event.kind ).replace( "{name}" , event.name )
        return title , "\n".join( told ) or title

    def _teller( self , store: Store ) -> sessions.Tell:
        ready: dict[ int , list[ str ] ] = {}

        def tell( tx: Transaction , user_id: int , event: sessions.Event ) -> None:
            if user_id not in ready:
                ready[ user_id ] = notices.ready( self.instances.control , store , user_id )
            notices.queue( tx , user_id , ready[ user_id ] , *self._words( event ) )

        return tell

    def heard( self , store: Store , user_id: int , reports: Iterable[ sessions.Heard ] ) -> None:
        """What the player said. Nothing is kept for someone who has no
        service set up."""
        if notices.ready( self.instances.control , store , user_id ) and sessions.heard( store , user_id , reports , utc_now() , self._teller( store ) ):
            self.nudge()

    def test( self , store: Store , user_id: int ) -> list[ tuple[ str , str ] ]:
        """Sends one now, by each service that is set up: (service, why it
        failed)."""
        out = []
        for service in notices.ready( self.instances.control , store , user_id ):
            target = notices.target( self.instances.control , store , user_id , service )
            if target is not None:
                failure , _ = send( target , self.language.get( "notices.test_title" ) , self.language.get( "notices.test_text" ) , self.settings.get().webhooks )
                notices.note_failure( store , user_id , service , failure )
                out.append( ( service , failure ) )
        return out

    def _send_due( self , store: Store ) -> tuple[ int , int ]:
        sent = failed = 0
        for record in notices.due( store , utc_now() , SENDS_PER_RUN ):
            target = notices.target( self.instances.control , store , record[ "user_id" ] , record[ "service" ] )
            failure , again = send( target , record[ "title" ] , record[ "text" ] , self.settings.get().webhooks ) if target is not None else ( "" , False )
            if target is not None:
                notices.note_failure( store , record[ "user_id" ] , record[ "service" ] , failure )
            notices.settle( store , record , bool( failure ) and again , utc_now() )
            sent += not failure
            failed += bool( failure )
        return sent , failed

    def run( self ) -> tuple[ str , str ]:
        counts = [ 0 , 0 ]

        def visit( _instance: object , store: Store ) -> None:
            sessions.look( store , utc_now() , self._teller( store ) )
            sent , failed = self._send_due( store )
            counts[ 0 ] += sent
            counts[ 1 ] += failed

        failures = self.instances.each( visit )
        error = "; ".join( f"{iid}: {failures[ iid ]}" for iid in sorted( failures ) )
        return ( "nothing to send" if counts == [ 0 , 0 ] else f"sent {counts[ 0 ]}, failed {counts[ 1 ]}" ) , error

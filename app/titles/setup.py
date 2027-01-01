"""The settings and keys that are in force for one person: their own, and the
owner's for the rest.

Everything is the owner's until the person sets it. Whose key is used decides
who pays, so with the owner's key an AI service is asked the way the owner set
it: its model, how hard it thinks, how long it answers, the steps and the
day's limit. A person's own of those count with a key of their own.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.core.db import Record , Store
from app.titles import agent , ai , models , store


@dataclass( frozen=True )
class Setup:
    control: Store
    # The person's instance, or control when it is only the owner's.
    db: Store
    who: int
    owners: Record
    mine: Record

    # -- settings -------------------------------------------------------------

    def value( self , name: str ) -> Any:
        """A setting as the person has it."""
        return self.mine[ "settings" ].get( name , self.owners[ name ] )

    def paid( self , service: str , name: str ) -> Any:
        """A setting that costs whoever has the service's key."""
        return self.value( name ) if self.is_own( service ) else self.owners[ name ]

    @property
    def instructions( self ) -> str:
        return str( self.mine[ "instructions" ] )

    # -- keys -----------------------------------------------------------------

    def is_own( self , name: str ) -> bool:
        return bool( self.mine[ name + "_key" ] )

    def has( self , name: str ) -> bool:
        return self.is_own( name ) or bool( self.owners[ name + "_key" ] )

    def key( self , name: str ) -> str:
        if self.is_own( name ):
            return store.unseal( self.db , self.mine[ name + "_key" ] )
        return store.unseal( self.control , self.owners[ name + "_key" ] )

    def payer( self , name: str ) -> int:
        """Whose key it is: the person's id, or 0 for the owner."""
        return self.who if self.is_own( name ) else 0

    def place( self , name: str ) -> Store:
        """Where what is noted about that key is kept."""
        return self.db if self.is_own( name ) else self.control

    def failed( self , name: str , why: str ) -> None:
        store.note_failure( self.place( name ) , name , why , self.payer( name ) )

    @property
    def search_url( self ) -> str:
        return str( ( self.mine if self.is_own( "search" ) else self.owners )[ "search_url" ] )

    @property
    def databases( self ) -> list[ str ]:
        """The film databases there is a key for."""
        return [ name for name in ( "tmdb" , "omdb" ) if self.has( name ) ]

    # -- the AI ---------------------------------------------------------------

    @property
    def service( self ) -> str:
        """The AI service to ask: the one the person chose, or else one they
        have a key for, or else the owner's."""
        chosen = self.mine[ "settings" ].get( "service" )
        if chosen and self.has( chosen ):
            return str( chosen )
        own = [ service for service in ai.SERVICES if self.is_own( service ) ]
        theirs = store.service_of( self.owners )
        if own:
            return theirs if theirs in own else own[ 0 ]
        return theirs

    @property
    def asks( self ) -> bool:
        return bool( self.service ) and self.value( "ai_when" ) != store.AI_OFF

    def listed( self , service: str ) -> Mapping[ str , Any ]:
        return ( ( self.mine if self.is_own( service ) else self.owners )[ "models" ] or {} ).get( service ) or {}

    def model( self , service: str ) -> str:
        return self.paid( service , service + "_model" ) or models.automatic( service , self.listed( service ) )

    def has_room( self ) -> bool:
        """Whether today's lookups are not used up."""
        service = self.service
        return bool( store.used_today( self.place( service ) , self.payer( service ) )[ "lookups" ] < self.paid( service , "per_day" ) )

    def take_lookup( self ) -> bool:
        service = self.service
        return store.take_lookup( self.place( service ) , self.paid( service , "per_day" ) , self.payer( service ) )

    def note_tokens( self , spent: ai.Spent ) -> None:
        store.note_tokens( self.place( self.service ) , spent.read , spent.wrote , self.payer( self.service ) )

    def pass_over( self , service: str , model: str ) -> None:
        """A model that was picked by itself does not take our questions: the
        next best is asked from now on."""
        if self.paid( service , service + "_model" ) or model == ai.MODELS[ service ]:
            return
        held = dict( self.listed( service ) )
        store.note( self.place( service ) , self.payer( service ) , "models" , service , { **held , "bad": [ *( held.get( "bad" ) or [] ) , model ][ -50: ] } )

    def helper( self , words: list[ str ] ) -> agent.Helper | None:
        """words are those of the people it is asked for."""
        if not self.asks:
            return None
        service = self.service
        said = "\n".join( part for part in ( self.owners[ "instructions" ] , *words ) if part.strip() )
        return agent.Helper(
            service , self.key( service ) , self.model( service ) , said , self.paid( service , "steps" ) , self.search_url , self.key( "search" ) ,
            self.paid( service , service + "_effort" ) , self.paid( service , service + "_length" ) ,
        )


def of_person( control: Store , db: Store , user_id: int ) -> Setup:
    return Setup( control , db , user_id , store.settings( control ) , store.person( db , user_id ) )


def of_owner( control: Store ) -> Setup:
    return Setup( control , control , 0 , store.settings( control ) , store.empty( 0 ) )


def refresh( setup: Setup , service: str ) -> Record:
    """Ask a service for its models now, with the key that is in force."""
    found = models.fetch( service , setup.key( service ) , setup.listed( service ) )
    store.note( setup.place( service ) , setup.payer( service ) , "models" , service , found )
    return found


def refresh_due( setup: Setup ) -> None:
    """The lists that are a day old. A person's setup brings only the lists of
    their own keys up to date, and the owner's those of the owner."""
    for service in ai.SERVICES:
        mine = setup.is_own( service ) if setup.who else setup.has( service )
        if mine and models.is_due( setup.listed( service ) ):
            refresh( setup , service )

"""The four AI services, behind one loop that lets a model use our tools.

Plain HTTPS, so there is no package to add for any of them. Each service has
its own way of writing down a conversation; an adapter keeps that to itself
and hands the loop the same few things. What a model said is sent back
exactly as it came, which all four ask for.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass , field
from typing import Any
from urllib.parse import quote

from app.titles import net

CLAUDE = "claude"
OPENAI = "openai"
GEMINI = "gemini"
MUSE = "muse"
SERVICES = ( CLAUDE , OPENAI , GEMINI , MUSE )

# What a service uses while its own list of models is not known (models.py).
MODELS = { CLAUDE: "claude-opus-5-6" , OPENAI: "gpt-6.2-sol" , GEMINI: "gemini-3.8-flash" , MUSE: "muse-spark-1.3" }

TIMEOUT_SECONDS = 180.0
TIMEOUT_HARD = 420.0
# Thinking counts as part of the answer, so harder thinking gets more room.
MOST_TOKENS = 8000
MOST_TOKENS_HARD = 32000
# How hard a model is told to think, where it can be told. "": as it likes.
EFFORTS = ( "none" , "minimal" , "low" , "medium" , "high" , "xhigh" , "max" )
HARD = ( "high" , "xhigh" , "max" )
MODEL_NAME = re.compile( r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,99}$" )


class AiError( Exception ):
    """The service gave no usable answer. The message is safe to show: it
    never has the key in it. waits is for trouble that may pass."""

    def __init__( self , message: str , status: int = 0 , waits: bool = False ) -> None:
        super().__init__( message )
        self.status = status
        self.waits = waits


@dataclass( frozen=True )
class Tool:
    name: str
    about: str
    # JSON Schema of an object with every property required.
    takes: dict[ str , Any ]


@dataclass( frozen=True )
class Call:
    id: str
    name: str
    given: dict[ str , Any ]


@dataclass
class Turn:
    calls: list[ Call ]
    text: str
    read: int = 0
    wrote: int = 0


@dataclass
class Spent:
    """Tokens used, for the owner to see."""

    read: int = 0
    wrote: int = 0
    turns: int = 0


def _reason( data: bytes ) -> str:
    """The service's own words for what went wrong, kept short."""
    try:
        said = json.loads( data )
    except ValueError:
        return ""
    if isinstance( said , list ) and said:
        said = said[ 0 ]
    error = said.get( "error" ) if isinstance( said , dict ) else None
    message = error.get( "message" ) if isinstance( error , dict ) else error
    return re.sub( r"\s+" , " " , str( message or "" ) )[ :200 ]


def _send( method: str , url: str , headers: dict[ str , str ] , body: dict[ str , Any ] | None , key: str , timeout: float = TIMEOUT_SECONDS ) -> Any:
    try:
        status , _ , data = net.request( method , url , { "Content-Type": "application/json" , "Accept": "application/json" , **headers } , json.dumps( body ).encode() if body is not None else None , timeout=timeout )
    except net.NetError as error:
        raise AiError( f"no reply: {error}" , waits=True ) from None
    if not 200 <= status <= 299:
        said = _reason( data ).replace( key , "…" )
        raise AiError( f"status {status}" + ( f": {said}" if said else "" ) , status , waits=status in ( 408 , 409 , 429 ) or status >= 500 )
    try:
        return json.loads( data )
    except ValueError:
        raise AiError( "the reply is not JSON" , status , waits=True ) from None


def _object( value: Any ) -> dict[ str , Any ]:
    if isinstance( value , str ):
        try:
            value = json.loads( value or "{}" )
        except ValueError:
            return {}
    return value if isinstance( value , dict ) else {}


class _Talk:
    """One conversation with one service."""

    def __init__( self , key: str , model: str , system: str , first: str , tools: list[ Tool ] , effort: str = "" , length: int = 0 ) -> None:
        self.key = key
        self.model = model
        self.system = system
        self.tools = tools
        self.effort = effort
        self.length = length or ( MOST_TOKENS_HARD if effort in HARD else MOST_TOKENS )
        self.timeout = TIMEOUT_HARD if effort in HARD else TIMEOUT_SECONDS
        self.history: list[ Any ] = [ self.said( first ) ]

    def said( self , text: str ) -> Any:
        return { "role": "user" , "content": text }

    def turn( self ) -> Turn:
        raise NotImplementedError

    def results( self , answers: list[ tuple[ Call , str ] ] ) -> None:
        raise NotImplementedError


class _Claude( _Talk ):
    BASE = "https://api.anthropic.com/v1"
    # Models that can hand a declined request to another one by themselves.
    FALLS_BACK = re.compile( r"^claude-(?:opus-5|fable-5|sonnet-5-[56])" )

    @staticmethod
    def headers( key: str ) -> dict[ str , str ]:
        return { "x-api-key": key , "anthropic-version": "2026-10-21" }

    def turn( self ) -> Turn:
        headers = self.headers( self.key )
        body: dict[ str , Any ] = {
            "model": self.model , "max_tokens": self.length , "system": self.system , "messages": self.history , "cache_control": { "type": "ephemeral" } ,
            "tools": [ { "name": tool.name , "description": tool.about , "input_schema": tool.takes } for tool in self.tools ] ,
        }
        if self.effort:
            body[ "output_config" ] = { "effort": self.effort }
        if self.FALLS_BACK.match( self.model ):
            headers[ "anthropic-beta" ] = "server-side-fallback-2026-07-01"
            body[ "fallbacks" ] = "default"
        reply = _send( "POST" , f"{self.BASE}/messages" , headers , body , self.key , self.timeout )
        stopped , parts = reply.get( "stop_reason" ) , reply.get( "content" ) or []
        if stopped == "refusal":
            raise AiError( "the model declined to answer" )
        if stopped in ( "max_tokens" , "schema_enforcement_failed" , "model_context_window_exceeded" ):
            raise AiError( f"the answer was cut off ({stopped})" )
        self.history.append( { "role": "assistant" , "content": parts } )
        used = reply.get( "usage" ) or {}
        read = sum( int( used.get( part ) or 0 ) for part in ( "input_tokens" , "cache_creation_input_tokens" , "cache_read_input_tokens" ) )
        calls = [ Call( str( part.get( "id" ) ) , str( part.get( "name" ) ) , _object( part.get( "input" ) ) ) for part in parts if part.get( "type" ) == "tool_use" ]
        return Turn( calls , "".join( str( part.get( "text" ) or "" ) for part in parts if part.get( "type" ) == "text" ) , read , int( used.get( "output_tokens" ) or 0 ) )

    def results( self , answers: list[ tuple[ Call , str ] ] ) -> None:
        self.history.append( { "role": "user" , "content": [ { "type": "tool_result" , "tool_use_id": call.id , "content": text } for call , text in answers ] } )


class _OpenAi( _Talk ):
    """OpenAI's Responses API, which Meta's Model API speaks too."""

    BASE = "https://api.openai.com/v1"

    @staticmethod
    def headers( key: str ) -> dict[ str , str ]:
        return { "Authorization": f"Bearer {key}" }

    def turn( self ) -> Turn:
        # Nothing is kept at the service, so its reasoning comes back sealed
        # and is sent along with the next question.
        reply = _send( "POST" , f"{self.BASE}/responses" , self.headers( self.key ) , {
            "model": self.model , "instructions": self.system , "input": self.history , "max_output_tokens": self.length , "store": False , "include": [ "reasoning.encrypted_content" ] ,
            "tools": [ { "type": "function" , "name": tool.name , "description": tool.about , "parameters": tool.takes , "strict": True } for tool in self.tools ] ,
            **( { "reasoning": { "effort": self.effort } } if self.effort else {} ) ,
        } , self.key , self.timeout )
        if reply.get( "status" ) in ( "incomplete" , "failed" , "cancelled" ):
            why = ( reply.get( "incomplete_details" ) or {} ).get( "reason" ) or reply.get( "status" )
            raise AiError( f"the answer was cut off ({why})" )
        items = reply.get( "output" ) or []
        self.history.extend( items )
        calls = [ Call( str( item.get( "call_id" ) ) , str( item.get( "name" ) ) , _object( item.get( "arguments" ) ) ) for item in items if item.get( "type" ) == "function_call" ]
        parts = [ part for item in items if item.get( "type" ) == "message" for part in item.get( "content" ) or [] ]
        used = reply.get( "usage" ) or {}
        return Turn( calls , "".join( str( part.get( "text" ) or "" ) for part in parts ) , int( used.get( "input_tokens" ) or 0 ) , int( used.get( "output_tokens" ) or 0 ) )

    def results( self , answers: list[ tuple[ Call , str ] ] ) -> None:
        self.history.extend( { "type": "function_call_output" , "call_id": call.id , "output": text } for call , text in answers )


class _Muse( _OpenAi ):
    BASE = "https://api.meta.ai/v1"


class _Gemini( _Talk ):
    BASE = "https://generativelanguage.googleapis.com/v1beta"

    @staticmethod
    def headers( key: str ) -> dict[ str , str ]:
        return { "x-goog-api-key": key }

    def said( self , text: str ) -> Any:
        return { "role": "user" , "parts": [ { "text": text } ] }

    @classmethod
    def schema( cls , value: Any ) -> Any:
        """Gemini's schemas have no additionalProperties."""
        if isinstance( value , dict ):
            return { name: cls.schema( part ) for name , part in value.items() if name != "additionalProperties" }
        return value

    def turn( self ) -> Turn:
        reply = _send( "POST" , f"{self.BASE}/models/{quote( self.model , safe='' )}:generateContent" , self.headers( self.key ) , {
            "systemInstruction": { "parts": [ { "text": self.system } ] } , "contents": self.history , "generationConfig": { "maxOutputTokens": self.length , **( { "thinkingConfig": { "thinkingLevel": self.effort.upper() } } if self.effort else {} ) } ,
            "tools": [ { "functionDeclarations": [ { "name": tool.name , "description": tool.about , "parameters": self.schema( tool.takes ) } for tool in self.tools ] } ] ,
        } , self.key , self.timeout )
        first = ( reply.get( "candidates" ) or [ {} ] )[ 0 ]
        content = first.get( "content" ) or {}
        parts = content.get( "parts" ) or []
        if not parts or first.get( "finishReason" ) not in ( None , "STOP" ):
            why = first.get( "finishReason" ) or ( reply.get( "promptFeedback" ) or {} ).get( "blockReason" ) or "nothing came back"
            raise AiError( f"the model gave no answer ({why})" )
        self.history.append( { **content , "role": "model" } )
        calls = [ Call( str( part[ "functionCall" ].get( "id" ) or "" ) , str( part[ "functionCall" ].get( "name" ) ) , _object( part[ "functionCall" ].get( "args" ) ) ) for part in parts if "functionCall" in part ]
        used = reply.get( "usageMetadata" ) or {}
        return Turn( calls , "".join( str( part.get( "text" ) or "" ) for part in parts if not part.get( "thought" ) ) , int( used.get( "promptTokenCount" ) or 0 ) , int( used.get( "candidatesTokenCount" ) or 0 ) + int( used.get( "thoughtsTokenCount" ) or 0 ) )

    def results( self , answers: list[ tuple[ Call , str ] ] ) -> None:
        self.history.append( { "role": "user" , "parts": [ { "functionResponse": { **( { "id": call.id } if call.id else {} ) , "name": call.name , "response": { "result": text } } } for call , text in answers ] } )


TALKS: dict[ str , type[ Any ] ] = { CLAUDE: _Claude , OPENAI: _OpenAi , GEMINI: _Gemini , MUSE: _Muse }


def listing( service: str , key: str ) -> list[ Any ]:
    """Every model a key may use, as the service describes them. Free to ask."""
    talk = TALKS[ service ]
    more = { GEMINI: "?pageSize=1000" , CLAUDE: "?limit=1000" }.get( service , "" )
    reply = _send( "GET" , f"{talk.BASE}/models{more}" , talk.headers( key ) , None , key )
    return list( reply.get( "models" if service == GEMINI else "data" ) or [] )


def try_out( service: str , key: str , model: str , effort: str = "" , length: int = 0 ) -> None:
    """One small question with a tool to use, or AiError with what is wrong."""
    done = Tool( "done" , "Say that you are ready." , { "type": "object" , "properties": { "ready": { "type": "boolean" , "description": "Whether you are ready" } } , "required": [ "ready" ] , "additionalProperties": False } )
    TALKS[ service ]( key , model , "You are being tested." , "Use the done tool once." , [ done ] , effort , length ).turn()


@dataclass
class Outcome:
    """What the tool that ends the loop was given, or None when the model
    never used it."""

    given: dict[ str , Any ] | None = None
    spent: Spent = field( default_factory=Spent )


def run( service: str , key: str , model: str , system: str , first: str , tools: dict[ str , tuple[ Tool , Callable[ [ dict[ str , Any ] ] , str ] ] ] , last: Tool , steps: int , effort: str = "" , length: int = 0 ) -> Outcome:
    """Let a model use the tools until it uses the last one, at most steps
    times round. The turn before the end tells it to answer now."""
    def start( effort: str ) -> Any:
        return TALKS[ service ]( key , model or MODELS[ service ] , system , first , [ tool for tool , _ in tools.values() ] + [ last ] , effort , length )

    talk = start( effort )
    outcome = Outcome()
    for left in range( steps - 1 , -1 , -1 ):
        try:
            turn: Turn = talk.turn()
        except AiError as error:
            # Another model may not take this effort. It can still think as it likes.
            if error.status != 400 or not effort or outcome.spent.turns:
                raise
            talk = start( "" )
            turn = talk.turn()
        outcome.spent.read += turn.read
        outcome.spent.wrote += turn.wrote
        outcome.spent.turns += 1
        done = next( ( call for call in turn.calls if call.name == last.name ) , None )
        if done is not None:
            outcome.given = done.given
            return outcome
        if not turn.calls:
            if left:
                talk.history.append( talk.said( f"Use the {last.name} tool to give your answer." ) )
            continue
        answers = []
        for call in turn.calls:
            tool = tools.get( call.name )
            try:
                text = tool[ 1 ]( call.given ) if tool else "There is no such tool."
            except Exception as error:  # noqa: BLE001 -- the model can go on without it
                text = f"That did not work ({type( error ).__name__}). Try something else."
            if left == 1:
                text += f"\n\nNo more lookups. Use the {last.name} tool now."
            answers.append( ( call , text ) )
        talk.results( answers )
    return outcome

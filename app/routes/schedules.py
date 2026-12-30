"""Schedules, playlists queued behind one another, and what the player has on
(app/lists/schedules.py)."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated , Any , Callable , ClassVar , Literal
from zoneinfo import ZoneInfo

import msgspec
from msgspec import Meta
from starlette.requests import Request

from app.apidocs import Reply , route
from app.apidocs import Request as RequestType
from app.core.db import Transaction
from app.library import places
from app.lists import keeping , schedules
from app.lists import store as lists
from app.models import to_iso , utc_now
from app.routes.admin import OkReply
from app.routes.helpers import DateTime , Page , Paged , Refused , cut_page , get_store
from app.routes.lists import TAG , ClockTime , ListName , ListRow , Name , lengths , list_row , me , tell

Seconds = Annotated[ int , Meta( ge=0 , le=schedules.MAX_SECONDS , description="How long it plays, counting only what was really played. 0: until its videos run out." ) ]
At = Annotated[ ClockTime , Meta( description="The time of day it begins at, such as 21:00, whatever plays before it. Empty: once the part before is over." ) ]
Slug = Annotated[ str , Meta( max_length=lists.MAX_SLUG , description="Its address, like default-mix: it plays at /play/{slug}. Empty: from its name." ) ]
Cut = Annotated[ bool , Meta( description="Whether the next part cuts off the video that plays. If not, it finishes first." ) ]
Repeat = Annotated[ bool , Meta( description="Whether it begins again after its last part." ) ]
Run = Annotated[ str , Meta( pattern=r"^([0-9a-f]{12})?$" , description="The run of what is on, from the answer that opened it." ) ]
Played = Annotated[ float , Meta( ge=0 , le=1_000_000 , description="How much of it was played so far, in seconds." ) ]


# -- what is on ---------------------------------------------------------------


class Waiting( Reply ):
    """A playlist that waits its turn."""

    id: str
    name: str


class PlayPart( Reply ):
    """What an address plays now, and what comes after."""

    id: str
    slug: str
    name: str
    schedule: Annotated[ bool , Meta( description="Whether the address is a schedule's. If not, it is a playlist's." ) ]
    run: Annotated[ str , Meta( description="Names this start of the part. Empty: the playlist plays as itself." ) ]
    queued: Annotated[ bool , Meta( description="Whether a queued playlist is on, in place of what the address opens." ) ]
    length: Annotated[ int , Meta( description="How long the part plays, in seconds. 0: no limit." ) ]
    played: Annotated[ float , Meta( description="How much of that was played." ) ]
    ends_at: Annotated[ DateTime | None , Meta( description="When a part with a time of day of its own is next." ) ]
    cut: Cut
    next: Annotated[ str , Meta( description="The name of what plays after it. Empty: nothing." ) ]
    waiting: Annotated[ list[ Waiting ] , Meta( description="The queued playlists, the next one first." ) ]


class PlayReply( Reply ):
    playlist: Annotated[ ListRow | None , Meta( description="The playlist that is on. None: everything was played." ) ]
    part: PlayPart


def play_reply( request: Request , base: schedules.Base , known: schedules.Known ) -> PlayReply:
    store , user_id , now = get_store( request ) , me( request ) , utc_now()
    with store.reading() as tx:
        zone = ZoneInfo( lists.state_tx( tx , user_id ).timezone )
    found = schedules.playing( base , known )
    if found is not None:
        # The one played last, or the one after it when that is over.
        at = found.index( found.current )
        if at < 0:
            found.current = ""
        else:
            place = places.of_video( store , user_id , found.items[ at ][ "video" ] )
            if place is not None and place.finished:
                found.current = found.items[ at + 1 ][ "id" ] if at + 1 < len( found.items ) else ""
    timed = base if isinstance( base , schedules.Schedule ) and base.block() and not base.away else None
    return PlayReply( playlist=list_row( found , lengths( request , [ found ] ) ) if found else None , part=PlayPart(
        id=base.id , slug=base.slug , name=base.name , schedule=isinstance( base , schedules.Schedule ) , run=schedules.run_of( base ) , queued=bool( base.away ) ,
        length=timed.length( known ) if timed else 0 , played=timed.now.get( "played" , 0 ) if timed else 0 , ends_at=to_iso( timed.ends_at( known , now , zone ) ) if timed else None , cut=timed.cut if timed else False ,
        next=schedules.next_name( base , known , now , zone ) , waiting=[ Waiting( id=each[ "id" ] , name=known[ each[ "list" ] ].name ) for each in base.waiting if each[ "list" ] in known ] ,
    ) )


def at_base( request: Request , name: str , work: Callable[ [ schedules.Base , schedules.Known , datetime , ZoneInfo ] , Any ] ) -> tuple[ schedules.Base , schedules.Known , Any ]:
    try:
        done = schedules.at_base( get_store( request ) , me( request ) , name , work )
    except lists.ListError as error:
        raise Refused( 409 , str( error ) ) from None
    if done is None:
        raise Refused( 404 , "no such playlist" )
    return done


class OpenList( RequestType , kw_only=True ):
    name: ListName
    timezone: Annotated[ str , Meta( max_length=60 , description="Yours, such as America/New_York, so a day begins when yours does." ) ] = ""


@route(
    "POST /api/lists/{name}/open" , summary="Get a playlist or schedule ready to play" ,
    tag=TAG , errors=( 404 , 409 ) , description="Takes out what is due to leave, and says which playlist is on and which of its items to go on with: the one played last, or the one after it when that is over. A schedule goes on in the part it was in, or in the one whose time of day it is." ,
    mcp_http="The player calls this when an address is opened." ,
)
def open_list( request: Request , body: OpenList ) -> PlayReply:
    store , user_id = get_store( request ) , me( request )
    if body.timezone:
        try:
            lists.set_timezone( store , user_id , body.timezone )
        except lists.ListError as error:
            raise Refused( 409 , str( error ) ) from None
    keeping.settle( store , user_id )
    base , known , _ = at_base( request , body.name , schedules.settle )
    return play_reply( request , base , known )


class PlayPath( RequestType ):
    name: ListName


@route(
    "GET /api/play/{name}" , summary="Show what an address plays" ,
    tag=TAG , errors=( 404 , ) , description="Which playlist is on at a playlist's or schedule's address, how far that part is, and what waits behind it. Changes nothing." ,
    mcp="get_playing" , read_only=True ,
)
def get_play( request: Request , body: PlayPath ) -> PlayReply:
    base , known , _ = at_base( request , body.name , lambda *_: None )
    return play_reply( request , base , known )


class GoOn( RequestType , kw_only=True ):
    name: ListName
    run: Run = ""
    how: Annotated[ Literal[ "next" , "over" , "back" , "start" ] , Meta( description="next: there was more in it. over: its videos ran out. back: to what the address itself plays, leaving a queued playlist. start: a schedule from its first part." ) ] = "next"
    played: Played = 0


@route(
    "POST /api/play/{name}/on" , summary="Go on to the next part" ,
    tag=TAG , errors=( 404 , 409 ) , description="Leaves the part that is on for what comes after it: a queued playlist, the next part of a schedule, or back to what was on before. When another device did so already, run is no longer the present one, and the answer only says what is on." ,
    mcp_http="The player calls this when a part is over." ,
)
def go_on( request: Request , body: GoOn ) -> PlayReply:
    def work( base: schedules.Base , known: schedules.Known , now: datetime , zone: ZoneInfo ) -> bool:
        schedules.heard( base , body.run , body.played , now )
        return schedules.go_on( base , known , body.run , body.how , now , zone )

    base , known , more = at_base( request , body.name , work )
    tell( request )
    reply = play_reply( request , base , known )
    if not more:
        reply.playlist = None
    return reply


class PartPlayed( RequestType ):
    name: ListName
    run: Run
    played: Played


@route(
    "POST /api/play/{name}/played" , summary="Say how much of a part was played" ,
    tag=TAG , errors=( 404 , ) , description="So a schedule goes on where it was on every device." ,
    mcp_http="The player calls this while it plays." ,
)
def part_played( request: Request , body: PartPlayed ) -> OkReply:
    # Nobody else's screen has to be drawn again for this.
    at_base( request , body.name , lambda base , known , now , zone: schedules.heard( base , body.run , body.played , now ) )
    return OkReply( ok=True )


class QueueLists( RequestType , kw_only=True ):
    name: ListName
    lists: Annotated[ list[ Annotated[ str , Meta( min_length=1 , max_length=100 ) ] ] , Meta( min_length=1 , max_length=schedules.MAX_WAITING , description="The playlists to queue, by id or address." ) ]
    first: Annotated[ bool , Meta( description="Before the others that wait." ) ] = False


class QueuedReply( Reply ):
    added: Annotated[ list[ str ] , Meta( description="What each is called in the queue, for taking it out." ) ]
    part: PlayPart


@route(
    "POST /api/play/{name}/queue" , summary="Queue whole playlists" ,
    tag=TAG , errors=( 404 , 409 ) , description="Each plays to its end once the video that is on is over, and then the playlist or schedule goes on where it was." ,
    mcp="queue_playlists" ,
)
def queue_lists( request: Request , body: QueueLists ) -> QueuedReply:
    def work( base: schedules.Base , known: schedules.Known , now: datetime , zone: ZoneInfo ) -> list[ str ]:
        wanted = [ next( ( each for each in known.values() if name in ( each.id , each.slug ) ) , None ) for name in body.lists ]
        if None in wanted:
            raise Refused( 404 , "no such playlist" )
        return schedules.queue( base , [ each for each in wanted if each ] , body.first )

    base , known , added = at_base( request , body.name , work )
    tell( request )
    return QueuedReply( added=added , part=play_reply( request , base , known ).part )


class UnqueueLists( RequestType ):
    name: ListName
    waiting: Annotated[ list[ Annotated[ str , Meta( pattern=r"^[0-9a-f]{12}$" ) ] ] , Meta( min_length=1 , max_length=schedules.MAX_WAITING , description="The ids they have in the queue." ) ]


@route(
    "POST /api/play/{name}/queue/remove" , summary="Take playlists out of the queue" ,
    tag=TAG , errors=( 404 , ) , description="They stay as they are; they only no longer wait." ,
    mcp="unqueue_playlists" ,
)
def unqueue_lists( request: Request , body: UnqueueLists ) -> OkReply:
    def work( base: schedules.Base , known: schedules.Known , now: datetime , zone: ZoneInfo ) -> None:
        base.waiting = [ each for each in base.waiting if each[ "id" ] not in body.waiting ]

    at_base( request , body.name , work )
    tell( request )
    return OkReply( ok=True )


# -- schedules ----------------------------------------------------------------


class NewPart( msgspec.Struct ):
    """A playlist in a schedule."""

    list: Annotated[ str , Meta( min_length=1 , max_length=100 , description="The playlist, by id or address." ) ]
    seconds: Seconds = 0
    at: At = ""


class SchedulePart( Reply ):
    """A playlist in a schedule, and when it plays."""

    list: str
    name: Annotated[ str , Meta( description="The playlist's name. Empty: it was deleted, and is passed over." ) ]
    seconds: Seconds
    at: At


class ScheduleRow( Reply ):
    """Playlists that play one after the other."""

    api_name: ClassVar[ str ] = "Schedule"
    id: str
    name: str
    slug: str
    cut: Cut
    repeat: Repeat
    parts: list[ SchedulePart ]
    updated_at: DateTime | None


def names_of( request: Request ) -> dict[ str , str ]:
    return { each.id: each.name for each in lists.of_person( get_store( request ) , me( request ) ) }


def schedule_row( found: schedules.Schedule , names: dict[ str , str ] ) -> ScheduleRow:
    parts = [ SchedulePart( list=each[ "list" ] , name=names.get( each[ "list" ] , "" ) , seconds=each[ "seconds" ] , at=each[ "at" ] ) for each in found.blocks ]
    return ScheduleRow( id=found.id , name=found.name , slug=found.slug , cut=found.cut , repeat=found.repeat , parts=parts , updated_at=to_iso( found.updated_at ) )


class SchedulesReply( Paged ):
    schedules: list[ ScheduleRow ]


@route(
    "GET /api/schedules" , summary="List your schedules" ,
    tag=TAG , description="Schedules play several playlists one after the other, each for a time or from a time of day." ,
    mcp="list_schedules" , read_only=True ,
)
def list_schedules( request: Request , body: Page ) -> SchedulesReply:
    page = cut_page( schedules.of_person( get_store( request ) , me( request ) ) , body )
    names = names_of( request )
    return SchedulesReply( schedules=[ schedule_row( each , names ) for each in page.pop( "rows" ) ] , **page )


class OneSchedule( Reply ):
    schedule: ScheduleRow


Parts = Annotated[ list[ NewPart ] , Meta( min_length=1 , max_length=schedules.MAX_BLOCKS , description="In the order they play." ) ]


def blocks_of( parts: list[ NewPart ] ) -> list[ schedules.Block ]:
    return [ { "list": each.list , "seconds": each.seconds , "at": each.at } for each in parts ]


class CreateSchedule( RequestType , kw_only=True ):
    name: Name
    parts: Parts
    slug: Slug = ""
    cut: Cut = False
    repeat: Repeat = False


@route(
    "POST /api/schedules" , summary="Create a schedule" ,
    tag=TAG , errors=( 409 , ) , description="For example an hour of one playlist, an hour of another, and then a third until it runs out." ,
    mcp="create_schedule" ,
)
def create_schedule( request: Request , body: CreateSchedule ) -> OneSchedule:
    try:
        with get_store( request ).transaction() as tx:
            made = schedules.create_tx( tx , me( request ) , body.name.strip() , blocks_of( body.parts ) , body.slug , cut=body.cut , repeat=body.repeat )
    except lists.ListError as error:
        raise Refused( 409 , str( error ) ) from None
    tell( request )
    return OneSchedule( schedule=schedule_row( made , names_of( request ) ) )


class EditSchedule( RequestType , kw_only=True ):
    name: ListName
    title: Annotated[ Name | None , Meta( description="Its new name. The address stays." ) ] = None
    slug: Annotated[ str , Meta( max_length=lists.MAX_SLUG , description="Its new address. An icon or bookmark of the old one stops working." ) ] = ""
    parts: Annotated[ Parts | None , Meta( description="All of its parts, in place of the ones it has." ) ] = None
    cut: Cut | None = None
    repeat: Repeat | None = None


def change( request: Request , name: str , work: Callable[ [ Transaction , schedules.Schedule ] , Any ] ) -> schedules.Schedule:
    try:
        found = schedules.change( get_store( request ) , me( request ) , name , work )
    except lists.ListError as error:
        raise Refused( 409 , str( error ) ) from None
    if found is None:
        raise Refused( 404 , "no such schedule" )
    tell( request )
    return found


@route(
    "POST /api/schedules/{name}/edit" , summary="Change a schedule" ,
    tag=TAG , errors=( 404 , 409 ) , description="Changes its name, address, parts or settings. What is not sent stays." ,
    mcp="edit_schedule" ,
)
def edit_schedule( request: Request , body: EditSchedule ) -> OneSchedule:
    def work( tx: Transaction , found: schedules.Schedule ) -> None:
        if body.title is not None:
            found.name = body.title.strip()
        if body.slug and body.slug != found.slug:
            schedules.set_slug_tx( tx , found , body.slug )
        if body.parts is not None:
            schedules.set_blocks_tx( tx , found , blocks_of( body.parts ) )
        if body.cut is not None:
            found.cut = body.cut
        if body.repeat is not None:
            found.repeat = body.repeat

    return OneSchedule( schedule=schedule_row( change( request , body.name , work ) , names_of( request ) ) )


@route(
    "POST /api/schedules/{name}/delete" , summary="Delete a schedule" ,
    tag=TAG , errors=( 404 , ) , description="Its playlists stay. It can be brought back for 30 days." ,
    mcp="delete_schedule" ,
)
def delete_schedule( request: Request , body: PlayPath ) -> OkReply:
    def work( _: Transaction , found: schedules.Schedule ) -> None:
        found.deleted_at = utc_now()

    change( request , body.name , work )
    return OkReply( ok=True )


@route(
    "POST /api/schedules/{name}/undelete" , summary="Bring back a deleted schedule" ,
    tag=TAG , errors=( 404 , ) , description="By its id, within 30 days." ,
    mcp="undelete_schedule" ,
)
def undelete_schedule( request: Request , body: PlayPath ) -> OneSchedule:
    found = schedules.undelete( get_store( request ) , me( request ) , body.name )
    if found is None:
        raise Refused( 404 , "no such schedule" )
    tell( request )
    return OneSchedule( schedule=schedule_row( found , names_of( request ) ) )

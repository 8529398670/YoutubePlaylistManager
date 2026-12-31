"""How the app's own playlists fill themselves (app/mixes/), and what a person
says about single videos for it: what kind it is, and more or less like it."""
from __future__ import annotations

import builtins
from typing import Annotated , Any , ClassVar , Literal

from msgspec import Meta
from starlette.requests import Request

from app.apidocs import PATH , QUERY , Reply , route
from app.apidocs import Request as RequestType
from app.core.db import Store , Transaction
from app.library import owned , suggestions
from app.library.catalog import Catalog
from app.lists import store as lists
from app.mixes import build , kinds , learn , recipe
from app.models import utc_now
from app.routes.admin import OkReply
from app.routes.helpers import Refused , get_store
from app.routes.lists import TAG , ListName , VideoID , change , me , tell

Kind = Literal[ "music" , "vlog" , "podcast" , "asmr" , "tv" , "movie" , "learning" , "other" ]
Style = Annotated[ Literal[ "mixed" , "calm" , "spread" , "shows" ] , Meta( description="mixed: step by step, the kinds of a step in turns. calm: the longest last. spread: no channel twice in a row. shows: what was begun first, then episodes, then films." ) ]
Count = Annotated[ int , Meta( ge=0 , le=recipe.MAX_COUNT , description="How many of them. 0: as learned." ) ]
Channel = Annotated[ str , Meta( max_length=60 , description="The id of a channel to take first. Empty: as learned." ) ]
Size = Annotated[ int , Meta( ge=0 , le=recipe.MAX_SIZE , description="How many videos in a day, or how many it holds. 0: as learned." ) ]
Hour = Annotated[ int , Meta( ge=0 , le=23 , description="The hour of the person's day at which the new videos go in." ) ]
Keepers = Annotated[ int , Meta( ge=0 , le=recipe.MAX_KEEPERS , description="In a daily playlist: how many of the videos that stay come up between the new ones each day." ) ]


class MixStep( Reply ):
    """One part of a mix, in order."""

    api_name: ClassVar[ str ] = "MixStep"
    kinds: list[ Kind ]
    count: Count
    channel: Channel
    learned: Annotated[ int , Meta( description="How many it comes to now." ) ]


class MixChannel( Reply ):
    api_name: ClassVar[ str ] = "MixChannel"
    id: str
    title: str
    plays: int


class LearnedKind( Reply ):
    """What the last 60 days of watching say about one kind of video."""

    api_name: ClassVar[ str ] = "LearnedKind"
    kind: Kind
    share: Annotated[ int , Meta( description="Its part of what is watched, in percent." ) ]
    again: Annotated[ int , Meta( description="How many in a hundred are watched again on another day." ) ]
    plays: int
    finishes: int
    channels: list[ MixChannel ]


class MixReply( Reply ):
    on: bool
    style: Style
    steps: list[ MixStep ]
    size: Size
    hour: Hour
    keepers: Keepers
    learned_size: Annotated[ int , Meta( description="How many videos make a day, as learned." ) ]
    learned: list[ LearnedKind ]


def _found( request: Request , name: str ) -> lists.OwnList:
    found = lists.called( get_store( request ) , me( request ) , name )
    if found is None:
        raise Refused( 404 , "no such playlist" )
    return found


def _world( store: Store , user_id: int ) -> build.World:
    now = utc_now()
    return build.read( store , user_id , now , build.local( store , user_id , now ).date() )


def _usual( found: lists.OwnList ) -> recipe.Recipe:
    """What a playlist begins with when it is to fill itself."""
    return next( ( make() for _ , slug , _ , make in recipe.MODES if slug == found.slug ) , None ) or recipe.now_playing()


def _show( found: lists.OwnList , learned: learn.Learned ) -> MixReply:
    mix = found.mix or _usual( found )
    counts = build.counts( mix , learned , build.size_of( mix , learned ) )
    return MixReply(
        on=bool( found.mix ) , style=mix[ "style" ] , steps=[ MixStep( **each , learned=count ) for each , count in zip( mix[ "steps" ] , counts , strict=True ) ] , size=mix[ "size" ] , hour=mix[ "hour" ] , keepers=mix[ "keepers" ] ,
        learned_size=learned.size , learned=[
            LearnedKind(
                kind=kind , share=round( 100 * learned.share[ kind ] ) , again=round( 100 * learned.again[ kind ] ) , plays=learned.plays.get( kind , 0 ) , finishes=learned.finishes.get( kind , 0 ) ,
                channels=[ MixChannel( id=channel , title=title , plays=plays ) for channel , title , plays in learned.channels.get( kind , [] ) ] ,
            ) for kind in kinds.KINDS
        ] ,
    )


class ShowMix( RequestType ):
    name: ListName


@route(
    "GET /api/lists/{name}/mix" , summary="Show how a playlist fills itself" ,
    tag=TAG , errors=( 404 , ) , description="The mix of one of your own playlists: its steps, and what your watching taught it. A count, size or channel that is 0 or empty follows what was learned." ,
    mcp="get_own_playlist_mix" , read_only=True ,
)
def get_mix( request: Request , body: ShowMix ) -> MixReply:
    found = _found( request , body.name )
    return _show( found , _world( get_store( request ) , me( request ) ).learned )


class StepSet( RequestType ):
    kinds: Annotated[ list[ Kind ] , Meta( min_length=1 , max_length=8 ) ]
    count: Count = 0
    channel: Channel = ""


class SetMix( RequestType , kw_only=True ):
    name: ListName
    on: Annotated[ bool , Meta( description="Off: the app puts nothing in by itself. What is there stays." ) ]
    style: Style | None = None
    steps: Annotated[ list[ StepSet ] , Meta( min_length=1 , max_length=recipe.MAX_STEPS ) ] | None = None
    size: Size | None = None
    hour: Hour | None = None
    keepers: Keepers | None = None


@route(
    "POST /api/lists/{name}/mix" , summary="Change how a playlist fills itself" ,
    tag=TAG , errors=( 404 , 409 ) , description="Turns the mix of one of your own playlists on or off, or changes it. What is not sent stays. What you set stays as you set it; 0 or empty goes back to what is learned." ,
    mcp="set_own_playlist_mix" ,
)
def set_mix( request: Request , body: SetMix ) -> OkReply:
    def work( _: Transaction , found: lists.OwnList ) -> None:
        if not body.on:
            found.mix = {}
            return
        mix = { **( found.mix or _usual( found ) ) }
        for name in ( "style" , "size" , "hour" , "keepers" ):
            if getattr( body , name ) is not None:
                mix[ name ] = getattr( body , name )
        if body.steps is not None:
            mix[ "steps" ] = [ recipe.step( *dict.fromkeys( each.kinds ) , count=each.count , channel=each.channel ) for each in body.steps ]
        found.mix = mix

    change( request , body.name , work )
    return OkReply( ok=True )


class MadeReply( Reply ):
    count: Annotated[ int , Meta( description="How many videos went in." ) ]


@route(
    "POST /api/lists/{name}/mix/make" , summary="Make a playlist's mix anew" ,
    tag=TAG , errors=( 404 , 409 ) , description="Takes out what the mix put in and chooses again, now. Videos you added, and those that stay, are left alone." ,
    mcp="make_own_playlist_mix" ,
)
def make_mix( request: Request , body: ShowMix ) -> MadeReply:
    store , user_id = get_store( request ) , me( request )
    found = _found( request , body.name )
    if not found.mix:
        raise Refused( 409 , "this playlist does not fill itself" )
    try:
        count = build.fill( store , _world( store , user_id ) , found.id , again=True )
    except lists.ListError as error:
        raise Refused( 409 , str( error ) ) from None
    tell( request )
    return MadeReply( count=count or 0 )


# -- single videos ------------------------------------------------------------


class ShowKind( RequestType ):
    video: Annotated[ VideoID , QUERY , Meta( description="A video's id." ) ] = ""


class KindReply( Reply ):
    kind: Annotated[ Literal[ "" , "music" , "vlog" , "podcast" , "asmr" , "tv" , "movie" , "learning" , "other" ] , Meta( description="Empty when the app knows too little of the video." ) ]
    why: Annotated[ Literal[ "" , "said" , "title" , "channel" , "youtube" ] , Meta( description="said: you told it. title: by its title. channel: by the channel's other videos. youtube: by YouTube's category." ) ]
    channel_id: str
    channel_title: str


def _kind( store: Store , user_id: int , video: str ) -> KindReply:
    catalog = Catalog( store )
    row = catalog.videos( [ video ] ).get( video )
    said = kinds.said_by( store , user_id )
    if row is None:
        kind = said.videos.get( video , "" )
        return KindReply( kind=kind , why="said" if kind else "" , channel_id="" , channel_title="" )
    sorter = kinds.Sorter( said )
    sorter.learn( catalog.pool( [ row[ "channel_id" ] ] , build.NEWEST , build.DRAWN , 0 ) )
    kind , why = sorter.of( row )
    return KindReply( kind=kind , why=why , channel_id=row[ "channel_id" ] , channel_title=row[ "channel_title" ] or "" )


@route(
    "GET /api/kinds" , summary="Show what kind a video is" ,
    tag=TAG , description="What the mixes take a video for, such as a vlog or a podcast, and why." ,
    mcp="get_video_kind" , read_only=True ,
)
def get_kind( request: Request , body: ShowKind ) -> KindReply:
    return _kind( get_store( request ) , me( request ) , body.video )


class SetKind( RequestType , kw_only=True ):
    video: VideoID
    kind: Annotated[ Literal[ "" , "music" , "vlog" , "podcast" , "asmr" , "tv" , "movie" , "learning" , "other" ] , Meta( description="Empty takes back what you said." ) ]
    whole_channel: Annotated[ bool , Meta( description="Say it of all videos of its channel, instead of this one." ) ] = False


@route(
    "POST /api/kinds" , summary="Say what kind a video is" ,
    tag=TAG , errors=( 404 , ) , description="Corrects what the mixes take a video, or its whole channel, for. It holds until you change it." ,
    mcp="set_video_kind" ,
)
def set_kind( request: Request , body: SetKind ) -> KindReply:
    store , user_id = get_store( request ) , me( request )
    if body.whole_channel:
        row = Catalog( store ).videos( [ body.video ] ).get( body.video )
        if row is None or not row[ "channel_id" ]:
            raise Refused( 404 , "the channel of this video is not known" )
        kinds.say( store , user_id , body.kind , channel=row[ "channel_id" ] )
    else:
        kinds.say( store , user_id , body.kind , video=body.video )
    return _kind( store , user_id , body.video )


Say = Annotated[ Literal[ "more" , "less" , "" ] , Meta( description="more: more like this. less: not interested, and it is never chosen again, in any playlist. Empty takes back what was said last." ) ]
SaidIn = Annotated[ str , Meta( max_length=100 , description="The playlist it is said in: the id or address of one of your own, or the id of one on YouTube. It counts most there, half as much elsewhere for videos of the same kind, such as vlogs, and little for the rest. Empty: said outside a playlist." ) ]


def _said_in( store: Store , user_id: int , name: str ) -> str:
    if not name:
        return ""
    found = lists.called( store , user_id , name )
    if found is not None:
        return found.id
    if owned.playlist( store , user_id , name ) is None:
        raise Refused( 404 , "no such playlist" )
    return name


def _say( store: Store , user_id: int , videos: list[ str ] , say: str , name: str , usual: dict[ str , str ] ) -> None:
    """usual: the title and channel of a video the catalog does not have."""
    if not say:
        suggestions.unsay( store , user_id , videos )
        return
    place = _said_in( store , user_id , name )
    catalog = Catalog( store )
    rows = catalog.videos( videos )
    said = kinds.said_by( store , user_id )
    sorter = kinds.Sorter( said )
    sorter.learn( catalog.pool( { row[ "channel_id" ] for row in rows.values() if row[ "channel_id" ] } , build.NEWEST , build.DRAWN , 0 ) )
    made = []
    for video in dict.fromkeys( videos ):
        row: dict[ str , Any ] = rows.get( video ) or {}
        made.append( {
            "video": video , "title": row.get( "title" ) or usual.get( "title" , "" ) , "channel": row.get( "channel_title" ) or usual.get( "channel" , "" ) , "channel_id": row.get( "channel_id" ) or "" , "duration": row.get( "duration" ) or 0 ,
            "kind": sorter.of( row )[ 0 ] if row else said.videos.get( video , "" ) ,
        } )
    suggestions.say( store , user_id , made , say == "more" , place )


class SayTaste( RequestType , kw_only=True ):
    video: Annotated[ VideoID , PATH ]
    say: Say
    list: SaidIn = ""
    title: Annotated[ str , Meta( max_length=300 ) ] = ""
    channel: Annotated[ str , Meta( max_length=300 , description="The name of its channel." ) ] = ""


@route(
    "POST /api/taste/{video}" , summary="Say more or less like this" ,
    tag=TAG , errors=( 404 , ) , description="Teaches the mixes and the suggestions what you like, by one video. Nothing changes on YouTube." ,
    mcp="say_video_taste" ,
)
def say_taste( request: Request , body: SayTaste ) -> OkReply:
    _say( get_store( request ) , me( request ) , [ body.video ] , body.say , body.list , { "title": body.title , "channel": body.channel } )
    return OkReply( ok=True )


class SayTastes( RequestType , kw_only=True ):
    videos: Annotated[ builtins.list[ VideoID ] , Meta( min_length=1 , max_length=lists.MAX_ITEMS ) ]
    say: Say
    list: SaidIn = ""


@route(
    "POST /api/taste" , summary="Say more or less like these" ,
    tag=TAG , errors=( 404 , ) , description="The same as for one video, for many at once." ,
    mcp="say_videos_taste" ,
)
def say_tastes( request: Request , body: SayTastes ) -> OkReply:
    _say( get_store( request ) , me( request ) , body.videos , body.say , body.list , {} )
    return OkReply( ok=True )


class SetTimezone( RequestType ):
    timezone: Annotated[ str , Meta( min_length=1 , max_length=64 , description="Such as America/New_York." ) ]


@route(
    "POST /api/timezone" , summary="Say your time zone" ,
    tag=TAG , errors=( 409 , ) , description="So a day of your playlists begins when yours does." ,
    mcp_http="The web app sends the browser's own time zone." ,
)
def set_timezone( request: Request , body: SetTimezone ) -> OkReply:
    try:
        lists.set_timezone( get_store( request ) , me( request ) , body.timezone )
    except lists.ListError as error:
        raise Refused( 409 , str( error ) ) from None
    return OkReply( ok=True )

"""The app's own player (static/js/player.js): what it played, and where to
open a video. One report feeds three records: the places
(app/library/places.py), the watch progress and the history, which the
browser extension feeds too (app/routes/watched.py)."""
from __future__ import annotations

from datetime import UTC , datetime
from typing import Annotated , ClassVar , Literal

import msgspec
from msgspec import Meta
from starlette.requests import Request

from app.apidocs import PATH , Reply , route
from app.apidocs import Request as RequestType
from app.core.security import actor_from , scope_from
from app.library import history , places , player , volumes , watched
from app.library.sync import TOPIC
from app.lists import keeping , sessions
from app.models import to_iso
from app.routes.admin import OkReply
from app.routes.helpers import DateTime , get_store
from app.routes.watched import TAG , Day , Seconds , check_days
from app.titles import job as title_job
from app.titles import store as titles

# A shorter playing is a video passed over, not one that was watched.
LEAST_SECONDS = 2

UnixTime = Annotated[ float , Meta( ge=0 , le=100_000_000_000 ) ]


class PlayedStretch( msgspec.Struct ):
    """A part played without a jump."""

    n: Annotated[ int , Meta( ge=0 , le=100_000 , description="Its number in this playing." ) ]
    start: Seconds
    end: Seconds
    at: Annotated[ UnixTime , Meta( description="When it began, in Unix seconds." ) ]
    until: Annotated[ UnixTime , Meta( description="When it last played, in Unix seconds." ) ]
    meant: Annotated[ bool , Meta( description="Whether a button chose this place, so it is no slip of the finger." ) ] = False


class PlayingReport( msgspec.Struct ):
    """One playing of a video, from its start until now."""

    video_id: Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" ) ]
    run: Annotated[ str , Meta( pattern=r"^[A-Za-z0-9-]{8,64}$" , description="A random name for this playing. Sending the same one again replaces what it said before." ) ]
    duration: Annotated[ Seconds , Meta( description="The video's length. 0 for a live stream." ) ]
    seconds: Annotated[ Seconds , Meta( description="Seconds of the video played in this playing, repeats included." ) ]
    stretches: Annotated[ list[ PlayedStretch ] , Meta( min_length=1 , max_length=places.MAX_STRETCHES ) ]
    device: Annotated[ str , Meta( max_length=40 ) ] = ""
    stopped: Annotated[ bool , Meta( description="Whether it is paused, over or left, so open screens show it now and not only when it is." ) ] = False
    day: Day = ""
    title: Annotated[ str , Meta( max_length=300 ) ] = ""
    channel: Annotated[ str , Meta( max_length=300 , description="The channel's name." ) ] = ""
    playlist: Annotated[ str , Meta( max_length=200 , description="What it plays in: the id of one of your own playlists or schedules, or the id or address of one of your YouTube playlists. Empty: on its own. Notifications of a playlist that starts or stops come from it." ) ] = ""
    over: Annotated[ bool , Meta( description="Whether that playlist is over with this video." ) ] = False


class SendPlaces( RequestType ):
    reports: Annotated[ list[ PlayingReport ] , Meta( min_length=1 , max_length=50 , description="At most 50." ) ]


@route(
    "POST /api/places" , summary="Report what the player played" ,
    tag=TAG , description="What the app's own player sends while it plays. Each report holds its whole playing so far, so sending one twice counts once. It fills in the watch progress and the history too." ,
    mcp_http="Sent by the app's player while it plays." ,
)
def send_places( request: Request , body: SendPlaces ) -> OkReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    check_days( { each.day for each in body.reports if each.day } )
    places.add( store , user_id , [
        places.Report( video_id=each.video_id , run=each.run , device=each.device , duration=each.duration , stretches=[ msgspec.structs.asdict( one ) for one in each.stretches ] )
        for each in body.reports if each.duration
    ] )
    counted = [ each for each in body.reports if each.seconds >= LEAST_SECONDS ]
    watched.add( store , user_id , [
        watched.Report( video_id=each.video_id , run=each.run , duration=each.duration , seconds=each.seconds , parts=[ ( one.start , one.end ) for one in each.stretches ] ) for each in counted
    ] )
    history.played( store , user_id , [
        ( each.day , { "video": each.video_id , "title": each.title , "channel": each.channel , "duration": round( each.duration ) , "plays": [ to_iso( datetime.fromtimestamp( int( each.stretches[ 0 ].at ) , UTC ) ) ] } )
        for each in counted if each.day
    ] )
    title_job.finished_now( store , user_id , { each.video_id for each in counted } )
    real = titles.shown_for( store , user_id , { each.video_id for each in body.reports } )
    request.app.state.notices.heard( store , user_id , [
        sessions.Heard( playlist=each.playlist , run=each.run , seconds=each.seconds , until=each.stretches[ -1 ].until , title=titles.text_of( real[ each.video_id ] ) if each.video_id in real else each.title , device=each.device , over=each.over ) for each in body.reports
    ] )
    # Not on every report: they come every few seconds, and open screens read
    # their lists again each time.
    if any( each.stopped for each in body.reports ):
        if keeping.settle( store , user_id , { each.video_id for each in body.reports } ):
            request.app.state.changes.tell( scope_from( request ) or "" , keeping.TOPIC )
        request.app.state.changes.tell( scope_from( request ) or "" , TOPIC )
    return OkReply( ok=True )


Effect = Annotated[ Literal[ "" , "stable" , "voice" , "off" ] , Meta( description="Which of YouTube's sound settings this video gets: Stable volume, Voice boost, or neither (off). Empty: as the playlist that plays says, or else the person's player settings, or else YouTube. Only the browser extension can switch them, where YouTube offers them." ) ]

Captions = Annotated[ Literal[ "" , "on" , "off" ] , Meta( description="Whether YouTube's captions show. Empty: as the playlist that plays says, or else the person's player settings, or else YouTube." ) ]


class LeftAt( Reply ):
    """A place the video was left at."""

    at: Annotated[ float , Meta( description="Seconds into the video." ) ]
    left_at: DateTime
    device: Annotated[ str , Meta( description="The kind of device, such as iPad." ) ]


class PlaceReply( Reply ):
    video_id: str
    spot: Annotated[ float , Meta( description="Where to open the video, in seconds. 0 when it was finished or never played." ) ]
    finished: bool
    guessed: Annotated[ bool , Meta( description="Whether spot comes from your YouTube history page, because the video was never played here." ) ]
    duration: Annotated[ float , Meta( description="0 when it is not known." ) ]
    trail: Annotated[ list[ LeftAt ] , Meta( description="The last places it was left at, newest first." ) ]
    volume: Annotated[ int , Meta( description="How loud to play it, in percent of the device's volume. 100 when volume_set is false." ) ]
    volume_set: Annotated[ bool , Meta( description="Whether that volume is this video's own. If not, the playlist that plays or the person's player settings can say another." ) ]
    effect: Effect
    captions: Captions


class ShowPlace( RequestType ):
    video_id: Annotated[ str , PATH , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" , description="The video's id." ) ]


@route(
    "GET /api/places/{video_id}" , summary="Where you are in a video" ,
    tag=TAG , description="Where to open a video, and the places it was left at. An accidental jump does not move the spot: it stays until the new place has played for 20 seconds." ,
    mcp="get_place" , read_only=True ,
)
def get_place( request: Request , body: ShowPlace ) -> PlaceReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    found = places.of_video( store , user_id , body.video_id )
    sound = volumes.of_video( store , user_id , body.video_id )
    sounding = { "volume": volumes.FULL if sound.volume is None else sound.volume , "volume_set": sound.volume is not None , "effect": sound.effect , "captions": sound.captions }
    if found is not None:
        return PlaceReply(
            video_id=body.video_id , spot=found.spot , finished=found.finished , guessed=False , duration=found.duration ,
            trail=[ LeftAt( at=each[ "end" ] , left_at=places.when( each ) , device=each[ "device" ] ) for each in found.trail ] , **sounding ,
        )
    seen = watched.of_videos( store , user_id , [ body.video_id ] ).get( body.video_id )
    length = seen.duration if seen else 0.0
    if seen and not length:
        length = history.duration_of( store , user_id , body.video_id )
    estimate = ( seen.estimate or 0 ) if seen else 0
    # The page rounds, and a video it calls 95% watched is over.
    spot = length * estimate / 100 if 0 < estimate < 95 else 0.0
    return PlaceReply( video_id=body.video_id , spot=spot , finished=False , guessed=spot > 0 , duration=length , trail=[] , **sounding )


VideoVolume = Annotated[ int , Meta( ge=volumes.USUAL , le=volumes.FULL , description="In percent of the device's volume. 100: as loud as the device is set. -1: as usual, which is as the playlist that plays says, or else the person's player settings." ) ]


class SetVolume( RequestType ):
    video_id: Annotated[ str , PATH , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" , description="The video's id." ) ]
    volume: VideoVolume | None = None
    effect: Effect | None = None
    captions: Captions | None = None


@route(
    "POST /api/volumes/{video_id}" , summary="Set the sound and captions of a video" ,
    tag=TAG , description="Kept for this video, on all your devices. It lowers the video below the device's own volume, which no web page can change. An iPhone does not let a page change a YouTube video's volume, so there the player says to turn it down. What is left out stays as it was." ,
    mcp="set_video_volume" ,
)
def set_volume( request: Request , body: SetVolume ) -> OkReply:
    volumes.put( get_store( request ) , actor_from( request ).user.id , body.video_id , body.volume , body.effect , body.captions )
    request.app.state.changes.tell( scope_from( request ) or "" , volumes.TOPIC )
    return OkReply( ok=True )


SoundVideoID = Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" ) ]
MAX_SOUNDS = 5000


class VideoSound( msgspec.Struct ):
    """The sound and captions of one video."""

    video_id: SoundVideoID
    volume: VideoVolume | None = None
    effect: Effect | None = None
    captions: Captions | None = None


class SoundBefore( Reply ):
    """What one video was set to, in the form POST /api/volumes takes."""

    api_name: ClassVar[ str ] = "SoundBefore"
    video_id: str
    volume: VideoVolume
    effect: Effect
    captions: Captions


class SetSounds( RequestType ):
    videos: Annotated[ list[ SoundVideoID ] , Meta( max_length=MAX_SOUNDS , description="The videos that all get the volume, effect and captions given here." ) ] = []
    volume: VideoVolume | None = None
    effect: Effect | None = None
    captions: Captions | None = None
    each: Annotated[ list[ VideoSound ] , Meta( max_length=MAX_SOUNDS , description="Videos that each get their own, such as the before of an earlier call to undo it." ) ] = []


class SoundsReply( Reply ):
    before: Annotated[ list[ SoundBefore ] , Meta( description="What each video was set to. Send it back as each to undo this." ) ]


@route(
    "POST /api/volumes" , summary="Set the sound and captions of many videos" ,
    tag=TAG , description="Like POST /api/volumes/{video_id} (set_video_volume over MCP), for up to 5,000 videos at once: all of them change, or none. What is left out stays as it was." ,
    mcp="set_videos_sound" ,
)
def set_sounds( request: Request , body: SetSounds ) -> SoundsReply:
    wanted = { video: volumes.Change( body.volume , body.effect , body.captions ) for video in body.videos }
    wanted |= { one.video_id: volumes.Change( one.volume , one.effect , one.captions ) for one in body.each }
    if not wanted:
        return SoundsReply( before=[] )
    before = volumes.put_many( get_store( request ) , actor_from( request ).user.id , wanted )
    request.app.state.changes.tell( scope_from( request ) or "" , volumes.TOPIC )
    return SoundsReply( before=[ SoundBefore( video_id=video , volume=volumes.USUAL if was.volume is None else was.volume , effect=was.effect , captions=was.captions ) for video , was in before.items() ] )


Level = Annotated[ str , Meta( pattern=r"^(100|[1-9]?[0-9])?$" , description="How loud videos play, in percent of the device's volume, as text: 0 to 100. Empty: as usual, which is 100. A video's own volume comes first." ) ]
Buttons = Annotated[ Literal[ "" , "over" , "fold" , "always" ] , Meta( description="over: on top of the video, gone a few seconds after the last touch. fold: under the video, folded into a strip meanwhile. always: under the video. Empty: as usual, which is over." ) ]
Design = Annotated[ Literal[ "" , "calm" , "bar" , "big" ] , Meta( description="How the buttons over the video look. calm: five round ones in the middle. bar: all in one bar at the foot. big: large ones with words. Empty: as usual, which is calm." ) ]
Fullscreen = Annotated[ Literal[ "" , "on" , "off" ] , Meta( description="Whether playing goes to fullscreen, where the browser can. Empty: as usual, which is on." ) ]
YouTubeHistory = Annotated[ Literal[ "" , "on" , "off" ] , Meta( description="off: videos play signed out of YouTube, so its watch history does not get them. The app's own history and places are kept either way. Empty: as usual, which is on." ) ]


InStep = Annotated[ Literal[ "" , "on" , "off" ] , Meta( description="Whether your devices that have the same playlist open play in step. A device where it was switched on or off in the player keeps its own choice. Empty: as usual, which is on." ) ]
Notices = Annotated[ Literal[ "" , "on" , "off" ] , Meta( description="Whether you are told on your phone when a playlist starts, stops or finishes, once a service is set up (GET /api/notices). Empty: as usual, which is on." ) ]

Censor = Annotated[ Literal[ "" , "on" , "off" ] , Meta( description="Whether bad words are censored in everything you play, and looked for ahead of time in your playlists. A video, a playlist or a channel can say otherwise. Empty: as usual, which is off." ) ]


class PlayerSettings( Reply ):
    """How the player behaves. Empty in a playlist: as the person's own settings say."""

    api_name: ClassVar[ str ] = "PlayerSettings"
    volume: Level = ""
    captions: Captions = ""
    effect: Effect = ""
    buttons: Buttons = ""
    design: Design = ""
    fullscreen: Fullscreen = ""
    history: YouTubeHistory = ""
    together: InStep = ""
    notices: Notices = ""
    censor: Censor = ""


class PlayerChanges( msgspec.Struct ):
    """What to change of the player's settings. What is left out stays as it was."""

    volume: Level | None = None
    captions: Captions | None = None
    effect: Effect | None = None
    buttons: Buttons | None = None
    design: Design | None = None
    fullscreen: Fullscreen | None = None
    history: YouTubeHistory | None = None
    together: InStep | None = None
    notices: Notices | None = None
    censor: Censor | None = None


class PlayerReply( Reply ):
    player: PlayerSettings


class ShowPlayer( RequestType ):
    pass


@route(
    "GET /api/player" , summary="Show your player settings" ,
    tag=TAG , description="How the player behaves for you, on all your devices. A playlist of your own can have other settings, and a video its own volume, captions and sound: those come first." ,
    mcp="get_player_settings" , read_only=True ,
)
def get_player( request: Request , body: ShowPlayer ) -> PlayerReply:
    return PlayerReply( player=PlayerSettings( **player.of_person( get_store( request ) , actor_from( request ).user.id ) ) )


class SetPlayer( RequestType , kw_only=True ):
    volume: Level | None = None
    captions: Captions | None = None
    effect: Effect | None = None
    buttons: Buttons | None = None
    design: Design | None = None
    fullscreen: Fullscreen | None = None
    history: YouTubeHistory | None = None
    together: InStep | None = None
    notices: Notices | None = None
    censor: Censor | None = None


@route(
    "POST /api/player" , summary="Change your player settings" ,
    tag=TAG , description="For everything you play, on all your devices. What is left out stays as it was. Captions that are off are kept off in every video, also where YouTube turns them on by itself. One playlist's own settings are changed with POST /api/lists/{name}/edit (edit_own_playlist over MCP)." ,
    mcp="set_player_settings" ,
)
def set_player( request: Request , body: SetPlayer ) -> PlayerReply:
    made = player.put( get_store( request ) , actor_from( request ).user.id , { name: getattr( body , name ) for name in player.CHOICES } )
    request.app.state.changes.tell( scope_from( request ) or "" , volumes.TOPIC )
    return PlayerReply( player=PlayerSettings( **made ) )

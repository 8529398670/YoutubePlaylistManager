"""Censoring bad words (app/censor/): what to censor in a video for the person
who watches it, what is censored at all, and each person's words."""
from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Annotated , Any , ClassVar , Literal

import msgspec
from msgspec import Meta
from starlette.requests import Request
from starlette.responses import Response

from app.apidocs import OWNER , PATH , QUERY , SESSION_ONLY , Reply , route
from app.apidocs import Request as RequestType
from app.censor import lists , matching , modal , rules , scanner , store
from app.censor.link import LinkError
from app.core.db import Store
from app.core.error_codes import CODE_NO_WORKER
from app.core.logs import KIND_ADMIN
from app.core.security import RequireControl , actor_from , manager_from , scope_from
from app.library.catalog import Catalog
from app.routes.helpers import Refused , get_store
from app.routes.logs import audit

TAG = "Censoring"
MAX_VIDEOS = 5000

VideoPath = Annotated[ str , PATH , Meta( pattern=r"^[A-Za-z0-9_-]{11}$" , description="The id of a video on YouTube." , extra={ "error": "video_id is not a YouTube video id" } ) ]
VideoID = Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_-]{11}$" , extra={ "error": "that is not a YouTube video id" } ) ]
Choice = Literal[ "" , "on" , "off" ]
Status = Annotated[ Literal[ "none" , "waiting" , "listening" , "done" , "failed" ] , Meta( description="none: nobody asked for it yet. waiting: others are before it." ) ]
Why = Annotated[ str , Meta( description="Why it failed: age, private, gone, live, long, blocked, download or error." ) ]
On = Annotated[ Choice , Meta( description="Empty: as the playlist, the channel or your player settings say." ) ]
Sound = Annotated[ Literal[ "" , "voice" , "silence" , "bleep" ] , Meta( description="voice: a spoken word in its place, such as darn. Empty: as usual." ) ]
Voice = Annotated[ Literal[ "" , "woman" , "man" ] , Meta( description="Who says it. Empty: as usual." ) ]
Words = Annotated[ str , Meta( min_length=1 , max_length=lists.LONGEST , extra={ "error": "a word is 1-60 characters" } ) ]
Instead = Annotated[ str , Meta( max_length=lists.LONGEST , pattern=r"^[\w' ,.!-]*$" , description="What the voice says. Empty: nothing." , extra={ "error": "what is said instead is at most 60 letters" } ) ]
SecretText = Annotated[ str , Meta( pattern=r"^[!-~]{0,200}$" , extra={ "error": "a token is at most 200 characters, without spaces" } ) ]
Milliseconds = Annotated[ int , Meta( ge=0 , le=10 ** 9 ) ]


def _me( request: Request ) -> int:
    return actor_from( request ).user.id


def _scanner( request: Request ) -> scanner.Scanner:
    return request.app.state.censor


def _file( request: Request ) -> lists.File:
    return request.app.state.censor_lists


def _told( request: Request ) -> None:
    _scanner( request ).tell( scope_from( request ) or "" )


def _lists( request: Request , person: Any ) -> lists.Lists:
    return lists.merge( _file( request ) , store.settings( manager_from( request ).control ) , person )


class _Known:
    """The cuts of the videos last asked for. A player asks every few seconds,
    and looking through the words of a long video takes a moment."""

    MOST = 32

    def __init__( self ) -> None:
        self._kept: OrderedDict[ tuple[ Any , ... ] , tuple[ lists.Lists , list[ matching.Cut ] ] ] = OrderedDict()
        self._lock = threading.Lock()

    def cuts( self , db: Store , record: Any , wanted: lists.Lists ) -> list[ matching.Cut ]:
        # round is another one when a video is listened to again, and the same
        # lists put together are the same object, which is kept here with its id.
        key = ( record[ "video" ] , record[ "round" ] , str( record[ "pieces" ] ) , record[ "captions" ] , id( wanted ) )
        with self._lock:
            found = self._kept.get( key )
            if found is not None:
                self._kept.move_to_end( key )
                return found[ 1 ]
        cuts = matching.cuts( wanted , *store.words_of( db , record ) )
        with self._lock:
            self._kept[ key ] = ( wanted , cuts )
            while len( self._kept ) > self.MOST:
                self._kept.popitem( last=False )
        return cuts


_known = _Known()


# -- one video ----------------------------------------------------------------


class Cut( Reply ):
    """Something to censor, in milliseconds from the start of the video."""

    api_name: ClassVar[ str ] = "Cut"
    start: int
    end: int
    said: Annotated[ str , Meta( description="What was heard. Empty where YouTube's captions hide a word that was not made out." ) ]
    instead: Annotated[ str , Meta( description="What the voice says there. Empty: nothing, it is silent." ) ]
    group: str
    clean: Annotated[ bool , Meta( description="You said this is no bad word, so it is played." ) ]


class VideoCensor( Reply ):
    api_name: ClassVar[ str ] = "VideoCensor"
    on: Annotated[ bool , Meta( description="Whether this video is censored for you." ) ]
    because: Annotated[ Literal[ "video" , "playlist" , "channel" , "all" , "usual" ] , Meta( description="What says so." ) ]
    set_on: Annotated[ On , Meta( description="What you said about this video alone." ) ]
    set_sound: Annotated[ Sound , Meta( description="The sound you chose for this video alone." ) ]
    sound: Literal[ "voice" , "silence" , "bleep" ]
    voice: Literal[ "woman" , "man" ]
    status: Status
    why: Why
    seconds: Annotated[ int , Meta( description="How long the video is, or 0 while that is not known." ) ]
    covered: Annotated[ list[ list[ int ] ] , Meta( description="The stretches that were listened to, each as its start and end in milliseconds." ) ]
    cuts: list[ Cut ]
    available: Annotated[ bool , Meta( description="Whether this server can listen to videos now." ) ]
    channel_id: Annotated[ str , Meta( description="Whose video it is. Empty while that is not known here." ) ]
    set_channel: Annotated[ On , Meta( description="What you said about all videos of that channel." ) ]


class ShowVideoCensor( RequestType , kw_only=True ):
    video_id: VideoPath
    playlist: Annotated[ str , QUERY , Meta( max_length=100 , description="The id or address of the playlist of yours that it plays in." ) ] = ""


def _status( request: Request , video: str , record: Any ) -> Status:
    if record is None:
        return "none"
    now = _scanner( request ).now
    if record[ "status" ] == store.WAITING and now is not None and ( now.scope , now.video ) == ( scope_from( request ) or "" , video ):
        return "listening"
    return record[ "status" ]  # type: ignore[no-any-return]


def _reply( request: Request , video: str , playlist: str = "" ) -> VideoCensor:
    db , user_id = get_store( request ) , _me( request )
    person = store.person( db , user_id )
    row = Catalog( db ).traits( [ video ] ).get( video ) or {}
    channel = row.get( "channel_id" ) or ""
    rule = rules.of_person( db , user_id ).of( video , channel , rules.of_playlist( db , user_id , playlist ) )
    said , wanted = person[ "videos" ].get( video , {} ) , _lists( request , person )
    record = store.scan_of( db , video )
    marks = person[ "marks" ].get( video , [] )
    return VideoCensor(
        on=rule.on , because=rule.because , set_on=said.get( "on" , "" ) , set_sound=said.get( "sound" , "" ) , sound=said.get( "sound" ) or wanted.sound , voice=wanted.voice ,  # type: ignore[arg-type]
        status=_status( request , video , record ) , why=record[ "why" ] if record is not None else "" , seconds=( record[ "seconds" ] if record is not None else 0 ) or row.get( "duration" ) or 0 ,  # type: ignore[arg-type]
        covered=store.covered( record ) if record is not None else [] , available=_scanner( request ).link.is_up() ,
        channel_id=channel , set_channel=person[ "channels" ].get( channel , "" ) ,
        cuts=[ Cut( start=cut.start , end=cut.end , said=cut.said , instead=cut.instead , group=cut.group , clean=store.is_marked( marks , cut.start ) ) for cut in _cuts( db , record , wanted ) ] ,
    )


def _cuts( db: Store , record: Any , wanted: lists.Lists ) -> list[ matching.Cut ]:
    if record is None:
        return []
    store.used( db , record )
    return _known.cuts( db , record , wanted )


@route(
    "GET /api/censor/videos/{video_id}" , summary="Show what is censored in a video" ,
    tag=TAG , description="Whether bad words are censored in it for you, and where they are, by your own words. The words are found by listening to it, which has to be asked for once: see POST /api/censor/videos/{video_id}/scan." ,
    mcp="get_video_censor" , read_only=True ,
)
def get_video_censor( request: Request , body: ShowVideoCensor ) -> VideoCensor:
    return _reply( request , body.video_id , body.playlist )


class ListVideosCensor( RequestType , kw_only=True ):
    videos: Annotated[ str , QUERY , Meta( pattern=r"^([A-Za-z0-9_-]{11}(,[A-Za-z0-9_-]{11}){0,99})?$" , description="Up to 100 video ids, with commas between them." , extra={ "error": "videos must be at most 100 YouTube video ids with commas between them" } ) ] = ""
    playlist: Annotated[ str , QUERY , Meta( max_length=100 , description="The id or address of the playlist of yours that they are in." ) ] = ""


class CensorState( Reply ):
    """How far one video is."""

    api_name: ClassVar[ str ] = "CensorState"
    video_id: str
    on: Annotated[ bool , Meta( description="Whether this video is censored for you." ) ]
    status: Status
    why: Why
    percent: Annotated[ int , Meta( description="How much of it was listened to." ) ]


class VideosCensorStates( Reply ):
    videos: Annotated[ list[ CensorState ] , Meta( description="In the order asked for." ) ]


@route(
    "GET /api/censor/videos" , summary="Show how far the censoring of videos is" ,
    tag=TAG , description="For many videos at once: whether each is censored for you, and whether it was listened to already. What is censored in one is in GET /api/censor/videos/{video_id} (get_video_censor over MCP)." ,
    mcp="list_videos_censor" , read_only=True ,
)
def list_videos_censor( request: Request , body: ListVideosCensor ) -> VideosCensorStates:
    db , user_id = get_store( request ) , _me( request )
    videos = list( dict.fromkeys( filter( None , body.videos.split( "," ) ) ) )
    said , playlist = rules.of_person( db , user_id ) , rules.of_playlist( db , user_id , body.playlist )
    scans , traits = store.scans_of( db , videos ) , Catalog( db ).traits( videos )
    return VideosCensorStates( videos=[
        CensorState(
            video_id=video , on=said.of( video , ( traits.get( video ) or {} ).get( "channel_id" ) or "" , playlist ).on ,
            status=_status( request , video , scans.get( video ) ) , why=scans[ video ][ "why" ] if video in scans else "" , percent=store.percent( scans.get( video ) ) ,
        ) for video in videos
    ] )


class SetVideoCensor( RequestType , kw_only=True ):
    video_id: VideoPath
    on: On | None = None
    sound: Sound | None = None


@route(
    "POST /api/censor/videos/{video_id}" , summary="Set the censoring of a video" ,
    tag=TAG , description="For you, on all your devices. What is left out stays as it was. With on set to on it is also listened to, if nobody asked for that before." ,
    mcp="set_video_censor" ,
)
def set_video_censor( request: Request , body: SetVideoCensor ) -> VideoCensor:
    _set_videos( request , { body.video_id: { "on": body.on , "sound": body.sound } } )
    return _reply( request , body.video_id )


def _set_videos( request: Request , wanted: dict[ str , dict[ str , str | None ] ] ) -> dict[ str , dict[ str , str ] ]:
    db , user_id = get_store( request ) , _me( request )
    before = store.set_videos( db , user_id , wanted )
    known = store.scans_of( db , wanted )
    for video , changes in wanted.items():
        if changes.get( "on" ) == "on" and video not in known:
            _scanner( request ).ask( scope_from( request ) or "" , db , video , user_id , ahead=len( wanted ) > 1 )
    _told( request )
    return before


class OneVideoCensor( msgspec.Struct ):
    """What one video is set to."""

    video_id: VideoID
    on: On | None = None
    sound: Sound | None = None


class SetVideosCensor( RequestType , kw_only=True ):
    videos: Annotated[ list[ VideoID ] , Meta( max_length=MAX_VIDEOS , description="The videos that all get what is given here." ) ] = []
    on: On | None = None
    sound: Sound | None = None
    each: Annotated[ list[ OneVideoCensor ] , Meta( max_length=MAX_VIDEOS , description="Videos that each get their own, such as the before of an earlier call to undo it." ) ] = []


class CensorBefore( Reply ):
    api_name: ClassVar[ str ] = "CensorBefore"
    video_id: str
    on: On
    sound: Sound


class VideosCensorReply( Reply ):
    before: Annotated[ list[ CensorBefore ] , Meta( description="What each was set to, to put it back." ) ]


@route(
    "POST /api/censor/videos" , summary="Set the censoring of many videos" ,
    tag=TAG , description="Like POST /api/censor/videos/{video_id} (set_video_censor over MCP), for up to 5,000 at once: all of them change, or none." ,
    mcp="set_videos_censor" ,
)
def set_videos_censor( request: Request , body: SetVideosCensor ) -> VideosCensorReply:
    wanted = { video: { "on": body.on , "sound": body.sound } for video in body.videos }
    wanted |= { one.video_id: { "on": one.on , "sound": one.sound } for one in body.each }
    before = _set_videos( request , wanted )
    return VideosCensorReply( before=[ CensorBefore( video_id=video , on=was[ "on" ] , sound=was[ "sound" ] ) for video , was in before.items() ] )  # type: ignore[arg-type]


class ScanVideo( RequestType , kw_only=True ):
    video_id: VideoPath
    at: Annotated[ Milliseconds , Meta( description="Where to begin, such as the place it plays at. The rest follows." ) ] = 0
    again: Annotated[ bool , Meta( description="Forget what was heard and listen to all of it again, for everyone here." ) ] = False


@route(
    "POST /api/censor/videos/{video_id}/scan" , summary="Look for bad words in a video" ,
    tag=TAG , errors=( 503 , ) , description="Has the server listen to the video and write down every word with its time. It is done once for everyone here, and each person's own words are looked up in that. It comes before what is only looked for ahead of time. Asked again while it is under way, it goes on from the new place." ,
    mcp="scan_video" ,
)
def scan_video( request: Request , body: ScanVideo ) -> VideoCensor:
    found = _scanner( request )
    if not found.link.is_up():
        raise Refused( 503 , "this server cannot listen to videos now" , code=CODE_NO_WORKER )
    found.ask( scope_from( request ) or "" , get_store( request ) , body.video_id , _me( request ) , body.at , again=body.again )
    _told( request )
    return _reply( request , body.video_id )


class MarkCut( RequestType , kw_only=True ):
    video_id: VideoPath
    at: Annotated[ Milliseconds , Meta( description="The start of the cut." ) ]
    clean: Annotated[ bool , Meta( description="true: it is no bad word, and is played. false: it is censored again." ) ]


@route(
    "POST /api/censor/videos/{video_id}/mark" , summary="Say that something is no bad word" ,
    tag=TAG , description="For one place in one video, and for you alone. A word that is never bad to you goes in the allow of POST /api/censor/settings." ,
    mcp="mark_cut" ,
)
def mark_cut( request: Request , body: MarkCut ) -> VideoCensor:
    store.set_mark( get_store( request ) , _me( request ) , body.video_id , body.at , body.clean )
    _told( request )
    return _reply( request , body.video_id )


class SayWord( RequestType , kw_only=True ):
    text: Annotated[ str , QUERY , Meta( max_length=lists.LONGEST ) ] = ""
    voice: Annotated[ Literal[ "woman" , "man" ] , QUERY ] = "woman"


@route(
    "GET /api/censor/voice" , summary="Hear a replacement" ,
    tag=TAG , errors=( 404 , 503 ) , description="An MP3 of one of the replacements in your lists, spoken." , reply_type="audio/mpeg" , reply_description="The sound" , mcp_http="It is a sound, for the player." ,
)
def say_word( request: Request , body: SayWord ) -> Response:
    db = get_store( request )
    # Only what is in the lists: this is no text reader for anything else.
    if not body.text or not _lists( request , store.person( db , _me( request ) ) ).says( body.text ):
        raise Refused( 404 , "that is not one of your replacements" )
    sound = store.spoken( db , body.voice , body.text )
    if sound is None:
        try:
            sound = _scanner( request ).link.say( body.text , body.voice )
        except LinkError:
            raise Refused( 503 , "this server cannot speak now" , code=CODE_NO_WORKER ) from None
        store.save_spoken( db , body.voice , body.text , sound )
    return Response( sound , media_type="audio/mpeg" , headers={ "Cache-Control": "private, max-age=2592000" } )


class SetChannelCensor( RequestType , kw_only=True ):
    channel_id: Annotated[ str , PATH , Meta( pattern=r"^UC[A-Za-z0-9_-]{22}$" , extra={ "error": "channel_id is not a channel id" } ) ]
    on: On


class ChannelCensor( Reply ):
    on: On


@route(
    "POST /api/censor/channels/{channel_id}" , summary="Set the censoring of a channel" ,
    tag=TAG , description="For all its videos, for you. What is said about a video or a playlist comes first." ,
    mcp="set_channel_censor" ,
)
def set_channel_censor( request: Request , body: SetChannelCensor ) -> ChannelCensor:
    store.set_channel( get_store( request ) , _me( request ) , body.channel_id , body.on )
    _told( request )
    return ChannelCensor( on=body.on )


class OneChannel( RequestType ):
    channel_id: Annotated[ str , PATH , Meta( pattern=r"^UC[A-Za-z0-9_-]{22}$" , extra={ "error": "channel_id is not a channel id" } ) ]


@route(
    "GET /api/censor/channels/{channel_id}" , summary="Show the censoring of a channel" ,
    tag=TAG , description="What you said about all its videos." , mcp="get_channel_censor" , read_only=True ,
)
def get_channel_censor( request: Request , body: OneChannel ) -> ChannelCensor:
    return ChannelCensor( on=store.person( get_store( request ) , _me( request ) )[ "channels" ].get( body.channel_id , "" ) )


# -- the words ----------------------------------------------------------------


class AddedWords( msgspec.Struct ):
    """Words of your own."""

    words: Annotated[ list[ Words ] , Meta( min_length=1 , max_length=50 ) ]
    instead: Instead = ""


class CensorWord( Reply ):
    api_name: ClassVar[ str ] = "CensorWord"
    words: str
    group: str
    usual: Annotated[ str , Meta( description="What is said instead when you do not say otherwise." ) ]


class CensorGroup( Reply ):
    api_name: ClassVar[ str ] = "CensorGroup"
    name: str
    on: bool
    usual: Annotated[ bool , Meta( description="Whether it is on when you do not say otherwise." ) ]


class CensorSettings( Reply ):
    """Your words and what is done about them. What you did not change is as the owner has it, and else as it comes with the app."""

    api_name: ClassVar[ str ] = "CensorSettings"
    sound: Sound
    usual_sound: Literal[ "voice" , "silence" , "bleep" ]
    voice: Voice
    usual_voice: Literal[ "woman" , "man" ]
    groups: list[ CensorGroup ]
    words: Annotated[ list[ CensorWord ] , Meta( description="Every word there is, censored or not." ) ]
    instead: Annotated[ dict[ str , str ] , Meta( description="What is said in place of a word, where you changed it." ) ]
    off: Annotated[ list[ str ] , Meta( description="Words that are not censored after all." ) ]
    add: list[ AddedWords ]
    allow: Annotated[ list[ str ] , Meta( description="Names and sayings that are never censored, such as Moby Dick." ) ]
    modal_set: Annotated[ bool , Meta( description="Whether a Modal token is set here. It is never shown." ) ]
    modal_error: Annotated[ str , Meta( description="Why it last did not work. Empty: it did." ) ]
    available: Annotated[ bool , Meta( description="Whether this server can listen to videos now." ) ]


class PersonCensorSettings( CensorSettings , kw_only=True ):
    api_name: ClassVar[ str ] = "PersonCensorSettings"
    modal: Annotated[ Literal[ "" , "off" ] , Meta( description="off: your videos are never listened to on Modal." ) ]
    modal_shared: Annotated[ bool , Meta( description="Whether the owner shares a Modal token, which is used when you have none." ) ]
    minutes: Annotated[ int , Meta( description="How many minutes of video a day the owner's token listens to for you." ) ]
    minutes_used: int


class OwnerCensorSettings( CensorSettings , kw_only=True ):
    api_name: ClassVar[ str ] = "OwnerCensorSettings"
    share: bool
    minutes: int


def _settings( request: Request , kind: type , mine: Any , below: Any , token_in: Any , **more: Any ) -> Any:
    file = _file( request )
    usual = lists.merge( file , below ) if below is not None else lists.merge( file )
    groups = { **file.on , **( below[ "groups" ] if below is not None else {} ) }
    said = { **( below[ "instead" ] if below is not None else {} ) }
    words = { lists.key_of( rule.words ): CensorWord( words=rule.words , group=rule.group , usual=said.get( rule.words , rule.instead ) ) for name in file.on for rule in reversed( file.words[ name ] ) }
    if below is not None:
        words |= { lists.key_of( word ): CensorWord( words=word , group=lists.OWN , usual=entry.get( "instead" , "" ) ) for entry in below[ "add" ] for word in entry[ "words" ] }
    return kind(
        sound=mine[ "sound" ] , usual_sound=usual.sound , voice=mine[ "voice" ] , usual_voice=usual.voice ,
        groups=[ CensorGroup( name=name , on=mine[ "groups" ].get( name , groups[ name ] ) , usual=groups[ name ] ) for name in file.on ] ,
        words=sorted( words.values() , key=lambda word: ( word.group , word.words ) ) , instead=mine[ "instead" ] , off=mine[ "off" ] ,
        add=[ AddedWords( entry[ "words" ] , entry.get( "instead" , "" ) ) for entry in mine[ "add" ] ] , allow=mine[ "allow" ] ,
        modal_set=all( token_in[ name ] for name in store.TOKENS ) , modal_error=token_in[ "failed" ] , available=_scanner( request ).link.is_up() , **more ,
    )


def _mine( request: Request ) -> PersonCensorSettings:
    db , user_id , control = get_store( request ) , _me( request ) , manager_from( request ).control
    person , owners = store.person( db , user_id ) , store.settings( control )
    return _settings(
        request , PersonCensorSettings , person , owners , person , modal=person[ "modal" ] , modal_shared=owners[ "share" ] and all( owners[ name ] for name in store.TOKENS ) ,
        minutes=owners[ "minutes" ] , minutes_used=store.seconds_today( control , modal.user_of( db , user_id ) ) // 60 ,
    )


@route(
    "GET /api/censor/settings" , summary="Show your bad words" ,
    tag=TAG , description="Which words are censored for you and what is said instead." ,
    mcp="get_censor_settings" , read_only=True ,
)
def get_censor_settings( request: Request ) -> PersonCensorSettings:
    return _mine( request )


Groups = Annotated[ dict[ str , bool ] , Meta( max_length=20 , description="The groups to switch, by name. All others are as usual." ) ]
InsteadMap = Annotated[ dict[ Words , Instead ] , Meta( max_length=lists.MOST_WORDS , description="What is said in place of a word, where that is not the usual." ) ]
Added = Annotated[ list[ AddedWords ] , Meta( max_length=lists.MOST_WORDS , description="Words of your own." ) ]
WordList = Annotated[ list[ Words ] , Meta( max_length=lists.MOST_WORDS ) ]


class SetCensorSettings( RequestType , kw_only=True ):
    sound: Sound | None = None
    voice: Voice | None = None
    groups: Groups | None = None
    instead: InsteadMap | None = None
    off: Annotated[ WordList | None , Meta( description="Words that are not censored after all." ) ] = None
    add: Added | None = None
    allow: Annotated[ WordList | None , Meta( description="Names and sayings that are never censored." ) ] = None
    modal: Annotated[ Literal[ "" , "off" ] | None , Meta( description="off: your videos are never listened to on Modal." ) ] = None


def _layer( body: Any ) -> dict[ str , Any ]:
    found = { name: value for name , value in msgspec.to_builtins( body ).items() if name in lists.LAYER and value is not None }
    for name in ( "off" , "allow" ):
        if name in found:
            found[ name ] = list( dict.fromkeys( word.strip() for word in found[ name ] if lists.key_of( word ) ) )
    if any( not lists.key_of( word ) for entry in found.get( "add" , () ) for word in entry[ "words" ] ):
        raise Refused( 400 , "a word needs letters" )
    return found


@route(
    "POST /api/censor/settings" , summary="Change your bad words" ,
    tag=TAG , errors=( 400 , ) , description="What is left out stays. A list or map that is given replaces the one before, so send all of it. Videos that were listened to follow at once." ,
    mcp="set_censor_settings" ,
)
def set_censor_settings( request: Request , body: SetCensorSettings ) -> PersonCensorSettings:
    store.set_personal( get_store( request ) , _me( request ) , _layer( body ) , {} , body.modal )
    _told( request )
    return _mine( request )


class SetModalToken( RequestType , kw_only=True ):
    id: Annotated[ SecretText , Meta( description="It starts with ak-. Empty forgets the token." ) ]
    secret: Annotated[ SecretText , Meta( description="It starts with as-." ) ]


def _token( body: SetModalToken ) -> dict[ str , str | None ]:
    if bool( body.id ) != bool( body.secret ):
        raise Refused( 400 , "a token is an id and a secret" )
    return { "modal_id": body.id , "modal_secret": body.secret }


@route(
    "POST /api/censor/settings/modal" , summary="Set your Modal token" ,
    tag=TAG , errors=( 400 , ) , description="What you ask for is then listened to on modal.com, on your account, which is quicker and misses less. Stored encrypted and never shown again." ,
    mcp_http="Keys are entered in the app, by the person they belong to." ,
)
def set_modal_token( request: Request , body: SetModalToken ) -> PersonCensorSettings:
    store.set_personal( get_store( request ) , _me( request ) , {} , _token( body ) )
    return _mine( request )


# -- the owner's --------------------------------------------------------------


def _owners( request: Request ) -> OwnerCensorSettings:
    owners = store.settings( manager_from( request ).control )
    return _settings( request , OwnerCensorSettings , owners , None , owners , share=owners[ "share" ] , minutes=owners[ "minutes" ] )


@route(
    "GET /api/owner/censor" , summary="Show everyone's bad words" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] , description="Which words are censored for everyone who did not say otherwise, in every instance." ,
)
def get_owner_censor( request: Request ) -> OwnerCensorSettings:
    return _owners( request )


class SetOwnerCensor( RequestType , kw_only=True ):
    sound: Sound | None = None
    voice: Voice | None = None
    groups: Groups | None = None
    instead: InsteadMap | None = None
    off: WordList | None = None
    add: Added | None = None
    allow: WordList | None = None
    share: Annotated[ bool | None , Meta( description="Whether your Modal token is used for everyone who has none." ) ] = None
    minutes: Annotated[ Annotated[ int , Meta( ge=0 , le=store.MOST_MINUTES ) ] | None , Meta( description="How many minutes of video a day it listens to for each person. After that it is done on this server." ) ] = None


@route(
    "POST /api/owner/censor" , summary="Change everyone's bad words" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] , errors=( 400 , ) , description="What is left out stays. A list or map that is given replaces the one before." ,
)
def set_owner_censor( request: Request , body: SetOwnerCensor ) -> OwnerCensorSettings:
    layer = _layer( body )
    store.set_settings( manager_from( request ).control , layer , { "share": body.share , "minutes": body.minutes } , {} )
    audit( request , KIND_ADMIN , "censoring changed" , { "changed": ", ".join( sorted( layer ) ) } )
    request.app.state.changes.tell_everyone( store.TOPIC )
    return _owners( request )


@route(
    "POST /api/owner/censor/modal" , summary="Set the Modal token for everyone" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] , errors=( 400 , ) , description="Stored encrypted and never shown again." ,
)
def set_owner_modal_token( request: Request , body: SetModalToken ) -> OwnerCensorSettings:
    store.set_settings( manager_from( request ).control , {} , {} , _token( body ) )
    audit( request , KIND_ADMIN , "Modal token set" , { "set": bool( body.id ) } )
    return _owners( request )

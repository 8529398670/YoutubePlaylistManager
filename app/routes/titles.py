"""Real titles of films and TV (app/titles/): what the app found, what a person
said themselves, their MediaTracker, and the owner's keys and settings."""
from __future__ import annotations

from typing import Annotated , Any , ClassVar , Literal

import msgspec
from msgspec import Meta
from starlette.requests import Request

from app.apidocs import OWNER , PATH , QUERY , SESSION_ONLY , Reply , route
from app.apidocs import Request as RequestType
from app.core import webhooks
from app.core.logs import KIND_ADMIN
from app.core.security import RequireControl , actor_from , manager_from , scope_from
from app.library import owned , watched
from app.library.catalog import Catalog
from app.lists import store as lists
from app.routes.helpers import DateTime , Page , Paged , Refused , cut_page , get_config , get_store
from app.routes.library import RealTitle , Video , real_title , video_row , with_real_titles
from app.routes.logs import audit
from app.titles import ai , by_hand , lookup , media_tracker , net , store
from app.titles import job as title_job

TAG = "Real titles"
TRACKER_TAG = "MediaTracker"

VideoPath = Annotated[ str , PATH , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" , description="The video's id." , extra={ "error": "video_id is not a video id" } ) ]
Mode = Annotated[ Literal[ "" , "all" , "off" ] , Meta( description="Empty: films and TV. all: every video in it is looked up. off: YouTube's titles, but for one you typed." ) ]
Instructions = Annotated[ str , Meta( max_length=4000 , description="Your own words for the AI." ) ]
SecretText = Annotated[ str , Meta( pattern=r"^[!-~]{0,400}$" , extra={ "error": "a key is at most 400 characters, without spaces" } ) ]
Address = Annotated[ str , Meta( max_length=500 ) ]


def _me( request: Request ) -> int:
    return actor_from( request ).user.id


def _finder( request: Request ) -> title_job.Finder:
    return request.app.state.titles


def _changed( request: Request ) -> None:
    request.app.state.changes.tell( scope_from( request ) or "" , title_job.TOPIC )


def _address( request: Request , url: str | None ) -> str | None:
    if url is None:
        return None
    url = url.strip().rstrip( "/" )
    refused = webhooks.check_url( url , get_config( request ).webhooks.allow_private_targets ) if url else ""
    if refused:
        raise Refused( 400 , refused )
    return url


# -- what was found -----------------------------------------------------------


class TitleRow( Reply ):
    """A video and what the app makes of it."""

    api_name: ClassVar[ str ] = "TitleRow"
    video: Annotated[ Video , Meta( description="As it is shown to you now." ) ]
    status: Annotated[ Literal[ "sure" , "unsure" , "none" , "yours" ] , Meta( description="sure: shown by itself. unsure: found, but not certain enough to show. none: nothing was found yet. yours: you said it yourself." ) ]
    found: Annotated[ RealTitle | None , Meta( description="What the app found, shown or not." ) ]
    title: Annotated[ str , Meta( description="found as one line, such as 1953 - Dangerous Crossing." ) ]
    why: Annotated[ list[ str ] , Meta( description="What agreed: name, near_name, year, cast, director, length, link, episode, or ai when only an AI says so." ) ]
    reason: Annotated[ str , Meta( description="The AI's own explanation, or empty." ) ]
    at: Annotated[ DateTime | None , Meta( description="When it was last looked up." ) ]


class ListTitles( Page , kw_only=True ):
    show: Annotated[ Literal[ "review" , "changed" , "missing" ] , QUERY , Meta( description="review: found but not sure, for you to say. changed: shown under a real title, newest first. missing: nothing found." ) ] = "review"


class TitlesReply( Paged ):
    titles: list[ TitleRow ]
    review: Annotated[ int , Meta( description="How many wait for you to look at them." ) ]
    changed: int
    missing: int
    waiting: Annotated[ int , Meta( description="How many were not looked up yet." ) ]


def _rows( request: Request , videos: list[ str ] , records: dict[ str , Any ] , own: dict[ str , Any ] ) -> list[ TitleRow ]:
    db , user_id = get_store( request ) , _me( request )
    known , seen = Catalog( db ).videos( videos ) , watched.of_videos( db , user_id , videos )
    shown = with_real_titles( request , [ video_row( known[ video ] , seen.get( video ) ) for video in videos if video in known ] )
    style = store.settings( manager_from( request ).control )[ "format" ]
    out = []
    for video in videos:
        if video not in known:
            continue
        record = records.get( video )
        named = record is not None and bool( record[ "name" ] )
        out.append( TitleRow(
            video=shown[ video ] , status="yours" if video in own else record[ "status" ] if record is not None else "none" ,
            found=real_title( record , known[ video ][ "title" ] ) if record is not None and named else None , title=store.text_of( record , style ) if record is not None and named else "" ,
            why=record[ "why" ] if record is not None else [] , reason=record[ "reason" ] if record is not None else "" , at=record[ "at" ] if record is not None else None ,
        ) )
    return out


@route(
    "GET /api/titles" , summary="List real titles" ,
    tag=TAG , description="The films and TV in your playlists by what the app found about their real titles: those to review, those shown under a real title, or those it found nothing for." ,
    mcp="list_titles" , read_only=True ,
)
def list_titles( request: Request , body: ListTitles ) -> TitlesReply:
    db , user_id = get_store( request ) , _me( request )
    videos , own = title_job.wanted_by( db , user_id ) , store.person( db , user_id )[ "own" ]
    records = store.found_for( db , videos | set( own ) )
    groups: dict[ str , list[ str ] ] = { "review": [] , "changed": [] , "missing": [] }
    for video in sorted( records.keys() | own.keys() , key=lambda video: ( ( own.get( video ) or records[ video ] )[ "at" ] , video ) , reverse=True ):
        status = store.SURE if video in own else records[ video ][ "status" ]
        groups[ { store.SURE: "changed" , store.UNSURE: "review" }.get( status , "missing" ) ].append( video )
    page = cut_page( groups[ body.show ] , body )
    return TitlesReply(
        titles=_rows( request , page.pop( "rows" ) , records , own ) , review=len( groups[ "review" ] ) , changed=len( groups[ "changed" ] ) , missing=len( groups[ "missing" ] ) ,
        waiting=len( videos - records.keys() - own.keys() ) , **page ,
    )


class ShowTitle( RequestType ):
    video_id: VideoPath


@route(
    "GET /api/titles/{video_id}" , summary="Show a video's real title" ,
    tag=TAG , errors=( 404 , ) , description="What the app found for one video, and why it thinks so." ,
    mcp="get_title" , read_only=True ,
)
def get_title( request: Request , body: ShowTitle ) -> TitleRow:
    return _one( request , body.video_id )


def _one( request: Request , video: str ) -> TitleRow:
    db = get_store( request )
    rows = _rows( request , [ video ] , store.found_for( db , [ video ] ) , store.person( db , _me( request ) )[ "own" ] )
    if not rows:
        raise Refused( 404 , "no such video" )
    return rows[ 0 ]


class Choice( Reply ):
    """One of several films of the same name."""

    api_name: ClassVar[ str ] = "TitleChoice"
    name: str
    year: int
    kind: str
    imdb_id: str


class SetTitle( RequestType , kw_only=True ):
    video_id: VideoPath
    use: Annotated[ Literal[ "typed" , "found" , "youtube" , "app" ] , Meta( description="typed: the title sent. found: what the app found, though it was not sure. youtube: YouTube's title. app: leave it to the app again." ) ]
    title: Annotated[ str , Meta( max_length=200 , description="For typed: the title, with the year or S1 E2 if you know it, or an IMDb link." ) ] = ""
    exact: Annotated[ bool , Meta( description="Keep the title just as it is typed, without looking it up." ) ] = False


class SetTitleReply( Reply ):
    title: TitleRow
    choices: Annotated[ list[ Choice ] , Meta( description="Set when several films have the typed name. Nothing was changed: send one's imdb_id as the title." ) ]


@route(
    "POST /api/titles/{video_id}" , summary="Say what a video's title is" ,
    tag=TAG , errors=( 400 , 404 ) , description="Only for you, and nothing changes on YouTube. A typed title is looked up, so that it gets its official name, year and links; when no database has it, it stays as you typed it. The app never overwrites it." ,
    mcp="set_title" ,
)
def set_title( request: Request , body: SetTitle ) -> SetTitleReply:
    db , user_id = get_store( request ) , _me( request )
    before = _one( request , body.video_id )
    said: dict[ str , Any ] | None = None
    if body.use == "youtube":
        said = { "youtube": True }
    elif body.use == "found":
        record = store.found_for( db , [ body.video_id ] ).get( body.video_id )
        if record is None or not record[ "name" ]:
            raise Refused( 400 , "nothing was found for this video" )
        said = { name: record[ name ] for name in by_hand.typed( "" ) }
    elif body.use == "typed":
        text = " ".join( body.title.split() )
        if not text:
            raise Refused( 400 , "type a title" )
        looked = by_hand.Looked( by_hand.typed( text ) ) if body.exact else by_hand.look( text , _finder( request ).databases() )
        # One without an IMDb id cannot be picked, as it has nothing to be told by.
        choices = [ Choice( name=each[ "name" ] , year=each[ "year" ] , kind=each[ "kind" ] , imdb_id=each[ "imdb_id" ] ) for each in looked.choices if each[ "imdb_id" ] ]
        if choices:
            return SetTitleReply( title=before , choices=choices )
        if looked.choices:
            looked = by_hand.Looked( by_hand.typed( text ) )
        if looked.said is None:
            raise Refused( 400 , "that IMDb link was not found" )
        said = looked.said
    store.set_own( db , user_id , body.video_id , said )
    _changed( request )
    return SetTitleReply( title=_one( request , body.video_id ) , choices=[] )


class FindTitle( RequestType ):
    video_id: VideoPath


@route(
    "POST /api/titles/{video_id}/find" , summary="Look a video's title up again" ,
    tag=TAG , errors=( 404 , ) , description="Takes every step again, with the AI if the owner has set one up and today's lookups are not used up. It can take a minute. A title of your own stays in use." ,
    mcp="find_title" ,
)
def find_title( request: Request , body: FindTitle ) -> TitleRow:
    db , finder = get_store( request ) , _finder( request )
    row = Catalog( db ).videos( [ body.video_id ] ).get( body.video_id )
    if row is None:
        raise Refused( 404 , "no such video" )
    held = store.settings( finder.control )
    before = store.found_for( db , [ body.video_id ] ).get( body.video_id )
    found = finder.look( held , row , None , True , store.person( db , _me( request ) )[ "instructions" ] )
    if before is None or found[ "status" ] == store.SURE or before[ "status" ] != store.SURE:
        store.save_found( db , found )
        _changed( request )
    return _one( request , body.video_id )


# -- your settings ------------------------------------------------------------


class PlaylistMode( Reply ):
    api_name: ClassVar[ str ] = "PlaylistTitles"
    playlist: Annotated[ str , Meta( description="The playlist's id." ) ]
    mode: Mode


class TitleChoices( Reply ):
    instructions: Instructions
    playlists: Annotated[ list[ PlaylistMode ] , Meta( description="Those that differ from the usual, films and TV." ) ]
    ai: Annotated[ bool , Meta( description="Whether an AI helps with what the free checks cannot tell." ) ]


def _choices( request: Request ) -> TitleChoices:
    mine , held = store.person( get_store( request ) , _me( request ) ) , store.settings( manager_from( request ).control )
    return TitleChoices(
        instructions=mine[ "instructions" ] , playlists=[ PlaylistMode( playlist=playlist , mode=mode ) for playlist , mode in mine[ "modes" ].items() ] ,
        ai=bool( store.service_of( held ) ) and held[ "ai_when" ] != store.AI_OFF ,
    )


@route(
    "GET /api/title-settings" , summary="Your settings for real titles" ,
    tag=TAG , description="Your words for the AI, and which playlists show real titles for every video or for none." ,
    mcp="get_title_settings" , read_only=True ,
)
def get_title_settings( request: Request ) -> TitleChoices:
    return _choices( request )


class SetTitleSettings( RequestType , kw_only=True ):
    instructions: Instructions


@route(
    "POST /api/title-settings" , summary="Set your words for the AI" ,
    tag=TAG , description="Read with the owner's own, when the AI looks up a video you have." ,
    mcp="set_title_settings" ,
)
def set_title_settings( request: Request , body: SetTitleSettings ) -> TitleChoices:
    store.set_instructions( get_store( request ) , _me( request ) , body.instructions.strip() )
    return _choices( request )


class SetPlaylistTitles( RequestType , kw_only=True ):
    playlist: Annotated[ str , PATH , Meta( max_length=100 , description="The id or address of one of your own playlists or of one on YouTube." ) ]
    mode: Mode


@route(
    "POST /api/title-settings/playlists/{playlist}" , summary="Set real titles for a playlist" ,
    tag=TAG , errors=( 404 , ) , description="Whether a playlist shows real titles for its films and TV, for every video, or not at all." ,
    mcp="set_playlist_titles" ,
)
def set_playlist_titles( request: Request , body: SetPlaylistTitles ) -> TitleChoices:
    db , user_id = get_store( request ) , _me( request )
    own = lists.called( db , user_id , body.playlist )
    match = None if own is not None else owned.playlist_called( db , user_id , body.playlist )
    if own is None and match is None:
        raise Refused( 404 , "no such playlist" )
    store.set_mode( db , user_id , own.id if own is not None else match[ 0 ].id , body.mode )  # type: ignore[index]
    _changed( request )
    return _choices( request )


# -- MediaTracker -------------------------------------------------------------


class TrackerRow( Reply ):
    """Something you finished, and what became of it in MediaTracker."""

    api_name: ClassVar[ str ] = "MediaTrackerRow"
    video_id: str
    title: Annotated[ str , Meta( description="Its real title, or YouTube's while that is not known." ) ]
    state: Annotated[ Literal[ "waiting" , "held" , "sent" , "missing" , "already" , "failed" , "undone" ] , Meta( description="waiting: for its real title, or to be sent. held: an episode, and that MediaTracker does not know episodes yet; it is asked again. sent: marked watched. missing: not in the library. already: it was watched there before. undone: put back." ) ]
    why: Annotated[ str , Meta( description="Why it did not arrive." ) ]
    finished_at: DateTime


class TrackerReply( Reply ):
    url: Annotated[ str , Meta( description="Its address." ) ]
    key_set: Annotated[ bool , Meta( description="Whether a key is set. It is never shown." ) ]
    on: Annotated[ bool , Meta( description="Whether what you finish is marked there." ) ]
    since: Annotated[ DateTime | None , Meta( description="Only what is finished after this counts." ) ]
    error: Annotated[ str , Meta( description="Why the last one did not arrive. Empty: it did." ) ]
    recent: Annotated[ list[ TrackerRow ] , Meta( description="The last 50, newest first." ) ]


def _tracker( request: Request ) -> TrackerReply:
    db , user_id = get_store( request ) , _me( request )
    found = media_tracker.connection( db , user_id )
    return TrackerReply(
        url=found[ "url" ] , key_set=bool( found[ "key" ] ) , on=found[ "on" ] , since=found[ "since" ] or None , error=found[ "failed" ] ,
        recent=[ TrackerRow( video_id=row[ "video" ] , title=store.text_of( row ) or row[ "youtube_title" ] , state=row[ "state" ] , why=row[ "why" ] , finished_at=row[ "finished_at" ] ) for row in media_tracker.outbox( db , user_id )[ :50 ] ] ,
    )


@route(
    "GET /api/media-tracker" , summary="Your MediaTracker" ,
    tag=TRACKER_TAG , description="Whether the films and TV episodes you finish are marked watched in your MediaTracker, and what became of the last ones." ,
    mcp="get_media_tracker" , read_only=True ,
)
def get_media_tracker( request: Request ) -> TrackerReply:
    return _tracker( request )


class SetTracker( RequestType , kw_only=True ):
    url: Annotated[ Address | None , Meta( description="Such as https://media.example.com. Another address needs its key too." ) ] = None
    key: Annotated[ SecretText | None , Meta( description="An API key made there, on your own account. Empty forgets it." ) ] = None
    on: bool | None = None


@route(
    "POST /api/media-tracker" , summary="Set up your MediaTracker" ,
    tag=TRACKER_TAG , errors=( 400 , ) , description="What is left out stays. The key is stored encrypted and never shown again. Only what you finish from now on is marked." ,
    mcp_http="Keys are entered in the app, by the person they belong to." ,
)
def set_media_tracker( request: Request , body: SetTracker ) -> TrackerReply:
    db , user_id = get_store( request ) , _me( request )
    url , before = _address( request , body.url ) , media_tracker.connection( db , user_id )
    if url and before[ "key" ] and url != before[ "url" ] and not body.key:
        raise Refused( 400 , "another address needs its key too" )
    media_tracker.set_connection( db , user_id , url , body.key , body.on )
    return _tracker( request )


class TestReply( Reply ):
    error: Annotated[ str , Meta( description="Empty when it works." ) ]


class TestTracker( RequestType ):
    pass


@route(
    "POST /api/media-tracker/test" , summary="Test your MediaTracker" ,
    tag=TRACKER_TAG , description="Reads one title from its library. Nothing is changed there." ,
    mcp="test_media_tracker" ,
)
def test_media_tracker( request: Request , body: TestTracker ) -> TestReply:
    to = media_tracker.tracker( get_store( request ) , _me( request ) , get_config( request ).webhooks.allow_private_targets )
    if to is None:
        return TestReply( error="its address and key are not set" )
    try:
        to.test()
    except media_tracker.TrackerError as error:
        return TestReply( error=str( error ) )
    return TestReply( error="" )


class TrackerVideo( RequestType ):
    video_id: VideoPath


@route(
    "POST /api/media-tracker/{video_id}/undo" , summary="Put a title back in MediaTracker" ,
    tag=TRACKER_TAG , errors=( 400 , 409 ) , description="Makes it there what it was before you finished it here." ,
    mcp="undo_media_tracker" ,
)
def undo_media_tracker( request: Request , body: TrackerVideo ) -> TrackerReply:
    try:
        undone = media_tracker.undo( get_store( request ) , _me( request ) , body.video_id , get_config( request ).webhooks.allow_private_targets )
    except media_tracker.TrackerError as error:
        raise Refused( 409 , f"MediaTracker: {error}" ) from None
    if undone is None:
        raise Refused( 400 , "there is nothing to undo" )
    return _tracker( request )


@route(
    "POST /api/media-tracker/{video_id}/retry" , summary="Send a title to MediaTracker again" ,
    tag=TRACKER_TAG , errors=( 400 , ) , description="For one that failed, that was not in the library, or that you had put back." ,
    mcp="retry_media_tracker" ,
)
def retry_media_tracker( request: Request , body: TrackerVideo ) -> TrackerReply:
    if not media_tracker.try_again( get_store( request ) , _me( request ) , body.video_id ):
        raise Refused( 400 , "there is nothing to send again" )
    return _tracker( request )


# -- the owner's --------------------------------------------------------------

KeyName = Literal[ "claude" , "openai" , "gemini" , "muse" , "tmdb" , "omdb" , "youtube" , "search" ]
Service = Literal[ "" , "claude" , "openai" , "gemini" , "muse" ]


class KeyState( Reply ):
    api_name: ClassVar[ str ] = "TitleKey"
    name: KeyName
    is_set: bool
    model: Annotated[ str , Meta( description="For an AI service, the model to ask. Empty: the usual one." ) ]
    usual_model: str
    error: Annotated[ str , Meta( description="Why it last did not work. Empty: it did." ) ]


class OwnerTitlesReply( Reply ):
    service: Annotated[ Service , Meta( description="The AI service to ask. Empty: the first with a key." ) ]
    ai_when: Annotated[ Literal[ "all" , "finished" , "off" ] , Meta( description="all: for every video the free checks cannot tell. finished: only for videos somebody watched to the end. off: never." ) ]
    instructions: Instructions
    format: Annotated[ Literal[ "year" , "plain" ] , Meta( description="year: 1953 - Dangerous Crossing. plain: Dangerous Crossing." ) ]
    per_day: int
    steps: int
    search_url: str
    keys: list[ KeyState ]
    used_today: Annotated[ int , Meta( description="AI lookups made today." ) ]
    tokens_read: int
    tokens_written: int


def _owners( request: Request ) -> OwnerTitlesReply:
    control = manager_from( request ).control
    held , used = store.settings( control ) , store.used_today( control )
    return OwnerTitlesReply(
        **{ name: held[ name ] for name in ( "service" , "ai_when" , "instructions" , "format" , "per_day" , "steps" , "search_url" ) } ,
        keys=[ KeyState( name=name , is_set=bool( held[ name + "_key" ] ) , model=held.get( name + "_model" , "" ) , usual_model=ai.MODELS.get( name , "" ) , error=( held[ "failed" ] or {} ).get( name , "" ) ) for name in store.KEYS ] ,  # type: ignore[arg-type]
        used_today=used[ "lookups" ] , tokens_read=used[ "read" ] , tokens_written=used[ "wrote" ] ,
    )


@route(
    "GET /api/owner/titles" , summary="Settings for real titles" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] ,
    description="The AI services, film databases and other settings for finding real titles, for every instance. Keys are never shown." ,
)
def get_owner_titles( request: Request ) -> OwnerTitlesReply:
    return _owners( request )


class SetOwnerTitles( RequestType , kw_only=True ):
    service: Service | None = None
    ai_when: Literal[ "all" , "finished" , "off" ] | None = None
    instructions: Instructions | None = None
    format: Literal[ "year" , "plain" ] | None = None
    per_day: Annotated[ int , Meta( ge=0 , le=5000 , description="The most AI lookups in a day." , extra={ "error": "lookups per day are 0-5000" } ) ] | None = None
    steps: Annotated[ int , Meta( ge=2 , le=20 , description="The most times the AI is asked for one video." , extra={ "error": "steps are 2-20" } ) ] | None = None
    search_url: Annotated[ Address | None , Meta( description="The address of a WebScraper, for the AI to search the web with." ) ] = None


@route(
    "POST /api/owner/titles" , summary="Change the settings for real titles" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] , errors=( 400 , ) , description="What is left out stays." ,
)
def set_owner_titles( request: Request , body: SetOwnerTitles ) -> OwnerTitlesReply:
    control = manager_from( request ).control
    before , url = store.settings( control ) , _address( request , body.search_url )
    # A key is only ever sent to the address it was entered for.
    moved = url is not None and url != before[ "search_url" ] and bool( before[ "search_key" ] )
    changed = { name: value for name , value in msgspec.structs.asdict( body ).items() if name in store.SETTINGS and value is not None }
    store.set_settings( control , { **changed , "search_url": url } , { "search": "" } if moved else {} )
    audit( request , KIND_ADMIN , "real title settings changed" , { "changed": ", ".join( sorted( changed ) ) } )
    return _owners( request )


class SetOwnerKey( RequestType , kw_only=True ):
    name: Annotated[ KeyName , PATH , Meta( description="claude, openai, gemini or muse; tmdb or omdb; youtube, for comments; search, for WebScraper." ) ]
    key: Annotated[ SecretText | None , Meta( description="Empty forgets it." ) ] = None
    model: Annotated[ str , Meta( pattern=r"^[A-Za-z0-9._:/-]{0,100}$" , extra={ "error": "that is not a model's name" } ) ] | None = None


@route(
    "POST /api/owner/titles/keys/{name}" , summary="Set a key for real titles" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] , description="It is stored encrypted and never shown again." ,
)
def set_owner_title_key( request: Request , body: SetOwnerKey ) -> OwnerTitlesReply:
    store.set_settings( manager_from( request ).control , { body.name + "_model": body.model } , { body.name: body.key } )
    audit( request , KIND_ADMIN , "real title key set" , { "name": body.name } )
    return _owners( request )


class TestOwnerKey( RequestType ):
    name: Annotated[ KeyName , PATH ]


class TestKeyReply( Reply ):
    error: Annotated[ str , Meta( description="Empty when it works." ) ]
    models: Annotated[ list[ str ] , Meta( description="For an AI service, the models the key can use." ) ]


@route(
    "POST /api/owner/titles/keys/{name}/test" , summary="Test a key for real titles" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] , description="Makes one small request with it. For an AI service it lists the models, which costs nothing." ,
)
def test_owner_title_key( request: Request , body: TestOwnerKey ) -> TestKeyReply:
    control = manager_from( request ).control
    held = store.settings( control )
    key = store.unseal( control , held[ body.name + "_key" ] )
    if not key:
        return TestKeyReply( error="no key is set" , models=[] )
    found: list[ str ] = []
    error = ""
    try:
        if body.name in ai.SERVICES:
            found = ai.models( body.name , key )
        else:
            _try_key( body.name , key , held[ "search_url" ] )
    except ( ai.AiError , net.NetError , ValueError , KeyError , TypeError ) as problem:
        error = str( problem ) or type( problem ).__name__
    store.note_failure( control , body.name , error )
    return TestKeyReply( error=error , models=found )


def _try_key( name: str , key: str , search_url: str ) -> None:
    if name == "tmdb":
        lookup.tmdb( key , "Casablanca" , 1942 )
    elif name == "omdb":
        if lookup.omdb_details( key , "tt0034583" ) is None:
            raise ValueError( "it gave no answer" )
    elif name == "youtube":
        net.get_json( "https://www.googleapis.com/youtube/v3/videos?part=id&id=dQw4w9WgXcQ" , { "X-Goog-Api-Key": key } )
    elif not search_url:
        raise ValueError( "its address is not set" )
    else:
        net.get_json( f"{search_url}/api/search?words=film" , { "Authorization": f"Bearer {key}" } , timeout=30.0 )

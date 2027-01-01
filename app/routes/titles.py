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
from app.titles import models as model_lists
from app.titles import setup as setups

TAG = "Real titles"
TRACKER_TAG = "MediaTracker"

VideoPath = Annotated[ str , PATH , Meta( pattern=r"^[A-Za-z0-9_-]{1,20}$" , description="The video's id." , extra={ "error": "video_id is not a video id" } ) ]
Mode = Annotated[ Literal[ "" , "all" , "off" ] , Meta( description="Empty: films and TV. all: every video in it is looked up. off: YouTube's titles, but for one you typed." ) ]
KeyName = Literal[ "claude" , "openai" , "gemini" , "muse" , "tmdb" , "omdb" , "youtube" , "search" ]
Service = Literal[ "" , "claude" , "openai" , "gemini" , "muse" ]
AiService = Literal[ "claude" , "openai" , "gemini" , "muse" ]
AiWhen = Literal[ "all" , "finished" , "off" ]
Format = Literal[ "year" , "plain" ]
Effort = Literal[ "" , "none" , "minimal" , "low" , "medium" , "high" , "xhigh" , "max" ]
PerDay = Annotated[ int , Meta( ge=0 , le=5000 , description="The most AI lookups in a day." , extra={ "error": "lookups per day are 0-5000" } ) ]
Steps = Annotated[ int , Meta( ge=2 , le=20 , description="The most times the AI is asked for one video." , extra={ "error": "steps are 2-20" } ) ]
ModelName = Annotated[ str , Meta( pattern=r"^(?:[A-Za-z0-9][A-Za-z0-9._:/-]{0,99})?$" , description="The model to ask. Empty: the newest of the usual family." , extra={ "error": "that is not a model's name" } ) ]
Length = Annotated[ int , Meta( ge=0 , le=64000 , description="The longest answer, in tokens, thinking included: 1000-64000. 0: by how hard it thinks." , extra={ "error": "the longest answer is 1000-64000 tokens, or 0" } ) ]
Instructions = Annotated[ str , Meta( max_length=4000 , description="Your own words for the AI." ) ]
SecretText = Annotated[ str , Meta( pattern=r"^[!-~]{0,400}$" , extra={ "error": "a key is at most 400 characters, without spaces" } ) ]
Address = Annotated[ str , Meta( max_length=500 ) ]


def _me( request: Request ) -> int:
    return actor_from( request ).user.id


def _setup( request: Request ) -> setups.Setup:
    return setups.of_person( manager_from( request ).control , get_store( request ) , _me( request ) )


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
    style = _setup( request ).value( "format" )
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
        looked = by_hand.Looked( by_hand.typed( text ) ) if body.exact else by_hand.look( text , _finder( request ).databases( _setup( request ) ) )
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
    tag=TAG , errors=( 404 , ) , description="Takes every step again, with the AI if one is set up and today's lookups are not used up. It can take a minute. A title of your own stays in use." ,
    mcp="find_title" ,
)
def find_title( request: Request , body: FindTitle ) -> TitleRow:
    db , finder = get_store( request ) , _finder( request )
    row = Catalog( db ).videos( [ body.video_id ] ).get( body.video_id )
    if row is None:
        raise Refused( 404 , "no such video" )
    setup = _setup( request )
    before = store.found_for( db , [ body.video_id ] ).get( body.video_id )
    found = finder.look( setup , row , None , True , [ setup.instructions ] )
    if before is None or found[ "status" ] == store.SURE or before[ "status" ] != store.SURE:
        store.save_found( db , found )
        _changed( request )
    return _one( request , body.video_id )


# -- your settings ------------------------------------------------------------


class PlaylistMode( Reply ):
    api_name: ClassVar[ str ] = "PlaylistTitles"
    playlist: Annotated[ str , Meta( description="The playlist's id." ) ]
    mode: Mode


class ModelRow( Reply ):
    api_name: ClassVar[ str ] = "TitleModel"
    id: str
    label: str
    efforts: Annotated[ list[ Effort ] , Meta( description="How hard it can be told to think." ) ]


class KeyState( Reply ):
    """A service and how it is asked."""

    api_name: ClassVar[ str ] = "TitleKey"
    name: KeyName
    is_set: Annotated[ bool , Meta( description="Whether you have set a key here. It is never shown." ) ]
    shared: Annotated[ bool , Meta( description="Whether the owner's key is used, as you have none of your own." ) ]
    error: Annotated[ str , Meta( description="Why your key last did not work. Empty: it did." ) ]
    model: Annotated[ str | None , Meta( description="For an AI service, the model that is set. Empty: the newest of the usual family. Null: as the owner has it." ) ]
    effort: Annotated[ Effort | None , Meta( description="How hard it thinks. Empty: as the model usually does. Null: as the owner has it." ) ]
    length: Annotated[ int | None , Meta( description="The longest answer, in tokens. 0: by how hard it thinks. Null: as the owner has it." ) ]
    asks_model: Annotated[ str , Meta( description="The model that is asked now." ) ]
    newest_model: Annotated[ str , Meta( description="The model an empty model stands for." ) ]
    models: Annotated[ list[ ModelRow ] , Meta( description="The models the service says it has, newest first, without those that cannot look up a title." ) ]
    models_at: Annotated[ DateTime | None , Meta( description="When the service was last asked for them. It is asked every day." ) ]
    models_error: str


def _keys( setup: setups.Setup ) -> list[ KeyState ]:
    out = []
    for name in store.KEYS:
        mine = setup.is_own( name ) if setup.who else setup.has( name )
        notes = setup.mine if setup.who else setup.owners
        row: dict[ str , Any ] = dict.fromkeys( ( "model" , "effort" , "length" , "models_at" ) )
        row.update( asks_model="" , newest_model="" , models=[] , models_error="" )
        if name in ai.SERVICES:
            listed = setup.listed( name )
            row.update( { part: setup.mine[ "settings" ].get( f"{name}_{part}" ) if setup.who else setup.owners[ f"{name}_{part}" ] for part in ( "model" , "effort" , "length" ) } )
            row.update(
                asks_model=setup.model( name ) if setup.has( name ) else "" , newest_model=model_lists.automatic( name , listed ) ,
                models=[ ModelRow( **each ) for each in listed.get( "list" ) or [] ] if mine else [] , models_at=listed.get( "at" ) or None if mine else None , models_error=listed.get( "error" ) or "" if mine else "" ,
            )
        out.append( KeyState( name=name , is_set=mine , shared=not mine and setup.has( name ) , error=( notes[ "failed" ] or {} ).get( name , "" ) if mine else "" , **row ) )  # type: ignore[arg-type]
    return out


class TitleSettings( Reply ):
    """The settings that are not about one service."""

    api_name: ClassVar[ str ] = "TitleSettings"
    service: Annotated[ Service , Meta( description="The AI service to ask. Empty: the first with a key." ) ]
    ai_when: Annotated[ AiWhen , Meta( description="all: for every video the free checks cannot tell. finished: only for videos watched to the end. off: never." ) ]
    format: Annotated[ Format , Meta( description="year: 1953 - Dangerous Crossing. plain: Dangerous Crossing." ) ]
    per_day: int
    steps: int


GENERAL = ( "service" , "ai_when" , "format" , "per_day" , "steps" )
Inheritable = Literal[
    "service" , "ai_when" , "format" , "per_day" , "steps" , "claude_model" , "claude_effort" , "claude_length" , "openai_model" , "openai_effort" , "openai_length" ,
    "gemini_model" , "gemini_effort" , "gemini_length" , "muse_model" , "muse_effort" , "muse_length" ,
]


class TitleChoices( Reply ):
    instructions: Instructions
    playlists: Annotated[ list[ PlaylistMode ] , Meta( description="Those that differ from the usual, films and TV." ) ]
    ai: Annotated[ bool , Meta( description="Whether an AI helps with what the free checks cannot tell." ) ]
    asks: Annotated[ Service , Meta( description="The AI service that is asked for you. Empty: none." ) ]
    settings: Annotated[ TitleSettings , Meta( description="As they are for you: your own, and the owner's for the rest." ) ]
    owners: Annotated[ TitleSettings , Meta( description="As the owner has them." ) ]
    own: Annotated[ list[ Inheritable ] , Meta( description="The settings you have set yourself. The rest are the owner's, and change with them." ) ]
    own_ai_key: Annotated[ bool , Meta( description="Whether the AI is asked with your own key. Only then do your steps, daily limit and model settings count: with the owner's key, the owner's do." ) ]
    keys: list[ KeyState ]
    search_url: Annotated[ str , Meta( description="The address of your own WebScraper." ) ]
    used_today: Annotated[ int , Meta( description="AI lookups made today with your own key." ) ]
    tokens_read: int
    tokens_written: int


def _choices( request: Request ) -> TitleChoices:
    setup = _setup( request )
    used = store.used_today( setup.db , setup.who )
    return TitleChoices(
        instructions=setup.instructions , playlists=[ PlaylistMode( playlist=playlist , mode=mode ) for playlist , mode in setup.mine[ "modes" ].items() ] ,
        ai=setup.asks , asks=setup.service if setup.asks else "" , settings=TitleSettings( **{ name: setup.value( name ) for name in GENERAL } ) , owners=TitleSettings( **{ name: setup.owners[ name ] for name in GENERAL } ) ,  # type: ignore[arg-type]
        own=sorted( setup.mine[ "settings" ] ) , own_ai_key=bool( setup.service ) and setup.is_own( setup.service ) , keys=_keys( setup ) , search_url=setup.mine[ "search_url" ] ,
        used_today=used[ "lookups" ] , tokens_read=used[ "read" ] , tokens_written=used[ "wrote" ] ,
    )


@route(
    "GET /api/title-settings" , summary="Your settings for real titles" ,
    tag=TAG , description="Your words for the AI, your own settings and keys, what you have from the owner, and which playlists show real titles for every video or for none. Keys are never shown." ,
    mcp="get_title_settings" , read_only=True ,
)
def get_title_settings( request: Request ) -> TitleChoices:
    return _choices( request )


class SetTitleSettings( RequestType , kw_only=True ):
    instructions: Instructions | None = None
    service: Service | None = None
    ai_when: AiWhen | None = None
    format: Format | None = None
    per_day: PerDay | None = None
    steps: Steps | None = None
    inherit: Annotated[ list[ Inheritable ] , Meta( max_length=20 , description="Settings to take from the owner again." ) ] = []


@route(
    "POST /api/title-settings" , summary="Change your settings for real titles" ,
    tag=TAG , description="What is left out stays. A setting you never set, or name in inherit, is the owner's. Your words are read with the owner's, when the AI looks up a video you have." ,
    mcp="set_title_settings" ,
)
def set_title_settings( request: Request , body: SetTitleSettings ) -> TitleChoices:
    db , user_id = get_store( request ) , _me( request )
    if body.instructions is not None:
        store.set_instructions( db , user_id , body.instructions.strip() )
    changed = { name: getattr( body , name ) for name in GENERAL if getattr( body , name ) is not None }
    if changed or body.inherit:
        store.set_personal( db , user_id , changed , body.inherit )
        _changed( request )
    return _choices( request )


class SetTitleKey( RequestType , kw_only=True ):
    name: Annotated[ KeyName , PATH , Meta( description="claude, openai, gemini or muse; tmdb or omdb; youtube, for comments; search, for WebScraper." ) ]
    key: Annotated[ SecretText | None , Meta( description="Empty forgets it, and the owner's is used again." ) ] = None
    url: Annotated[ Address | None , Meta( description="For search: the address of your WebScraper. Another address forgets its key." ) ] = None
    model: ModelName | None = None
    effort: Annotated[ Effort | None , Meta( description="How hard it thinks. Empty: as the model usually does." ) ] = None
    length: Length | None = None


def _service_settings( name: str , body: Any ) -> dict[ str , Any ]:
    """A service's own settings out of a request, checked."""
    if name not in ai.SERVICES:
        return {}
    changed = { f"{name}_{part}": getattr( body , part ) for part in ( "model" , "effort" , "length" ) if getattr( body , part ) is not None }
    if not all( store.is_good( each , value ) for each , value in changed.items() ):
        raise Refused( 400 , "the longest answer is 1000-64000 tokens, or 0" )
    return changed


@route(
    "POST /api/title-settings/keys/{name}" , summary="Set your own key for real titles" ,
    tag=TAG , errors=( 400 , ) , description="Used in place of the owner's, for videos you have. It is stored encrypted and never shown again. With a key for an AI service its models are listed at once." ,
    mcp_http="Keys are entered in the app, by the person they belong to." ,
)
def set_title_key( request: Request , body: SetTitleKey ) -> TitleChoices:
    db , before = get_store( request ) , _setup( request )
    url = _address( request , body.url ) if body.name == "search" else None
    moved = url is not None and url != before.mine[ "search_url" ] and before.is_own( "search" )
    store.set_personal( db , before.who , _service_settings( body.name , body ) , (), { body.name: body.key if body.key is not None or not moved else "" } , url )
    if body.key and body.name in ai.SERVICES:
        setups.refresh( _setup( request ) , body.name )
    return _choices( request )


class OneTitleKey( RequestType ):
    name: Annotated[ KeyName , PATH ]


class OneAiKey( RequestType ):
    name: Annotated[ AiService , PATH ]


class TestKeyReply( Reply ):
    error: Annotated[ str , Meta( description="Empty when it works." ) ]


@route(
    "POST /api/title-settings/keys/{name}/test" , summary="Test your own key for real titles" ,
    tag=TAG , description="Makes one small request with it. An AI service is asked one short question, with the model and settings that are set." ,
    mcp="test_title_key" ,
)
def test_title_key( request: Request , body: OneTitleKey ) -> TestKeyReply:
    setup = _setup( request )
    return _test( setup , body.name ) if setup.is_own( body.name ) else TestKeyReply( error="no key is set" )


@route(
    "POST /api/title-settings/keys/{name}/models" , summary="List an AI service's models again" ,
    tag=TAG , errors=( 400 , ) , description="Asks the service now, with your own key. It happens every day by itself, and costs nothing." ,
    mcp="refresh_title_models" ,
)
def refresh_title_models( request: Request , body: OneAiKey ) -> TitleChoices:
    setup = _setup( request )
    if not setup.is_own( body.name ):
        raise Refused( 400 , "no key is set" )
    setups.refresh( setup , body.name )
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

class OwnerTitlesReply( Reply ):
    settings: TitleSettings
    instructions: Instructions
    search_url: str
    keys: list[ KeyState ]
    used_today: Annotated[ int , Meta( description="AI lookups made today." ) ]
    tokens_read: int
    tokens_written: int


def _owners( request: Request ) -> OwnerTitlesReply:
    control = manager_from( request ).control
    setup , used = setups.of_owner( control ) , store.used_today( control )
    return OwnerTitlesReply(
        settings=TitleSettings( **{ name: setup.owners[ name ] for name in GENERAL } ) , instructions=setup.owners[ "instructions" ] , search_url=setup.owners[ "search_url" ] , keys=_keys( setup ) ,  # type: ignore[arg-type]
        used_today=used[ "lookups" ] , tokens_read=used[ "read" ] , tokens_written=used[ "wrote" ] ,
    )


@route(
    "GET /api/owner/titles" , summary="Settings for real titles" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] ,
    description="The AI services, film databases and other settings for finding real titles, for every instance. A person has them until they set their own. Keys are never shown." ,
)
def get_owner_titles( request: Request ) -> OwnerTitlesReply:
    return _owners( request )


class SetOwnerTitles( RequestType , kw_only=True ):
    service: Service | None = None
    ai_when: AiWhen | None = None
    instructions: Instructions | None = None
    format: Format | None = None
    per_day: PerDay | None = None
    steps: Steps | None = None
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
    model: ModelName | None = None
    effort: Annotated[ Effort | None , Meta( description="How hard it thinks. Empty: as the model usually does." ) ] = None
    length: Length | None = None


@route(
    "POST /api/owner/titles/keys/{name}" , summary="Set a key for real titles" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] , errors=( 400 , ) , description="It is stored encrypted and never shown again. With a key for an AI service its models are listed at once." ,
)
def set_owner_title_key( request: Request , body: SetOwnerKey ) -> OwnerTitlesReply:
    control = manager_from( request ).control
    store.set_settings( control , _service_settings( body.name , body ) , { body.name: body.key } )
    audit( request , KIND_ADMIN , "real title key set" , { "name": body.name } )
    if body.key and body.name in ai.SERVICES:
        setups.refresh( setups.of_owner( control ) , body.name )
    return _owners( request )


@route(
    "POST /api/owner/titles/keys/{name}/test" , summary="Test a key for real titles" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] , description="Makes one small request with it. An AI service is asked one short question, with the model and settings that are set." ,
)
def test_owner_title_key( request: Request , body: OneTitleKey ) -> TestKeyReply:
    setup = setups.of_owner( manager_from( request ).control )
    return _test( setup , body.name ) if setup.has( body.name ) else TestKeyReply( error="no key is set" )


@route(
    "POST /api/owner/titles/keys/{name}/models" , summary="List an AI service's models" ,
    tag=TAG , role=OWNER , access=SESSION_ONLY , use=[ RequireControl ] , errors=( 400 , ) , description="Asks the service now. It happens every day by itself, and costs nothing." ,
)
def refresh_owner_title_models( request: Request , body: OneAiKey ) -> OwnerTitlesReply:
    setup = setups.of_owner( manager_from( request ).control )
    if not setup.has( body.name ):
        raise Refused( 400 , "no key is set" )
    setups.refresh( setup , body.name )
    return _owners( request )


def _test( setup: setups.Setup , name: str ) -> TestKeyReply:
    error = ""
    try:
        if name in ai.SERVICES:
            ai.try_out( name , setup.key( name ) , setup.model( name ) , setup.paid( name , name + "_effort" ) , setup.paid( name , name + "_length" ) )
        else:
            _try_key( name , setup.key( name ) , setup.search_url )
    except ( ai.AiError , net.NetError , ValueError , KeyError , TypeError ) as problem:
        error = str( problem ) or type( problem ).__name__
    setup.failed( name , error )
    return TestKeyReply( error=error )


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

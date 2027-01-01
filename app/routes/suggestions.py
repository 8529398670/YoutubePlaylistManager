"""The Today screen: videos offered to a person, their yes or no, and what the
last refreshes did. The browser extension sends the YouTube homepage here."""
from __future__ import annotations

import builtins
from typing import Annotated , Any , ClassVar , Literal

import msgspec
from msgspec import Meta
from starlette.requests import Request

from app.apidocs import Reply , route
from app.apidocs import Request as RequestType
from app.core.db import Store
from app.core.security import actor_from , manager_from , scope_from
from app.library import owned , suggestions
from app.library.catalog import KIND_VIDEO , Catalog
from app.lists import keeping
from app.lists import store as lists
from app.models import to_iso , utc_now
from app.playlists import apply , rules , runs , trends
from app.playlists.job import TOPIC , of_person
from app.routes.admin import OkReply
from app.routes.helpers import DateTime , Refused , get_store
from app.routes.library import RealTitle , with_real_titles
from app.routes.lists import change
from app.routes.managed import Reason , RunRow , VideoID , run_row
from app.youtube.client import ApiError

TAG = "Today"

# How many of each kind are offered at once, and how many refreshes are shown.
MOST = 30
RUNS = 5
TRENDS = 20


class HomepageVideo( msgspec.Struct ):
    """One video on the YouTube homepage."""

    video_id: VideoID
    title: Annotated[ str , Meta( max_length=300 ) ] = ""
    channel: Annotated[ str , Meta( max_length=300 , description="The channel's name." ) ] = ""
    channel_id: Annotated[ str , Meta( pattern=r"^[A-Za-z0-9_-]{0,64}$" ) ] = ""
    duration: Annotated[ int , Meta( ge=0 , le=10_000_000 , description="Seconds. 0 when the page does not say." ) ] = 0


class SendHomepage( RequestType ):
    videos: Annotated[ list[ HomepageVideo ] , Meta( min_length=1 , max_length=200 , description="At most 200, in the order of the page." ) ]


class SendHomepageReply( Reply ):
    ok: bool
    new: Annotated[ int , Meta( description="How many were not seen there before." ) ]


@route(
    "POST /api/suggestions/homepage" , summary="Report the YouTube homepage" ,
    tag=TAG , description="What the browser extension read from your YouTube homepage. It is kept for you alone, and one you do not answer is forgotten a week after it was last there." ,
    mcp_http="Sent by the browser extension, from a page only it can read." ,
)
def send_homepage( request: Request , body: SendHomepage ) -> SendHomepageReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    new = suggestions.read_homepage( store , user_id , [
        { "video": each.video_id , "title": each.title , "channel": each.channel , "channel_id": each.channel_id , "duration": each.duration } for each in body.videos
    ] )
    if new:
        request.app.state.changes.tell( scope_from( request ) or "" , TOPIC )
    return SendHomepageReply( ok=True , new=new )


class Suggestion( Reply ):
    """A video you could add."""

    api_name: ClassVar[ str ] = "Suggestion"
    id: str
    title: str
    channel_title: str
    duration: int | None
    published_at: Annotated[ str , Meta( description="Empty when it is not known." ) ]
    thumbnail: str
    reason: Reason
    real: Annotated[ RealTitle | None , Meta( description="Set when title is the real title of a film or TV episode, and not what the uploader called it." ) ] = None


class Target( Reply ):
    """A managed playlist a video can go in."""

    api_name: ClassVar[ str ] = "SuggestionTarget"
    playlist_id: str
    title: str
    main: bool
    homepage: Annotated[ bool , Meta( description="It is offered on the Today screen." ) ]
    waiting: str


class TodayReply( Reply ):
    homepage: Annotated[ list[ Suggestion ] , Meta( description="From your YouTube homepage, best first, without what you have watched, answered or have in a managed playlist." ) ]
    uploads: Annotated[ list[ Suggestion ] , Meta( description="New uploads from your subscriptions that no refresh has taken, best first." ) ]
    homepage_at: Annotated[ DateTime | None , Meta( description="When the extension last sent your homepage. Null if it never has." ) ]
    history_fresh: Annotated[ bool , Meta( description="The extension sent your history in the last two days." ) ]
    playlists: list[ Target ]
    runs: Annotated[ list[ RunRow ] , Meta( description="The latest changes to your managed playlists, newest first." ) ]


def _suggestion( video: str , title: str , channel: str , duration: int | None , published: str , reason: dict[ str , Any ] ) -> Suggestion:
    return Suggestion( id=video , title=title or video , channel_title=channel , duration=duration or None , published_at=published , thumbnail=f"https://i.ytimg.com/vi/{video}/mqdefault.jpg" , reason=Reason( **reason ) )


def _traits( record: dict[ str , Any ] ) -> tuple[ str , int , str , str ]:
    return record[ "channel_id" ] , record[ "duration" ] , record[ "title" ] , record[ "channel" ]


@route(
    "GET /api/suggestions" , summary="Today's suggestions" ,
    tag=TAG , description="Videos you could add to a managed playlist or one of your own, from your YouTube homepage and your subscriptions, ranked by what you watch, and what the last refreshes changed. Answer each with POST /api/suggestions/answer (answer_suggestion over MCP)." ,
    mcp="list_suggestions" , read_only=True ,
)
def list_suggestions( request: Request ) -> TodayReply:
    store , user_id , now = get_store( request ) , actor_from( request ).user.id , utc_now()
    managed = rules.of_person( store , user_id )
    watching = apply.watching_of( store , user_id , now )
    taste , catalog = watching.taste , Catalog( store )
    mine = { each.id: each for each in owned.playlists( store , user_id ) }
    held = { item[ "video" ] for each in managed if each.playlist_id in mine for item in mine[ each.playlist_id ].items }
    dropped = { video for each in managed for video in each.dropped }

    seen = [ record for record in suggestions.everything( store , user_id ) if record[ "homepage" ] ]
    open_ones = [ record for record in seen if suggestions.is_offered( record ) and record[ "video" ] not in watching.played and record[ "video" ] not in held | dropped ]
    known = catalog.videos( record[ "video" ] for record in open_ones )
    # The catalog knows a Short or a live stream the page did not say was one.
    open_ones = [ record for record in open_ones if ( known.get( record[ "video" ] ) or { "kind": KIND_VIDEO } )[ "kind" ] == KIND_VIDEO ]
    open_ones.sort( key=lambda record: taste.score( *_traits( record ) ) , reverse=True )
    homepage = [
        _suggestion( record[ "video" ] , record[ "title" ] , record[ "channel" ] , record[ "duration" ] , ( known.get( record[ "video" ] ) or {} ).get( "published_at" , "" ) , taste.reason( *_traits( record ) ) )
        for record in open_ones[ :MOST ]
    ]
    offered = { each.id for each in homepage }
    picks = [ pick for pick in apply.candidates( store , user_id , watching , now , dropped=dropped ) if pick.video not in offered ][ :MOST ]
    rows = catalog.videos( pick.video for pick in picks )
    uploads = [ _suggestion( pick.video , pick.title , rows[ pick.video ][ "channel_title" ] or "" , pick.duration , rows[ pick.video ][ "published_at" ] , pick.reason ) for pick in picks if pick.video in rows ]
    shown = with_real_titles( request , [ *homepage , *uploads ] )
    return TodayReply(
        homepage=[ shown[ each.id ] for each in homepage ] , uploads=[ shown[ each.id ] for each in uploads ] , homepage_at=max( ( record[ "last_at" ] for record in seen ) , default=None ) , history_fresh=apply.is_fresh( store , user_id , now ) ,
        playlists=[ Target( playlist_id=each.playlist_id , title=mine[ each.playlist_id ].title , main=each.main , homepage=each.rules.homepage , waiting=each.waiting ) for each in managed if each.playlist_id in mine ] ,
        runs=[ run_row( run , mine[ run.playlist_id ].title ) for run in runs.of_person( store , user_id ) if run.playlist_id in mine and ( run.changes or run.refused ) ][ :RUNS ] ,
    )


class AnswerReply( Reply ):
    ok: bool
    added: Annotated[ list[ str ] , Meta( description="With list: the new item's id." ) ] = []
    left: Annotated[ list[ str ] , Meta( description="With list: the items of an earlier day that made room for it, as with POST /api/lists/{name}/items/add (add_to_own_playlist over MCP)." ) ] = []


class AnswerSuggestion( RequestType ):
    video_id: VideoID
    yes: Annotated[ bool , Meta( description="Yes adds it to the playlist right away. No never offers it again." ) ]
    playlist_id: Annotated[ str , Meta( max_length=64 , description="A managed playlist's id. Empty is your main one." ) ] = ""
    list: Annotated[ str , Meta( max_length=100 , description="Instead of playlist_id: one of the app's own playlists, by its id or address, from GET /api/lists (list_own_playlists over MCP)." ) ] = ""
    where: Annotated[ Literal[ "" , "top" , "end" ] , Meta( description="Where in the playlist it goes. Empty: where the app itself puts new videos." ) ] = ""
    added: Annotated[ bool , Meta( description="With yes: it was added to a playlist some other way, so only remember the answer." ) ] = False
    passed: Annotated[ builtins.list[ VideoID ] , Meta( max_length=MOST , description="Suggestions the person saw above this one and left unanswered. They stay on offer, and count a little toward what is not added. Leave it out unless a person looked at them." ) ] = []


def _offered( store: Store , user_id: int , videos: list[ str ] ) -> dict[ str , dict[ str , Any ] ]:
    """Those of the videos that could have been suggested to this person."""
    found = { video: record for video in videos if ( record := suggestions.get( store , user_id , video ) ) is not None }
    subscribed = owned.subscriptions( store , user_id )
    for video , row in Catalog( store ).videos( set( videos ) - set( found ) ).items():
        # The catalog is everyone's here, so only a subscription's video counts.
        if row[ "channel_id" ] in subscribed:
            found[ video ] = { "video": video , "title": row[ "title" ] , "channel": row[ "channel_title" ] or "" , "channel_id": row[ "channel_id" ] , "duration": row[ "duration" ] or 0 }
    return found


@route(
    "POST /api/suggestions/answer" , summary="Answer a suggestion" ,
    tag=TAG , errors=( 404 , 409 ) , description="Yes adds a suggested video right away: to a managed playlist on YouTube, below the pinned ones, or with list to one of your own playlists in the app. No hides it for good. Both teach the ranking what you like (GET /api/suggestions/trends)." ,
    mcp="answer_suggestion" ,
)
def answer_suggestion( request: Request , body: AnswerSuggestion ) -> AnswerReply:
    reply = AnswerReply( ok=True )
    store , user_id = get_store( request ) , actor_from( request ).user.id
    offered = _offered( store , user_id , [ body.video_id , *body.passed ] )
    video = offered.pop( body.video_id , None )
    if video is None:
        raise Refused( 404 , "no such suggestion" )
    if body.yes and body.added:
        pass
    elif body.yes and body.list:
        row = Catalog( store ).videos( [ body.video_id ] ).get( body.video_id )
        item = lists.new_item( body.video_id , "" , video[ "title" ] , video[ "channel" ] , ( row[ "duration" ] if row else 0 ) or video[ "duration" ] or 0 , "" )
        _ , left = change( request , body.list , lambda tx , found: keeping.add_tx( tx , found , [ item ] , body.where ) )
        reply = AnswerReply( ok=True , added=[ item[ "id" ] ] , left=[ each[ "id" ] for each in left ] )
    elif body.yes:
        managed = rules.of_person( store , user_id )
        target = next( ( each for each in managed if each.playlist_id == body.playlist_id or ( not body.playlist_id and each.main ) ) , None )
        if target is None:
            raise Refused( 409 , "that playlist is not managed" if body.playlist_id else "choose a playlist to manage first" )
        try:
            api = of_person( manager_from( request ).control )( store , user_id )
            apply.add_one( store , api , target , body.video_id , video[ "title" ] , { "code": "homepage" if video.get( "homepage" ) else "hand" } , top=body.where != "end" )
        except ( apply.ApplyError , ApiError , *apply.STOPS ) as error:
            raise Refused( 409 , str( error ) ) from None
    suggestions.answer( store , user_id , video , body.yes )
    suggestions.pass_over( store , user_id , offered.values() )
    request.app.state.changes.tell( scope_from( request ) or "" , TOPIC )
    return reply


class TakeBackAnswer( RequestType ):
    video_id: VideoID


@route(
    "POST /api/suggestions/forget" , summary="Take back a no" ,
    tag=TAG , errors=( 404 , ) , description="Forgets your answer to a suggestion, so it can be offered again. A video you said yes to stays in its playlist." ,
    mcp="forget_answer" ,
)
def forget_answer( request: Request , body: TakeBackAnswer ) -> OkReply:
    if not suggestions.take_back( get_store( request ) , actor_from( request ).user.id , body.video_id ):
        raise Refused( 404 , "no such suggestion" )
    request.app.state.changes.tell( scope_from( request ) or "" , TOPIC )
    return OkReply( ok=True )


class Trend( Reply ):
    """One thing the videos you add, or do not add, have in common."""

    api_name: ClassVar[ str ] = "Trend"
    kind: Annotated[ Literal[ "channel" , "word" , "length" ] , Meta( description="What it is about: the channel, a word in the title, or the video's length." ) ]
    value: Annotated[ str , Meta( description="The channel's id, the word, or under_5, 5_to_20, 20_to_60 or over_60 (minutes)." ) ]
    label: Annotated[ str , Meta( description="The channel's name; otherwise the same as value." ) ]
    lean: Annotated[ float , Meta( description="-1 to 1: above 0 is added more often than your usual, below 0 less often." ) ]
    added: Annotated[ int , Meta( description="Videos like this you added." ) ]
    not_added: Annotated[ int , Meta( description="Videos like this you said no to, took out unwatched or passed over." ) ]


class TrendsReply( Reply ):
    added: Annotated[ int , Meta( description="Videos learned from that you added: a yes, or put in by hand." ) ]
    not_added: Annotated[ int , Meta( description="Videos learned from that you did not add." ) ]
    trends: Annotated[ list[ Trend ] , Meta( description="The clearest first, at most 20. Empty until there is enough to go by." ) ]


@route(
    "GET /api/suggestions/trends" , summary="What you tend to add" ,
    tag=TAG , description="Leanings learned from the videos you added to your managed playlists and those you did not. They are trends, not rules: use them to inform a judgment, never to rule a video in or out. In the app they only move suggestions up or down a little, and they fade with time." ,
    mcp="list_trends" , read_only=True ,
)
def list_trends( request: Request ) -> TrendsReply:
    store , user_id = get_store( request ) , actor_from( request ).user.id
    found = apply.watching_of( store , user_id , utc_now() ).taste.trends
    return TrendsReply( added=found.added , not_added=found.not_added , trends=[
        Trend( kind=kind , value=value , label=( found.names.get( value ) or value ) if kind == trends.CHANNEL else value , lean=round( lean , 2 ) , added=tally.added , not_added=tally.not_added )
        for kind , value , lean , tally in found.strongest( TRENDS )
    ] )

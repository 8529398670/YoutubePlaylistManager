// Keeps what tracker.js reports until the app has it. Every report is stored
// first, under "run:<id>", so closing the browser or losing the network only
// delays it.
const BATCH = 50;
// The most that waits while the app cannot be reached; the oldest goes first.
const MAX_WAITING = 2000;
const RETRY = "retry";
// How often the history page and the homepage are read. A read soon after another is skipped.
// The alarm keeps the name it had in older versions, so there is only one.
const READ = "daily";
const READ_MINUTES = 30;
const SOON_MS = 25 * 60 * 1000;
// In English, since its headings are the only dates the page has.
const HISTORY = "https://www.youtube.com/feed/history?hl=en";
const HISTORY_BATCH = 500;
const HOMEPAGE = "https://www.youtube.com/?hl=en";
const HOMEPAGE_BATCH = 200;

// The key to the app stays out of reach of scripts running in web pages.
chrome.storage.local.setAccessLevel( { accessLevel: "TRUSTED_CONTEXTS" } );

// One send at a time.
let turn = Promise.resolve();
function inTurn( work ) {
  const done = turn.then( work );
  turn = done.catch( () => {} );
  return done;
}

async function waiting() {
  const all = await chrome.storage.local.get( null );
  return Object.keys( all ).filter( ( key ) => key.startsWith( "run:" ) ).map( ( key ) => ( { key: key , ...all[ key ] } ) ).sort( ( a , b ) => a.at - b.at );
}

async function keep( report ) {
  const key = "run:" + report.run;
  const before = ( await chrome.storage.local.get( key ) )[ key ];
  if ( before && before.report.seconds > report.seconds ) return;
  await chrome.storage.local.set( { [ key ]: { at: Date.now() , report: report } } );
  const all = await waiting();
  if ( all.length > MAX_WAITING ) await chrome.storage.local.remove( all.slice( 0 , all.length - MAX_WAITING ).map( ( each ) => each.key ) );
}

async function note( problem ) {
  await chrome.storage.local.set( { problem: problem } );
  await chrome.action.setBadgeBackgroundColor( { color: "#b3261e" } );
  await chrome.action.setBadgeText( { text: problem === "refused" ? "!" : "" } );
}

// The app's answer, or null when it could not be reached.
async function ask( app , path , body ) {
  try {
    return await fetch( app.origin + path , {
      method: body ? "POST" : "GET",
      headers: { Authorization: "Bearer " + app.key , ...( body ? { "Content-Type": "application/json" } : {} ) },
      body: body ? JSON.stringify( body ) : undefined,
      credentials: "omit",
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout( 20000 ),
    } );
  } catch ( error ) {
    return null;
  }
}

async function send() {
  const { app } = await chrome.storage.local.get( "app" );
  if ( app && await sendReports( app ) && await sendHistory( app ) && await sendHomepage( app ) ) await chrome.alarms.clear( RETRY );
}

// Says why the app took nothing, and tries again in a minute.
async function later( reply ) {
  await note( reply && ( reply.status === 401 || reply.status === 403 ) ? "refused" : "unreachable" );
  await chrome.alarms.create( RETRY , { delayInMinutes: 1 } );
  return false;
}

// What the history page said, by day: { "2026-12-31": [ video , ... ] }.
async function sendHistory( app ) {
  for ( ;; ) {
    const { pages } = await chrome.storage.local.get( "pages" );
    const batch = Object.values( pages || {} ).flat().slice( 0 , HISTORY_BATCH );
    if ( batch.length === 0 ) return sendComplete( app );
    const reply = await ask( app , "/api/watched/history" , { videos: batch } );
    if ( !reply || !( reply.ok || reply.status === 400 ) ) return later( reply );
    let left = batch.length;
    for ( const day of Object.keys( pages ) ) {
      const gone = Math.min( left , pages[ day ].length );
      pages[ day ].splice( 0 , gone );
      left -= gone;
      if ( pages[ day ].length === 0 ) delete pages[ day ];
    }
    await chrome.storage.local.set( { pages: pages } );
    await note( "" );
  }
}

// The videos last seen on the homepage. The next read replaces what waits here.
async function sendHomepage( app ) {
  const { homepage } = await chrome.storage.local.get( "homepage" );
  if ( !homepage || homepage.length === 0 ) return true;
  const reply = await ask( app , "/api/suggestions/homepage" , { videos: homepage } );
  // 404: an app too old to know about the homepage.
  if ( !reply || !( reply.ok || reply.status === 400 || reply.status === 404 ) ) return later( reply );
  await chrome.storage.local.remove( "homepage" );
  await note( "" );
  return true;
}

// Once the app has every day before this one, it is told so.
async function sendComplete( app ) {
  const { newlyComplete } = await chrome.storage.local.get( "newlyComplete" );
  if ( !newlyComplete ) return true;
  const reply = await ask( app , "/api/watched/history" , { videos: [] , complete_to: newlyComplete } );
  if ( !reply || !( reply.ok || reply.status === 400 ) ) return later( reply );
  await chrome.storage.local.remove( "newlyComplete" );
  if ( reply.ok ) await chrome.storage.local.set( { completeTo: newlyComplete } );
  return true;
}

// Asks the app how far back its history has no gaps: a Takeout import moves
// that, and deleting the history there undoes it.
async function learnComplete() {
  const { app } = await chrome.storage.local.get( "app" );
  const reply = app ? await ask( app , "/api/watched" ) : null;
  if ( reply && reply.ok ) await chrome.storage.local.set( { completeTo: ( await reply.json() ).history_complete_to || "" } );
}

// Everything from the page's top back to a complete day was read, so now
// every day before the page's "Today" is complete.
async function markComplete( openedAt ) {
  const { paused } = await chrome.storage.local.get( "paused" );
  if ( paused ) return;
  await chrome.storage.local.set( { newlyComplete: dateText( new Date( openedAt ) ) , gap: "" } );
  await send();
}

async function sendReports( app ) {
  for ( ;; ) {
    const batch = ( await waiting() ).slice( 0 , BATCH );
    if ( batch.length === 0 ) return true;
    const reply = await ask( app , "/api/watched" , { reports: batch.map( ( each ) => each.report ) } );
    // 400: the app will never take these, so they must not hold up the rest.
    if ( reply && ( reply.ok || reply.status === 400 ) ) {
      // Not one that has grown since it was sent.
      const now = await chrome.storage.local.get( batch.map( ( each ) => each.key ) );
      await chrome.storage.local.remove( batch.filter( ( each ) => now[ each.key ] && now[ each.key ].at === each.at ).map( ( each ) => each.key ) );
      await note( "" );
      if ( reply.ok ) await chrome.storage.local.set( { sentAt: Date.now() } );
      continue;
    }
    return later( reply );
  }
}

// How far one video was watched, 0 to 100, or 0 for "cannot tell". The link's
// own time is exact. The bar is never drawn shorter than 10, so a bar of 10
// with no time says nothing.
function percentOf( row ) {
  if ( row.at !== null && row.length > 0 ) return Math.min( 100 , Math.round( 100 * row.at / row.length ) );
  return row.bar > 10 && row.bar <= 100 ? row.bar : 0;
}

function dateText( date ) {
  return [ date.getFullYear() , String( date.getMonth() + 1 ).padStart( 2 , "0" ) , String( date.getDate() ).padStart( 2 , "0" ) ].join( "-" );
}

// The day a heading on the page means: "Today", "Yesterday", "Tuesday",
// "Dec 8" (or "8 Dec"), "Dec 8, 2024". "" for anything else.
function dayOf( label , now ) {
  const back = ( days ) => new Date( now.getFullYear() , now.getMonth() , now.getDate() - days );
  const text = ( label || "" ).trim();
  if ( text === "Today" ) return dateText( now );
  if ( text === "Yesterday" ) return dateText( back( 1 ) );
  for ( let days = 1; days <= 7; days += 1 ) {
    if ( back( days ).toLocaleDateString( "en-US" , { weekday: "long" } ) === text ) return dateText( back( days ) );
  }
  const found = text.match( /^([A-Z][a-z]{2})[a-z]* (\d{1,2})(?:, (\d{4}))?$/ );
  const other = text.match( /^(\d{1,2}) ([A-Z][a-z]{2})[a-z]*(?: (\d{4}))?$/ );
  const [ name , date , year ] = found ? found.slice( 1 ) : other ? [ other[ 2 ] , other[ 1 ] , other[ 3 ] ] : [ "" ];
  const month = [ "Jan" , "Feb" , "Mar" , "Apr" , "May" , "Jun" , "Jul" , "Aug" , "Sep" , "Oct" , "Nov" , "Dec" ].indexOf( name );
  if ( month < 0 ) return "";
  const day = new Date( Number( year || now.getFullYear() ) , month , Number( date ) );
  // Without a year it is the last time that date came round.
  if ( !year && day > now ) day.setFullYear( day.getFullYear() - 1 );
  return dateText( day );
}

// Keeps rows, in the order of the page, until the app has them. openedAt is
// when the page was made, which its "Today" means. dated is false if the page's
// headings could not be read as dates; then only progress is kept. joined is
// true if the rows go back past the day the app's history is complete to.
async function saveHistory( rows , openedAt ) {
  const { paused , pages , completeTo } = await chrome.storage.local.get( [ "paused" , "pages" , "completeTo" ] );
  if ( paused ) return { dated: true , joined: false };
  const now = new Date( openedAt );
  const read = {};
  for ( const row of rows ) {
    if ( !/^[A-Za-z0-9_-]{1,20}$/.test( row.video_id || "" ) ) continue;
    const day = dayOf( row.label , now );
    const percent = percentOf( row );
    if ( !day && percent === 0 ) continue;
    read[ day ] = read[ day ] || new Map();
    if ( read[ day ].has( row.video_id ) ) continue;
    read[ day ].set( row.video_id , {
      video_id: row.video_id , day: day , percent: percent , duration: row.length || 0 , kind: row.kind || "" ,
      title: ( row.title || "" ).slice( 0 , 200 ) , channel: ( row.channel || "" ).slice( 0 , 200 ) ,
      channel_id: /^UC[A-Za-z0-9_-]{1,60}$/.test( row.channel_id || "" ) ? row.channel_id : "" ,
    } );
  }
  const all = pages || {};
  for ( const [ day , videos ] of Object.entries( read ) ) {
    // This read can be a shorter part of the day than one still waiting.
    all[ day ] = [ ...videos.values() , ...( all[ day ] || [] ).filter( ( each ) => !videos.has( each.video_id ) ) ];
  }
  await chrome.storage.local.set( { pages: all } );
  await send();
  const days = Object.keys( read ).filter( Boolean );
  return { dated: days.length > 0 || rows.length === 0 , joined: Boolean( completeTo ) && days.some( ( day ) => day < completeTo ) };
}

// The JSON object that starts at text[ from ].
function objectAt( text , from ) {
  let depth = 0;
  let quoted = false;
  for ( let n = from; n < text.length; n += 1 ) {
    const c = text[ n ];
    if ( quoted ) {
      if ( c === "\\" ) n += 1;
      else if ( c === '"' ) quoted = false;
    } else if ( c === '"' ) quoted = true;
    else if ( c === "{" ) depth += 1;
    else if ( c === "}" ) {
      depth -= 1;
      if ( depth === 0 ) return JSON.parse( text.slice( from , n + 1 ) );
    }
  }
  return null;
}

// The first value called name, anywhere inside.
function find( thing , name ) {
  if ( !thing || typeof thing !== "object" ) return undefined;
  if ( Object.hasOwn( thing , name ) ) return thing[ name ];
  for ( const value of Object.values( thing ) ) {
    const found = find( value , name );
    if ( found !== undefined ) return found;
  }
  return undefined;
}

function wordsOf( text ) {
  return text ? text.simpleText || ( text.runs || [] ).map( ( run ) => run.text ).join( "" ) : "";
}

// "1:02:03" is 3723, and "LIVE" is nothing.
function secondsOf( clock ) {
  return /^\d+(:\d{2}){1,2}$/.test( clock || "" ) ? clock.split( ":" ).reduce( ( all , part ) => all * 60 + Number( part ) , 0 ) : 0;
}

// The three ways the page describes a video: most are a lockup, Shorts are in
// a shelf, and a few still come the old way.
function lockupRow( item ) {
  const bar = find( item , "startPercent" );
  const at = find( item , "startTimeSeconds" );
  const lines = find( item.metadata , "metadataRows" ) || [];
  const first = lines.flatMap( ( line ) => line.metadataParts || [] )[ 0 ];
  return {
    video_id: item.contentId , bar: typeof bar === "number" ? bar : 0 , at: typeof at === "number" ? at : null ,
    length: secondsOf( ( find( item.contentImage , "thumbnailBadgeViewModel" ) || {} ).text ) , kind: "video" ,
    title: ( find( item.metadata , "title" ) || {} ).content , channel: ( ( first || {} ).text || {} ).content , channel_id: find( item.metadata , "browseId" ) ,
  };
}

function shortRow( item ) {
  return { video_id: find( item.onTap , "videoId" ) , bar: 0 , at: null , length: 0 , kind: "short" , title: ( find( item.overlayMetadata , "primaryText" ) || {} ).content };
}

function oldRow( item ) {
  return {
    video_id: item.videoId , bar: find( item.thumbnailOverlays , "percentDurationWatched" ) || 0 , at: null ,
    length: secondsOf( wordsOf( item.lengthText ) ) , kind: find( item.navigationEndpoint , "reelWatchEndpoint" ) ? "short" : "video" ,
    title: wordsOf( item.title ) , channel: wordsOf( item.ownerText ) , channel_id: find( item.ownerText , "browseId" ) ,
  };
}

// The videos in the history page's source, which holds about the last week: a
// section for each day, under its heading.
function rowsIn( html ) {
  const rows = [];
  for ( const match of html.matchAll( /"itemSectionRenderer"\s*:\s*(?=\{)/g ) ) {
    let section = null;
    try {
      section = objectAt( html , match.index + match[ 0 ].length );
    } catch ( error ) {
      section = null;
    }
    if ( !section ) continue;
    const label = wordsOf( ( find( section.header , "itemSectionHeaderRenderer" ) || {} ).title );
    for ( const item of section.contents || [] ) {
      const found = item.lockupViewModel ? [ lockupRow( item.lockupViewModel ) ] : item.videoRenderer ? [ oldRow( item.videoRenderer ) ]
        : ( ( item.reelShelfRenderer || {} ).items || [] ).filter( ( each ) => each.shortsLockupViewModel ).map( ( each ) => shortRow( each.shortsLockupViewModel ) );
      found.forEach( ( row ) => rows.push( { ...row , label: label } ) );
    }
  }
  return rows;
}

// The videos in the homepage's source, in the order of the page. Shorts come in
// shelves of their own, ads in slots, and neither is read. A live stream or a
// premiere has no length, and a mix or a playlist is not a video.
function homepageIn( html ) {
  const videos = new Map();
  for ( const match of html.matchAll( /"richItemRenderer"\s*:\s*(?=\{)/g ) ) {
    let item = null;
    try {
      item = objectAt( html , match.index + match[ 0 ].length );
    } catch ( error ) {
      item = null;
    }
    const content = ( item || {} ).content || {};
    const lockup = content.lockupViewModel;
    const row = lockup && lockup.contentType === "LOCKUP_CONTENT_TYPE_VIDEO" ? lockupRow( lockup ) : content.videoRenderer ? oldRow( content.videoRenderer ) : null;
    if ( !row || row.kind !== "video" || row.length === 0 || !/^[A-Za-z0-9_-]{1,20}$/.test( row.video_id || "" ) || videos.has( row.video_id ) ) continue;
    videos.set( row.video_id , {
      video_id: row.video_id , title: ( row.title || "" ).slice( 0 , 300 ) , channel: ( row.channel || "" ).slice( 0 , 300 ) ,
      channel_id: /^UC[A-Za-z0-9_-]{1,60}$/.test( row.channel_id || "" ) ? row.channel_id : "" , duration: row.length ,
    } );
  }
  return [ ...videos.values() ].slice( 0 , HOMEPAGE_BATCH );
}

async function readHomepage() {
  let problem = "";
  try {
    const reply = await fetch( HOMEPAGE , { credentials: "include" , cache: "no-store" , signal: AbortSignal.timeout( 60000 ) } );
    const html = await reply.text();
    const videos = homepageIn( html );
    // Signed out, it is nobody's homepage.
    if ( !/"LOGGED_IN"\s*:\s*true/.test( html ) ) problem = "signed-out";
    else if ( videos.length === 0 ) problem = "empty";
    else {
      const { paused } = await chrome.storage.local.get( "paused" );
      if ( paused ) return;
      await chrome.storage.local.set( { homepage: videos } );
      await send();
    }
  } catch ( error ) {
    problem = "failed";
  }
  await chrome.storage.local.set( { homepageProblem: problem , ...( problem ? {} : { homepageAt: Date.now() } ) } );
}

// Reads the history page the way the browser would open it, without a tab.
async function readHistory() {
  let problem = "";
  const openedAt = Date.now();
  try {
    const reply = await fetch( HISTORY , { credentials: "include" , cache: "no-store" , signal: AbortSignal.timeout( 60000 ) } );
    const html = await reply.text();
    const rows = rowsIn( html );
    if ( rows.length > 0 ) {
      await learnComplete();
      const { dated , joined } = await saveHistory( rows , openedAt );
      problem = dated ? "" : "dates";
      const { completeTo } = await chrome.storage.local.get( "completeTo" );
      if ( joined ) await markComplete( openedAt );
      else if ( dated ) await chrome.storage.local.set( { gap: completeTo || "" } );
    } else problem = /"LOGGED_IN"\s*:\s*true/.test( html ) ? "empty" : "signed-out";
  } catch ( error ) {
    problem = "failed";
  }
  await chrome.storage.local.set( { historyProblem: problem , ...( problem ? {} : { historyAt: Date.now() } ) } );
}

async function readSometimes() {
  const { app , paused , noDaily , noHomepage , historyTriedAt , homepageTriedAt } = await chrome.storage.local.get( [ "app" , "paused" , "noDaily" , "noHomepage" , "historyTriedAt" , "homepageTriedAt" ] );
  if ( !app || paused ) return;
  const due = ( triedAt ) => Date.now() - ( triedAt || 0 ) >= SOON_MS;
  // The history first, so the app knows what was watched before it suggests.
  if ( !noDaily && due( historyTriedAt ) ) {
    await chrome.storage.local.set( { historyTriedAt: Date.now() } );
    await readHistory();
  }
  if ( !noHomepage && due( homepageTriedAt ) ) {
    await chrome.storage.local.set( { homepageTriedAt: Date.now() } );
    await readHomepage();
  }
}

// Opens the history page in front, where it can scroll, and starts history.js.
async function importHistory() {
  await learnComplete();
  const tab = await chrome.tabs.create( { url: HISTORY , active: true } );
  for ( let tries = 0; tries < 60; tries += 1 ) {
    await new Promise( ( done ) => setTimeout( done , 500 ) );
    try {
      if ( await chrome.tabs.sendMessage( tab.id , { type: "import" } ) ) return;
    } catch ( error ) {
      // The page is not there yet.
    }
  }
}

// The code from the app's Connections screen: its address, then #, then a key.
function readCode( code ) {
  try {
    const url = new URL( code.trim() );
    const key = url.hash.slice( 1 );
    return /^https?:$/.test( url.protocol ) && key ? { origin: url.origin , key: key } : null;
  } catch ( error ) {
    return null;
  }
}

async function connect( code ) {
  const app = readCode( code );
  if ( !app ) return "code";
  const reply = await ask( app , "/api/watched" );
  if ( !reply ) return "unreachable";
  if ( !reply.ok ) return "refused";
  await chrome.storage.local.set( { app: app } );
  await note( "" );
  await tellMenu();
  inTurn( send );
  inTurn( readSometimes );
  return "";
}

async function state() {
  const { app , paused , problem , sentAt , noDaily , historyAt , historyProblem , pages , gap , noHomepage , homepageAt , homepageProblem , noMenu } = await chrome.storage.local.get( [ "app" , "paused" , "problem" , "sentAt" , "noDaily" , "historyAt" , "historyProblem" , "pages" , "gap" , "noHomepage" , "homepageAt" , "homepageProblem" , "noMenu" ] );
  return { origin: app ? app.origin : "" , paused: Boolean( paused ) , problem: problem || "" , sentAt: sentAt || 0 , waiting: ( await waiting() ).length + Object.values( pages || {} ).flat().length ,
    daily: !noDaily , historyAt: historyAt || 0 , historyProblem: historyProblem || "" , gap: gap || "" ,
    homepage: !noHomepage , homepageAt: homepageAt || 0 , homepageProblem: homepageProblem || "" , menu: !noMenu };
}

// Answers whether tracking is paused, so the page forgets what it has so far.
async function watched( report ) {
  const { paused } = await chrome.storage.local.get( "paused" );
  if ( paused ) return { paused: true };
  await keep( report );
  await inTurn( send );
  return { paused: false };
}

// ---- The menu on youtube.com (menu.js) ----

const VIDEO_ID = /^[A-Za-z0-9_-]{11}$/;
const PLACES = [ "top" , "sorted" , "end" ];
// How long the menu waits to say that YouTube has made a change.
const SETTLE_TRIES = 12;
const SETTLE_MS = 1000;

class Problem extends Error {}

// The app's answer to one request of the menu, or a Problem in words.
async function menuAsk( path , body ) {
  const { app } = await chrome.storage.local.get( "app" );
  if ( !app ) throw new Problem( "Connect the extension to the app first: click its icon in the toolbar." );
  const reply = await ask( app , path , body );
  if ( !reply ) throw new Problem( "The app could not be reached." );
  const said = await reply.json().catch( () => ( {} ) );
  if ( reply.ok ) return said;
  if ( reply.status === 401 ) throw new Problem( "The app did not accept this connection. Connect the extension again." );
  if ( reply.status === 404 && !said.error ) throw new Problem( "The app is too old for this. Update it first." );
  throw new Problem( said.error ? "The app said: " + said.error + "." : "The app could not do that." );
}

const wait = ( ms ) => new Promise( ( done ) => setTimeout( done , ms ) );

// Changes on YouTube are made in the background: waits for one to be over.
async function settled( edit ) {
  if ( !edit ) return { same: true };
  let now = edit;
  for ( let tries = 0; now.state === "waiting" && !now.error && tries < SETTLE_TRIES; tries += 1 ) {
    await wait( SETTLE_MS );
    now = ( await menuAsk( "/api/edits/" + encodeURIComponent( edit.id ) ) ).edit;
  }
  if ( now.state === "waiting" ) return { later: true };
  const refused = now.changes.find( ( each ) => each.state === "refused" );
  if ( refused ) throw new Problem( "YouTube refused it: " + refused.error + "." );
  return now.made > 0 ? { undo: now.can_undo ? { edit: now.id } : null } : { same: true };
}

function checkedVideo( video ) {
  if ( !video || !VIDEO_ID.test( video.id || "" ) ) throw new Problem( "That is not a video." );
  return { id: video.id , title: String( video.title || "" ) , channel: String( video.channel || "" ) };
}

const listPath = ( on , list , act ) => ( on === "app" ? "/api/lists/" : "/api/playlists/" ) + encodeURIComponent( list ) + act;

async function menuOpen( message ) {
  const { id } = checkedVideo( { id: message.video_id } );
  const { where } = await chrome.storage.local.get( "where" );
  return { ...await menuAsk( "/api/videos/" + id + "/playlists" ) , where: PLACES.includes( where ) ? where : "top" };
}

async function addToOwn( list , video , where ) {
  // The app asks YouTube for the title, which is surer than the page's; the
  // page's is for when it cannot.
  const status = await menuAsk( "/api/videos/" + video.id + "/playlists" );
  const item = { link: video.id , ...( status.youtube ? {} : { title: video.title.slice( 0 , 300 ) , channel: video.channel.slice( 0 , 300 ) } ) };
  const made = await menuAsk( listPath( "app" , list , "/items/add" ) , { videos: [ item ] , where: where } );
  return { undo: { list: list , added: made.added , left: made.left } };
}

async function menuAdd( message ) {
  const video = checkedVideo( message.video );
  const where = PLACES.includes( message.where ) ? message.where : "end";
  if ( message.on === "app" ) return addToOwn( message.list , video , where );
  return settled( ( await menuAsk( listPath( "youtube" , message.list , "/videos/add" ) , { videos: [ video.id ] , where: where } ) ).edit );
}

// Moves the video to either end of a playlist it is in, or takes it out.
async function menuChange( message ) {
  const own = message.on === "app";
  const entries = message.entries;
  if ( message.what === "remove" ) {
    if ( !own ) return settled( ( await menuAsk( listPath( "youtube" , message.list , "/videos/remove" ) , { entries: entries } ) ).edit );
    await menuAsk( listPath( "app" , message.list , "/items/remove" ) , { items: entries } );
    return { undo: { list: message.list , added: [] , left: entries } };
  }
  const after = message.what === "end" ? message.last : "";
  // It is the last one already.
  if ( entries.includes( after ) ) return { same: true };
  if ( !own ) return settled( ( await menuAsk( listPath( "youtube" , message.list , "/videos/move" ) , { entries: entries , after: after } ) ).edit );
  await menuAsk( listPath( "app" , message.list , "/items/move" ) , { items: entries , after: after } );
  return {};
}

async function menuNew( message ) {
  const video = checkedVideo( message.video );
  const title = String( message.title || "" ).trim().slice( 0 , 150 );
  // Undoing this would delete a playlist, which a key may not do on YouTube.
  if ( message.on !== "app" ) return { ...await settled( ( await menuAsk( "/api/playlists" , { title: title , videos: [ video.id ] } ) ).edit ) , undo: null };
  const made = await menuAsk( "/api/lists" , { name: title } );
  await addToOwn( made.playlist.id , video , "end" );
  return {};
}

async function menuUndo( { undo } ) {
  if ( undo.edit ) return settled( ( await menuAsk( "/api/edits/" + encodeURIComponent( undo.edit ) + "/undo" , {} ) ).edit );
  if ( undo.added.length > 0 ) await menuAsk( listPath( "app" , undo.list , "/items/remove" ) , { items: undo.added } );
  if ( undo.left.length > 0 ) await menuAsk( listPath( "app" , undo.list , "/items/restore" ) , { items: undo.left } );
  return {};
}

async function menuTaste( message ) {
  const video = checkedVideo( message.video );
  await menuAsk( "/api/taste/" + video.id , { say: message.say === "less" ? "less" : "more" , title: video.title.slice( 0 , 300 ) , channel: video.channel.slice( 0 , 300 ) } );
  return {};
}

async function menuLike( message ) {
  const video = checkedVideo( message.video );
  return settled( ( await menuAsk( "/api/youtube/rate" , { videos: [ video.id ] , rating: "like" , title: video.title.slice( 0 , 200 ) } ) ).edit );
}

async function menuOn() {
  const { app , noMenu } = await chrome.storage.local.get( [ "app" , "noMenu" ] );
  return { on: Boolean( app ) && !noMenu };
}

// Tells the YouTube tabs that are open whether the menu is wanted.
async function tellMenu() {
  const now = await menuOn();
  for ( const tab of await chrome.tabs.query( { url: chrome.runtime.getManifest().content_scripts[ 0 ].matches } ) ) {
    chrome.tabs.sendMessage( tab.id , { type: "menu" , ...now } ).catch( () => {} );
  }
}

// A Problem as words the menu can show.
const inWords = ( work ) => async ( message ) => {
  try {
    return await work( message );
  } catch ( error ) {
    return { problem: error instanceof Problem ? error.message : "That did not work. Try again." };
  }
};

const MENU_ANSWERS = {
  menu: menuOn,
  "menu-open": inWords( menuOpen ),
  "menu-add": inWords( menuAdd ),
  "menu-change": inWords( menuChange ),
  "menu-new": inWords( menuNew ),
  "menu-undo": inWords( menuUndo ),
  "menu-taste": inWords( menuTaste ),
  "menu-like": inWords( menuLike ),
  "menu-where": ( message ) => PLACES.includes( message.where ) && chrome.storage.local.set( { where: message.where } ),
};

const ANSWERS = {
  ...MENU_ANSWERS,
  "menu-switch": async ( message ) => {
    await chrome.storage.local.set( { noMenu: !message.on } );
    await tellMenu();
  },
  watched: ( message ) => watched( message.report ),
  history: ( message ) => inTurn( () => saveHistory( message.rows , message.openedAt ) ),
  complete: ( message ) => inTurn( () => markComplete( message.openedAt ) ),
  import: () => importHistory(),
  daily: async ( message ) => {
    await chrome.storage.local.set( { noDaily: !message.on } );
    inTurn( readSometimes );
  },
  homepage: async ( message ) => {
    await chrome.storage.local.set( { noHomepage: !message.on } );
    // What waits was read before it was switched off.
    if ( !message.on ) await chrome.storage.local.remove( "homepage" );
    inTurn( readSometimes );
  },
  state: () => state(),
  connect: ( message ) => connect( message.code ),
  disconnect: () => inTurn( async () => { await chrome.storage.local.clear(); await note( "" ); await tellMenu(); } ),
  pause: ( message ) => chrome.storage.local.set( { paused: message.on } ),
};

chrome.runtime.onMessage.addListener( ( message , sender , answer ) => {
  // The scripts in a web page may report what it plays and what its history
  // says, and do what the menu there offers, and nothing else.
  const fromPage = [ "watched" , "history" , "complete" , ...Object.keys( MENU_ANSWERS ) ];
  const own = ( sender.url || "" ).startsWith( chrome.runtime.getURL( "" ) );
  if ( sender.id !== chrome.runtime.id || !Object.hasOwn( ANSWERS , message.type ) || ( !own && !fromPage.includes( message.type ) ) ) return false;
  Promise.resolve( ANSWERS[ message.type ]( message ) ).then( ( result ) => answer( result ?? null ) , () => answer( null ) );
  return true;
} );
// Chrome runs the scripts for youtube.com only in pages opened after the extension was
// installed or updated, so the YouTube tabs already open are given it here.
chrome.runtime.onInstalled.addListener( async () => {
  const [ script ] = chrome.runtime.getManifest().content_scripts;
  for ( const tab of await chrome.tabs.query( { url: script.matches } ) ) {
    // A tab that is asleep or showing an error cannot take it, and loads again anyway.
    chrome.scripting.executeScript( { target: { tabId: tab.id } , files: script.js } ).catch( () => {} );
  }
} );

chrome.alarms.get( READ ).then( ( found ) => found || chrome.alarms.create( READ , { delayInMinutes: 1 , periodInMinutes: READ_MINUTES } ) );
chrome.alarms.onAlarm.addListener( ( alarm ) => inTurn( alarm.name === READ ? readSometimes : send ) );
chrome.runtime.onStartup.addListener( () => inTurn( send ) );

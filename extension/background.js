// Keeps what tracker.js reports until the app has it. Every report is stored
// first, under "run:<id>", so closing the browser or losing the network only
// delays it.
const BATCH = 50;
// The most that waits while the app cannot be reached; the oldest goes first.
const MAX_WAITING = 2000;
const RETRY = "retry";
// The history page is read once a day; this often the clock is looked at,
// since the browser may be closed when a day is up.
const DAILY = "daily";
const LOOK_MINUTES = 30;
const DAY_MS = 24 * 60 * 60 * 1000;
const HISTORY = "https://www.youtube.com/feed/history";
const ESTIMATES_BATCH = 500;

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
  if ( app && await sendReports( app ) && await sendEstimates( app ) ) await chrome.alarms.clear( RETRY );
}

// Says why the app took nothing, and tries again in a minute.
async function later( reply ) {
  await note( reply && ( reply.status === 401 || reply.status === 403 ) ? "refused" : "unreachable" );
  await chrome.alarms.create( RETRY , { delayInMinutes: 1 } );
  return false;
}

// What the history page said, by video: { id: percent }.
async function sendEstimates( app ) {
  for ( ;; ) {
    const { estimates } = await chrome.storage.local.get( "estimates" );
    const batch = Object.entries( estimates || {} ).slice( 0 , ESTIMATES_BATCH );
    if ( batch.length === 0 ) return true;
    const reply = await ask( app , "/api/watched/history" , { videos: batch.map( ( [ id , percent ] ) => ( { video_id: id , percent: percent } ) ) } );
    if ( !reply || !( reply.ok || reply.status === 400 ) ) return later( reply );
    batch.forEach( ( [ id ] ) => delete estimates[ id ] );
    await chrome.storage.local.set( { estimates: estimates } );
    await note( "" );
  }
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

async function saveHistory( rows ) {
  const { paused , estimates } = await chrome.storage.local.get( [ "paused" , "estimates" ] );
  if ( paused ) return;
  const all = estimates || {};
  for ( const row of rows ) {
    const percent = percentOf( row );
    if ( percent > 0 && /^[A-Za-z0-9_-]{1,20}$/.test( row.video_id || "" ) ) all[ row.video_id ] = Math.max( all[ row.video_id ] || 0 , percent );
  }
  await chrome.storage.local.set( { estimates: all } );
  await send();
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

// The videos in the history page's source, which holds about the last week.
function rowsIn( html ) {
  const rows = [];
  for ( const match of html.matchAll( /"lockupViewModel"\s*:\s*(?=\{)/g ) ) {
    let item = null;
    try {
      item = objectAt( html , match.index + match[ 0 ].length );
    } catch ( error ) {
      item = null;
    }
    const bar = find( item , "startPercent" );
    if ( !item || typeof bar !== "number" ) continue;
    const at = find( item , "startTimeSeconds" );
    const clock = String( ( find( item , "thumbnailBadgeViewModel" ) || {} ).text || "" );
    const length = /^\d+(:\d{2}){1,2}$/.test( clock ) ? clock.split( ":" ).reduce( ( all , part ) => all * 60 + Number( part ) , 0 ) : 0;
    rows.push( { video_id: item.contentId , bar: bar , at: typeof at === "number" ? at : null , length: length } );
  }
  return rows;
}

// Reads the history page the way the browser would open it, without a tab.
async function readHistory() {
  let problem = "";
  try {
    const reply = await fetch( HISTORY , { credentials: "include" , cache: "no-store" , signal: AbortSignal.timeout( 60000 ) } );
    const html = await reply.text();
    const rows = rowsIn( html );
    if ( rows.length > 0 ) await saveHistory( rows );
    else problem = /"LOGGED_IN"\s*:\s*true/.test( html ) ? "empty" : "signed-out";
  } catch ( error ) {
    problem = "failed";
  }
  await chrome.storage.local.set( { historyProblem: problem , ...( problem ? {} : { historyAt: Date.now() } ) } );
}

async function daily() {
  const { app , paused , noDaily , historyTriedAt } = await chrome.storage.local.get( [ "app" , "paused" , "noDaily" , "historyTriedAt" ] );
  if ( !app || paused || noDaily || Date.now() - ( historyTriedAt || 0 ) < DAY_MS ) return;
  await chrome.storage.local.set( { historyTriedAt: Date.now() } );
  await readHistory();
}

// Opens the history page in front, where it can scroll, and starts history.js.
async function importHistory() {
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
  inTurn( send );
  inTurn( daily );
  return "";
}

async function state() {
  const { app , paused , problem , sentAt , noDaily , historyAt , historyProblem , estimates } = await chrome.storage.local.get( [ "app" , "paused" , "problem" , "sentAt" , "noDaily" , "historyAt" , "historyProblem" , "estimates" ] );
  return { origin: app ? app.origin : "" , paused: Boolean( paused ) , problem: problem || "" , sentAt: sentAt || 0 , waiting: ( await waiting() ).length + Object.keys( estimates || {} ).length ,
    daily: !noDaily , historyAt: historyAt || 0 , historyProblem: historyProblem || "" };
}

// Answers whether tracking is paused, so the page forgets what it has so far.
async function watched( report ) {
  const { paused } = await chrome.storage.local.get( "paused" );
  if ( paused ) return { paused: true };
  await keep( report );
  await inTurn( send );
  return { paused: false };
}

const ANSWERS = {
  watched: ( message ) => watched( message.report ),
  history: ( message ) => inTurn( () => saveHistory( message.rows ) ),
  import: () => importHistory(),
  daily: async ( message ) => {
    await chrome.storage.local.set( { noDaily: !message.on } );
    inTurn( daily );
  },
  state: () => state(),
  connect: ( message ) => connect( message.code ),
  disconnect: () => inTurn( async () => { await chrome.storage.local.clear(); await note( "" ); } ),
  pause: ( message ) => chrome.storage.local.set( { paused: message.on } ),
};

chrome.runtime.onMessage.addListener( ( message , sender , answer ) => {
  // A web page's script may report what it plays and what its history says,
  // and nothing else.
  const own = ( sender.url || "" ).startsWith( chrome.runtime.getURL( "" ) );
  if ( sender.id !== chrome.runtime.id || !Object.hasOwn( ANSWERS , message.type ) || ( !own && message.type !== "watched" && message.type !== "history" ) ) return false;
  Promise.resolve( ANSWERS[ message.type ]( message ) ).then( ( result ) => answer( result ?? null ) , () => answer( null ) );
  return true;
} );
// Chrome runs tracker.js only in pages opened after the extension was
// installed or updated, so the YouTube tabs already open are given it here.
chrome.runtime.onInstalled.addListener( async () => {
  const [ script ] = chrome.runtime.getManifest().content_scripts;
  for ( const tab of await chrome.tabs.query( { url: script.matches } ) ) {
    // A tab that is asleep or showing an error cannot take it, and loads again anyway.
    chrome.scripting.executeScript( { target: { tabId: tab.id } , files: script.js } ).catch( () => {} );
  }
} );

chrome.alarms.get( DAILY ).then( ( found ) => found || chrome.alarms.create( DAILY , { delayInMinutes: 1 , periodInMinutes: LOOK_MINUTES } ) );
chrome.alarms.onAlarm.addListener( ( alarm ) => inTurn( alarm.name === DAILY ? daily : send ) );
chrome.runtime.onStartup.addListener( () => inTurn( send ) );

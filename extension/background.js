// Keeps what tracker.js reports until the app has it. Every report is stored
// first, under "run:<id>", so closing the browser or losing the network only
// delays it.
const BATCH = 50;
// The most that waits while the app cannot be reached; the oldest goes first.
const MAX_WAITING = 2000;
const RETRY = "retry";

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
  if ( !app ) return;
  for ( ;; ) {
    const batch = ( await waiting() ).slice( 0 , BATCH );
    if ( batch.length === 0 ) {
      await chrome.alarms.clear( RETRY );
      return;
    }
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
    await note( reply && ( reply.status === 401 || reply.status === 403 ) ? "refused" : "unreachable" );
    await chrome.alarms.create( RETRY , { delayInMinutes: 1 } );
    return;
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
  return "";
}

async function state() {
  const { app , paused , problem , sentAt } = await chrome.storage.local.get( [ "app" , "paused" , "problem" , "sentAt" ] );
  return { origin: app ? app.origin : "" , paused: Boolean( paused ) , problem: problem || "" , sentAt: sentAt || 0 , waiting: ( await waiting() ).length };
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
  state: () => state(),
  connect: ( message ) => connect( message.code ),
  disconnect: () => inTurn( async () => { await chrome.storage.local.clear(); await note( "" ); } ),
  pause: ( message ) => chrome.storage.local.set( { paused: message.on } ),
};

chrome.runtime.onMessage.addListener( ( message , sender , answer ) => {
  // A web page's script may report what it plays and nothing else.
  const own = ( sender.url || "" ).startsWith( chrome.runtime.getURL( "" ) );
  if ( sender.id !== chrome.runtime.id || !Object.hasOwn( ANSWERS , message.type ) || ( !own && message.type !== "watched" ) ) return false;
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

chrome.alarms.onAlarm.addListener( () => inTurn( send ) );
chrome.runtime.onStartup.addListener( () => inTurn( send ) );

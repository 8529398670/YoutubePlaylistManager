const PROBLEMS = {
  code: "That is not a connection code. Copy the whole code from the Connections screen.",
  permission: "The extension needs your permission to reach the app. Press Connect again and allow it.",
  unreachable: "The app could not be reached. What you watch is kept here and sent later.",
  refused: "The app did not accept this connection. Make a new connection code and connect again.",
};
const HISTORY_PROBLEMS = {
  "signed-out": "The history was not read: this browser is not signed in to YouTube.",
  empty: "The history was not read: no videos were found. YouTube may have changed the page.",
  dates: "The history's dates could not be read. Set YouTube's language to English (US)." ,
  failed: "The history was not read: YouTube could not be reached. It is tried again soon.",
};
const HOMEPAGE_PROBLEMS = {
  "signed-out": "The homepage was not read: this browser is not signed in to YouTube.",
  empty: "The homepage was not read: no videos were found. YouTube may have changed the page.",
  failed: "The homepage was not read: YouTube could not be reached. It is tried again soon.",
};
const get = ( id ) => document.getElementById( id );
const tell = ( message ) => chrome.runtime.sendMessage( message );

async function paint() {
  const now = await tell( { type: "state" } );
  get( "connect" ).hidden = now.origin !== "" && now.problem !== "refused";
  get( "connected" ).hidden = now.origin === "";
  get( "where" ).textContent = "Connected to " + now.origin;
  const sent = now.sentAt ? "Last sent " + new Date( now.sentAt ).toLocaleString( [] , { dateStyle: "medium" , timeStyle: "short" } ) + "." : "Nothing sent yet. Play a video on YouTube.";
  get( "sent" ).textContent = sent + ( now.waiting ? " Waiting to be sent: " + now.waiting + "." : "" );
  get( "paused" ).checked = now.paused;
  get( "daily" ).checked = now.daily;
  const gap = now.gap ? " Some days since " + new Date( now.gap + "T00:00" ).toLocaleDateString( [] , { dateStyle: "medium" } ) + " are missing. Press Import history to fill them in." : "";
  get( "history" ).textContent = HISTORY_PROBLEMS[ now.historyProblem ] || ( now.historyAt ? "History last read " + new Date( now.historyAt ).toLocaleString( [] , { dateStyle: "medium" , timeStyle: "short" } ) + "." + gap : "" );
  get( "homepage" ).checked = now.homepage;
  get( "menu" ).checked = now.menu;
  get( "homepage-read" ).textContent = HOMEPAGE_PROBLEMS[ now.homepageProblem ] || ( now.homepageAt ? "Homepage last read " + new Date( now.homepageAt ).toLocaleString( [] , { dateStyle: "medium" , timeStyle: "short" } ) + "." : "" );
  get( "problem" ).textContent = PROBLEMS[ now.problem ] || "";
}

get( "connect" ).addEventListener( "submit" , async ( event ) => {
  event.preventDefault();
  const code = get( "code" ).value.trim();
  let pattern = "";
  try {
    const url = new URL( code );
    // A match pattern has no port; it covers them all.
    if ( /^https?:$/.test( url.protocol ) && url.hostname ) pattern = url.protocol + "//" + url.hostname + "/*";
  } catch ( error ) {
    pattern = "";
  }
  if ( !pattern ) {
    get( "problem" ).textContent = PROBLEMS.code;
    return;
  }
  // Asked for straight from the press, as the browser requires.
  const allowed = await chrome.permissions.request( { origins: [ pattern ] } );
  const problem = allowed ? await tell( { type: "connect" , code: code } ) : "permission";
  if ( problem ) {
    get( "problem" ).textContent = problem === "unreachable" ? "The app could not be reached at that address." : PROBLEMS[ problem ];
    return;
  }
  get( "code" ).value = "";
  await paint();
} );

get( "paused" ).addEventListener( "change" , ( event ) => tell( { type: "pause" , on: event.target.checked } ) );
get( "daily" ).addEventListener( "change" , ( event ) => tell( { type: "daily" , on: event.target.checked } ) );
get( "homepage" ).addEventListener( "change" , ( event ) => tell( { type: "homepage" , on: event.target.checked } ) );
get( "menu" ).addEventListener( "change" , ( event ) => tell( { type: "menu-switch" , on: event.target.checked } ) );
get( "import" ).addEventListener( "click" , () => tell( { type: "import" } ) );
get( "disconnect" ).addEventListener( "click" , async () => {
  await tell( { type: "disconnect" } );
  await paint();
} );

paint();

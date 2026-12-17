// Runs on youtube.com. On the watch history page it reads how far each video
// was watched, from its picture's progress bar and link, and hands that to
// background.js: whatever is on screen when someone visits, or, after Import
// history in the popup, everything, by scrolling to the end.
( () => {
  const LOOK_EVERY_MS = 3000;
  // Scrolling gives up after this long with nothing new while in view.
  const PATIENCE_MS = 30000;
  // The page draws its first videos before its "load more" marker, so the end
  // is only the end once the marker has been gone this long.
  const END_MS = 5000;
  const sent = new Map();
  let importing = false;

  function here() {
    return location.pathname === "/feed/history";
  }

  // "1:02:03" is 3723, and "LIVE" is nothing.
  function secondsOf( text ) {
    const clock = ( text || "" ).trim();
    return /^\d+(:\d{2}){1,2}$/.test( clock ) ? clock.split( ":" ).reduce( ( all , part ) => all * 60 + Number( part ) , 0 ) : 0;
  }

  function read( item ) {
    const bar = item.querySelector( ".ytThumbnailOverlayProgressBarHostWatchedProgressBarSegment" );
    const link = item.querySelector( "a[href*='/watch?']" );
    if ( !bar || !link ) return null;
    const params = new URL( link.href , location.origin ).searchParams;
    const badge = Array.from( item.querySelectorAll( "badge-shape" ) ).map( ( each ) => secondsOf( each.textContent ) ).find( Boolean );
    return { video_id: params.get( "v" ) , bar: parseInt( bar.style.width , 10 ) , at: params.has( "t" ) ? parseInt( params.get( "t" ) , 10 ) : null , length: badge || 0 };
  }

  // Sends what has not been sent yet. False once the extension is gone.
  async function collect() {
    const rows = [];
    document.querySelectorAll( "ytd-browse yt-lockup-view-model" ).forEach( ( item ) => {
      const row = read( item );
      if ( !row ) return;
      const mark = [ row.bar , row.at ].join();
      if ( sent.get( row.video_id ) === mark ) return;
      sent.set( row.video_id , mark );
      rows.push( row );
    } );
    if ( rows.length > 0 ) await chrome.runtime.sendMessage( { type: "history" , rows: rows } );
    return rows.length;
  }

  function box() {
    const words = document.createElement( "span" );
    const button = document.createElement( "button" );
    const holder = document.createElement( "div" );
    holder.setAttribute( "role" , "status" );
    holder.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:99999;max-width:340px;padding:14px 16px;border-radius:10px;background:#0b7a70;color:#fff;font:15px/1.4 system-ui,sans-serif;box-shadow:0 4px 18px rgba(0,0,0,.35)";
    button.type = "button";
    button.style.cssText = "display:block;margin-top:10px;padding:5px 14px;border:0;border-radius:6px;background:#fff;color:#0b4f49;font:inherit;cursor:pointer";
    holder.append( words , button );
    document.body.append( holder );
    return { holder , words , button };
  }

  async function importAll() {
    if ( importing ) return;
    importing = true;
    const { holder , words , button } = box();
    let stopped = false;
    button.textContent = "Stop";
    button.onclick = () => { stopped = true; };
    let newsAt = Date.now();
    let moreAt = Date.now();
    let problem = "";
    try {
      while ( !stopped && here() && Date.now() - newsAt < PATIENCE_MS ) {
        // A page out of view is not drawn, so nothing more loads. Wait for it.
        if ( document.hidden ) newsAt = moreAt = Date.now();
        if ( await collect() > 0 ) newsAt = Date.now();
        words.textContent = "Importing your watch history: " + sent.size + " videos so far. Keep this tab in view.";
        const more = document.querySelector( "ytd-browse ytd-continuation-item-renderer" );
        if ( !more && sent.size > 0 && Date.now() - moreAt > END_MS ) break;
        if ( more ) {
          moreAt = Date.now();
          // Away and back, or a second look at the same place loads nothing.
          window.scrollBy( 0 , -400 );
          more.scrollIntoView();
        }
        await new Promise( ( done ) => setTimeout( done , 700 ) );
      }
      await collect();
    } catch ( error ) {
      problem = "The extension was updated. Reload this page and import again.";
    }
    words.textContent = problem || ( sent.size > 0 ? "Imported " + sent.size + " videos. You can close this tab." : "No videos with progress were found on this page." );
    button.textContent = "Close";
    button.onclick = () => holder.remove();
    importing = false;
  }

  chrome.runtime.onMessage.addListener( ( message , sender , answer ) => {
    // Until the page has a body there is nowhere to show the progress. No
    // answer makes background.js ask again.
    if ( message.type !== "import" || !here() || !document.body ) return false;
    importAll();
    answer( true );
    return false;
  } );

  const timer = setInterval( () => {
    if ( !here() || importing || document.hidden ) return;
    collect().catch( () => clearInterval( timer ) );
  } , LOOK_EVERY_MS );
} )();

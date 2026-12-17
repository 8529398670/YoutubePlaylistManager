// Runs on youtube.com. On the watch history page it reads each day's videos, in
// order, with how far each was watched, and hands them to background.js:
// whatever is on screen when someone visits, or, after Import history in the
// popup, everything, by scrolling back to where the app's history is complete,
// or to the end.
( () => {
  const LOOK_EVERY_MS = 3000;
  // Scrolling gives up after this long with nothing new while in view.
  const PATIENCE_MS = 30000;
  // The page draws its first videos before its "load more" marker, so the end
  // is only the end once the marker has been gone this long.
  const END_MS = 5000;
  // What each day's videos were when they were last sent, by its heading.
  const sent = new Map();
  let openedAt = Date.now();
  let importing = false;
  // Whether what was read goes back to where the app's history is complete.
  let joined = false;
  // While importing, only this many sections at the end can still change.
  const OPEN_SECTIONS = 6;
  const done = new WeakMap();

  function here() {
    return location.pathname === "/feed/history";
  }

  // "1:02:03" is 3723, and "LIVE" is nothing.
  function secondsOf( text ) {
    const clock = ( text || "" ).trim();
    return /^\d+(:\d{2}){1,2}$/.test( clock ) ? clock.split( ":" ).reduce( ( all , part ) => all * 60 + Number( part ) , 0 ) : 0;
  }

  function words( item , where ) {
    const found = item.querySelector( where );
    return found ? found.textContent.trim() : "";
  }

  // A lockup, a Short in a shelf, or a video drawn the old way.
  function read( item ) {
    const link = item.querySelector( "a[href*='/watch?'], a[href*='/shorts/']" );
    if ( !link ) return null;
    const url = new URL( link.href , location.origin );
    const short = url.pathname.startsWith( "/shorts/" );
    const bar = item.querySelector( ".ytThumbnailOverlayProgressBarHostWatchedProgressBarSegment, ytd-thumbnail-overlay-resume-playback-renderer #progress" );
    return {
      video_id: short ? url.pathname.split( "/" )[ 2 ] : url.searchParams.get( "v" ) , kind: short ? "short" : "video" ,
      bar: bar ? parseInt( bar.style.width , 10 ) || 0 : 0 , at: url.searchParams.has( "t" ) ? parseInt( url.searchParams.get( "t" ) , 10 ) : null ,
      length: Array.from( item.querySelectorAll( "badge-shape" ) ).map( ( each ) => secondsOf( each.textContent ) ).find( Boolean ) || 0 ,
      title: words( item , "#video-title" ) || words( item , "h3" ) , channel: short ? words( item , "#channel-name a" ) : words( item , ".ytContentMetadataViewModelMetadataText, #channel-name a" ) ,
    };
  }

  // The days on the page, by heading. A long day can be in two sections.
  function days() {
    const found = new Map();
    document.querySelectorAll( "ytd-browse ytd-item-section-renderer" ).forEach( ( section , at , all ) => {
      // YouTube keeps the pages someone came from, hidden.
      if ( section.offsetParent === null ) return;
      const label = words( section , "ytd-item-section-header-renderer #title" );
      const items = Array.from( section.querySelectorAll( "yt-lockup-view-model, ytm-shorts-lockup-view-model, ytd-video-renderer" ) );
      const known = done.get( section );
      const closed = importing && at < all.length - OPEN_SECTIONS && known && known.count === items.length;
      const rows = closed ? known.rows : items.map( read ).filter( Boolean );
      done.set( section , { count: items.length , rows: rows } );
      if ( label ) found.set( label , [ ...( found.get( label ) || [] ) , ...rows.map( ( row ) => ( { ...row , label: label } ) ) ] );
    } );
    return found;
  }

  // Sends each day that is not as it was last sent, whole, since its order
  // counts. Answers how many videos are new. Fails once the extension is gone.
  async function collect() {
    const rows = [];
    let more = 0;
    days().forEach( ( day , label ) => {
      const mark = JSON.stringify( day );
      const before = sent.get( label ) || { mark: "" , count: 0 };
      if ( before.mark === mark ) return;
      more += Math.max( 0 , day.length - before.count );
      sent.set( label , { mark: mark , count: day.length } );
      rows.push( ...day );
    } );
    if ( rows.length > 0 ) {
      const reply = await chrome.runtime.sendMessage( { type: "history" , rows: rows , openedAt: openedAt } );
      if ( reply && reply.joined ) joined = true;
    }
    return more;
  }

  function count() {
    return Array.from( sent.values() ).reduce( ( all , day ) => all + day.count , 0 );
  }

  function box() {
    const text = document.createElement( "span" );
    const button = document.createElement( "button" );
    const holder = document.createElement( "div" );
    holder.setAttribute( "role" , "status" );
    holder.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:99999;max-width:340px;padding:14px 16px;border-radius:10px;background:#0b7a70;color:#fff;font:15px/1.4 system-ui,sans-serif;box-shadow:0 4px 18px rgba(0,0,0,.35)";
    button.type = "button";
    button.style.cssText = "display:block;margin-top:10px;padding:5px 14px;border:0;border-radius:6px;background:#fff;color:#0b4f49;font:inherit;cursor:pointer";
    holder.append( text , button );
    document.body.append( holder );
    return { holder , text , button };
  }

  async function importAll() {
    if ( importing ) return;
    importing = true;
    const { holder , text , button } = box();
    let stopped = false;
    button.textContent = "Stop";
    button.onclick = () => { stopped = true; };
    let newsAt = Date.now();
    let moreAt = Date.now();
    let problem = "";
    let ended = false;
    // The whole page is sent again, so joined is about this import.
    sent.clear();
    joined = false;
    try {
      while ( !stopped && here() && Date.now() - newsAt < PATIENCE_MS ) {
        // A page out of view is not drawn, so nothing more loads. Wait for it.
        if ( document.hidden ) newsAt = moreAt = Date.now();
        if ( await collect() > 0 ) newsAt = Date.now();
        if ( joined ) break;
        text.textContent = "Importing your watch history: " + count() + " videos so far. Keep this tab in view.";
        const more = document.querySelector( "ytd-browse ytd-continuation-item-renderer" );
        if ( !more && count() > 0 && Date.now() - moreAt > END_MS ) ended = true;
        if ( ended ) break;
        if ( more ) {
          moreAt = Date.now();
          // Away and back, or a second look at the same place loads nothing.
          window.scrollBy( 0 , -400 );
          more.scrollIntoView();
        }
        await new Promise( ( done ) => setTimeout( done , 700 ) );
      }
      await collect();
      if ( !stopped && here() && ( joined || ended ) ) await chrome.runtime.sendMessage( { type: "complete" , openedAt: openedAt } );
    } catch ( error ) {
      problem = "The extension was updated. Reload this page and import again.";
    }
    text.textContent = problem || ( count() > 0 ? "Imported " + count() + " videos" + ( joined ? ", back to where your history was complete" : "" ) + ". You can close this tab." : "No videos were found on this page." );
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

  // YouTube moves between pages without loading them again.
  document.addEventListener( "yt-navigate-finish" , () => {
    openedAt = Date.now();
    sent.clear();
  } );

  const timer = setInterval( () => {
    if ( !here() || importing || document.hidden ) return;
    collect().catch( () => clearInterval( timer ) );
  } , LOOK_EVERY_MS );
} )();

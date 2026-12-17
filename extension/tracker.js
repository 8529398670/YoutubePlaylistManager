// Runs on youtube.com. Works out which parts of a video really play and hands
// them to background.js, which sends them to the app.
//
// A "run" is one playing of one video: everything from when it starts here
// until another video (or a reload) takes over. Each report holds the whole
// run so far, so one that is sent twice, or lost, does no harm.
( () => {
  // A run counts once this much has played. It also throws away the moment
  // when YouTube moves to the next video and its address and its player
  // disagree about which one it is.
  const LEAST_SECONDS = 2;
  const REPORT_EVERY_MS = 15000;
  const MAX_PARTS = 200;

  let run = null;
  // The player's place and the clock at the last look, or null after a jump.
  let last = null;

  // Only the main player: not the previews that play under the mouse, and not
  // an advertisement, which plays in the same element.
  function mainPlayer( video ) {
    if ( !( video instanceof HTMLVideoElement ) ) return null;
    const player = video.closest( "#movie_player, #shorts-player" );
    return player && !player.classList.contains( "ad-showing" ) ? player : null;
  }

  function idIn( address ) {
    let url;
    try {
      url = new URL( address , location.origin );
    } catch ( error ) {
      return "";
    }
    const id = url.pathname === "/watch" ? url.searchParams.get( "v" ) : ( url.pathname.match( /^\/(?:shorts|live)\/([^/]+)/ ) || [] )[ 1 ];
    return /^[A-Za-z0-9_-]{1,20}$/.test( id || "" ) ? id : "";
  }

  // The page's address, or in the small player that stays open while browsing,
  // the link its title carries.
  function videoId( player ) {
    const title = player.querySelector( "a.ytp-title-link[href]" );
    return idIn( location.href ) || ( title ? idIn( title.href ) : "" );
  }

  function titleOf( player ) {
    const title = player.querySelector( "a.ytp-title-link" );
    return title ? title.textContent.trim().slice( 0 , 200 ) : "";
  }

  function today() {
    const now = new Date();
    return [ now.getFullYear() , String( now.getMonth() + 1 ).padStart( 2 , "0" ) , String( now.getDate() ).padStart( 2 , "0" ) ].join( "-" );
  }

  function lengthOf( player , video ) {
    const live = player.querySelector( ".ytp-time-display.ytp-live" );
    return live || !Number.isFinite( video.duration ) ? 0 : video.duration;
  }

  function addPart( parts , start , end ) {
    const open = parts[ parts.length - 1 ];
    if ( open && start >= open[ 0 ] && start <= open[ 1 ] + 0.5 ) {
      open[ 1 ] = Math.max( open[ 1 ] , end );
      return;
    }
    parts.push( [ start , end ] );
    if ( parts.length <= MAX_PARTS ) return;
    // Tidy up: put them in order, join what touches, then close the smallest gap.
    parts.sort( ( a , b ) => a[ 0 ] - b[ 0 ] );
    for ( let n = parts.length - 1; n > 0; n -= 1 ) {
      if ( parts[ n ][ 0 ] <= parts[ n - 1 ][ 1 ] + 0.5 ) join( parts , n );
    }
    while ( parts.length > MAX_PARTS ) {
      let at = 1;
      for ( let n = 2; n < parts.length; n += 1 ) {
        if ( parts[ n ][ 0 ] - parts[ n - 1 ][ 1 ] < parts[ at ][ 0 ] - parts[ at - 1 ][ 1 ] ) at = n;
      }
      join( parts , at );
    }
  }

  function join( parts , n ) {
    parts[ n - 1 ][ 1 ] = Math.max( parts[ n - 1 ][ 1 ] , parts[ n ][ 1 ] );
    parts.splice( n , 1 );
  }

  function report() {
    if ( !run || run.seconds < LEAST_SECONDS || run.seconds === run.reported ) return;
    run.reported = run.seconds;
    run.reportedAt = Date.now();
    const { id , video_id , duration , seconds , parts , day , at , title } = run;
    try {
      chrome.runtime.sendMessage( { type: "watched" , report: { run: id , video_id , duration , seconds , parts , day , at , title } } ).then( ( answer ) => {
        if ( answer && answer.paused && run && run.id === id ) run = null;
      } , () => {} );
    } catch ( error ) {
      // The extension was updated or removed: this page's copy is cut off
      // until a reload.
      stop();
    }
  }

  function look( video ) {
    const player = mainPlayer( video );
    if ( !player ) {
      last = null;
      return;
    }
    const id = videoId( player );
    const duration = lengthOf( player , video );
    if ( !id ) {
      last = null;
      return;
    }
    if ( !run || run.video !== video || run.video_id !== id || Math.abs( run.duration - duration ) > 2 ) {
      report();
      run = { id: crypto.randomUUID() , video: video , video_id: id , duration: duration , seconds: 0 , parts: [] , day: today() , at: Math.floor( Date.now() / 1000 ) , title: "" , reported: 0 , reportedAt: Date.now() };
      // The first look comes a moment after the start, which counts too.
      last = duration > 0 && video.currentTime < 1 ? { place: 0 , at: performance.now() } : null;
    }
    run.duration = duration;
    // The player can still carry the last video's title for a moment.
    if ( run.seconds >= LEAST_SECONDS ) run.title = titleOf( player ) || run.title;
    const now = { place: video.currentTime , at: performance.now() };
    if ( last ) {
      const played = now.place - last.place;
      // More than could have played since the last look is a jump.
      const most = ( now.at - last.at ) / 1000 * video.playbackRate + 1;
      if ( played > 0 && played <= most ) {
        run.seconds += played;
        addPart( run.parts , last.place , now.place );
      }
    }
    last = video.seeking ? null : now;
    if ( Date.now() - run.reportedAt >= REPORT_EVERY_MS ) report();
  }

  function onTime( event ) {
    look( event.target );
  }

  function onStop( event ) {
    if ( !mainPlayer( event.target ) ) return;
    look( event.target );
    last = null;
    report();
  }

  function onJump( event ) {
    if ( run && event.target === run.video ) last = null;
  }

  function onLeave() {
    report();
  }

  function onHide() {
    if ( document.hidden ) report();
  }

  // Media events do not bubble, but a listener on the document still sees
  // them on their way down, whichever player YouTube makes.
  const heard = [
    [ "timeupdate" , onTime ] , [ "pause" , onStop ] , [ "ended" , onStop ] ,
    [ "seeking" , onJump ] , [ "emptied" , onJump ] , [ "visibilitychange" , onHide ] ,
  ];
  function stop() {
    heard.forEach( ( [ name , listener ] ) => document.removeEventListener( name , listener , true ) );
    window.removeEventListener( "pagehide" , onLeave );
  }
  heard.forEach( ( [ name , listener ] ) => document.addEventListener( name , listener , true ) );
  window.addEventListener( "pagehide" , onLeave );
} )();

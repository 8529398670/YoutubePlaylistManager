// Runs on youtube.com. A right click on a video or a Short opens a menu that
// adds it to a playlist. With Shift held, the browser's own menu opens.
//
// It is drawn in a closed shadow root, out of reach of the page's styles and
// scripts, and only real presses count. Everything it does goes through
// background.js, which alone knows the app and its key.
( () => {
  // What plays over a thumbnail under the mouse. It has no title of its own.
  const PREVIEW = "ytd-video-preview";
  // A video in a grid, a list, a shelf or a side bar.
  const CARDS = [
    "yt-lockup-view-model" , "ytd-rich-item-renderer" , "ytd-rich-grid-media" , "ytd-video-renderer" , "ytd-compact-video-renderer" , "ytd-grid-video-renderer",
    "ytd-playlist-video-renderer" , "ytd-playlist-panel-video-renderer" , "ytd-reel-item-renderer" , PREVIEW , "ytm-shorts-lockup-view-model",
    "ytm-video-with-context-renderer" , "ytm-compact-video-renderer" , "ytm-rich-item-renderer" , "ytm-playlist-video-renderer",
  ].join( "," );
  const TITLES = "#video-title, .ytLockupMetadataViewModelTitle, .shortsLockupViewModelHostMetadataTitle, .media-item-headline, h3";
  const CHANNELS = "ytd-channel-name a, a[href^='/@'], a[href^='/channel/']";
  // What keeps the browser's menu.
  const OWN_MENU = "input, textarea, select, [contenteditable], a[href], ytd-comments, ytd-engagement-panel-section-list-renderer";
  const PLACES = [ [ "top" , "Top" ] , [ "sorted" , "Sorted" ] , [ "end" , "Bottom" ] ];
  const ORDERS = {
    published: { asc: "oldest first" , desc: "newest first" },
    title: { asc: "A to Z" , desc: "Z to A" },
    duration: { asc: "shortest first" , desc: "longest first" },
    channel: { asc: "by channel, A to Z" , desc: "by channel, Z to A" },
    added: { asc: "last added at the bottom" , desc: "last added at the top" },
  };
  const WENT = { top: "at the top" , end: "at the bottom" };
  // With more playlists than this, there is a field to find one.
  const MANY = 8;
  const TOAST_MS = 9000;
  const SCROLL_SLACK = 80;

  const CSS = `
    :host { all: initial; }
    * { box-sizing: border-box; }
    .menu, .toast { position: fixed; z-index: 2147483647; font: 14px/1.4 Roboto, Arial, sans-serif; color: #0f0f0f; background: #fff; border: 1px solid #0002; border-radius: 12px; box-shadow: 0 4px 32px #0003; }
    .menu { width: 320px; max-width: calc( 100vw - 16px ); max-height: calc( 100vh - 16px ); display: flex; flex-direction: column; padding: 8px 0; overflow-y: auto; }
    .title { padding: 4px 16px 8px; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; flex: none; }
    .list { overflow-y: auto; min-height: 96px; max-height: 300px; flex: 0 1 auto; }
    .heading, .note, .hint { color: #606060; font-size: 12px; }
    .heading { padding: 6px 16px 2px; }
    .hint { padding: 6px 16px 2px; flex: none; }
    .line { display: flex; gap: 12px; align-items: center; width: 100%; min-height: 36px; padding: 6px 16px; border: 0; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; flex: none; }
    .line:hover, .line:focus-visible { background: #0000000d; outline: none; }
    .line:focus-visible { box-shadow: inset 0 0 0 2px #065fd4; }
    .line:disabled { opacity: 0.5; cursor: default; }
    .words { flex: 1; min-width: 0; }
    .name, .note { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .mark { flex: none; color: #065fd4; font-size: 12px; font-weight: 500; }
    .danger { color: #b3261e; }
    hr { width: 100%; margin: 6px 0; border: 0; border-top: 1px solid #0000001a; flex: none; }
    .places { display: flex; gap: 4px; margin: 0 16px 8px; padding: 3px; border-radius: 8px; background: #0000000d; flex: none; }
    .places button { flex: 1; padding: 5px 0; border: 0; border-radius: 6px; background: none; color: inherit; font: inherit; cursor: pointer; }
    .places button[aria-pressed="true"] { background: #fff; box-shadow: 0 1px 3px #0003; font-weight: 500; }
    .places button:focus-visible { outline: 2px solid #065fd4; }
    .still { padding: 8px 16px; color: #606060; }
    input { margin: 0 16px 8px; padding: 7px 10px; border: 1px solid #0003; border-radius: 8px; background: none; color: inherit; font: inherit; flex: none; }
    input:focus { outline: 2px solid #065fd4; outline-offset: -1px; }
    .toast { left: 24px; bottom: 24px; display: flex; gap: 16px; align-items: center; max-width: min( 480px , calc( 100vw - 48px ) ); padding: 12px 16px; color: #fff; background: #0f0f0f; }
    .toast button { border: 0; background: none; color: #3ea6ff; font: inherit; font-weight: 500; cursor: pointer; }
    .dark .menu { color: #f1f1f1; background: #282828; border-color: #fff2; }
    .dark .heading, .dark .note, .dark .hint, .dark .still { color: #aaa; }
    .dark .line:hover, .dark .line:focus-visible, .dark .places { background: #ffffff1a; }
    .dark .places button[aria-pressed="true"] { background: #ffffff33; }
    .dark hr { border-color: #fff2; }
    .dark input { border-color: #fff4; }
    .dark .mark { color: #3ea6ff; }
    .dark .danger { color: #ffb4ab; }
    .dark .toast { color: #0f0f0f; background: #f1f1f1; }
    .dark .toast button { color: #065fd4; }
  `;

  // Whether the menu is wanted here: connected, and not switched off.
  let on = false;
  let host = null;
  let root = null;
  let menu = null;
  let toast = null;
  let toastTimer = 0;
  // The video the menu is about, and what the app said of its playlists.
  let video = null;
  let answer = null;
  let where = "top";
  let at = { x: 0 , y: 0 , scrolled: 0 };

  // ---- Which video ----

  function idIn( address ) {
    let url;
    try {
      url = new URL( address , location.origin );
    } catch ( error ) {
      return "";
    }
    if ( !/(^|\.)youtube\.com$/.test( url.hostname ) ) return "";
    // A playlist links to its first video, and only a row in one has an index.
    // Many songs link to the radio (RD) that starts with them.
    const list = url.searchParams.get( "list" ) || "";
    if ( list && !list.startsWith( "RD" ) && !url.searchParams.has( "index" ) ) return "";
    const id = url.pathname === "/watch" ? url.searchParams.get( "v" ) : ( url.pathname.match( /^\/(?:shorts|live)\/([^/]+)/ ) || [] )[ 1 ];
    return /^[A-Za-z0-9_-]{11}$/.test( id || "" ) ? id : "";
  }

  function wordsOf( box , selector ) {
    for ( const each of box ? box.querySelectorAll( selector ) : [] ) {
      const words = ( each.getAttribute( "title" ) || each.textContent ).trim().replace( /\s+/g , " " );
      if ( words ) return words.slice( 0 , 300 );
    }
    return "";
  }

  // What the page calls the video, by its card or the one under its preview.
  function called( id , card , link ) {
    if ( card && card.matches( PREVIEW ) ) {
      const under = [ ...document.querySelectorAll( `a[href*="${id}"]` ) ].find( ( each ) => !each.closest( PREVIEW ) && each.closest( CARDS ) );
      return under ? called( id , under.closest( CARDS ) , under ) : { id: id , title: "" , channel: "" };
    }
    const title = wordsOf( card , TITLES ) || wordsOf( link , TITLES ) || ( link.title || link.textContent ).trim().replace( /\s+/g , " " ).slice( 0 , 300 );
    return { id: id , title: title , channel: wordsOf( card , CHANNELS ) };
  }

  function videoAt( event ) {
    const target = event.composedPath()[ 0 ];
    if ( !( target instanceof Element ) ) return null;
    const link = target.closest( "a[href]" );
    const card = target.closest( CARDS );
    const ad = target.closest( "ytd-ad-slot-renderer" );
    const named = link ? idIn( link.href ) : "";
    if ( named ) return called( named , card , link );
    // A link to something else, such as the channel, keeps the browser's menu.
    if ( target.closest( OWN_MENU ) || ad ) return null;
    if ( card ) {
      const first = card.querySelector( "a[href*='/watch?'], a[href*='/shorts/'], a[href*='/live/']" );
      const id = first ? idIn( first.href ) : "";
      return id ? called( id , card , first ) : null;
    }
    // The video that is open: a Short anywhere on it, another by its title,
    // since its player has a menu of its own.
    const open = idIn( location.origin + location.pathname + ( location.pathname === "/watch" ? "?v=" + new URLSearchParams( location.search ).get( "v" ) : "" ) );
    if ( !open ) return null;
    const title = document.title.replace( /^\(\d+\) /, "" ).replace( / - YouTube$/ , "" );
    if ( location.pathname.startsWith( "/shorts/" ) && target.closest( "ytd-shorts, ytm-shorts, #shorts-player" ) ) return { id: open , title: title , channel: "" };
    if ( target.closest( "ytd-watch-metadata #title" ) ) return { id: open , title: title , channel: wordsOf( document.querySelector( "ytd-watch-metadata #owner" ) , CHANNELS ) };
    return null;
  }

  // ---- Talking to background.js ----

  function alive() {
    return Boolean( chrome.runtime && chrome.runtime.id );
  }

  async function tell( message ) {
    try {
      return await chrome.runtime.sendMessage( message ) || { problem: "The extension did not answer. Try again." };
    } catch ( error ) {
      return { problem: "The extension was updated. Reload this page." };
    }
  }

  // ---- Drawing ----

  function el( tag , look = {} , ...children ) {
    const made = document.createElement( tag );
    for ( const [ name , value ] of Object.entries( look ) ) {
      if ( name === "class" ) made.className = value;
      else if ( name === "press" ) made.addEventListener( "click" , ( event ) => { if ( event.isTrusted ) value(); } );
      else if ( name === "disabled" ) made.disabled = value;
      else made.setAttribute( name , value );
    }
    made.append( ...children );
    return made;
  }

  function line( words , press , look = {} ) {
    return el( "button" , { type: "button" , role: "menuitem" , class: "line" + ( look.danger ? " danger" : "" ) , press: press , disabled: Boolean( look.disabled ) } ,
      el( "span" , { class: "words" } , el( "span" , { class: "name" , title: words } , words ) , ...( look.note ? [ el( "span" , { class: "note" } , look.note ) ] : [] ) ) ,
      ...( look.mark ? [ el( "span" , { class: "mark" } , look.mark ) ] : [] ) );
  }

  function ready() {
    if ( !host ) {
      host = document.createElement( "div" );
      root = host.attachShadow( { mode: "closed" } );
      root.append( el( "style" , {} , CSS ) , el( "div" ) );
    }
    if ( !host.isConnected ) document.documentElement.append( host );
    root.lastChild.className = document.documentElement.hasAttribute( "dark" ) ? "dark" : "";
    return root.lastChild;
  }

  function show( ...children ) {
    const box = ready();
    if ( !menu ) {
      menu = el( "div" , { class: "menu" , role: "menu" , "aria-label": "Add to playlist" } );
      box.append( menu );
    }
    menu.replaceChildren( el( "div" , { class: "title" , title: video.title } , video.title || "This video" ) , ...children );
    fit();
  }

  // Inside the window, whatever the corner.
  function fit() {
    const size = menu.getBoundingClientRect();
    menu.style.left = Math.max( 8 , Math.min( at.x , innerWidth - size.width - 8 ) ) + "px";
    menu.style.top = Math.max( 8 , Math.min( at.y , innerHeight - size.height - 8 ) ) + "px";
  }

  function focusFirst() {
    const first = menu && ( menu.querySelector( "input" ) || menu.querySelector( ".line:not(:disabled)" ) );
    if ( first ) first.focus( { preventScroll: true } );
  }

  function close() {
    if ( menu ) menu.remove();
    menu = null;
  }

  function say( words , undo ) {
    const box = ready();
    clearTimeout( toastTimer );
    if ( toast ) toast.remove();
    toast = el( "div" , { class: "toast" , role: "status" } , el( "span" , {} , words ) , ...( undo ? [ el( "button" , { type: "button" , press: undo } , "Undo" ) ] : [] ) );
    box.append( toast );
    const mine = toast;
    toastTimer = setTimeout( () => mine.remove() , TOAST_MS );
  }

  // Closes the menu, does it, and says how it went.
  async function act( doing , message , done ) {
    close();
    say( doing );
    const said = await tell( message );
    if ( said.problem ) say( said.problem );
    else say( said.later ? "Saved. YouTube has not made the change yet; the app keeps trying." : said.same ? "Nothing had to change." : done , said.undo ? async () => {
      say( "Undoing…" );
      const back = await tell( { type: "menu-undo" , undo: said.undo } );
      say( back.problem || "Undone." );
    } : null );
  }

  // ---- Its pages ----

  function orderOf( list ) {
    return list.sorted_by ? ORDERS[ list.sorted_by.by ][ list.sorted_by.dir ] : "";
  }

  function add( list ) {
    const order = orderOf( list );
    const went = where === "sorted" ? ( order ? "sorted " + order : "in its usual place" ) : WENT[ where ];
    act( "Adding to " + list.title + "…" , { type: "menu-add" , on: list.on , list: list.id , video: video , where: where } , "Added to " + list.title + ", " + went + "." );
  }

  function rows( typed ) {
    const wanted = typed.trim().toLowerCase();
    const found = answer.playlists.filter( ( each ) => each.title.toLowerCase().includes( wanted ) );
    const part = ( on , heading ) => {
      const lists = found.filter( ( each ) => each.on === on );
      return lists.length === 0 ? [] : [ el( "div" , { class: "heading" } , heading ) , ...lists.map( ( list ) => {
        const inside = list.entries.length > 0;
        const note = where === "sorted" ? ( orderOf( list ) || "In no order, so it goes in the usual place" ) : list.count + ( list.count === 1 ? " video" : " videos" );
        return line( list.title , () => ( inside ? drawList( list ) : add( list ) ) , { note: note , mark: inside ? "✓ In it" : "" , disabled: on === "youtube" && !answer.youtube } );
      } ) ];
    };
    const all = [ ...part( "app" , "In the app" ) , ...part( "youtube" , answer.youtube ? "On YouTube" : "On YouTube (not connected in the app)" ) ];
    return all.length > 0 ? all : [ el( "div" , { class: "still" } , answer.playlists.length > 0 ? "No playlist by that name." : "No playlists yet." ) ];
  }

  function draw() {
    const list = el( "div" , { class: "list" } );
    let typed = "";
    const fill = () => list.replaceChildren( ...( answer ? rows( typed ) : [ el( "div" , { class: "still" } , "Loading…" ) ] ) );
    const places = el( "div" , { class: "places" , role: "group" , "aria-label": "Where it goes" } , ...PLACES.map( ( [ name , words ] ) => el( "button" , { type: "button" , "aria-pressed": String( name === where ) , press: () => {
      where = name;
      tell( { type: "menu-where" , where: name } );
      [ ...places.children ].forEach( ( each , n ) => each.setAttribute( "aria-pressed" , String( PLACES[ n ][ 0 ] === name ) ) );
      fill();
    } } , words ) ) );
    const find = [];
    if ( answer && answer.playlists.length > MANY ) {
      const input = el( "input" , { type: "text" , placeholder: "Find a playlist" , "aria-label": "Find a playlist" , autocomplete: "off" , spellcheck: "false" } );
      input.addEventListener( "input" , () => {
        typed = input.value;
        fill();
      } );
      find.push( input );
    }
    fill();
    const { id , title } = video;
    const link = "https://www.youtube.com/watch?v=" + id;
    show(
      places , ...find , list , el( "hr" ) ,
      line( "New playlist with this…" , drawNew , { disabled: !answer } ) ,
      line( "Like on YouTube" , () => act( "Liking…" , { type: "menu-like" , video: video } , "Liked." ) , { disabled: !answer || !answer.youtube } ) ,
      line( "More like this" , () => act( "Saving…" , { type: "menu-taste" , video: video , say: "more" } , "The app will suggest more like this." ) ) ,
      line( "Not interested" , () => act( "Saving…" , { type: "menu-taste" , video: video , say: "less" } , "The app will not suggest this." ) ) ,
      el( "hr" ) ,
      line( "Open in a new tab" , () => {
        close();
        window.open( link , "_blank" , "noopener" );
      } ) ,
      line( "Copy link" , async () => {
        close();
        try {
          await navigator.clipboard.writeText( link );
          say( "Link copied." );
        } catch ( error ) {
          say( "The link could not be copied." );
        }
      } ) ,
      el( "div" , { class: "hint" } , "Shift + right click opens the browser's menu." ) ,
    );
  }

  // A playlist it is in already.
  function drawList( list ) {
    const change = ( what , doing , done ) => act( doing , { type: "menu-change" , on: list.on , list: list.id , entries: list.entries , last: list.last , what: what } , done );
    show(
      line( "‹ Back" , back ) , el( "hr" ) , el( "div" , { class: "heading" } , "In " + list.title ) ,
      line( "Move to the top" , () => change( "top" , "Moving…" , "Moved to the top of " + list.title + "." ) ) ,
      line( "Move to the bottom" , () => change( "end" , "Moving…" , "Moved to the bottom of " + list.title + "." ) ) ,
      line( "Remove from it" , () => change( "remove" , "Removing…" , "Removed from " + list.title + "." ) , { danger: true } ) ,
    );
    focusFirst();
  }

  function drawNew() {
    const input = el( "input" , { type: "text" , maxlength: "150" , placeholder: "Name" , "aria-label": "Name of the new playlist" , autocomplete: "off" } );
    const make = ( on ) => {
      const title = input.value.trim();
      if ( !title || ( on === "youtube" && /[<>]/.test( title ) ) ) {
        input.focus();
        return;
      }
      act( "Making " + title + "…" , { type: "menu-new" , on: on , title: title , video: video } , "Made " + title + ", with this video in it." );
    };
    show(
      line( "‹ Back" , back ) , el( "hr" ) , input ,
      line( "Make it in the app" , () => make( "app" ) ) ,
      line( "Make it on YouTube" , () => make( "youtube" ) , { note: "Private" , disabled: !answer.youtube } ) ,
    );
    input.focus( { preventScroll: true } );
  }

  function back() {
    draw();
    focusFirst();
  }

  async function open( found , x , y ) {
    close();
    video = found;
    answer = null;
    at = { x: x , y: y , scrolled: scrollY };
    draw();
    focusFirst();
    const mine = menu;
    const said = await tell( { type: "menu-open" , video_id: found.id } );
    if ( menu !== mine ) return;
    if ( said.problem ) {
      menu.querySelector( ".list" ).replaceChildren( el( "div" , { class: "still" } , said.problem ) );
      return;
    }
    where = said.where;
    answer = said;
    draw();
    focusFirst();
  }

  // ---- Listening ----

  function onMenu( event ) {
    if ( !alive() ) {
      stop();
      return;
    }
    if ( host && event.target === host ) {
      event.preventDefault();
      event.stopImmediatePropagation();
      return;
    }
    close();
    if ( !on || !event.isTrusted || event.shiftKey ) return;
    const found = videoAt( event );
    if ( !found ) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    open( found , event.clientX , event.clientY );
  }

  function onPress( event ) {
    if ( menu && event.target !== host ) close();
  }

  // YouTube's shortcuts must not hear what is typed here.
  function onKey( event ) {
    if ( !menu || ( event.target !== host && event.key !== "Escape" ) ) return;
    event.stopImmediatePropagation();
    if ( event.type !== "keydown" ) return;
    if ( event.key === "Escape" ) {
      event.preventDefault();
      close();
    } else if ( event.key === "ArrowDown" || event.key === "ArrowUp" ) {
      event.preventDefault();
      const all = [ ...menu.querySelectorAll( "input, .line:not(:disabled)" ) ];
      const now = all.indexOf( root.activeElement );
      const next = all[ ( now + ( event.key === "ArrowDown" ? 1 : all.length - 1 ) + ( now < 0 && event.key === "ArrowUp" ? 1 : 0 ) ) % all.length ];
      if ( next ) next.focus();
    }
  }

  // The last of a trackpad's scroll can come after the press.
  function onScroll() {
    if ( menu && Math.abs( scrollY - at.scrolled ) > SCROLL_SLACK ) close();
  }

  // The videos in the page say this too.
  function onResize( event ) {
    if ( event.target === window ) close();
  }

  function onTold( message ) {
    if ( message.type === "menu" ) {
      on = message.on;
      if ( !on ) close();
    }
    return false;
  }

  const heard = [
    [ "contextmenu" , onMenu ] , [ "pointerdown" , onPress ] , [ "keydown" , onKey ] , [ "keypress" , onKey ] , [ "keyup" , onKey ],
    [ "scroll" , onScroll ] , [ "resize" , onResize ] , [ "yt-navigate-start" , close ],
  ];
  // Once the extension was updated, this copy makes room for the new one.
  function stop() {
    close();
    heard.forEach( ( [ name , listener ] ) => window.removeEventListener( name , listener , true ) );
  }
  heard.forEach( ( [ name , listener ] ) => window.addEventListener( name , listener , true ) );
  chrome.runtime.onMessage.addListener( onTold );
  tell( { type: "menu" } ).then( ( said ) => { on = Boolean( said.on ); } );
} )();

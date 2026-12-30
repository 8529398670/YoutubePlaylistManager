// The menu of a video, the same on every screen: by a right click, a long press
// on a touch screen, the menu key, or the button with the three dots (dots).
// With Shift held, the browser's own menu opens.
//
// It works on any row whose title came from Videos.cell. What only one screen
// can do with a video is in the title's `menu`:
//
//   words.querySelector( ".video-title" ).menu = {
//     own: [ { key: "tools.remove" , run: () => ... , danger: true } ],
//     liked: true,      // offers to take the like back
//     youtube: false,   // no "Add to YouTube playlist": own has something better
//   };
const Menu = {
  HOLD_MS: 500,
  // How far a finger may wander and still be holding.
  WANDER: 10,
  box: null,
  from: null,
  // When a long press last opened it.
  heldAt: -Infinity,

  init() {
    this.box = Dom.el( "div" , { class: "dropdown-menu video-menu" , attrs: { role: "menu" } } );
    document.body.appendChild( this.box );
    // On the window: Bootstrap takes the arrow keys of its menus at the
    // document, for the first menu of the page.
    window.addEventListener( "keydown" , ( event ) => { if ( this.shown() && this.box.contains( event.target ) ) this.onKey( event ); } , true );
    this.box.addEventListener( "contextmenu" , ( event ) => event.preventDefault() );
    document.addEventListener( "contextmenu" , ( event ) => {
      if ( event.shiftKey && event.button === 2 ) return;
      const title = this.titleAt( event.target );
      if ( !title ) return;
      event.preventDefault();
      // A long press on Android comes as both.
      if ( performance.now() - this.heldAt < 700 ) return;
      const byKey = event.clientX === 0 && event.clientY === 0;
      const at = title.getBoundingClientRect();
      this.open( title , byKey ? at.left : event.clientX , byKey ? at.bottom : event.clientY );
    } );
    document.addEventListener( "pointerdown" , ( event ) => { if ( this.shown() && !this.box.contains( event.target ) ) this.close(); } , true );
    window.addEventListener( "scroll" , ( event ) => { if ( event.target !== this.box ) this.close(); } , true );
    window.addEventListener( "resize" , () => this.close() );
    window.addEventListener( "nav" , () => this.close() );
    this.initHold();
  },

  // iPhone and iPad have no contextmenu for a long press.
  initHold() {
    let timer = null;
    let start = null;
    let held = false;
    const stop = () => {
      window.clearTimeout( timer );
      timer = null;
    };
    document.addEventListener( "touchstart" , ( event ) => {
      stop();
      held = false;
      const title = event.touches.length === 1 ? this.titleAt( event.target ) : null;
      if ( !title ) return;
      start = { x: event.touches[ 0 ].clientX , y: event.touches[ 0 ].clientY };
      timer = window.setTimeout( () => {
        timer = null;
        held = true;
        this.heldAt = performance.now();
        this.open( title , start.x , start.y );
      } , this.HOLD_MS );
    } , { passive: true } );
    document.addEventListener( "touchmove" , ( event ) => {
      if ( timer && Math.hypot( event.touches[ 0 ].clientX - start.x , event.touches[ 0 ].clientY - start.y ) > this.WANDER ) stop();
    } , { passive: true } );
    // Letting go is no tap on what is under the finger.
    document.addEventListener( "touchend" , ( event ) => {
      stop();
      if ( held && event.cancelable ) event.preventDefault();
      held = false;
    } , { passive: false } );
    document.addEventListener( "touchcancel" , stop );
  },

  // The title of the row something is in. A field or a text that is marked
  // keeps the browser's menu.
  titleAt( target ) {
    if ( !target.closest || target.closest( "input, textarea, select, .video-menu" ) || String( window.getSelection() ) ) return null;
    const row = target.closest( "tr, .video" );
    const title = row && row.querySelector( ".video-title" );
    return title && title.video ? title : null;
  },

  // The button for a row's last cell.
  dots( title ) {
    const label = I18n.get( "ui.more_actions" ).replace( "{name}" , () => title.video.title || title.video.id );
    const button = Dom.el( "button" , {
      class: "btn btn-sm btn-outline-secondary row-menu-toggle",
      attrs: { type: "button" , "aria-haspopup": "menu" , "aria-label": label , title: label , "data-no-track": "" },
      children: [ Dom.el( "i" , { class: "bi bi-three-dots" , attrs: { "aria-hidden": "true" } } ) ],
    } );
    // The press on it closed the menu a moment ago, if it was open.
    let wasOpen = false;
    button.addEventListener( "pointerdown" , () => { wasOpen = this.shown() && this.from === button; } , true );
    button.addEventListener( "click" , () => {
      const at = button.getBoundingClientRect();
      if ( !wasOpen ) this.open( title , at.right , at.bottom + 4 , button );
      wasOpen = false;
    } );
    return button;
  },

  // ---- What is in it ----

  items( title ) {
    const video = title.video;
    const more = title.menu || {};
    const plays = Boolean( title.playerItem );
    const onYouTube = !video.url;
    const item = ( key , icon , run , look = {} ) => ( { key: key , icon: icon , run: run , ...look } );
    const write = { write: true };
    const parts = [
      plays ? [
        item( "menu.play" , "play-fill" , () => title.click() ),
        item( "menu.play_next" , "skip-end" , () => this.enqueue( video , true ) , write ),
        item( "menu.queue" , "music-note-list" , () => this.enqueue( video , false ) , write ),
        item( "menu.from_start" , "arrow-counterclockwise" , () => Player.playAt( title , 0 ) ),
        item( "menu.places" , "signpost" , () => this.places( title ) , { opens: true } ),
        item( "menu.volume" , "volume-down" , () => this.volumes( title ) , { opens: true , write: true } ),
      ] : [],
      [
        item( "lists.add_to" , "plus-lg" , () => this.lists( title ) , { opens: true , write: true } ),
        ...( onYouTube && more.youtube !== false ? [ item( "edits.add_to" , "youtube" , () => Edits.addToPlaylist( [ video.id ] ) , write ) ] : [] ),
      ],
      onYouTube ? [
        item( "mixes.more_like" , "stars" , () => Mixes.say( video , "more" ) , write ),
        item( "mixes.not_interested" , "hand-thumbs-down" , () => Mixes.say( video , "less" , more.refused ) , write ),
        item( "mixes.this_is" , "tag" , () => this.kinds( title ) , { opens: true , write: true } ),
      ] : [],
      ( more.own || [] ).map( ( each ) => ( { ...write , ...each } ) ),
      [
        ...( onYouTube ? [
          item( more.liked ? "edits.unlike" : "edits.like" , "hand-thumbs-up" , () => Edits.run( () => Api.rateVideos( [ video.id ] , more.liked ? "none" : "like" , video.title ) ) , write ),
          item( "menu.on_youtube" , "box-arrow-up-right" , () => window.open( Videos.url( video.id ) , "_blank" , "noopener" ) ),
        ] : [] ),
        item( "menu.copy_link" , "link-45deg" , () => this.copy( video.url || Videos.url( video.id ) ) ),
      ],
    ];
    return parts.filter( ( part ) => part.length > 0 );
  },

  async copy( link ) {
    try {
      await navigator.clipboard.writeText( link );
      Dom.toast( I18n.get( "ui.copied" ) , "ok" );
    } catch ( error ) {
      App.showError( I18n.get( "menu.copy_failed" ) );
    }
  },

  async enqueue( video , next ) {
    try {
      await Player.enqueue( video , next );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  // A second page of the menu, in place of the first: a menu beside a menu has
  // no room on a phone.
  async page( key , title , load ) {
    const back = { key: "menu.back" , icon: "chevron-left" , run: () => this.draw( this.items( title ) , title ) , opens: true };
    this.draw( [ [ back ] , [ { words: I18n.get( "ui.loading" ) , still: true } ] ] , title , key );
    const shown = this.page.shown = {};
    let found;
    try {
      found = await load();
    } catch ( error ) {
      found = [ [ { words: Dom.worded( error ) , still: true } ] ];
    }
    if ( this.shown() && this.page.shown === shown ) this.draw( [ [ back ] , ...found.filter( ( part ) => part.length > 0 ) ] , title , key );
  },

  lists( title ) {
    const video = title.video;
    return this.page( "lists.add_to" , title , async () => [
      ( await Picks.all( "lists" , ( offset ) => Api.lists( offset ) ) ).map( ( list ) => ( {
        words: list.name,
        write: true,
        run: async () => {
          try {
            await Lists.send( list.id , [ Lists.linkOf( video ) ] , { where: "" , stays: "" } );
          } catch ( error ) {
            App.showError( Dom.worded( error ) );
          }
        },
      } ) ),
      [ { key: "menu.more_choices" , icon: "sliders" , write: true , run: () => Lists.addTo( [ video ] ) } ],
    ] );
  },

  kinds( title ) {
    const video = title.video;
    return this.page( "mixes.this_is" , title , async () => {
      const now = await Api.kindOf( video.id );
      return [
        Mixes.KINDS.map( ( kind ) => ( { key: "mixes.kind_" + kind , icon: kind === now.kind ? "check2" : "dot" , note: kind === now.kind ? I18n.get( "mixes.kind_by_" + now.why ) : "" , write: true , run: () => Mixes.setKind( video , kind ) } ) ),
        now.why === "said" ? [ { key: "mixes.kind_forget" , icon: "arrow-counterclockwise" , write: true , run: () => Mixes.setKind( video , "" ) } ] : [],
      ];
    } );
  },

  volumes( title ) {
    const id = title.video.id;
    return this.page( "menu.volume" , title , async () => {
      const now = ( await Api.place( id ) ).volume;
      const levels = [ ...new Set( [ ...Volume.LEVELS , now ] ) ].sort( ( a , b ) => b - a );
      return [ levels.map( ( level ) => ( { words: level + "%" , icon: level === now ? "check2" : "dot" , note: level === 100 ? I18n.get( "menu.volume_full" ) : "" , write: true , run: () => Volume.choose( id , level ) } ) ) ];
    } );
  },

  places( title ) {
    return this.page( "menu.places" , title , async () => {
      const place = await Api.place( title.video.id );
      if ( place.trail.length === 0 && place.spot === 0 ) return [ [ { words: I18n.get( "menu.no_places" ) , still: true } ] ];
      const rows = place.trail.map( ( each ) => ( { at: each.at , note: [ Dom.ago( new Date( each.left_at ) ) , each.device ].filter( Boolean ).join( " · " ) } ) );
      if ( rows.length === 0 ) rows.push( { at: place.spot , note: I18n.get( "menu.place_guessed" ) } );
      return [ rows.map( ( row ) => ( { words: Videos.length( Math.floor( row.at ) ) , note: row.note , run: () => Player.playAt( title , row.at ) } ) ) ];
    } );
  },

  // ---- Showing it ----

  shown() { return this.box.classList.contains( "show" ); },

  open( title , x , y , from ) {
    this.from = from || ( document.activeElement !== document.body ? document.activeElement : null );
    this.at = { x: x , y: y };
    this.draw( this.items( title ) , title );
  },

  draw( parts , title , page ) {
    this.page.shown = null;
    const name = title.video.title || title.video.id;
    this.box.setAttribute( "aria-label" , name );
    this.box.replaceChildren(
      Dom.el( "div" , { class: "dropdown-header text-truncate" , text: page ? I18n.get( page ) : name } ),
      ...parts.flatMap( ( part , n ) => [ ...( n > 0 ? [ Dom.el( "hr" , { class: "dropdown-divider" , attrs: { role: "separator" } } ) ] : [] ) , ...part.map( ( each ) => this.line( each ) ) ] ),
    );
    this.box.classList.add( "show" );
    // Inside the window, whatever the corner.
    const box = this.box.getBoundingClientRect();
    const fit = ( want , size , room ) => Math.max( 8 , Math.min( want , room - size - 8 ) );
    this.box.style.left = fit( this.at.x , box.width , document.documentElement.clientWidth ) + "px";
    this.box.style.top = fit( this.at.y , box.height , window.innerHeight ) + "px";
    this.box.scrollTop = 0;
    const first = this.lines()[ page ? 1 : 0 ] || this.lines()[ 0 ];
    if ( first ) first.focus( { preventScroll: true } );
  },

  line( each ) {
    const words = each.words || I18n.get( each.key );
    if ( each.still ) return Dom.el( "div" , { class: "dropdown-item-text small text-body-secondary" , text: words } );
    return Dom.el( "button" , {
      class: "dropdown-item" + ( each.danger ? " text-danger" : "" ),
      attrs: { type: "button" , role: "menuitem" , tabindex: "-1" , "data-scroll": "free" , ...( each.write ? { "data-write": "" } : {} ) , ...( each.key ? {} : { "data-no-track": "" } ) },
      on: { click: () => {
        if ( !each.opens ) this.close( true );
        each.run();
      } },
      children: [
        Dom.el( "i" , { class: "bi bi-" + ( each.icon || "dot" ) , attrs: { "aria-hidden": "true" } } ),
        Dom.el( "span" , { class: "text-truncate" , text: words } ),
        ...( each.note ? [ Dom.el( "span" , { class: "small text-body-secondary text-truncate ms-auto" , text: each.note } ) ] : [] ),
        ...( each.opens && each.key !== "menu.back" ? [ Dom.el( "i" , { class: "bi bi-chevron-right ms-auto" , attrs: { "aria-hidden": "true" } } ) ] : [] ),
      ],
    } );
  },

  lines() { return Dom.all( ".dropdown-item" , this.box ).filter( ( each ) => each.offsetParent !== null ); },

  close( back ) {
    if ( !this.box || !this.shown() ) return;
    this.box.classList.remove( "show" );
    // Not by a click elsewhere: that has the focus now.
    if ( back && this.from && this.from.isConnected ) this.from.focus( { preventScroll: true } );
  },

  onKey( event ) {
    const lines = this.lines();
    const at = lines.indexOf( document.activeElement );
    const to = { ArrowDown: at + 1 , ArrowUp: at - 1 , Home: 0 , End: lines.length - 1 }[ event.key ];
    if ( event.key === "Escape" || event.key === "Tab" ) this.close( true );
    else if ( event.key === "ArrowRight" && at >= 0 && lines[ at ].querySelector( ".bi-chevron-right" ) ) lines[ at ].click();
    else if ( event.key === "ArrowLeft" && lines[ 0 ].querySelector( ".bi-chevron-left" ) ) lines[ 0 ].click();
    else if ( to !== undefined ) lines[ ( to + lines.length ) % lines.length ].focus();
    // Enter and Space press the button by themselves. A letter goes to the
    // first line that begins with it.
    else if ( event.key.length === 1 && event.key !== " " && !event.metaKey && !event.ctrlKey ) {
      const hit = [ ...lines.slice( at + 1 ) , ...lines.slice( 0 , at + 1 ) ].find( ( each ) => each.textContent.trim().toLowerCase().startsWith( event.key.toLowerCase() ) );
      if ( hit ) hit.focus();
    } else {
      event.stopPropagation();
      return;
    }
    event.preventDefault();
    event.stopPropagation();
  },
};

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
//     place: { id , name },     // the playlist the row is in
//     refused: async () => [],  // its items to take out when not wanted
//     added: { did , undone },  // what else happens when it is added to a
//                               // playlist, and when that is undone
//   };
//
// Opened on a ticked row, it is about all the ticked videos (Picks.make).
const Menu = {
  HOLD_MS: 500,
  // How far a finger may wander and still be holding.
  WANDER: 10,
  box: null,
  from: null,
  // The Picks it is about, or null when it is about one video.
  many: null,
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
    // A phone's keyboard, coming up for a field in here, does both.
    window.addEventListener( "scroll" , ( event ) => { if ( event.target !== this.box && !this.typing() ) this.close(); } , true );
    window.addEventListener( "resize" , () => { if ( !this.typing() ) this.close(); } );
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
    if ( !target.closest || target.closest( "input, textarea, select, .video-menu, .row-grip" ) || String( window.getSelection() ) ) return null;
    const row = target.closest( "tr, .video" );
    const title = row && row.querySelector( ".video-title" );
    return title && title.video ? title : null;
  },

  // The button for a row's last cell.
  dots( title ) {
    const label = I18n.get( "ui.more_actions" ).replace( "{name}" , () => title.video.title || title.video.id );
    return this.opener( label , "three-dots" , ( x , y , button ) => this.open( title , x , y , button ) );
  },

  // The button that opens the page to add it to a playlist.
  plus( title ) {
    const button = this.opener( I18n.get( "lists.add_to" ) + ": " + ( title.video.title || title.video.id ) , "plus-lg" , ( x , y , from ) => {
      this.from = from;
      this.at = { x: x , y: y };
      this.many = null;
      this.straight = true;
      this.lists( title );
    } );
    button.setAttribute( "data-write" , "" );
    return button;
  },

  // The dots at the end of a Videos.cell, for a table with no column for them.
  beside( cell ) {
    const title = cell.querySelector( ".video-title" );
    if ( title.video ) cell.appendChild( Dom.el( "div" , { class: "ms-auto" , children: [ this.dots( title ) ] } ) );
    return cell;
  },

  opener( label , icon , open ) {
    const button = Dom.el( "button" , {
      class: "btn btn-sm btn-outline-secondary row-menu-toggle",
      attrs: { type: "button" , "aria-haspopup": "menu" , "aria-label": label , title: label , "data-no-track": "" },
      children: [ Dom.el( "i" , { class: "bi bi-" + icon , attrs: { "aria-hidden": "true" } } ) ],
    } );
    // The press on it closed the menu a moment ago, if it was open.
    let wasOpen = false;
    button.addEventListener( "pointerdown" , () => { wasOpen = this.shown() && this.from === button; } , true );
    button.addEventListener( "click" , () => {
      const at = button.getBoundingClientRect();
      if ( !wasOpen ) open( at.right , at.bottom + 4 , button );
      wasOpen = false;
    } );
    return button;
  },

  // ---- What is in it ----

  typing() { return this.shown() && this.box.contains( document.activeElement ) && document.activeElement.matches( "input" ); },

  // The ticks of the row, if it and others are ticked.
  picksOf( title ) {
    const row = title.closest( "tr" );
    const box = row && row.querySelector( ".pick-box" );
    return box && box.picks.acts && box.picks.has( box.value ) && box.picks.keys().length > 1 ? box.picks : null;
  },

  // For all the ticked videos. What only makes sense for one is left out.
  manyItems( picks ) {
    const keys = picks.keys();
    const place = picks.acts.place && picks.acts.place();
    const add = ( key , icon , act ) => ( { key: key , icon: icon , write: true , run: async () => {
      try {
        if ( await act( await picks.acts.videos( keys ) ) ) picks.clear();
      } catch ( error ) {
        App.showError( Dom.worded( error ) );
      }
    } } );
    return [
      [
        { key: "menu.sound" , icon: "volume-down" , run: () => this.sound( null ) , opens: true , write: true },
        { key: "censor.bad_words" , icon: "chat-square-dots" , run: () => this.censor( null ) , opens: true , write: true },
      ],
      [
        add( "lists.add_to" , "plus-lg" , ( videos ) => Lists.addTo( videos ) ),
        ...( picks.acts.youtube !== false ? [ add( "edits.add_to" , "youtube" , ( videos ) => Edits.addToPlaylist( videos.filter( ( video ) => !video.url ).map( ( video ) => video.id ) ) ) ] : [] ),
      ],
      [
        add( "mixes.more_like" , "stars" , ( videos ) => Mixes.say( videos , "more" , place ) ),
        add( "mixes.not_interested" , "hand-thumbs-down" , ( videos ) => Mixes.say( videos , "less" , place , picks.acts.refused && ( () => picks.acts.refused( keys ) ) ) ),
      ],
      picks.acts.own( keys ).map( ( each ) => ( { write: true , ...each } ) ),
    ].filter( ( part ) => part.length > 0 );
  },

  items( title ) {
    if ( this.many ) return this.manyItems( this.many );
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
        item( "menu.sound" , "volume-down" , () => this.sound( title ) , { opens: true , write: true } ),
        ...( onYouTube ? [ item( "censor.bad_words" , "chat-square-dots" , () => this.censor( title ) , { opens: true , write: true } ) ] : [] ),
      ] : [],
      [
        item( "lists.add_to" , "plus-lg" , () => this.lists( title ) , { opens: true , write: true } ),
        ...( onYouTube && more.youtube !== false ? [ item( "edits.add_to" , "youtube" , () => Edits.addToPlaylist( [ video.id ] , more.added ) , write ) ] : [] ),
      ],
      onYouTube ? [
        item( "mixes.more_like" , "stars" , () => Mixes.say( [ video ] , "more" , more.place ) , write ),
        item( "mixes.not_interested" , "hand-thumbs-down" , () => Mixes.say( [ video ] , "less" , more.place , more.refused ) , write ),
        item( "mixes.this_is" , "tag" , () => this.kinds( title ) , { opens: true , write: true } ),
        item( "titles.menu" , "ticket-perforated" , () => this.realTitle( title ) , { opens: true , write: true } ),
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
    // Opened straight from a button, there is nothing to go back to.
    const start = this.straight ? [] : [ [ back ] ];
    this.draw( [ ...start , [ { words: I18n.get( "ui.loading" ) , still: true } ] ] , title , key );
    const shown = this.page.shown = {};
    let found;
    try {
      found = await load();
    } catch ( error ) {
      found = [ [ { words: Dom.worded( error ) , still: true } ] ];
    }
    if ( this.shown() && this.page.shown === shown ) this.draw( [ ...start , ...found.filter( ( part ) => part.length > 0 ) ] , title , key );
  },

  // A press on a playlist adds at once, to the place chosen above it.
  lists( title ) {
    const video = title.video;
    const more = title.menu || {};
    let where = "";
    const add = ( words , act ) => ( { words: words , icon: "plus-lg" , write: true , run: async () => {
      try {
        await act();
      } catch ( error ) {
        App.showError( Dom.worded( error ) );
      }
    } } );
    return this.page( "lists.add_to" , title , async () => {
      const [ own , youtube ] = await Promise.all( [ Cached.lists() , video.url ? [] : Cached.youtube().catch( () => [] ) ] );
      const others = youtube.filter( ( each ) => !more.place || each.id !== more.place.id );
      const heading = ( key ) => ( { words: I18n.get( key ) , still: true } );
      const parts = () => [
        [ heading( "lists.where" ) , ...[ "" , "top" , "end" , "sorted" ].map( ( each ) => ( { key: "lists.where_" + ( each || "usual" ) , icon: each === where ? "check2" : "dot" , now: each === where , write: true , stays: true , run: () => {
          where = each;
          this.redraw( parts() );
        } } ) ) ],
        own.length > 0 ? [ heading( "today.target_own" ) , ...own.map( ( list ) => add( list.name , () => Lists.send( list.id , [ Lists.linkOf( video ) ] , { where: where , stays: "" } , more.added ) ) ) ] : [],
        others.length > 0 ? [ heading( "today.target_youtube" ) , ...others.map( ( each ) => add( each.title , () => Edits.send( each.id , [ video.id ] , where , more.added ) ) ) ] : [],
        [ { key: "menu.more_choices" , icon: "sliders" , write: true , run: () => Lists.addTo( [ video ] , more.added ) } ],
      ].filter( ( part ) => part.length > 0 );
      return parts();
    } );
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

  // What the title is: typed, looked up, or back to YouTube's (titles.js).
  realTitle( title ) {
    const video = title.video;
    return this.page( "titles.menu" , title , async () => Titles.menuItems( video , await Api.title( video.id ) ) );
  },

  // Volume, YouTube's sound settings and captions. It stays open, since they
  // are often set together.
  sound( title ) {
    const picks = this.many;
    return this.page( "menu.sound" , title , async () => {
      const videos = picks ? await picks.acts.videos( picks.keys() ) : [ title.video ];
      const now = {};
      if ( !picks ) {
        const place = await Api.place( title.video.id );
        Object.assign( now , { volume: place.volume_set ? place.volume : Volume.USUAL , effect: place.effect , captions: place.captions } );
      }
      const set = ( name , value ) => {
        now[ name ] = value;
        this.redraw( parts() );
        return Volume.choose( videos , { [ name ]: value } );
      };
      const line = ( name , value , look ) => ( { ...look , icon: now[ name ] === value ? "check2" : "dot" , now: now[ name ] === value , write: true , stays: true , run: () => set( name , value ) } );
      const parts = () => [
        [
          { field: now.volume >= 0 ? now.volume : "" , set: ( level ) => set( "volume" , level ) },
          ...Volume.LEVELS.map( ( level ) => line( "volume" , level , { words: level + "%" , note: level === Volume.FULL ? I18n.get( "menu.volume_full" ) : "" } ) ),
          line( "volume" , Volume.USUAL , { key: "menu.volume_usual" } ),
        ],
        ...( videos.some( ( video ) => !video.url ) ? [
          [
            { words: I18n.get( "menu.sound_youtube" ) , still: true },
            ...Volume.EFFECTS.map( ( each ) => line( "effect" , each , { key: "player.effect_" + ( each || "usual" ) } ) ),
            ...( Volume.heard() ? [] : [ { words: I18n.get( "menu.sound_unheard" ) , still: true } ] ),
          ],
          [
            { words: I18n.get( "player.captions" ) , still: true },
            ...Volume.CAPTIONS.map( ( each ) => line( "captions" , each , { key: "player.captions_" + ( each || "usual" ) } ) ),
          ],
        ] : [] ),
      ];
      return parts();
    } );
  },

  // Whether bad words are censored in it, and how. It stays open.
  censor( title ) {
    const picks = this.many;
    return this.page( "censor.bad_words" , title , async () => {
      const videos = ( picks ? await picks.acts.videos( picks.keys() ) : [ title.video ] ).filter( ( video ) => !video.url );
      let found = picks ? null : await Api.videoCensor( title.video.id );
      const now = found ? { on: found.set_on , sound: found.set_sound } : {};
      const again = ( answer ) => {
        found = answer;
        this.redraw( parts() );
      };
      const ask = async ( work ) => {
        try {
          again( await work() );
        } catch ( error ) {
          App.showError( Dom.worded( error ) );
        }
      };
      const heading = ( words ) => ( { words: words , still: true } );
      const line = ( name , value ) => ( { key: "censor." + name + "_" + ( value || "usual" ) , icon: now[ name ] === value ? "check2" : "dot" , now: now[ name ] === value , write: true , stays: true , run: async () => {
        now[ name ] = value;
        this.redraw( parts() );
        await Censor.set( videos , { [ name ]: value } );
        if ( found ) await ask( () => Api.videoCensor( title.video.id ) );
      } } );
      const parts = () => [
        [ ...( found ? [ heading( Censor.state( found ) ) ] : [] ) , ...[ "" , "on" , "off" ].map( ( each ) => line( "on" , each ) ) ],
        [ heading( I18n.get( "censor.sound" ) ) , ...[ "" , "voice" , "bleep" , "silence" ].map( ( each ) => line( "sound" , each ) ) ],
        found ? [
          ...( found.available && [ "none" , "failed" , "done" ].includes( found.status ) ? [ { key: found.status === "done" ? "censor.scan_again" : "censor.scan" , icon: "ear" , write: true , stays: true , run: () => ask( () => Api.scanVideo( title.video.id , { again: found.status === "done" } ) ) } ] : [] ),
          ...( found.cuts.length > 0 ? [ { key: "censor.found" , icon: "list-ul" , opens: true , run: () => this.badWords( title ) } ] : [] ),
        ] : [],
        found && found.channel_id ? [
          heading( I18n.get( "censor.channel" ) ),
          ...[ "" , "on" , "off" ].map( ( each ) => ( { key: "censor.on_" + ( each || "usual" ) , icon: found.set_channel === each ? "check2" : "dot" , now: found.set_channel === each , write: true , stays: true , run: () => ask( async () => {
            await Api.setChannelCensor( found.channel_id , each );
            return Api.videoCensor( title.video.id );
          } ) } ) ),
        ] : [],
      ].filter( ( part ) => part.length > 0 );
      return parts();
    } );
  },

  // What was found in it. A press says it is no bad word after all, or is one.
  badWords( title ) {
    return this.page( "censor.found" , title , async () => {
      let found = await Api.videoCensor( title.video.id );
      const parts = () => [
        [ { words: I18n.get( "censor.found_about" ) , still: true } ],
        found.cuts.slice( 0 , Censor.LISTED ).map( ( cut ) => ( { words: Videos.length( Math.floor( cut.start / 1000 ) ) + "  " + Censor.said( cut ) , note: cut.clean ? I18n.get( "censor.played" ) : cut.instead , icon: cut.clean ? "dot" : "check2" , now: !cut.clean , write: true , stays: true , run: async () => {
          try {
            found = await Api.markCut( title.video.id , cut.start , !cut.clean );
            this.redraw( parts() );
          } catch ( error ) {
            App.showError( Dom.worded( error ) );
          }
        } } ) ),
      ];
      return parts();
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
    this.many = this.picksOf( title );
    this.straight = false;
    this.draw( this.items( title ) , title );
  },

  // The Sound page alone, for all that is ticked, from the bar's button.
  openSound( button , picks ) {
    const at = button.getBoundingClientRect();
    this.from = button;
    this.at = { x: at.left , y: at.bottom + 4 };
    this.many = picks;
    this.straight = true;
    this.sound( null );
  },

  // The same page after a choice in it: nothing moves.
  redraw( parts ) {
    if ( !this.shown() ) return;
    const at = this.lines().indexOf( document.activeElement );
    const top = this.box.scrollTop;
    const { title , page , start } = this.drawn;
    this.draw( [ ...start , ...parts ] , title , page );
    this.box.scrollTop = top;
    if ( at >= 0 && this.lines()[ at ] ) this.lines()[ at ].focus( { preventScroll: true } );
  },

  draw( parts , title , page ) {
    this.page.shown = null;
    this.drawn = { title: title , page: page , start: page && !this.straight ? parts.slice( 0 , 1 ) : [] };
    const name = this.many ? Managed.words( "edits.picked" , { count: Videos.count( this.many.keys().length ) } ) : title.video.title || title.video.id;
    const heading = !page ? name : this.many ? I18n.get( page ) + " · " + name : I18n.get( page );
    this.box.setAttribute( "aria-label" , name );
    this.box.replaceChildren(
      Dom.el( "div" , { class: "dropdown-header text-truncate" , text: heading } ),
      ...parts.flatMap( ( part , n ) => [ ...( n > 0 ? [ Dom.el( "hr" , { class: "dropdown-divider" , attrs: { role: "separator" } } ) ] : [] ) , ...part.map( ( each ) => ( "field" in each ? this.field( each ) : this.line( each ) ) ) ] ),
    );
    this.box.classList.add( "show" );
    // Inside the window, whatever the corner.
    const box = this.box.getBoundingClientRect();
    const fit = ( want , size , room ) => Math.max( 8 , Math.min( want , room - size - 8 ) );
    this.box.style.left = fit( this.at.x , box.width , document.documentElement.clientWidth ) + "px";
    this.box.style.top = fit( this.at.y , box.height , window.innerHeight ) + "px";
    this.box.scrollTop = 0;
    // Not a field: on a phone that brings up the keyboard.
    const lines = this.lines().filter( ( each ) => !each.matches( "input" ) );
    const first = lines[ this.drawn.start.length ] || lines[ 0 ];
    if ( first ) first.focus( { preventScroll: true } );
  },

  // Any whole percentage: { field: what it is now , set: ( level ) => ... }.
  field( each ) {
    const input = Dom.el( "input" , { class: "form-control form-control-sm" , attrs: { type: "number" , min: "0" , max: "100" , step: "1" , inputmode: "numeric" , enterkeyhint: "done" , placeholder: "0–100" , "aria-label": I18n.get( "menu.volume_field" ) , "data-write": "" } } );
    input.value = String( each.field );
    const send = () => {
      const level = Volume.read( input );
      input.classList.toggle( "is-invalid" , level === null );
      if ( level !== null ) each.set( level );
    };
    input.addEventListener( "input" , () => input.classList.remove( "is-invalid" ) );
    // Enter comes by way of onKey, which has the keys first.
    input.send = send;
    return Dom.el( "div" , { class: "menu-field" , attrs: { "data-write": "" } , children: [
      Dom.el( "div" , { class: "input-group input-group-sm" , children: [
        input,
        Dom.el( "span" , { class: "input-group-text" , text: "%" } ),
        Dom.el( "button" , { class: "btn btn-outline-primary" , text: I18n.get( "menu.volume_set" ) , attrs: { type: "button" , tabindex: "-1" } , on: { click: send } } ),
      ] } ),
    ] } );
  },

  line( each ) {
    const words = each.words || I18n.get( each.key );
    if ( each.still ) return Dom.el( "div" , { class: "dropdown-item-text small text-body-secondary" , text: words } );
    return Dom.el( "button" , {
      class: "dropdown-item" + ( each.danger ? " text-danger" : "" ),
      attrs: { type: "button" , role: "now" in each ? "menuitemradio" : "menuitem" , ...( "now" in each ? { "aria-checked": String( each.now ) } : {} ) , tabindex: "-1" , "data-scroll": "free" , ...( each.write ? { "data-write": "" } : {} ) , ...( each.key ? {} : { "data-no-track": "" } ) },
      on: { click: () => {
        if ( !each.opens && !each.stays ) this.close( true );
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

  lines() { return Dom.all( ".dropdown-item, .menu-field input" , this.box ).filter( ( each ) => each.offsetParent !== null ); },

  close( back ) {
    if ( !this.box || !this.shown() ) return;
    this.box.classList.remove( "show" );
    // Not by a click elsewhere: that has the focus now.
    if ( back && this.from && this.from.isConnected ) this.from.focus( { preventScroll: true } );
  },

  onKey( event ) {
    const lines = this.lines();
    const at = lines.indexOf( document.activeElement );
    // In a field the keys are for typing. Tab goes on to the next line.
    if ( event.target.matches( "input" ) && event.key !== "Escape" ) {
      event.stopPropagation();
      if ( event.key === "Enter" ) event.target.send();
      if ( event.key !== "Tab" ) return;
      event.preventDefault();
      lines[ ( at + ( event.shiftKey ? -1 : 1 ) + lines.length ) % lines.length ].focus();
      return;
    }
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

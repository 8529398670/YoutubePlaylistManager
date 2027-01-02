// The app's own player. It plays YouTube videos (player_youtube.js) and direct
// links (player_media.js) in one queue, with one set of buttons, and knows
// exactly what was played.
//
// The player lives outside the screens, so it goes on while someone looks
// around: on /watch/<id> it fills the window, on any other screen it is small,
// in a corner.
//
// Nothing that was played can be lost. Play is kept as stretches: a jump, on
// purpose or not, ends one and begins another, and the end of the old one is a
// place to go back to. The server works out where to open the video from them
// (app/library/places.py). Reports go out every few seconds, and wait in the
// browser while the server cannot be reached.
const Player = {
  TICK_MS: 250,
  REPORT_MS: 5000,
  // The same four numbers as app/library/places.py.
  LEAST_SECONDS: 1,
  SETTLE_SECONDS: 20,
  JOIN_SECONDS: 3,
  END_SECONDS: 5,
  MAX_STRETCHES: 200,
  // Apple's fullscreen closes when a video ends, but stays for one that is
  // replaced just before.
  EARLY_SECONDS: 0.8,
  RATES: [ 0.5 , 0.75 , 1 , 1.25 , 1.5 , 1.75 , 2 ],
  SLEEP_MINUTES: [ 15 , 30 , 45 , 60 , 90 , 120 ],

  item: null,
  queue: [],
  driver: null,
  // This playing: { id , n , seconds , stretches , day }.
  run: null,
  stretch: null,
  // The player's place and the clock at the last look, null after a pause.
  last: null,
  // Where a button asked to go, so that jump is known to be meant.
  meant: null,
  // The place this video was opened at, and the places left since, newest last.
  spot: 0,
  left: [],
  // Goes up with every video opened, so a late answer for another is dropped.
  opening: 0,
  // What the click that is being handled chose.
  chosen: null,
  offered: false,
  // From opening a video until it plays: the player still tells of the last one.
  loading: false,
  // The next video's place, fetched ahead: { id , place }.
  ahead: null,
  // The screen to go back to, and the last one that was not the player's.
  cameFrom: "",
  before: "",
  sleepAt: 0,
  sleepAtEnd: false,
  sending: false,
  saidAt: 0,
  // The app's own playlist that plays, or null: { id , slug , name , lock }.
  list: null,
  // What was opened, the playlist itself or a schedule, and how far it is: as
  // PlayPart in app/routes/schedules.py. Null without a playlist.
  part: null,
  // The address that was opened last, also while it still loads.
  address: "",
  // Playlists queued while a video plays that is in none: their addresses.
  then: [],
  // Whether the next part is being asked for.
  going: false,
  toldPartAt: 0,
  // The item of it the server was told is playing.
  told: "",
  // Whether this playing locks, whether it is locked now, and when someone
  // last touched the player.
  lockOn: false,
  locked: false,
  touchedAt: 0,
  LOCK_AFTER_MS: 10000,
  HIDE_AFTER_MS: 4000,
  // From here on a video of a YouTube playlist counts as watched.
  WATCHED_PERCENT: 90,
  // The menus under "More" close by themselves too, a little later.
  MORE_AFTER_MS: 20000,
  more: false,
  // Whether the place is being chosen on the bar right now.
  scrubbing: false,
  // What the last press on the video was made with: "mouse", "touch", ...
  pressedWith: "",
  // The first play goes to fullscreen, also when it began with a tap on
  // YouTube's own button. Not again after someone left fullscreen.
  fullAtPlay: false,
  leftFull: false,
  // Safari did not count the tap on YouTube's frame: the next one here does it.
  fullDue: false,
  // What an address like /playlists/road-trip/play asked for, until it opens.
  wanted: null,
  // Started by such an address, so without a tap: the first click on the video
  // is for fullscreen, and for the sound if the browser held that back.
  oneClick: false,
  silent: false,
  // In front of the name in address, for one of YouTube's playlists.
  YOUTUBES: "youtube-playlists/",
  // Tapped before there was a video to tap: it plays once it is there.
  asked: false,
  // Where the buttons are: under the video, or in one of the designs over it.
  arranged: "",
  PLACES: {
    under: { words: [] , buttons: [ "previous" , "back60" , "back15" , "play" , "forward15" , "forward60" , "next" ] , tools: [ "skip" , "takeback" , "places" , "words" , "fullscreen" , "lock" , "together" , "more" ] , acts: [] },
    calm: { words: [ "lock" , "together" , "more" ] , buttons: [ "previous" , "back15" , "play" , "forward15" , "next" ] , tools: [ "skip" , "fullscreen" ] , acts: [ "takeback" , "places" , "words" , "back60" , "forward60" ] },
    bar: { words: [] , buttons: [ "previous" , "back15" , "play" , "forward15" , "next" ] , tools: [ "skip" , "lock" , "together" , "more" , "fullscreen" ] , acts: [ "takeback" , "places" , "words" , "back60" , "forward60" ] },
    big: { words: [] , buttons: [ "back15" , "play" , "forward15" , "next" ] , tools: [ "skip" , "lock" , "together" , "fullscreen" , "more" ] , acts: [ "takeback" , "places" , "words" , "previous" , "back60" , "forward60" ] },
  },
  // The pauses undone lately, and the place an accidental scrub goes back to.
  undone: [],
  puttingBack: null,
  // How long this video played for its time limit, in seconds.
  spent: 0,
  // Whether the video that is loading is to play at once.
  starting: false,

  init() {
    PlayerMedia.init();
    PlayerPrefs.init();
    Volume.init();
    Censor.init();
    [ PlayerYouTube , PlayerMedia ].forEach( ( driver ) => {
      driver.heard = ( what , detail ) => { if ( this.driver === driver ) this.onHeard( what , detail ); };
    } );
    Dom.show( Dom.get( "watch-panel" ) , true );
    Dom.all( "[data-player-jump]" ).forEach( ( button ) => button.addEventListener( "click" , () => this.jump( Number( button.dataset.playerJump ) ) ) );
    const press = ( id , run ) => Dom.get( id ).addEventListener( "click" , run );
    press( "player-play" , () => this.toggle() );
    press( "player-previous" , () => this.previous() );
    press( "player-next" , () => this.next() );
    press( "player-takeback" , () => this.takeBack() );
    press( "player-offer-back" , () => this.takeBack() );
    press( "player-offer-next" , () => this.next() );
    press( "player-shrink" , () => this.shrink() );
    press( "player-expand" , () => this.expand() );
    press( "player-close" , () => this.close() );
    press( "player-fullscreen" , () => this.toggleFullscreen() );
    press( "player-places-button" , () => this.togglePlaces() );
    press( "player-skip" , () => this.skip() );
    press( "player-part-next" , () => this.goOn( "next" , false ) );
    press( "player-lock" , () => this.toggleLock() );
    press( "player-together-button" , () => this.setTogether( Together.on() ? "off" : "on" ) );
    press( "player-more" , () => this.showMore( !this.more ) );
    press( "player-more-close" , () => this.showMore( false ) );
    press( "player-places-close" , () => this.showPlaces( false ) );
    this.initSeek();
    press( "player-strip" , () => this.touched() );
    this.initTouch();
    Changes.watch( "lists" , { refresh: () => this.refreshQueue() } );
    this.fillMenus();
    window.addEventListener( "nav" , ( event ) => this.onNav( event.detail.screen ) );
    window.addEventListener( "pagehide" , () => {
      this.report( true );
      this.keepSpent();
      Together.goodbye();
    } );
    document.addEventListener( "visibilitychange" , () => { if ( document.hidden ) this.report( true ); } );
    // Older Safari has only the second.
    [ "fullscreenchange" , "webkitfullscreenchange" ].forEach( ( name ) => document.addEventListener( name , () => {
      this.fullDue = false;
      if ( this.fullscreenElement() ) this.endOneClick();
      if ( !this.fullscreenElement() ) this.leftFull = true;
      this.paintFullscreen();
    } ) );
    // A tap on YouTube's frame reaches this page only as a loss of focus. It
    // counts for fullscreen for a moment, which is over once the video plays.
    window.addEventListener( "blur" , () => window.setTimeout( () => {
      if ( this.driver !== PlayerYouTube || document.activeElement !== PlayerYouTube.frame() ) return;
      if ( this.oneClick && !this.cold() ) this.clickedOnce();
      else if ( this.fullAtPlay ) this.goFull( false );
    } ) );
    // Any click or key brings the sound, also one on a button.
    [ "click" , "keydown" ].forEach( ( name ) => document.addEventListener( name , ( event ) => { if ( event.key !== "Escape" ) this.unsilence(); } , true ) );
    window.addEventListener( "online" , () => this.send( false ) );
    window.setInterval( () => this.look() , this.TICK_MS );
    window.setInterval( () => this.report( false ) , this.REPORT_MS );
    this.send( false );
  },

  // ---- What this browser remembers ----

  setting( name , fallback ) {
    try {
      return window.localStorage.getItem( "player-" + name ) || fallback;
    } catch ( error ) {
      return fallback;
    }
  },

  remember( name , value ) {
    try {
      window.localStorage.setItem( "player-" + name , value );
    } catch ( error ) { /* storage blocked: it just is not remembered */ }
  },

  touch() { return navigator.maxTouchPoints > 1; },
  // An iPad says it is a Mac.
  apple() { return /iPhone|iPod|iPad/.test( navigator.userAgent ) || ( /Mac/.test( navigator.platform ) && this.touch() ); },
  safari() { return navigator.vendor === "Apple Computer, Inc."; },
  canFullscreen() { return Boolean( document.fullscreenEnabled || document.webkitFullscreenEnabled ); },

  // The ways to fill the screen here: "fill" the window, "real" fullscreen
  // with our buttons, which iPhone has only for a video on its own, and
  // "apple", which is that.
  screens() {
    return [ "fill" , ...( this.canFullscreen() ? [ "real" ] : [] ) , ...( this.apple() ? [ "apple" ] : [] ) ];
  },

  screen() {
    // Apple's player is for this device only; the rest is a setting.
    if ( this.apple() && this.setting( "screen" , "" ) === "apple" ) return "apple";
    return this.canFullscreen() && PlayerPrefs.get( "fullscreen" ) === "on" ? "real" : "fill";
  },

  device() {
    const agent = navigator.userAgent;
    if ( /iPhone|iPod/.test( agent ) ) return "iPhone";
    if ( this.apple() ) return "iPad";
    if ( /Android/.test( agent ) ) return "Android";
    return { mac: "Mac" , windows: "Windows" , linux: "Linux" }[ Shortcuts.os() ];
  },

  // ---- Opening ----

  path( id ) { return "/watch/" + encodeURIComponent( id ); },

  // A video for the queue, from what the API says of it.
  itemOf( video ) {
    return { id: video.id , title: video.title || "" , channel: video.channel_title || "" , url: video.url || "" , real: video.real || null };
  },

  // A video's title was changed: the same video in the queue, and the one
  // playing, take the new title and links.
  retitle( video ) {
    [ this.item , ...this.queue ].filter( ( each ) => each && each.id === video.id ).forEach( ( each ) => {
      each.title = video.title || each.title;
      each.real = video.real || null;
    } );
    if ( this.item && this.item.id === video.id ) this.paint();
  },

  // The playing video's title, read again: a change made elsewhere, or a video
  // opened by its address alone.
  async retitleNow() {
    const item = this.item;
    if ( !item || item.url ) return;
    try {
      const found = ( await Api.title( item.id ) ).video;
      if ( this.item === item ) this.retitle( found );
    } catch ( error ) {
      // It plays under the title it has.
    }
  },

  // A title was clicked. Its link opens /watch/<id> through Nav; this only
  // says what the queue is: the whole table, where the table is a playlist.
  choose( link ) {
    const table = link.closest( "[data-plays-on]" );
    const rows = table ? Dom.all( ".video-title" , table ).map( ( each ) => each.playerItem ).filter( Boolean ) : [];
    const item = link.playerItem;
    this.chosen = { item: item , queue: rows.length > 0 ? rows : [ item ] , list: ( table && table.playerList ) || null , at: this.wantedAt };
    window.setTimeout( () => { this.chosen = null; } );
  },

  // The same as a click on the title, but from a certain place.
  playAt( link , at ) {
    this.wantedAt = at;
    link.click();
    this.wantedAt = undefined;
  },

  // Plays a video soon and then goes on: next, or after the others queued. In
  // one of the app's playlists it is put there, for all devices, and leaves
  // once it is watched. With nothing on, it waits in a playlist called Queue.
  async enqueue( video , next ) {
    const send = ( id ) => Api.addItems( id , { videos: [ Lists.linkOf( video ) ] , where: next ? "next" : "queue" , stays: "watched" , queued: true } );
    const words = I18n.get( next ? "menu.plays_next" : "menu.queued" );
    if ( this.list ) {
      const id = this.list.id;
      const added = ( await send( id ) ).added;
      Undo.record( { label: words , toast: true , undo: () => Api.removeItems( id , added ) , redo: () => Api.restoreItems( id , added ) } );
      return;
    }
    if ( this.item ) {
      let at = this.at() + 1;
      while ( !next && this.queue[ at ] && this.queue[ at ].queued ) at += 1;
      this.queue = [ ...this.queue.slice( 0 , at ) , { ...this.itemOf( video ) , queued: true } , ...this.queue.slice( at ) ];
      this.paint();
      Dom.toast( words , "ok" );
      return;
    }
    const found = ( await Picks.all( "lists" , ( offset ) => Api.lists( offset ) ) ).find( ( each ) => each.slug === "queue" );
    const list = found || ( await Api.createList( { name: I18n.get( "menu.queue_name" ) , kind: "watch" } ) ).playlist;
    await send( list.id );
    Dom.toast( Managed.words( "menu.in_queue" , { name: list.name } ) , "ok" , { text: I18n.get( "player.play" ) , run: () => this.playList( list.slug ) } );
  },

  // Plays one of the app's own playlists from where it was left. Called in a
  // tap, so it may start with sound.
  playList( slug ) {
    this.chosen = { slug: slug };
    Nav.go( "/play/" + encodeURIComponent( slug ) );
    this.chosen = null;
  },

  // A whole playlist, once this video is over; then what plays now goes on.
  async enqueueList( list , next ) {
    const words = Managed.words( next ? "schedules.plays_next" : "schedules.queued" , { name: list.name } );
    if ( this.part ) {
      const base = this.part.id;
      let added = ( await Api.queueLists( base , [ list.id ] , next ) ).added;
      Undo.record( { label: words , toast: true , undo: () => Api.unqueueLists( base , added ) , redo: async () => { added = ( await Api.queueLists( base , [ list.id ] , next ) ).added; } } );
    } else if ( this.item ) {
      this.then = next ? [ list.slug , ...this.then ] : [ ...this.then , list.slug ];
      Dom.toast( words , "ok" );
      this.paint();
    } else if ( next ) this.playList( list.slug );
    else Dom.toast( I18n.get( "schedules.nothing_on" ) , "ok" , { text: Managed.words( "lists.play_one" , { name: list.name } ) , run: () => this.playList( list.slug ) } );
  },

  // ---- Started by its address ----

  // Nav found an address that says to play: it starts on the screen that shows
  // next, and the address stays.
  startAt( action ) { this.wanted = action; },

  async startWanted( name , own ) {
    const address = own ? name : this.YOUTUBES + name;
    // Back to it while it plays.
    if ( this.item && this.address === address && this.driver && this.driver.playing() ) {
      this.setMode( "full" );
      return;
    }
    this.then = [];
    if ( own ) {
      this.openList( name , true , true );
      return;
    }
    const opening = this.beginOpening( address , true , true );
    try {
      await this.playYouTube( name , opening );
    } catch ( error ) {
      if ( opening === this.opening ) this.nothing( error.message );
    }
  },

  // From the video of it that was played last, or the one after that once it
  // was watched. Round to the top after the last.
  async playYouTube( name , opening ) {
    const videos = ( await Picks.all( "videos" , ( offset ) => Api.playlist( name , offset , 1000 ) ) ).filter( ( each ) => !each.gone && each.kind !== "upcoming" );
    if ( opening !== this.opening ) return;
    if ( videos.length === 0 ) throw new Error( I18n.get( "lists.nothing_to_play" ) );
    const at = ( video ) => ( video.watched && video.watched.last_at ) || "";
    const last = videos.reduce( ( best , each , index ) => ( at( each ) > ( best < 0 ? "" : at( videos[ best ] ) ) ? index : best ) , -1 );
    const done = last >= 0 && ( videos[ last ].watched.percent || 0 ) >= this.WATCHED_PERCENT;
    const start = last < 0 ? 0 : ( last + ( done ? 1 : 0 ) ) % videos.length;
    const queue = videos.map( ( each ) => this.itemOf( each ) );
    this.queue = queue;
    this.useList( null );
    this.address = this.YOUTUBES + name;
    this.open( queue[ start ] , { play: true } );
  },

  clickedOnce() {
    this.endOneClick();
    this.unsilence();
    this.goFull( true );
  },

  endOneClick() {
    if ( !this.oneClick ) return;
    this.oneClick = false;
    this.fullDue = false;
    this.say( "" );
    this.paint();
  },

  // It plays without sound until the first click.
  heldBack() {
    this.silent = true;
    this.oneClick = true;
    this.sayOneClick();
  },

  unsilence() {
    if ( !this.silent ) return;
    this.silent = false;
    if ( this.driver ) this.driver.sound();
  },

  // It plays: what the first click is for.
  sayOneClick() {
    const full = this.screen() === "real" && !this.fullscreenElement();
    if ( !full && !this.silent ) {
      this.oneClick = false;
      return;
    }
    this.say( I18n.get( full ? ( this.silent ? "player.click_both" : "player.click_fullscreen" ) : "player.click_sound" ) );
    this.touched();
  },

  onScreen() { return [ "watch" , "play" ].includes( Nav.current() ); },

  onNav( screen ) {
    const wanted = this.wanted;
    this.wanted = null;
    if ( screen !== "watch" && screen !== "play" ) {
      this.before = window.location.pathname;
      this.setMode( this.item ? "mini" : "" );
      return;
    }
    const id = Nav.under();
    if ( screen === "play" && wanted ) {
      this.startWanted( id , wanted.own );
      return;
    }
    if ( screen === "play" && !( this.chosen && this.chosen.list && this.chosen.list.slug === id ) ) {
      if ( this.item && this.address === id && !( this.chosen && !( this.driver && this.driver.playing() ) ) ) this.setMode( "full" );
      else {
        this.then = [];
        this.openList( id , Boolean( this.chosen ) );
      }
      return;
    }
    const chosen = this.chosen && ( screen === "play" || this.chosen.item && this.chosen.item.id === id ) ? this.chosen : null;
    const same = this.item && ( screen === "play" ? this.item.entry === chosen.item.entry && this.part && this.part.slug === id : this.item.id === id );
    if ( same && ( !chosen || this.driver && this.driver.playing() ) ) {
      this.setMode( "full" );
      if ( chosen ) this.goFull( true );
      if ( chosen && chosen.at !== undefined ) this.seek( chosen.at );
      return;
    }
    this.oneClick = false;
    const item = chosen ? chosen.item : this.queue.find( ( each ) => each.id === id ) || { id: id , title: "" , channel: "" , url: "" };
    if ( chosen ) {
      this.queue = chosen.queue;
      this.then = [];
      this.useList( chosen.list );
      if ( chosen.list ) {
        Together.join( this.part , false );
        // Not in a queued one any more.
        Api.goOn( this.part.id , "" , "back" , 0 ).then( () => this.refreshQueue() ).catch( () => {} );
      }
    } else if ( !this.queue.includes( item ) ) {
      this.queue = [ item ];
      this.useList( null );
    }
    this.setMode( "full" );
    if ( chosen ) {
      if ( this.queue.some( ( each ) => each.url ) ) PlayerMedia.unlock();
      this.goFull( true );
    } else {
      this.fullAtPlay = true;
      this.leftFull = false;
    }
    // A page just loaded waits for its one tap: no browser starts a sound
    // without it.
    this.open( item , { play: Boolean( chosen ) , at: chosen ? chosen.at : undefined } );
  },

  // ---- The app's own playlists ----

  // part: what the server said of it. Without, the playlist was opened itself.
  useList( list , part ) {
    const now = list ? part || { id: list.id , slug: list.slug , name: list.name , schedule: false , run: "" , queued: false , length: 0 , played: 0 , ends_at: null , cut: false , next: "" , waiting: [] } : null;
    if ( !now || !this.part || now.id !== this.part.id ) Together.leave();
    const same = ( list ? list.id : "" ) === ( this.list ? this.list.id : "" );
    this.part = now;
    this.address = now ? now.slug : "";
    this.list = list;
    if ( same ) return;
    this.told = "";
    this.setLocked( false );
    this.lockOn = Boolean( list && list.lock );
    this.askWhy( null );
  },

  // Everything in the playlist that can play, as the queue has it.
  async listItems( id ) {
    const rows = await Picks.all( "items" , ( offset ) => Api.list( id , offset , 1000 ) );
    return rows.filter( ( row ) => !row.video.gone && row.video.kind !== "upcoming" ).map( ( row ) => this.listItem( row ) );
  },

  listItem( row ) { return { ...this.itemOf( row.video ) , url: row.url , entry: row.item , queued: row.queued , limit: row.limit , startAt: row.start_at , endAt: row.end_at , from: row.from_time , to: row.to_time }; },

  // Whether the playlist plays it at this time of day.
  inTime( item ) {
    if ( !item.from && !item.to ) return true;
    const now = new Date().toTimeString().slice( 0 , 5 );
    const from = item.from || "00:00";
    const to = item.to || "24:00";
    return from <= to ? now >= from && now < to : now >= from || now < to;
  },

  // What plays after this one.
  following() { return this.queue.slice( this.at() + 1 ).find( ( each ) => this.inTime( each ) ); },

  // wanted: an address started it.
  async openList( slug , play , wanted ) {
    const opening = this.beginOpening( slug , play , wanted );
    let found;
    try {
      found = await this.ask( async () => this.findItem( await Api.openList( slug , Intl.DateTimeFormat().resolvedOptions().timeZone ) ) , opening );
    } catch ( error ) {
      if ( opening !== this.opening ) return;
      if ( error.status === 404 && wanted && await this.isYouTubes( slug , opening ) ) return;
      if ( opening === this.opening ) this.nothing( error.status === 404 ? I18n.get( "lists.unknown" ) : error.message );
      return;
    }
    if ( opening !== this.opening ) return;
    const { playlist: list , part , items } = found;
    const item = await this.unlessFinished( found , opening );
    if ( opening !== this.opening ) return;
    if ( items.length === 0 ) {
      this.nothing( I18n.get( "lists.nothing_to_play" ) , part.name );
      return;
    }
    this.queue = items;
    this.useList( list , part );
    // In step already, when the others went on to another playlist.
    await Together.join( part , true );
    if ( opening !== this.opening ) return;
    const others = Together.state;
    const theirs = others && Together.others.length > 0 && items.find( ( each ) => each.entry === others.item );
    if ( theirs ) {
      this.spent = others.played;
      this.open( theirs , { play: play || others.playing , at: Together.expected() , followed: others.playing } );
      return;
    }
    if ( !item ) {
      this.nothing( I18n.get( "lists.not_now" ) , part.name );
      return;
    }
    this.open( item , { play: play } );
  },

  // The player fills the window and says it is loading. Returns the number that
  // tells whether something else was opened since.
  beginOpening( address , play , wanted ) {
    this.oneClick = Boolean( wanted );
    this.address = address;
    this.asked = false;
    this.report( true );
    const opening = this.opening += 1;
    if ( this.driver ) this.driver.pause();
    this.setMode( "full" );
    if ( play ) {
      PlayerMedia.unlock();
      this.goFull( true );
    } else {
      this.fullAtPlay = true;
      this.leftFull = false;
    }
    Dom.text( Dom.get( "player-title" ) , I18n.get( "ui.loading" ) );
    Dom.text( Dom.get( "player-under" ) , "" );
    this.say( "" );
    return opening;
  },

  // The video the playlist was left at or, once that was played to its end, the
  // one after it: round to the top when it was the last.
  async unlessFinished( { playlist: list , items , item } , opening ) {
    if ( !item || item.entry !== list.current ) return item;
    // What is still to be sent is newer. There, 0 says it was finished.
    let spot = this.waitingSpot( item.id );
    let finished = spot === 0;
    if ( spot === null ) {
      try {
        const place = await this.ask( () => Api.place( item.id ) , opening );
        spot = place.spot;
        finished = place.finished;
      } catch ( error ) {
        return item;
      }
    }
    if ( !finished && !( item.endAt > 0 && spot >= item.endAt - this.END_SECONDS ) ) return item;
    const at = items.indexOf( item );
    return [ ...items.slice( at + 1 ) , ...items.slice( 0 , at + 1 ) ].find( ( each ) => this.inTime( each ) );
  },

  // YouTube's playlists had the addresses under /playlists before.
  async isYouTubes( slug , opening ) {
    try {
      await this.playYouTube( slug , opening );
      return true;
    } catch ( error ) {
      return false;
    }
  },

  // The videos of the playlist that is on, and the one to go on with: from
  // where it was left, and round to the top. Past parts with nothing that can
  // play now.
  async findItem( reply ) {
    let found = reply;
    for ( let n = 0; found.playlist; n += 1 ) {
      const items = await this.listItems( found.playlist.id );
      const from = Math.max( 0 , items.findIndex( ( each ) => each.entry === found.playlist.current ) );
      const item = [ ...items.slice( from ) , ...items.slice( 0 , from ) ].find( ( each ) => this.inTime( each ) );
      if ( item || !found.part.next || n >= 8 ) return { ...found , items: items , item: item };
      found = await Api.goOn( found.part.id , found.part.run , "over" , 0 );
    }
    return { ...found , items: [] , item: undefined };
  },

  // ---- One part after another ----

  // The time of this part of a schedule is up, by its length or the clock.
  partIsUp() {
    const part = this.part;
    return Boolean( part ) && !part.queued && ( ( part.length > 0 && part.played >= part.length ) || ( Boolean( part.ends_at ) && Date.now() >= Date.parse( part.ends_at ) ) );
  },

  // Whether another playlist is on after this video, though this one has more.
  // Single videos queued by hand go first.
  partIsDue() {
    const next = this.following();
    return this.partIsUp() || Boolean( this.part && !this.part.queued && this.part.waiting.length > 0 && !( next && next.queued ) );
  },

  // Whether anything plays after this video.
  hasNext() { return Boolean( this.following() || ( this.part && this.part.next ) || this.then.length > 0 ); },

  // The video is over, or not wanted any more: what comes now. auto as in
  // next. False when that was all.
  onward( auto ) {
    const next = this.following();
    if ( this.part && ( this.partIsDue() || ( !next && ( this.part.next || this.part.run ) ) ) ) {
      // Devices in step do not all ask: the one that leads does.
      if ( auto && !Together.lead ) this.waitForLead( next ? "next" : "over" );
      else this.goOn( next ? "next" : "over" , true );
      return true;
    }
    if ( next ) this.go( next , auto );
    else if ( this.then.length > 0 ) this.openList( this.then.shift() , true );
    else return false;
    return true;
  },

  waitForLead( how ) {
    const opening = this.opening;
    window.setTimeout( () => {
      // It may have paused, or come to the end of everything.
      if ( Together.state && !Together.state.playing ) return;
      if ( opening === this.opening && this.part && !this.going ) this.goOn( how , true );
    } , 5000 );
  },

  // Leaves this part for the one after it. how: see GoOn in
  // app/routes/schedules.py. done: the video is over, and the playlist goes on
  // after it another time.
  async goOn( how , done ) {
    if ( this.going || !this.part ) return;
    this.report( true );
    this.going = true;
    const opening = this.opening += 1;
    const part = this.part;
    const next = this.following();
    let found = null;
    try {
      if ( done ) await Api.playingItem( this.list.id , next ? next.entry : "" );
      found = await this.findItem( await Api.goOn( part.id , part.run , how , part.queued ? 0 : part.played ) );
    } catch ( error ) {
      // Without the server it stays with this playlist.
      part.length = 0;
      part.ends_at = null;
    } finally {
      this.going = false;
    }
    if ( opening !== this.opening ) return;
    if ( !found ) {
      if ( !done ) return;
      if ( next ) this.go( next , true );
      else this.over();
      return;
    }
    if ( !found.item ) {
      this.part = found.part;
      if ( this.then.length > 0 ) this.openList( this.then.shift() , true );
      else this.over();
      return;
    }
    this.queue = found.items;
    this.useList( found.playlist , found.part );
    this.open( found.item , { play: true } );
  },

  // Everything was played.
  over() {
    this.tellOver();
    this.setLocked( false );
    if ( this.driver ) this.driver.pause();
    this.told = "";
    this.say( I18n.get( "lists.over" ) );
    Together.acted( false );
    this.paint();
  },

  // Now and then, and as it stops: how much of this part was played.
  tellPart( stopped ) {
    const part = this.part;
    if ( !part || !part.run || !part.fresh || ( !stopped && Date.now() - this.toldPartAt < 15000 ) ) return;
    part.fresh = false;
    this.toldPartAt = Date.now();
    Api.partPlayed( part.id , part.run , part.played ).catch( () => { part.fresh = true; } );
  },

  // An address with nothing behind it to play.
  nothing( words , title ) {
    if ( this.driver ) this.driver.stop();
    this.item = null;
    this.queue = [];
    this.useList( null );
    Dom.text( Dom.get( "player-title" ) , title || I18n.get( "lists.one_heading" ) );
    this.say( words );
  },

  // The playlist changed, here or on another device. What plays goes on, and
  // keeps its spot in the queue also when it has left the playlist.
  async refreshQueue() {
    const list = this.list;
    if ( !list ) return;
    const base = this.part.id;
    let items;
    let now;
    let part;
    try {
      ( { playlist: now , part } = await Api.playing( base ) );
      // Another device went on already, and says so itself.
      if ( !now || now.id !== list.id ) return;
      items = await this.listItems( list.id );
    } catch ( error ) {
      return;
    }
    if ( !this.item || !this.list || this.list.id !== list.id || this.part.id !== base || this.going ) return;
    if ( part.run === this.part.run ) part.played = Math.max( part.played , this.part.played );
    this.part = part;
    this.address = part.slug;
    const here = items.findIndex( ( each ) => each.entry === this.item.entry );
    // The same object: at() looks for it.
    if ( here >= 0 ) items[ here ] = Object.assign( this.item , { queued: items[ here ].queued , limit: items[ here ].limit , startAt: items[ here ].startAt , endAt: items[ here ].endAt , from: items[ here ].from , to: items[ here ].to } );
    else {
      const after = this.queue.slice( this.at() + 1 ).map( ( each ) => items.findIndex( ( other ) => other.entry === each.entry ) ).find( ( at ) => at >= 0 );
      items.splice( after === undefined ? items.length : after , 0 , this.item );
    }
    this.queue = items;
    if ( now.lock !== this.list.lock ) this.lockOn = now.lock;
    this.list = now;
    if ( !this.lockOn ) this.setLocked( false );
    this.paint();
  },

  // Every device goes on from the video that plays.
  tellPlaying() {
    const entry = this.list && this.item.entry;
    if ( !entry || !Together.lead || this.told === entry ) return;
    this.told = entry;
    const list = this.list.id;
    this.ask( () => Api.playingItem( list , entry ) , this.opening ).catch( () => { if ( this.told === entry ) this.told = ""; } );
  },

  // Not wanted: it is collected with the skipped ones, and the next one plays.
  async skip() {
    const item = this.item;
    const list = this.list;
    if ( !item || !item.entry || !list ) return;
    const at = this.driver ? this.driver.time() : 0;
    this.report( true );
    const last = !this.hasNext();
    this.next();
    try {
      await Api.skipItem( list.id , item.entry , at );
    } catch ( error ) {
      this.say( error.message );
      return;
    }
    this.askWhy( item );
    if ( last ) this.say( I18n.get( "lists.over" ) );
  },

  // One tap says why, or nothing at all: it goes by itself.
  askWhy( item ) {
    const box = Dom.get( "player-why" );
    window.clearTimeout( this.whyTimer );
    Dom.show( box , Boolean( item ) );
    if ( !item ) return;
    if ( !this.locked ) this.touched();
    const button = ( words , look , press ) => Dom.el( "button" , { class: "btn btn-sm " + look , text: words , attrs: { type: "button" } , on: { click: async () => {
      this.askWhy( null );
      try {
        await press();
      } catch ( error ) {
        this.say( error.message );
      }
    } } } );
    box.replaceChildren(
      Dom.el( "span" , { class: "player-why-title" , text: Managed.words( "skips.skipped" , { title: item.title || item.id } ) } ),
      ...Lists.REASONS.map( ( why ) => button( I18n.get( "skips.why_" + why ) , "btn-outline-light" , () => Api.explainSkip( item.id , why ) ) ),
      button( I18n.get( "skips.undo" ) , "btn-warning" , async () => {
        await Api.undoSkip( item.id );
        await this.refreshQueue();
        const back = this.queue.find( ( each ) => each.entry === item.entry );
        if ( back ) this.go( back );
      } ),
    );
    this.whyTimer = window.setTimeout( () => this.askWhy( null ) , 15000 );
  },

  // ---- Lock, and buttons that come and go ----
  //
  // With the buttons over the video (PlayerPrefs, "over"), they fade a few
  // seconds after the last touch, and the lock's slider with them: a tap brings
  // back whichever it is. A sheet of glass over the video (player-shade) hears
  // that tap, because one on YouTube's frame never reaches this page. It lies
  // there only once the video plays: the first tap has to be YouTube's own on
  // an iPhone or iPad, and so has one on an ad before the video.
  //
  // With the buttons under it, nothing covers the video, as YouTube's rules
  // want. A lock then turns off every button and key of ours, and what happens
  // to YouTube's own player is undone: a pause plays on, a scrub goes back.

  isOver() { return PlayerPrefs.get( "buttons" ) === "over" && this.screen() !== "apple"; },

  // Waiting for a tap on the video itself.
  cold() { return this.driver === PlayerYouTube && ( PlayerYouTube.mustBeTapped() || Dom.get( "player" ).classList.contains( "player-blocked" ) ); },

  // Ready to play and go to fullscreen in one tap on the glass, or on Play.
  warm() { return this.driver === PlayerYouTube && PlayerYouTube.warmth !== ""; },

  startWarm() {
    this.fullAtPlay = false;
    this.say( "" );
    // First: Safari lets this tap count for both, in this order.
    PlayerYouTube.playWarm();
    this.goFull( true );
    this.paint();
  },

  initTouch() {
    const box = Dom.get( "player" );
    // Capture: also what a button does with the press for itself.
    [ "pointerdown" , "keydown" , "input" ].forEach( ( name ) => Dom.get( "player" ).querySelector( ".player-panel" ).addEventListener( name , () => this.touched() , true ) );
    box.addEventListener( "pointermove" , ( event ) => { if ( event.pointerType === "mouse" ) this.touched(); } );
    const stage = box.querySelector( ".player-stage" );
    stage.addEventListener( "pointerdown" , ( event ) => { this.pressedWith = event.pointerType; } );
    stage.addEventListener( "click" , () => this.tapped() );
    stage.addEventListener( "dblclick" , () => { if ( this.pressedWith === "mouse" && this.isOver() && !this.locked ) this.toggleFullscreen(); } );
    document.addEventListener( "keydown" , ( event ) => { if ( event.key === "Tab" && this.item && box.dataset.mode === "full" ) this.touched(); } );
    const slider = Dom.get( "player-unlock" );
    // A slide, not a tap: it has to begin at the lock's end of the bar.
    let bad = false;
    slider.addEventListener( "pointerdown" , ( event ) => {
      const bar = slider.getBoundingClientRect();
      bad = event.clientX - bar.left > bar.width / 4;
    } );
    slider.addEventListener( "input" , () => {
      if ( bad ) slider.value = "0";
      else if ( Number( slider.value ) >= 95 ) this.unlock();
    } );
    slider.addEventListener( "change" , () => {
      slider.value = "0";
      bad = false;
    } );
  },

  // On the video. A mouse plays and pauses, as it does everywhere; a finger
  // shows the buttons and puts them away.
  tapped() {
    const box = Dom.get( "player" );
    if ( box.dataset.mode !== "full" ) return;
    if ( this.warm() ) {
      this.startWarm();
      return;
    }
    if ( this.fullAtPlay && !PlayerYouTube.ready && ( this.loading || !this.item ) ) {
      this.asked = true;
      if ( PlayerYouTube.waiting ) PlayerYouTube.waiting.play = true;
      PlayerMedia.unlock();
      this.goFull( true );
      return;
    }
    if ( this.oneClick && !this.locked && this.driver && this.driver.playing() ) {
      this.clickedOnce();
      return;
    }
    if ( this.fullDue && this.pressedWith !== "mouse" ) {
      this.fullDue = false;
      this.say( "" );
      this.goFull( true );
      return;
    }
    if ( this.pressedWith === "mouse" && this.isOver() && !this.locked ) {
      this.toggle();
      this.touched();
      return;
    }
    if ( this.more ) this.showMore( false );
    else if ( this.isOver() && !Dom.get( "player-places" ).hidden ) this.showPlaces( false );
    else if ( this.isOver() && !Dom.get( "player-words" ).hidden ) Censor.showWords( false );
    else if ( PlayerPrefs.get( "buttons" ) !== "always" && !box.classList.contains( "player-idle" ) && this.driver && this.driver.playing() ) this.setIdle( true );
    else this.touched();
  },

  touched() {
    this.touchedAt = Date.now();
    this.setIdle( false );
  },

  setIdle( idle ) { Dom.get( "player" ).classList.toggle( "player-idle" , idle ); },

  // Apple's own fullscreen is Apple's: nothing here can lock it.
  canLock() { return this.screen() !== "apple"; },

  toggleLock() {
    this.lockOn = !this.lockOn;
    this.setLocked( this.lockOn && this.canLock() );
    this.paint();
  },

  unlock() {
    this.setLocked( false );
    this.touched();
    this.say( I18n.get( "player.unlocked" ) );
  },

  setLocked( locked ) {
    this.locked = locked;
    this.puttingBack = null;
    this.undone = [];
    Dom.get( "player" ).classList.toggle( "player-locked" , locked );
    Dom.show( Dom.get( "player-lockbar" ) , locked );
    Dom.get( "player-unlock" ).value = "0";
    if ( !locked ) return;
    this.showPlaces( false );
    this.showMore( false );
  },

  // Looked at while it plays: is it time to lock, or to put the buttons away?
  settle() {
    const still = Date.now() - this.touchedAt;
    const asking = this.offered || !Dom.get( "player-why" ).hidden || !Dom.get( "player-places" ).hidden || !Dom.get( "player-words" ).hidden;
    if ( asking || this.scrubbing || this.oneClick ) return;
    if ( this.more ) {
      if ( still > this.MORE_AFTER_MS ) this.showMore( false );
      return;
    }
    if ( this.lockOn && !this.locked && this.canLock() && still > this.LOCK_AFTER_MS ) this.setLocked( true );
    if ( PlayerPrefs.get( "buttons" ) !== "always" && still > this.HIDE_AFTER_MS ) this.setIdle( true );
  },

  // Paused while locked: it plays on. Three times in ten seconds is someone
  // who means it, so then the lock opens.
  playOn() {
    const opening = this.opening;
    window.setTimeout( () => {
      if ( !this.locked || Censor.holding || Together.pausedByOthers() || opening !== this.opening || document.hidden || !this.driver || this.driver.playing() ) return;
      const length = this.driver.length();
      if ( length > 0 && length - this.driver.time() < 1 ) return;
      const now = Date.now();
      this.undone = [ ...this.undone.filter( ( each ) => now - each < 10000 ) , now ];
      if ( this.undone.length >= 3 ) this.unlock();
      else this.driver.play();
    } , 300 );
  },

  // Scrubbed while locked: back to where it was. True while that is under way.
  goBack( place ) {
    const now = Date.now();
    if ( !this.puttingBack ) {
      this.puttingBack = { place: this.stretch.end , until: now + 4000 };
      this.driver.seek( this.stretch.end );
      return true;
    }
    if ( Math.abs( place - this.puttingBack.place ) <= 1.5 ) {
      this.puttingBack = null;
      this.last = null;
      return false;
    }
    // It will not go: better open than stuck.
    if ( now > this.puttingBack.until ) {
      this.unlock();
      return false;
    }
    return true;
  },

  // Asks again for a few seconds when the server is briefly out of reach: one
  // lost answer must not lose the place or the playlist.
  async ask( question , opening ) {
    for ( const wait of [ 500 , 1500 , 3000 , 0 ] ) {
      try {
        return await question();
      } catch ( error ) {
        const passing = !error.status || error.status === 429 || error.status >= 500;
        if ( !passing || wait === 0 || opening !== this.opening ) throw error;
        await Together.pause( wait );
      }
    }
    return null;
  },

  async open( item , options ) {
    this.report( true );
    const opening = this.opening += 1;
    if ( !options.followed && ( !this.item || this.item.entry !== item.entry || !item.entry ) ) this.spent = this.keptSpent( item );
    this.item = item;
    this.loading = true;
    this.starting = Boolean( options.play );
    this.run = null;
    this.stretch = null;
    this.last = null;
    this.meant = null;
    this.left = [];
    this.spot = 0;
    this.puttingBack = null;
    this.offer( false );
    this.say( "" );
    this.showPlaces( false );
    this.paint();
    if ( !item.url && !item.title ) this.retitleNow();
    const censored = Censor.begin( item , opening );
    let place = null;
    try {
      place = this.ahead && this.ahead.id === item.id && this.ahead.place ? this.ahead.place : await this.ask( () => Api.place( item.id ) , opening );
    } catch ( error ) {
      // Without the server it still plays, from the start or from what is
      // waiting here to be sent.
    }
    // On a new device: nothing may play before the history setting is known.
    await PlayerPrefs.loaded;
    await censored;
    if ( opening !== this.opening ) return;
    const waiting = this.waitingSpot( item.id );
    const left = waiting !== null ? waiting : place ? place.spot : 0;
    // It begins where the playlist says: never played here, or only a part of
    // it is wanted and it was left outside that.
    const fresh = item.endAt > 0 ? left < item.startAt || left >= item.endAt - this.END_SECONDS : item.startAt > 0 && waiting === null && place && !place.finished && place.trail.length === 0;
    const at = options.at !== undefined ? options.at : fresh ? item.startAt : left;
    if ( !options.followed ) Together.opened( item , at , options.play , options.auto );
    this.spot = at;
    this.left = place ? place.trail.map( ( each ) => each.at ).reverse().filter( ( each ) => Math.abs( each - at ) > this.JOIN_SECONDS ) : [];
    if ( at > this.JOIN_SECONDS && !options.followed && !fresh ) this.say( Managed.words( place && place.guessed ? "player.resumed_guess" : "player.resumed" , { time: Videos.length( Math.floor( at ) ) } ) );
    if ( !place && waiting === null && options.at === undefined ) this.say( I18n.get( "player.no_place" ) );
    const driver = item.url ? PlayerMedia : PlayerYouTube;
    if ( this.driver && this.driver !== driver ) this.driver.stop();
    this.driver = driver;
    Dom.show( Dom.get( "player-youtube" ) , driver === PlayerYouTube );
    PlayerMedia.show( driver === PlayerMedia );
    Volume.begin( place );
    Censor.load( at );
    try {
      await driver.load( item , at , options.play || this.asked , this.screen() !== "apple" );
    } catch ( error ) {
      if ( opening === this.opening ) this.say( error.message );
    }
    this.ahead = null;
    if ( opening !== this.opening ) return;
    this.asked = false;
    this.paint();
  },

  // Goes on to another video of the queue. The address follows while the
  // player fills the window; it is not a step for the Back button.
  go( item , auto ) {
    if ( Dom.get( "player" ).dataset.mode === "full" && Nav.current() === "watch" ) window.history.replaceState( null , "" , this.path( item.id ) );
    this.open( item , { play: true , auto: Boolean( auto ) } );
  },

  at() { return this.queue.indexOf( this.item ); },

  // auto: nobody pressed anything, the one before is over.
  next( auto ) { if ( !this.onward( Boolean( auto ) ) && this.driver ) this.driver.pause(); },

  // Its time is up: the next one plays, and this one goes on from here
  // another time.
  timeUp() {
    this.spent = 0;
    this.keepSpent();
    this.report( true );
    if ( this.onward( true ) ) {
      this.say( I18n.get( "player.time_up" ) );
      return;
    }
    if ( this.list ) Api.playingItem( this.list.id , "" ).catch( () => {} );
    this.over();
  },

  // The part of it that was wanted was played.
  partOver() {
    this.spent = 0;
    this.keepSpent();
    this.report( true );
    if ( this.sleepAtEnd ) {
      this.fallAsleep();
      return;
    }
    if ( this.onward( true ) ) return;
    if ( this.list ) Api.playingItem( this.list.id , "" ).catch( () => {} );
    this.over();
  },

  // A reload does not begin the time limit again.
  keepSpent() { if ( this.item && this.item.entry && this.item.limit > 0 ) this.remember( "spent" , JSON.stringify( { entry: this.item.entry , spent: Math.round( this.spent ) , at: Date.now() } ) ); },

  keptSpent( item ) {
    if ( !item.entry || !item.limit ) return 0;
    try {
      const kept = JSON.parse( this.setting( "spent" , "{}" ) );
      return kept.entry === item.entry && Date.now() - kept.at < 6 * 3600 * 1000 ? kept.spent : 0;
    } catch ( error ) {
      return 0;
    }
  },

  previous() {
    const item = this.queue[ this.at() - 1 ];
    if ( item ) this.go( item );
    else this.seek( 0 );
  },

  close() {
    this.report( true );
    this.oneClick = false;
    if ( this.silent ) this.unsilence();
    this.useList( null );
    this.setLocked( false );
    this.lockOn = false;
    this.opening += 1;
    Censor.end();
    if ( this.driver ) this.driver.stop();
    this.leaveFullscreen();
    this.item = null;
    this.queue = [];
    this.then = [];
    const full = Dom.get( "player" ).dataset.mode === "full";
    this.setMode( "" );
    if ( full ) this.leaveScreen();
  },

  shrink() {
    this.leaveFullscreen();
    this.leaveScreen();
  },

  // Back to the screen the video was opened from, or the first one when the
  // page began here.
  leaveScreen() {
    if ( !this.onScreen() ) return;
    if ( this.cameFrom ) Nav.go( this.cameFrom );
    else Nav.show( Nav.landing() );
  },

  expand() { if ( this.item ) Nav.go( this.part ? "/play/" + encodeURIComponent( this.part.slug ) : this.path( this.item.id ) ); },

  // ---- Buttons ----

  toggle() {
    if ( !this.driver ) return;
    if ( this.warm() ) this.startWarm();
    else if ( this.driver.playing() ) this.driver.pause();
    else {
      // In Safari every press of play does, also after fullscreen was left.
      this.goFull( this.safari() );
      // A link may come after a video: the tap counts for it too.
      if ( this.driver !== PlayerMedia ) PlayerMedia.unlock();
      this.driver.play();
    }
  },

  seek( to ) {
    if ( !this.driver ) return;
    const length = this.driver.length();
    const place = Math.max( 0 , length > 0 ? Math.min( to , length - 1 ) : to );
    this.meant = { place: place , at: performance.now() };
    Censor.going( place );
    this.driver.seek( place );
    this.offer( false );
    Together.acted( true );
  },

  // To where the other devices are. No place to come back from.
  follow( to ) {
    this.meant = { place: to , at: performance.now() };
    this.returning = true;
    Censor.going( to );
    this.driver.seek( Math.max( 0 , to ) );
  },

  // From here on it is a new playing: another device told of the last part, or
  // will tell of the next.
  freshRun() {
    if ( !this.run ) return;
    this.run = null;
    this.stretch = null;
    this.last = null;
    this.spot = this.driver ? this.driver.time() : 0;
  },

  jump( by ) { if ( this.driver ) this.seek( this.driver.time() + by ); },

  // The place before the last jump; again for the one before that.
  takeBack() {
    if ( !this.driver ) return;
    const here = this.driver.time();
    while ( this.left.length > 0 && Math.abs( this.left[ this.left.length - 1 ] - here ) <= this.JOIN_SECONDS ) this.left.pop();
    const place = this.left.pop();
    if ( place === undefined ) return;
    this.returning = true;
    this.seek( place );
    this.driver.play();
    this.say( Managed.words( "player.took_back" , { time: Videos.length( Math.floor( place ) ) } ) );
    this.paint();
  },

  // ---- The bar to choose a place on ----

  initSeek() {
    const bar = Dom.get( "player-seek" );
    bar.addEventListener( "input" , () => {
      this.scrubbing = true;
      this.paintTime();
    } );
    // Also a drag that ends where it began, which changes nothing.
    const done = () => { this.scrubbing = false; };
    bar.addEventListener( "change" , () => {
      done();
      this.seek( Number( bar.value ) );
      this.touched();
    } );
    [ "pointerup" , "pointercancel" , "blur" ].forEach( ( name ) => bar.addEventListener( name , () => window.setTimeout( done ) ) );
  },

  // ---- Following what plays ----

  onHeard( what , detail ) {
    Censor.look();
    // On an iPhone or iPad trying would spoil the tap that starts it.
    if ( what === "blocked" && this.oneClick && !this.silent && !this.apple() ) {
      this.silent = true;
      this.driver.playSilent();
      return;
    }
    if ( what === "playing" && this.driver.current() ) {
      this.loading = false;
      Volume.playing();
      Dom.get( "player" ).classList.remove( "player-blocked" );
      if ( this.fullAtPlay ) {
        this.goFull( false );
        window.setTimeout( () => this.missedFull() , 700 );
      }
      this.fullAtPlay = false;
      if ( this.oneClick ) this.sayOneClick();
      const rate = Together.lead || !Together.state ? Number( this.setting( "rate" , "1" ) ) : Together.state.rate;
      // YouTube starts every video at its usual speed.
      if ( this.driver.rate() !== rate ) this.driver.setRate( rate );
      this.tellPlaying();
    }
    // Not for a wait for the network, nor between two videos.
    const stopped = [ "blocked" , "error" ].includes( what ) || ( what === "ended" && !this.hasNext() ) || ( what === "paused" && !( this.driver.length() - this.driver.time() < 1 ) );
    if ( stopped && !this.locked ) this.touched();
    if ( what === "blocked" ) {
      this.setLocked( false );
      Dom.get( "player" ).classList.add( "player-blocked" );
      this.fullAtPlay = true;
      this.say( I18n.get( this.driver === PlayerYouTube ? "player.tap_video" : "player.tap_play" ) );
    }
    if ( what === "warm" ) {
      this.setLocked( false );
      this.touched();
      this.say( I18n.get( this.isOver() ? "player.tap_start" : "player.tap_play" ) );
    }
    if ( what === "error" ) this.failed( detail );
    if ( what === "other" ) Volume.apply();
    this.look();
    if ( what === "paused" ) {
      this.last = null;
      this.report( true );
      if ( this.locked ) this.playOn();
    }
    if ( what === "playing" || what === "paused" ) Together.acted( false );
    if ( what === "ended" ) this.ended();
    this.paint();
  },

  failed( code ) {
    const key = { 100: "player.error_gone" , 101: "player.error_blocked" , 150: "player.error_blocked" , media: "player.error_media" }[ code ] || "player.error_other";
    const more = this.hasNext();
    this.say( I18n.get( key ) + ( more ? " " + I18n.get( "player.error_next" ) : "" ) );
    if ( !more ) {
      this.setLocked( false );
      return;
    }
    const opening = this.opening;
    window.setTimeout( () => { if ( opening === this.opening ) this.next( true ); } , 4000 );
  },

  // Four times a second: did it play on from the last look, or jump?
  look() {
    if ( !this.item || !this.driver ) return;
    // Also while it loads: captions can be there before the picture.
    Volume.useCaptions();
    if ( this.loading || this.going ) return;
    Censor.look();
    if ( this.sleepAt > 0 && Date.now() >= this.sleepAt ) this.fallAsleep();
    Together.tick();
    Volume.heed();
    if ( !this.driver.playing() || !this.driver.current() ) {
      this.last = null;
      this.paintTime();
      return;
    }
    const now = { place: this.driver.time() , at: performance.now() };
    if ( this.locked && this.stretch && ( this.puttingBack || ( !this.meant && !this.goesOn( now ) ) ) && this.goBack( now.place ) ) return;
    this.settle();
    // Played up to its end, not jumped past it.
    const over = this.item.endAt > 0 && Boolean( this.last ) && this.last.place < this.item.endAt && now.place >= this.item.endAt && this.goesOn( now );
    if ( this.goesOn( now ) ) {
      const gained = now.place - this.stretch.end;
      if ( gained > 0 ) {
        this.run.seconds += gained;
        this.stretch.end = now.place;
      }
      this.stretch.until = Date.now() / 1000;
      if ( this.last ) this.countTime( ( now.at - this.last.at ) / 1000 );
      this.offerIfSettled();
    } else this.begin( now.place );
    this.last = now;
    // While it plays, a word about where it began is soon old.
    if ( this.saidAt > 0 && !this.oneClick && Date.now() - this.saidAt > 8000 ) {
      this.say( "" );
      this.saidAt = 0;
    }
    this.paintTime();
    const length = this.driver.length();
    if ( this.item.limit > 0 && this.spent >= this.item.limit && Together.lead ) {
      this.timeUp();
      return;
    }
    if ( over && Together.lead ) {
      this.partOver();
      return;
    }
    if ( this.part && this.part.cut && Together.lead && this.partIsUp() ) {
      this.goOn( "next" , false );
      return;
    }
    if ( ( length > 0 && length - now.place < 20 ) || ( this.item.endAt > now.place && this.item.endAt - now.place < 20 ) ) this.lookAhead();
    // Apple's fullscreen has to be handed the next video before this one ends.
    if ( this.screen() === "apple" && length > 0 && length - now.place < this.EARLY_SECONDS && this.hasNext() && !this.sleepAtEnd ) this.ended();
  },

  // Seconds really played, for the limits of the video and of the part.
  countTime( seconds ) {
    this.spent += seconds;
    if ( !this.part || !this.part.run ) return;
    if ( !this.part.queued ) this.part.played += seconds;
    this.part.fresh = true;
  },

  // The same link again, where it is.
  reload() {
    const at = this.driver.time();
    this.last = null;
    this.driver.load( this.item , at , !this.driver.paused() , this.screen() !== "apple" );
  },

  // So the next video can start at its place without a wait.
  async lookAhead() {
    const item = this.following();
    if ( !item || ( this.ahead && this.ahead.id === item.id ) ) return;
    this.ahead = { id: item.id , place: null };
    try {
      this.ahead.place = await Api.place( item.id );
    } catch ( error ) {
      this.ahead = null;
    }
  },

  goesOn( now ) {
    if ( !this.stretch ) return false;
    // After a pause, or while it was loading.
    if ( !this.last ) return Math.abs( now.place - this.stretch.end ) <= 1.5 && !this.meant;
    const played = now.place - this.last.place;
    // More than could have played since the last look is a jump.
    return played >= -0.5 && played <= ( now.at - this.last.at ) / 1000 * this.driver.rate() + 1.5;
  },

  // A new stretch, from place. The end of the one before is kept to go back to.
  begin( place ) {
    const meant = Boolean( this.meant && performance.now() - this.meant.at < 10000 && Math.abs( place - this.meant.place ) < 10 );
    this.meant = null;
    // Scrubbed in YouTube's own player.
    if ( !meant && this.stretch ) Together.acted( true );
    let before = this.stretch;
    // A moment on the way to somewhere is no stretch.
    if ( before && before.end - before.start < 0.5 && this.run.stretches.length > 1 ) {
      this.run.stretches.pop();
      before = this.run.stretches[ this.run.stretches.length - 1 ];
    }
    if ( !this.run ) {
      const now = new Date();
      const day = [ now.getFullYear() , String( now.getMonth() + 1 ).padStart( 2 , "0" ) , String( now.getDate() ).padStart( 2 , "0" ) ].join( "-" );
      this.run = { id: this.newId() , seconds: 0 , stretches: [] , day: day , n: 0 };
    }
    const seconds = Date.now() / 1000;
    const from = before ? before.end : this.spot;
    const steady = meant || Math.abs( place - from ) <= this.JOIN_SECONDS;
    this.stretch = { n: this.run.n , start: place , end: place , at: seconds , until: seconds , meant: meant , steady: steady };
    this.run.n += 1;
    this.run.stretches.push( this.stretch );
    if ( this.run.stretches.length > this.MAX_STRETCHES ) this.trim();
    const jumped = Math.abs( place - from ) > this.JOIN_SECONDS;
    // Pressing a button several times is one jump: a moment between two
    // presses is no place to go back to.
    // After a scrub, any place that was not itself a scrub is worth keeping.
    const worth = before ? before.end - before.start >= this.LEAST_SECONDS || ( !meant && before.steady ) : from > 0;
    if ( jumped && worth && !this.returning ) this.left.push( from );
    this.returning = false;
    if ( jumped && !meant && worth ) this.offer( true , from );
    this.paint();
  },

  // The shortest goes, but never one of the last few.
  trim() {
    const rows = this.run.stretches;
    let at = 0;
    for ( let n = 1; n < rows.length - 20; n += 1 ) {
      if ( rows[ n ].end - rows[ n ].start < rows[ at ].end - rows[ at ].start ) at = n;
    }
    rows.splice( at , 1 );
  },

  isSteady() {
    return Boolean( this.stretch ) && ( this.stretch.steady || this.stretch.end - this.stretch.start >= this.SETTLE_SECONDS );
  },

  offerIfSettled() {
    if ( this.offered && this.isSteady() ) this.offer( false );
  },

  // The end counts when it was played to. When a scrub landed there, it asks.
  ended() {
    if ( this.going ) return;
    const length = this.driver.length();
    const there = this.stretch && length > 0 && length - this.stretch.end <= this.END_SECONDS;
    if ( length > 0 && !there ) this.begin( length );
    if ( length > 0 && !this.isSteady() ) {
      this.report( true );
      this.offer( true , this.left[ this.left.length - 1 ] );
      return;
    }
    this.report( true );
    if ( this.sleepAtEnd ) {
      this.fallAsleep();
      return;
    }
    if ( this.onward( true ) ) return;
    this.tellOver();
    this.setLocked( false );
    if ( this.list ) this.say( I18n.get( "lists.over" ) );
  },

  newId() {
    // randomUUID is only there on https and localhost.
    if ( window.crypto.randomUUID ) return window.crypto.randomUUID();
    return [ ...window.crypto.getRandomValues( new Uint8Array( 16 ) ) ].map( ( each ) => each.toString( 16 ).padStart( 2 , "0" ) ).join( "" );
  },

  // ---- Reports ----

  // stopped: a pause, the end, another video or leaving the page.
  report( stopped ) {
    const run = this.run;
    // Another device tells of this playing.
    if ( !run || !this.item || run.stretches.length === 0 || !Together.lead ) return;
    this.keepSpent();
    this.tellPart( stopped );
    const moved = run.reported !== run.seconds + ":" + run.n;
    if ( !moved && !( stopped && !run.told ) ) return;
    run.reported = run.seconds + ":" + run.n;
    run.told = stopped;
    const round = ( value ) => Math.round( Math.max( 0 , value ) * 100 ) / 100;
    this.keep( {
      video_id: this.item.id , run: run.id , duration: round( this.driver.length() ) , seconds: round( run.seconds ) , device: this.device() , day: run.day ,
      title: ( Videos.youtubeTitle( this.item ) || this.driver.title() ).slice( 0 , 300 ) , playlist: this.playlistId() , over: Boolean( run.over ) , channel: ( this.item.channel || this.driver.channel() ).slice( 0 , 300 ) , stopped: stopped ,
      stretches: run.stretches.map( ( each ) => ( { n: each.n , start: round( each.start ) , end: round( each.end ) , at: round( each.at ) , until: round( each.until ) , meant: each.meant } ) ) ,
    } );
    this.send( stopped );
  },

  // The playlist or schedule that plays, for the server.
  playlistId() {
    if ( this.part ) return this.part.id;
    return this.address.startsWith( this.YOUTUBES ) ? this.address.slice( this.YOUTUBES.length ) : "";
  },

  // Nothing comes after this video.
  tellOver() {
    const run = this.run;
    if ( !run ) return;
    run.over = true;
    run.told = false;
    this.report( true );
    run.over = false;
  },

  // What the server has not confirmed: run -> its newest report. Kept per
  // account, so nobody's playing is ever sent as another person's.
  outbox: null,

  storeName() { return "player-unsent-" + ( App.currentUser ? App.currentUser.id : "" ); },

  unsent() {
    if ( this.outbox ) return this.outbox;
    try {
      this.outbox = JSON.parse( window.localStorage.getItem( this.storeName() ) ) || {};
    } catch ( error ) {
      this.outbox = {};
    }
    return this.outbox;
  },

  saveUnsent() {
    try {
      const rows = this.unsent();
      if ( Object.keys( rows ).length > 0 ) window.localStorage.setItem( this.storeName() , JSON.stringify( rows ) );
      else window.localStorage.removeItem( this.storeName() );
    } catch ( error ) { /* storage blocked or full: it is still in memory */ }
  },

  keep( report ) {
    const rows = this.unsent();
    rows[ report.run ] = report;
    Object.keys( rows ).slice( 0 , -200 ).forEach( ( run ) => delete rows[ run ] );
    this.saveUnsent();
  },

  // Where a report that is still waiting says this video was left.
  waitingSpot( id ) {
    const mine = Object.values( this.unsent() ).filter( ( each ) => each.video_id === id );
    if ( mine.length === 0 ) return null;
    const newest = mine.reduce( ( a , b ) => ( b.stretches[ b.stretches.length - 1 ].until > a.stretches[ a.stretches.length - 1 ].until ? b : a ) );
    let spot = null;
    newest.stretches.forEach( ( each ) => {
      if ( spot === null || each.meant || Math.abs( each.start - spot ) <= this.JOIN_SECONDS || each.end - each.start >= this.SETTLE_SECONDS ) spot = each.end;
    } );
    return newest.duration > 0 && spot >= newest.duration - this.END_SECONDS ? 0 : spot;
  },

  async send( leaving ) {
    const reports = Object.values( this.unsent() ).slice( 0 , 50 );
    if ( reports.length === 0 || ( this.sending && !leaving ) ) return;
    this.sending = true;
    try {
      await Api.sendPlaces( reports , leaving );
      this.forget( reports );
    } catch ( error ) {
      // Refused for good: the same words would be refused again.
      if ( error.status === 400 || error.status === 422 ) this.forget( reports );
    } finally {
      this.sending = false;
    }
  },

  forget( reports ) {
    const rows = this.unsent();
    // One that grew meanwhile is still to be sent.
    reports.forEach( ( each ) => { if ( rows[ each.run ] === each ) delete rows[ each.run ]; } );
    this.saveUnsent();
  },

  // ---- Fullscreen ----

  // Something was started. chosen: another video or playlist, and not only
  // Play, which leaves the window as it is once someone left fullscreen.
  goFull( chosen ) {
    if ( chosen ) {
      this.leftFull = false;
      this.touched();
    }
    if ( this.screen() === "real" && !this.leftFull && Dom.get( "player" ).dataset.mode === "full" ) this.enterFullscreen();
  },

  // It plays, but the browser did not let it go to fullscreen.
  missedFull() {
    if ( this.fullscreenElement() || this.leftFull || !this.touch() || !this.isOver() || this.screen() !== "real" || Dom.get( "player" ).dataset.mode !== "full" ) return;
    this.fullDue = true;
    this.say( I18n.get( "player.tap_fullscreen" ) );
    this.touched();
  },

  enterFullscreen() {
    const box = Dom.get( "player" );
    const enter = box.requestFullscreen || box.webkitRequestFullscreen;
    if ( !enter || this.fullscreenElement() ) return;
    // Refused outside a tap: it fills the window instead.
    Promise.resolve( enter.call( box ) ).catch( () => {} );
  },

  fullscreenElement() { return document.fullscreenElement || document.webkitFullscreenElement || null; },

  leaveFullscreen() {
    if ( !this.fullscreenElement() ) return;
    Promise.resolve( ( document.exitFullscreen || document.webkitExitFullscreen ).call( document ) ).catch( () => {} );
  },

  toggleFullscreen() {
    if ( this.fullscreenElement() ) this.leaveFullscreen();
    else this.enterFullscreen();
  },

  chooseScreen( screen ) {
    this.remember( "screen" , screen === "apple" ? "apple" : "" );
    // Where there is no real fullscreen, filling the window says nothing about
    // the other devices.
    if ( screen !== "apple" && this.canFullscreen() ) PlayerPrefs.set( "fullscreen" , screen === "real" ? "on" : "off" );
    if ( screen === "apple" ) this.setLocked( false );
    if ( screen !== "real" ) this.leaveFullscreen();
    else this.enterFullscreen();
    // Apple's player needs a frame of its own, opened at the same place.
    if ( this.driver && this.item && PlayerYouTube.inline !== ( screen !== "apple" ) ) this.open( this.item , { play: false , at: this.driver.time() } );
    this.paint();
  },

  // ---- Sleep and speed ----

  chooseSleep( value ) {
    this.sleepAtEnd = value === "end";
    this.sleepAt = Number( value ) > 0 ? Date.now() + Number( value ) * 60000 : 0;
    this.paint();
  },

  fallAsleep() {
    this.sleepAt = 0;
    this.sleepAtEnd = false;
    this.setLocked( false );
    Dom.get( "player-sleep" ).value = "";
    this.driver.pause();
    this.say( I18n.get( "player.slept" ) );
  },

  fillMenus() {
    const option = ( value , text ) => Dom.el( "option" , { text: text , attrs: { value: value } } );
    const rate = Dom.get( "player-rate" );
    rate.replaceChildren( ...this.RATES.map( ( each ) => option( String( each ) , each + "×" ) ) );
    rate.value = this.setting( "rate" , "1" );
    rate.addEventListener( "change" , () => {
      this.remember( "rate" , rate.value );
      if ( this.driver ) this.driver.setRate( Number( rate.value ) );
      Together.acted( false );
    } );
    const together = Dom.get( "player-together" );
    together.replaceChildren( ...[ "" , "on" , "off" ].map( ( each ) => option( each , I18n.get( "player.together_" + ( each || "usual" ) ) ) ) );
    together.addEventListener( "change" , () => this.setTogether( together.value ) );
    const sleep = Dom.get( "player-sleep" );
    sleep.replaceChildren( option( "" , I18n.get( "player.sleep_off" ) ) , option( "end" , I18n.get( "player.sleep_end" ) ) ,
      ...this.SLEEP_MINUTES.map( ( each ) => option( String( each ) , I18n.get( "player.sleep_minutes" ).replace( "{minutes}" , String( each ) ) ) ) );
    sleep.addEventListener( "change" , () => this.chooseSleep( sleep.value ) );
    const screen = Dom.get( "player-screen" );
    screen.replaceChildren( ...this.screens().map( ( each ) => option( each , I18n.get( "player.screen_" + each ) ) ) );
    screen.addEventListener( "change" , () => this.chooseScreen( screen.value ) );
    const buttons = Dom.get( "player-show" );
    buttons.replaceChildren( ...PlayerPrefs.options( "buttons" ).map( ( each ) => option( each.value , each.label ) ) );
    buttons.addEventListener( "change" , () => PlayerPrefs.set( "buttons" , buttons.value ) );
    [ "design" , "history" ].forEach( ( name ) => {
      const select = Dom.get( "player-" + name );
      select.replaceChildren( ...PlayerPrefs.options( name ).map( ( each ) => option( each.value , each.label ) ) );
      select.addEventListener( "change" , () => PlayerPrefs.set( name , select.value ) );
    } );
    Dom.show( Dom.get( "player-screen-box" ) , this.screens().length > 1 );
    Dom.show( Dom.get( "player-fullscreen" ) , this.canFullscreen() );
  },

  // For this device only: "on", "off", or "" as the settings say.
  setTogether( value ) {
    this.remember( "together" , value );
    Together.sync();
    this.paint();
  },

  // Set here, on the Player screen or on another device.
  prefsChanged() {
    Volume.prefsChanged();
    Censor.refresh();
    Together.sync();
    if ( !this.item || !this.driver ) return;
    this.touched();
    this.paint();
    // YouTube's own buttons come and go only with a new frame, and so does its
    // watch history. For the buttons alone, an iPhone or iPad keeps the frame.
    if ( this.driver !== PlayerYouTube || !PlayerYouTube.player ) return;
    const bare = PlayerYouTube.inline && this.isOver();
    const moves = PlayerYouTube.moves();
    if ( this.loading ) {
      if ( moves ) PlayerYouTube.move( this.item ).then( () => this.paint() , ( error ) => this.say( error.message ) );
      return;
    }
    if ( !moves && ( PlayerYouTube.bare === bare || ( PlayerYouTube.started && this.apple() ) ) ) return;
    this.open( this.item , { play: !this.driver.paused() , at: this.driver.time() , followed: true } );
  },

  showMore( open ) {
    this.more = open;
    Dom.get( "player" ).classList.toggle( "player-more-open" , open );
    Dom.get( "player-more" ).setAttribute( "aria-expanded" , String( open ) );
    if ( open ) this.showPlaces( false );
  },

  // ---- Places ----

  togglePlaces() { this.showPlaces( Dom.get( "player-places" ).hidden ); },

  async showPlaces( open ) {
    const box = Dom.get( "player-places" );
    Dom.show( box , open );
    if ( open ) Censor.showWords( false );
    Dom.get( "player-places-button" ).setAttribute( "aria-expanded" , String( open ) );
    if ( !open || !this.item ) return;
    if ( this.more ) this.showMore( false );
    this.report( true );
    const list = Dom.get( "player-places-list" );
    let place;
    try {
      place = await Api.place( this.item.id );
    } catch ( error ) {
      list.replaceChildren( Dom.el( "p" , { class: "mb-0" , text: error.message } ) );
      return;
    }
    const button = ( at , words ) => Dom.el( "button" , { class: "btn player-place" , attrs: { type: "button" } , on: { click: () => {
      this.seek( at );
      this.driver.play();
      this.showPlaces( false );
    } } , children: [ Dom.el( "span" , { class: "player-place-time" , text: Videos.length( Math.floor( at ) ) } ) , Dom.el( "span" , { text: words } ) ] } );
    list.replaceChildren(
      button( 0 , I18n.get( "player.place_start" ) ),
      ...place.trail.map( ( each ) => button( each.at , [ Dom.ago( new Date( each.left_at ) ) , each.device ].filter( Boolean ).join( " · " ) ) ),
    );
  },

  // ---- Drawing ----

  // Puts each button where the design has it. They are the same buttons in all.
  // Until the first tap on the video, the corners at the foot are YouTube's, so
  // fullscreen is at the top.
  arrange( design , cold ) {
    if ( this.arranged === design + cold ) return;
    this.arranged = design + cold;
    const box = Dom.get( "player" );
    const held = box.contains( document.activeElement ) ? document.activeElement : null;
    const named = { previous: "player-previous" , play: "player-play" , next: "player-next" , skip: "player-skip" , takeback: "player-takeback" , places: "player-places-button" , words: "player-words-button" , fullscreen: "player-fullscreen" , lock: "player-lock" , together: "player-together-button" , more: "player-more" };
    const jumps = { back60: -60 , back15: -15 , forward15: 15 , forward60: 60 };
    const find = ( name ) => ( named[ name ] ? Dom.get( named[ name ] ) : box.querySelector( `[data-player-jump="${ jumps[ name ] }"]` ) );
    const places = this.PLACES[ design ];
    places.words.forEach( ( name ) => Dom.get( "player-shrink" ).before( find( name ) ) );
    box.querySelector( ".player-buttons" ).append( ...places.buttons.map( find ) );
    box.querySelector( ".player-foot > .player-tools" ).append( ...places.tools.map( find ) );
    box.querySelector( ".player-acts" ).append( ...places.acts.map( find ) );
    if ( cold ) Dom.get( "player-shrink" ).before( find( "fullscreen" ) );
    if ( held && document.activeElement !== held ) held.focus();
  },

  setMode( mode ) {
    const box = Dom.get( "player" );
    if ( mode === "full" && box.dataset.mode !== "full" ) this.cameFrom = this.before;
    box.dataset.mode = mode;
    Dom.show( box , mode !== "" );
    document.documentElement.classList.toggle( "player-full" , mode === "full" );
    document.documentElement.classList.toggle( "player-mini" , mode === "mini" );
    this.paint();
  },

  say( words ) {
    Dom.text( Dom.get( "player-says" ) , words );
    this.saidAt = Date.now();
  },

  // After a jump nobody asked for with a button.
  offer( open , place ) {
    this.offered = open;
    if ( open && !this.locked ) this.touched();
    Dom.show( Dom.get( "player-offer" ) , open );
    if ( !open ) return;
    const known = place !== undefined && place > 0;
    Dom.show( Dom.get( "player-offer-back" ) , known );
    if ( known ) Dom.text( Dom.get( "player-offer-back" ) , Managed.words( "player.offer_back" , { time: Videos.length( Math.floor( place ) ) } ) );
    Dom.show( Dom.get( "player-offer-next" ) , this.hasNext() );
  },

  paint() {
    const box = Dom.get( "player" );
    const over = this.isOver();
    box.dataset.buttons = over ? "over" : PlayerPrefs.get( "buttons" ) === "fold" ? "fold" : "always";
    box.dataset.design = over ? PlayerPrefs.get( "design" ) : "";
    this.arrange( over ? box.dataset.design : "under" , over && this.cold() );
    if ( !over && this.more ) this.showMore( false );
    Dom.show( Dom.get( "player-design-box" ) , over );
    Dom.show( Dom.get( "player-history-box" ) , this.driver === PlayerYouTube );
    [ "design" , "history" ].forEach( ( name ) => { Dom.get( "player-" + name ).value = PlayerPrefs.get( name ); } );
    // Where nothing else has a bar to choose a place on.
    box.dataset.seek = String( over || this.driver === PlayerMedia || PlayerYouTube.bare );
    box.dataset.shade = String( over && ( this.warm() || ( !this.loading && !this.cold() ) ) );
    box.classList.toggle( "player-cold" , this.cold() );
    box.classList.toggle( "player-once" , this.oneClick && Boolean( this.driver && this.driver.playing() ) );
    box.classList.toggle( "player-apple" , this.apple() );
    Dom.get( "player-show" ).value = PlayerPrefs.get( "buttons" );
    Dom.get( "player-screen" ).value = this.screen();
    if ( !this.item ) return;
    const title = this.item.title || ( this.driver ? this.driver.title() : "" ) || I18n.get( "player.untitled" );
    Dom.text( Dom.get( "player-title" ) , title );
    this.paintReal();
    const count = this.queue.length > 1 ? Managed.words( "player.position" , { at: this.at() + 1 , count: this.queue.length } ) : "";
    Dom.text( Dom.get( "player-strip-title" ) , title );
    Dom.text( Dom.get( "player-under" ) , [ this.item.channel || ( this.driver ? this.driver.channel() : "" ) , this.list ? this.list.name : "" , count , Together.words() ].filter( Boolean ).join( " · " ) );
    const outside = Dom.get( "player-youtube-link" );
    Dom.show( outside , !this.item.url );
    outside.href = Videos.url( this.item.id );
    Dom.get( "player-next" ).disabled = !this.hasNext();
    const inStep = Together.on();
    const together = Dom.get( "player-together-button" );
    Dom.show( Dom.get( "player-together-box" ) , Boolean( this.list ) );
    Dom.get( "player-together" ).value = Together.own();
    Dom.show( together , Boolean( this.list ) );
    together.setAttribute( "aria-pressed" , String( inStep ) );
    together.title = I18n.get( inStep ? "player.together_title_on" : "player.together_title_off" );
    together.querySelector( "i" ).className = inStep ? "bi bi-people-fill" : "bi bi-person";
    Dom.show( Dom.get( "player-skip" ) , Boolean( this.list && this.item.entry ) );
    const lock = Dom.get( "player-lock" );
    Dom.show( lock , this.canLock() );
    lock.setAttribute( "aria-pressed" , String( this.lockOn ) );
    lock.querySelector( "i" ).className = this.lockOn ? "bi bi-lock-fill" : "bi bi-unlock";
    Dom.get( "player-takeback" ).disabled = this.left.length === 0;
    this.paintFullscreen();
    this.paintPart();
    this.paintTime();
  },

  // The links beside the title of a film or episode, and what YouTube calls it.
  paintReal() {
    const real = this.item.real;
    const links = Dom.get( "player-links" );
    // Only when they changed: a redrawn link would lose the focus.
    const key = this.item.id + "\n" + ( real ? [ real.imdb , real.parents_guide , real.apple_tv , real.wikipedia ].join( "\n" ) : "" );
    if ( links.dataset.key !== key ) {
      links.dataset.key = key;
      links.replaceChildren( ...[ Videos.links( this.item ) ].filter( Boolean ) );
    }
    Dom.show( Dom.get( "player-real" ) , Boolean( real ) );
    Dom.text( Dom.get( "player-real" ) , real ? Managed.words( "titles.on_youtube" , { title: real.youtube_title } ) : "" );
  },

  // Which part of a schedule is on, or which queued playlist, and what waits.
  paintPart() {
    const part = this.part;
    const waiting = part ? part.waiting : [];
    const shown = Boolean( part ) && ( part.schedule || part.queued || waiting.length > 0 );
    Dom.show( Dom.get( "player-part" ) , shown );
    if ( !shown ) return;
    Dom.show( Dom.get( "player-part-next" ) , part.next !== "" );
    Dom.text( Dom.get( "player-part-next" ) , Managed.words( "schedules.go_on" , { name: part.next } ) );
    Dom.get( "player-part-waiting" ).replaceChildren( ...waiting.map( ( each ) => Dom.el( "button" , {
      class: "btn btn-sm btn-outline-light", attrs: { type: "button" , "data-write": "" , "aria-label": Managed.words( "schedules.unqueue" , { name: each.name } ) , title: Managed.words( "schedules.unqueue" , { name: each.name } ) },
      children: [ Dom.el( "span" , { text: each.name + " " } ) , Dom.el( "i" , { class: "bi bi-x-lg" , attrs: { "aria-hidden": "true" } } ) ],
      on: { click: () => Api.unqueueLists( part.id , [ each.id ] ).catch( ( error ) => this.say( error.message ) ) },
    } ) ) );
    Dom.show( Dom.get( "player-part-waits" ) , waiting.length > 0 );
  },

  partWords() {
    const part = this.part;
    if ( part.queued ) return Managed.words( "schedules.from_queue" , { name: this.list.name } );
    if ( !part.schedule ) return this.list.name;
    const words = { schedule: part.name , name: this.list.name };
    if ( this.partIsUp() ) return Managed.words( "schedules.on_last" , words );
    if ( part.length > 0 ) return Managed.words( "schedules.on_left" , { ...words , minutes: Math.max( 1 , Math.ceil( ( part.length - part.played ) / 60 ) ) } );
    if ( part.ends_at ) return Managed.words( "schedules.on_until" , { ...words , time: new Date( part.ends_at ).toLocaleTimeString( [] , { hour: "numeric" , minute: "2-digit" } ) } );
    return Managed.words( "schedules.on" , words );
  },

  paintFullscreen() {
    const on = Boolean( this.fullscreenElement() );
    Dom.get( "player-fullscreen" ).setAttribute( "aria-pressed" , String( on ) );
    Dom.get( "player-fullscreen" ).querySelector( "i" ).className = on ? "bi bi-fullscreen-exit" : "bi bi-arrows-fullscreen";
  },

  paintTime() {
    if ( !this.driver ) return;
    const playing = this.driver.playing();
    const play = Dom.get( "player-play" );
    if ( play.dataset.playing !== String( playing ) ) {
      play.dataset.playing = String( playing );
      play.querySelector( "i" ).className = playing ? "bi bi-pause-fill" : "bi bi-play-fill";
      play.setAttribute( "aria-label" , I18n.get( playing ? "player.pause" : "player.play" ) );
      Dom.text( Dom.get( "player-play-word" ) , I18n.get( playing ? "player.pause" : "player.play" ) );
    }
    const length = this.driver.length();
    const left = this.item && this.item.limit > 0 ? Managed.words( "player.time_left" , { time: Videos.length( Math.max( 0 , Math.ceil( this.item.limit - this.spent ) ) ) } ) : "";
    const words = Videos.length( this.scrubbing ? Number( Dom.get( "player-seek" ).value ) : Math.floor( this.driver.time() ) ) + ( length > 0 ? " / " + Videos.length( Math.floor( length ) ) : "" ) + ( this.item && this.item.endAt > 0 ? " · " + Managed.words( "lists.timed_end" , { time: Videos.length( this.item.endAt ) } ) : "" ) + ( left ? " · " + left : "" );
    const bar = Dom.get( "player-seek" );
    bar.disabled = length === 0;
    if ( !this.scrubbing ) {
      bar.max = String( Math.max( 1 , Math.floor( length ) ) );
      bar.value = String( Math.floor( this.driver.time() ) );
    }
    bar.style.setProperty( "--played" , ( length > 0 ? Math.min( 100 , Number( bar.value ) / length * 100 ) : 0 ) + "%" );
    bar.setAttribute( "aria-valuetext" , Videos.length( Number( bar.value ) ) );
    const time = Dom.get( "player-time" );
    if ( time.textContent !== words ) Dom.text( time , words );
    if ( !this.part || Dom.get( "player-part" ).hidden ) return;
    const part = this.partWords();
    if ( Dom.get( "player-part-on" ).textContent !== part ) Dom.text( Dom.get( "player-part-on" ) , part );
  },
};

// The keys YouTube uses, where it has one. They do nothing while no video is
// open.
[
  [ "player_play" , [ "K" ] , () => Player.toggle() ],
  [ "player_back" , [ "J" ] , () => Player.jump( -15 ) ],
  [ "player_forward" , [ "L" ] , () => Player.jump( 15 ) ],
  [ "player_take_back" , [ "B" ] , () => Player.takeBack() ],
  [ "player_next" , [ "Shift+N" ] , () => Player.next() ],
  [ "player_previous" , [ "Shift+P" ] , () => Player.previous() ],
  [ "player_skip" , [ "Shift+S" ] , () => Player.skip() ],
  [ "player_fullscreen" , [ "F" ] , () => Player.toggleFullscreen() ],
].forEach( ( [ id , keys , run ] ) => Shortcuts.register( { id: id , label: "shortcuts." + id , keys: keys , run: () => ( Player.item && !Player.locked ? run() : false ) } ) );

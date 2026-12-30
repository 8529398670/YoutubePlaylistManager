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

  init() {
    PlayerMedia.init();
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
    this.fillMenus();
    window.addEventListener( "nav" , ( event ) => this.onNav( event.detail.screen ) );
    window.addEventListener( "pagehide" , () => this.report( true ) );
    document.addEventListener( "visibilitychange" , () => { if ( document.hidden ) this.report( true ); } );
    document.addEventListener( "fullscreenchange" , () => this.paintFullscreen() );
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
  canFullscreen() { return Boolean( document.fullscreenEnabled || document.webkitFullscreenEnabled ); },

  // The ways to fill the screen here: "fill" the window, "real" fullscreen
  // with our buttons, which iPhone has only for a video on its own, and
  // "apple", which is that.
  screens() {
    return [ "fill" , ...( this.canFullscreen() ? [ "real" ] : [] ) , ...( this.apple() ? [ "apple" ] : [] ) ];
  },

  screen() {
    const saved = this.setting( "screen" , "" );
    if ( this.screens().includes( saved ) ) return saved;
    return this.touch() && this.canFullscreen() ? "real" : "fill";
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
    return { id: video.id , title: video.title || "" , channel: video.channel_title || "" , url: video.url || "" };
  },

  // A title was clicked. Its link opens /watch/<id> through Nav; this only
  // says what the queue is: the whole table, where the table is a playlist.
  choose( link ) {
    const table = link.closest( "[data-plays-on]" );
    const rows = table ? Dom.all( ".video-title" , table ).map( ( each ) => each.playerItem ).filter( Boolean ) : [];
    const item = link.playerItem;
    this.chosen = { item: item , queue: rows.length > 0 ? rows : [ item ] };
    window.setTimeout( () => { this.chosen = null; } );
  },

  onNav( screen ) {
    if ( screen !== "watch" ) {
      this.before = window.location.pathname;
      if ( this.item ) this.setMode( "mini" );
      return;
    }
    const id = Nav.under();
    const chosen = this.chosen && this.chosen.item.id === id ? this.chosen : null;
    if ( this.item && this.item.id === id && ( !chosen || this.driver && this.driver.playing() ) ) {
      this.setMode( "full" );
      if ( chosen && this.screen() === "real" ) this.enterFullscreen();
      return;
    }
    const item = chosen ? chosen.item : this.queue.find( ( each ) => each.id === id ) || { id: id , title: "" , channel: "" , url: "" };
    if ( chosen ) this.queue = chosen.queue;
    else if ( !this.queue.includes( item ) ) this.queue = [ item ];
    this.setMode( "full" );
    if ( chosen ) {
      if ( this.queue.some( ( each ) => each.url ) ) PlayerMedia.unlock();
      if ( this.screen() === "real" ) this.enterFullscreen();
    }
    // A page just loaded waits for its one tap: no browser starts a sound
    // without it.
    this.open( item , { play: Boolean( chosen ) } );
  },

  async open( item , options ) {
    this.report( true );
    const opening = this.opening += 1;
    this.item = item;
    this.loading = true;
    this.run = null;
    this.stretch = null;
    this.last = null;
    this.meant = null;
    this.left = [];
    this.spot = 0;
    this.offer( false );
    this.say( "" );
    this.showPlaces( false );
    this.paint();
    let place = null;
    try {
      place = this.ahead && this.ahead.id === item.id && this.ahead.place ? this.ahead.place : await Api.place( item.id );
    } catch ( error ) {
      // Without the server it still plays, from the start or from what is
      // waiting here to be sent.
    }
    if ( opening !== this.opening ) return;
    const waiting = this.waitingSpot( item.id );
    const at = options.at !== undefined ? options.at : waiting !== null ? waiting : place ? place.spot : 0;
    this.spot = at;
    this.left = place ? place.trail.map( ( each ) => each.at ).reverse().filter( ( each ) => Math.abs( each - at ) > this.JOIN_SECONDS ) : [];
    if ( at > this.JOIN_SECONDS ) this.say( Managed.words( place && place.guessed ? "player.resumed_guess" : "player.resumed" , { time: Videos.length( Math.floor( at ) ) } ) );
    const driver = item.url ? PlayerMedia : PlayerYouTube;
    if ( this.driver && this.driver !== driver ) this.driver.stop();
    this.driver = driver;
    Dom.show( Dom.get( "player-youtube" ) , driver === PlayerYouTube );
    Dom.show( Dom.get( "player-media" ) , driver === PlayerMedia );
    try {
      await driver.load( item , at , options.play , this.screen() !== "apple" );
    } catch ( error ) {
      if ( opening === this.opening ) this.say( error.message );
    }
    this.ahead = null;
    if ( opening === this.opening ) this.paint();
  },

  // Goes on to another video of the queue. The address follows while the
  // player fills the window; it is not a step for the Back button.
  go( item ) {
    if ( Dom.get( "player" ).dataset.mode === "full" && Nav.current() === "watch" ) window.history.replaceState( null , "" , this.path( item.id ) );
    this.open( item , { play: true } );
  },

  at() { return this.queue.indexOf( this.item ); },

  next() {
    const item = this.queue[ this.at() + 1 ];
    if ( item ) this.go( item );
    else if ( this.driver ) this.driver.pause();
  },

  previous() {
    const item = this.queue[ this.at() - 1 ];
    if ( item ) this.go( item );
    else this.seek( 0 );
  },

  close() {
    this.report( true );
    this.opening += 1;
    if ( this.driver ) this.driver.stop();
    this.leaveFullscreen();
    this.item = null;
    this.queue = [];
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
    if ( Nav.current() !== "watch" ) return;
    if ( this.cameFrom ) Nav.go( this.cameFrom );
    else Nav.show( Nav.landing() );
  },

  expand() { if ( this.item ) Nav.go( this.path( this.item.id ) ); },

  // ---- Buttons ----

  toggle() {
    if ( !this.driver ) return;
    if ( this.driver.playing() ) this.driver.pause();
    else this.driver.play();
  },

  seek( to ) {
    if ( !this.driver ) return;
    const length = this.driver.length();
    const place = Math.max( 0 , length > 0 ? Math.min( to , length - 1 ) : to );
    this.meant = { place: place , at: performance.now() };
    this.driver.seek( place );
    this.offer( false );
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

  // ---- Following what plays ----

  onHeard( what , detail ) {
    if ( what === "playing" && this.driver.current() ) {
      this.loading = false;
      Dom.get( "player" ).classList.remove( "player-blocked" );
      const rate = Number( this.setting( "rate" , "1" ) );
      // YouTube starts every video at its usual speed.
      if ( this.driver.rate() !== rate ) this.driver.setRate( rate );
    }
    if ( what === "blocked" ) {
      Dom.get( "player" ).classList.add( "player-blocked" );
      this.say( I18n.get( this.driver === PlayerYouTube ? "player.tap_video" : "player.tap_play" ) );
    }
    if ( what === "error" ) this.failed( detail );
    this.look();
    if ( what === "paused" ) {
      this.last = null;
      this.report( true );
    }
    if ( what === "ended" ) this.ended();
    this.paint();
  },

  failed( code ) {
    const key = { 100: "player.error_gone" , 101: "player.error_blocked" , 150: "player.error_blocked" , media: "player.error_media" }[ code ] || "player.error_other";
    const more = Boolean( this.queue[ this.at() + 1 ] );
    this.say( I18n.get( key ) + ( more ? " " + I18n.get( "player.error_next" ) : "" ) );
    if ( !more ) return;
    const opening = this.opening;
    window.setTimeout( () => { if ( opening === this.opening ) this.next(); } , 4000 );
  },

  // Four times a second: did it play on from the last look, or jump?
  look() {
    if ( !this.item || !this.driver || this.loading ) return;
    if ( this.sleepAt > 0 && Date.now() >= this.sleepAt ) this.fallAsleep();
    if ( !this.driver.playing() || !this.driver.current() ) {
      this.last = null;
      this.paintTime();
      return;
    }
    const now = { place: this.driver.time() , at: performance.now() };
    if ( this.goesOn( now ) ) {
      const gained = now.place - this.stretch.end;
      if ( gained > 0 ) {
        this.run.seconds += gained;
        this.stretch.end = now.place;
      }
      this.stretch.until = Date.now() / 1000;
      this.offerIfSettled();
    } else this.begin( now.place );
    this.last = now;
    // While it plays, a word about where it began is soon old.
    if ( this.saidAt > 0 && Date.now() - this.saidAt > 8000 ) {
      this.say( "" );
      this.saidAt = 0;
    }
    this.paintTime();
    const length = this.driver.length();
    if ( length > 0 && length - now.place < 20 ) this.lookAhead();
    // Apple's fullscreen has to be handed the next video before this one ends.
    if ( this.screen() === "apple" && length > 0 && length - now.place < this.EARLY_SECONDS && this.queue[ this.at() + 1 ] && !this.sleepAtEnd ) this.ended();
  },

  // So the next video can start at its place without a wait.
  async lookAhead() {
    const item = this.queue[ this.at() + 1 ];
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
    if ( this.queue[ this.at() + 1 ] ) this.next();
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
    if ( !run || !this.item || run.stretches.length === 0 ) return;
    const moved = run.reported !== run.seconds + ":" + run.n;
    if ( !moved && !( stopped && !run.told ) ) return;
    run.reported = run.seconds + ":" + run.n;
    run.told = stopped;
    const round = ( value ) => Math.round( Math.max( 0 , value ) * 100 ) / 100;
    this.keep( {
      video_id: this.item.id , run: run.id , duration: round( this.driver.length() ) , seconds: round( run.seconds ) , device: this.device() , day: run.day ,
      title: ( this.item.title || this.driver.title() ).slice( 0 , 300 ) , channel: ( this.item.channel || this.driver.channel() ).slice( 0 , 300 ) , stopped: stopped ,
      stretches: run.stretches.map( ( each ) => ( { n: each.n , start: round( each.start ) , end: round( each.end ) , at: round( each.at ) , until: round( each.until ) , meant: each.meant } ) ) ,
    } );
    this.send( stopped );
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
    this.remember( "screen" , screen );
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
    } );
    const sleep = Dom.get( "player-sleep" );
    sleep.replaceChildren( option( "" , I18n.get( "player.sleep_off" ) ) , option( "end" , I18n.get( "player.sleep_end" ) ) ,
      ...this.SLEEP_MINUTES.map( ( each ) => option( String( each ) , I18n.get( "player.sleep_minutes" ).replace( "{minutes}" , String( each ) ) ) ) );
    sleep.addEventListener( "change" , () => this.chooseSleep( sleep.value ) );
    const screen = Dom.get( "player-screen" );
    screen.replaceChildren( ...this.screens().map( ( each ) => option( each , I18n.get( "player.screen_" + each ) ) ) );
    screen.value = this.screen();
    screen.addEventListener( "change" , () => this.chooseScreen( screen.value ) );
    Dom.show( Dom.get( "player-screen-box" ) , this.screens().length > 1 );
    Dom.show( Dom.get( "player-fullscreen" ) , this.canFullscreen() );
  },

  // ---- Places ----

  togglePlaces() { this.showPlaces( Dom.get( "player-places" ).hidden ); },

  async showPlaces( open ) {
    const box = Dom.get( "player-places" );
    Dom.show( box , open );
    Dom.get( "player-places-button" ).setAttribute( "aria-expanded" , String( open ) );
    if ( !open || !this.item ) return;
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
    Dom.show( Dom.get( "player-offer" ) , open );
    if ( !open ) return;
    const known = place !== undefined && place > 0;
    Dom.show( Dom.get( "player-offer-back" ) , known );
    if ( known ) Dom.text( Dom.get( "player-offer-back" ) , Managed.words( "player.offer_back" , { time: Videos.length( Math.floor( place ) ) } ) );
    Dom.show( Dom.get( "player-offer-next" ) , Boolean( this.queue[ this.at() + 1 ] ) );
  },

  paint() {
    if ( !this.item ) return;
    const title = this.item.title || ( this.driver ? this.driver.title() : "" ) || I18n.get( "player.untitled" );
    Dom.text( Dom.get( "player-title" ) , title );
    const count = this.queue.length > 1 ? Managed.words( "player.position" , { at: this.at() + 1 , count: this.queue.length } ) : "";
    Dom.text( Dom.get( "player-under" ) , [ this.item.channel || ( this.driver ? this.driver.channel() : "" ) , count ].filter( Boolean ).join( " · " ) );
    const outside = Dom.get( "player-youtube-link" );
    Dom.show( outside , !this.item.url );
    outside.href = Videos.url( this.item.id );
    Dom.get( "player-next" ).disabled = !this.queue[ this.at() + 1 ];
    Dom.get( "player-takeback" ).disabled = this.left.length === 0;
    this.paintFullscreen();
    this.paintTime();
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
    }
    const length = this.driver.length();
    const words = Videos.length( Math.floor( this.driver.time() ) ) + ( length > 0 ? " / " + Videos.length( Math.floor( length ) ) : "" );
    const time = Dom.get( "player-time" );
    if ( time.textContent !== words ) Dom.text( time , words );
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
  [ "player_fullscreen" , [ "F" ] , () => Player.toggleFullscreen() ],
].forEach( ( [ id , keys , run ] ) => Shortcuts.register( { id: id , label: "shortcuts." + id , keys: keys , run: () => ( Player.item ? run() : false ) } ) );

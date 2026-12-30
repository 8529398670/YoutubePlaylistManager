// The browser's own player, for player.js: direct links to audio and video.
// The same methods as PlayerYouTube (player_youtube.js).
const PlayerMedia = {
  unlocked: false,
  // While the silent sound plays, nothing it does is news.
  quiet: false,
  native: false,
  heard: () => {},

  element() { return Dom.get( "player-media" ); },

  init() {
    const media = this.element();
    const say = ( name , what ) => media.addEventListener( name , () => {
      if ( !this.quiet && media.src ) this.heard( what );
    } );
    say( "playing" , "playing" );
    say( "pause" , "paused" );
    say( "ended" , "ended" );
    media.addEventListener( "error" , () => {
      if ( !this.quiet && media.getAttribute( "src" ) ) this.heard( "error" , "media" );
    } );
  },

  // iPhone and iPad let this element start by itself only once it has played
  // in a tap. Called in one, it plays a moment of silence, so the queue can go
  // from a YouTube video to a link later on.
  unlock() {
    if ( this.unlocked || this.element().getAttribute( "src" ) ) return;
    const media = this.element();
    this.quiet = true;
    media.src = URL.createObjectURL( new Blob( [ this.silence() ] , { type: "audio/wav" } ) );
    const done = ( worked ) => {
      this.unlocked = worked;
      if ( this.quiet ) media.pause();
      this.quiet = false;
    };
    media.play().then( () => done( true ) , () => done( false ) );
  },

  // A tenth of a second of 8-bit mono at 8 kHz.
  silence() {
    const samples = 800;
    const view = new DataView( new ArrayBuffer( 44 + samples ) );
    const text = ( at , words ) => [ ...words ].forEach( ( letter , index ) => view.setUint8( at + index , letter.charCodeAt( 0 ) ) );
    text( 0 , "RIFF" );
    view.setUint32( 4 , 36 + samples , true );
    text( 8 , "WAVEfmt " );
    view.setUint32( 16 , 16 , true );
    view.setUint16( 20 , 1 , true );
    view.setUint16( 22 , 1 , true );
    view.setUint32( 24 , 8000 , true );
    view.setUint32( 28 , 8000 , true );
    view.setUint16( 32 , 1 , true );
    view.setUint16( 34 , 8 , true );
    text( 36 , "data" );
    view.setUint32( 40 , samples , true );
    for ( let at = 44; at < view.byteLength; at += 1 ) view.setUint8( at , 128 );
    return view.buffer;
  },

  // inline is false for Apple's own fullscreen player.
  async load( item , at , play , inline ) {
    const media = this.element();
    this.quiet = false;
    this.native = !inline;
    media.src = item.url;
    if ( at > 0 ) media.addEventListener( "loadedmetadata" , () => { media.currentTime = at; } , { once: true } );
    if ( play ) this.play();
    else media.load();
  },

  play() {
    const media = this.element();
    media.play().then( () => {
      this.unlocked = true;
      // Only a video has a picture to fill the screen with.
      if ( this.native && media.videoWidth > 0 && media.webkitEnterFullscreen ) {
        try { media.webkitEnterFullscreen(); } catch ( error ) { /* not in a tap: it plays in the page */ }
      }
    } , ( error ) => {
      // AbortError: something else was loaded meanwhile.
      if ( error.name === "NotAllowedError" ) this.heard( "blocked" );
    } );
  },

  pause() { this.element().pause(); },
  seek( to ) { this.element().currentTime = to; },
  playing() {
    const media = this.element();
    return !media.paused && !media.ended && !media.seeking && media.readyState > 2;
  },
  paused() { return this.element().paused; },
  time() { return this.element().currentTime || 0; },
  length() {
    const length = this.element().duration;
    return Number.isFinite( length ) ? length : 0;
  },
  rate() { return this.element().playbackRate; },
  setRate( rate ) { this.element().playbackRate = rate; },
  current() { return true; },
  title() { return ""; },
  channel() { return ""; },

  stop() {
    const media = this.element();
    media.pause();
    media.removeAttribute( "src" );
    media.load();
  },
};

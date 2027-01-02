// Bad words in the video that plays, for player.js. The server listened to the
// video and says where they are (app/censor/). Here YouTube's player is muted
// for that moment, and a spoken word or a bleep goes in its place. Nothing is
// changed in the video itself.
//
// Where the server has not listened yet, the player waits until there is a
// head start, and it is muted there, so nothing slips through on the way.
// "Play anyway" ends that for this video.
//
// It mutes and never sets the volume: volume.js watches that for a change by
// hand.
const Censor = {
  // How far ahead of the player the server has to be: to begin, and at least.
  START_MS: 18000,
  LEAST_MS: 3000,
  // The mute is on its way to YouTube's frame for about this long.
  AHEAD_MS: 60,
  TICK_MS: 100,
  ASK_MS: 5000,
  // A video that cannot be listened to is passed over after this long, when
  // nobody is there to answer.
  PASS_MS: 20000,
  FASTEST: 1.4,
  CLIPS_MS: 90000,
  // How many videos one request sets, and how many words a list shows.
  MOST: 5000,
  LISTED: 400,
  // The most that can be on its way to the ears (headphones without a wire).
  LATEST_MS: 500,
  TOLD_MS: 280,
  // Until it was learned: rather a little too early than too late.
  UNKNOWN_MS: 200,
  // What the server said, or null: VideoCensor in app/routes/censor.py.
  found: null,
  item: null,
  // "Play anyway" was pressed.
  anyway: false,
  // While it waits for the server: when that began.
  holding: 0,
  // censor_clock.js once it is needed. false: there is none, and this page's own
  // timer does it.
  clock: null,
  timer: null,
  askedAt: 0,
  // Where the server was last asked to go on from.
  askedFor: null,
  // The cut that is being played over, so each is said once.
  cut: null,
  // The place and the time of the last mute, until the delay is learned from it.
  mutedAt: null,
  // After a jump, until when the player may still tell the old place.
  jumping: 0,
  context: null,
  sounding: null,
  clips: new Map(),

  init() {
    Changes.watch( "censor" , { refresh: () => this.refresh() } );
    Dom.onPress( Dom.get( "player-censor-anyway" ) , () => this.playAnyway() );
    Dom.onPress( Dom.get( "player-words-button" ) , () => this.showWords( true ) );
    Dom.onPress( Dom.get( "player-words-close" ) , () => this.showWords( false ) );
    const choice = Dom.get( "player-censor" );
    choice.replaceChildren( ...[ "" , "on" , "off" ].map( ( each ) => Dom.el( "option" , { text: I18n.get( "censor.on_" + ( each || "usual" ) ) , attrs: { value: each } } ) ) );
    choice.addEventListener( "change" , () => this.choose( { on: choice.value } ) );
    // Browsers let a page make a sound only after a tap or a key.
    [ "click" , "keydown" ].forEach( ( name ) => document.addEventListener( name , () => { if ( this.on() || Player.setting( "censored" , "" ) ) this.ready(); } , true ) );
    // Other speakers or headphones have another delay.
    if ( navigator.mediaDevices ) navigator.mediaDevices.addEventListener( "devicechange" , () => Player.remember( "delay" , "" ) );
    window.addEventListener( "pagehide" , () => this.hush( false ) );
  },

  on() { return Boolean( this.found && this.found.on && this.item === Player.item ); },

  // ---- What the server knows ----

  // Another video is about to open. The player waits for the answer.
  async begin( item , opening ) {
    this.end();
    this.item = item;
    if ( item.url ) return;
    try {
      const found = await Player.ask( () => Api.videoCensor( item.id , Player.list ? Player.list.id : "" ) , opening );
      if ( this.item === item ) this.take( found );
    } catch ( error ) {
      if ( this.item === item && PlayerPrefs.get( "censor" ) === "on" ) Player.say( I18n.get( "censor.unknown" ) );
    }
  },

  end() {
    this.later( null );
    this.silence();
    this.hush( false );
    this.found = null;
    this.item = null;
    this.anyway = false;
    this.holding = 0;
    this.cut = null;
    this.mutedAt = null;
    this.askedFor = null;
    this.jumping = 0;
    this.showWords( false );
    this.paint();
  },

  take( found ) {
    this.found = found;
    if ( found.on ) Player.remember( "censored" , "1" );
    this.paint();
    this.look();
  },

  async refresh() {
    const item = this.item;
    if ( !item || item.url || item !== Player.item ) return;
    this.askedAt = Date.now();
    try {
      const found = await Api.videoCensor( item.id , Player.list ? Player.list.id : "" );
      if ( item === this.item ) this.take( found );
    } catch ( error ) { /* asked again soon */ }
  },

  // From the menu in the player, for this video alone.
  async choose( values ) {
    const item = this.item;
    if ( !item || item.url ) return;
    try {
      const found = await Api.setVideoCensor( item.id , values );
      if ( item !== this.item ) return;
      this.anyway = false;
      this.take( found );
      // In a playlist with rules of its own.
      if ( Player.list ) this.refresh();
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      this.paint();
    }
  },

  // For videos on any screen, with a way back.
  async set( videos , values ) {
    const ids = [ ...new Set( videos.map( ( video ) => video.id ) ) ];
    if ( ids.length === 0 ) return;
    const send = async ( field , rows , rest ) => {
      const before = [];
      for ( let from = 0 ; from < rows.length ; from += this.MOST ) before.push( ...( await Api.setVideosCensor( { [ field ]: rows.slice( from , from + this.MOST ) , ...rest } ) ).before );
      this.refresh();
      return before;
    };
    try {
      const before = await send( "videos" , ids , values );
      Undo.record( {
        label: ids.length === 1 ? I18n.get( "censor.saved" ) : Managed.words( "censor.saved_many" , { count: Videos.count( ids.length ) } ),
        toast: true,
        undo: () => send( "each" , before , {} ),
        redo: () => send( "videos" , ids , values ),
      } );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  // How far the server is with a video, in words.
  state( found ) {
    if ( found.status === "done" ) return Managed.words( found.cuts.length > 0 ? "censor.status_done" : "censor.status_clean" , { count: Videos.count( found.cuts.length ) } );
    if ( found.status === "failed" ) return this.why( found );
    if ( found.status === "none" && !found.available ) return I18n.get( "censor.unavailable" );
    const heard = found.covered.reduce( ( sum , [ from , to ] ) => sum + to - from , 0 );
    return Managed.words( "censor.status_" + found.status , { percent: found.seconds > 0 ? Math.min( 99 , Math.round( heard / found.seconds / 10 ) ) : 0 } );
  },

  why( found ) { return I18n.get( "censor.why_" + found.why ) || I18n.get( "censor.why_error" ); },

  said( cut ) { return cut.said.replace( /^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu , "" ) || I18n.get( "censor.hidden_word" ); },

  // ---- The words found, in the player ----

  showWords( open ) {
    const box = Dom.get( "player-words" );
    Dom.show( box , open );
    if ( !open ) return;
    if ( Player.more ) Player.showMore( false );
    Player.showPlaces( false );
    Dom.text( Dom.get( "player-words-state" ) , this.state( this.found ) );
    const list = Dom.get( "player-words-list" );
    list.replaceChildren( ...this.found.cuts.slice( 0 , this.LISTED ).map( ( cut ) => {
      const time = Videos.length( Math.floor( cut.start / 1000 ) );
      const clean = Dom.el( "button" , { class: "btn btn-sm btn-outline-light" , text: I18n.get( cut.clean ? "censor.mark_bad" : "censor.mark_clean" ) , attrs: { type: "button" , "data-write": "" } , on: { click: async () => {
        try {
          const found = await Api.markCut( this.item.id , cut.start , !cut.clean );
          this.take( { ...found , on: this.found.on , because: this.found.because } );
          const top = list.scrollTop;
          this.showWords( true );
          list.scrollTop = top;
        } catch ( error ) {
          Player.say( Dom.worded( error ) );
        }
      } } } );
      return Dom.el( "div" , { class: "player-word-row" , children: [
        Dom.el( "button" , { class: "btn player-place" , attrs: { type: "button" } , on: { click: () => {
          Player.seek( Math.max( 0 , cut.start / 1000 - 3 ) );
          Player.driver.play();
        } } , children: [ Dom.el( "span" , { class: "player-place-time" , text: time } ) , Dom.el( "span" , { text: this.said( cut ) } ) ] } ),
        clean,
      ] } );
    } ) );
  },

  // ---- Places, in milliseconds ----

  place() { return ( Player.driver ? Player.driver.time() : 0 ) * 1000; },

  // Up to where the server has listened, going on from a place.
  coveredTo( place ) {
    if ( this.found.status === "done" ) return Infinity;
    const length = this.found.seconds * 1000;
    let end = place;
    for ( const [ from , to ] of this.found.covered ) if ( from <= end + 50 && to > end ) end = to;
    return length > 0 && end >= length - 1500 ? Infinity : end;
  },

  cutAt( place ) { return this.found.cuts.find( ( each ) => !each.clean && each.start <= place && place < each.end ) || null; },

  // Whether nothing may be heard at this place.
  quietAt( place ) { return Boolean( this.cutAt( place ) ) || ( !this.anyway && this.coveredTo( place ) <= place ); },

  // The video's clock says what is heard. What comes right after that has left
  // the browser already, and a mute does not take it back: a few milliseconds
  // with the computer's own speakers, and a fifth of a second and more on the
  // way to some headphones. So it mutes that much earlier, and what goes in the
  // word's place, which is on its way as long, arrives on time.
  //
  // The browser tells how long that is, and is often wrong. But muted, the
  // clock no longer waits for the ears and jumps ahead by just that much, so
  // it is learned at each word, and kept for the next time.
  delay() {
    const told = this.context ? ( this.context.outputLatency || this.context.baseLatency || 0 ) * 1000 : 0;
    return Math.min( this.LATEST_MS , Math.max( told , Number( Player.setting( "delay" , "" ) || this.UNKNOWN_MS ) ) );
  },

  learn( place , rate ) {
    const since = this.mutedAt ? performance.now() - this.mutedAt.at : 0;
    // YouTube's player tells of the jump a moment later.
    if ( since < this.TOLD_MS ) return;
    const jump = ( place - this.mutedAt.place ) / rate - since;
    this.mutedAt = null;
    if ( since < 4 * this.TOLD_MS && jump > -50 && jump <= this.LATEST_MS ) Player.remember( "delay" , String( Math.max( 0 , Math.round( jump ) ) ) );
  },

  // ---- While it plays ----

  // Looks again after this many milliseconds; null: not by itself.
  later( ms ) {
    if ( !this.clock && ms !== null && this.clock !== false ) {
      try {
        this.clock = new Worker( "/js/censor_clock.js" );
        this.clock.onmessage = () => this.look();
        this.clock.onerror = () => { this.clock = false; };
      } catch ( error ) { this.clock = false; }
    }
    window.clearTimeout( this.timer );
    if ( this.clock ) this.clock.postMessage( ms );
    else if ( ms !== null ) this.timer = window.setTimeout( () => this.look() , ms );
  },

  // A video is about to load at this place.
  load( at ) { if ( this.on() ) this.hush( this.quietAt( at * 1000 ) ); },

  // A jump was asked for. The player tells the old place for a moment.
  going( to ) {
    this.mutedAt = null;
    if ( !this.on() || !this.quietAt( to * 1000 ) ) return;
    this.jumping = performance.now() + 700;
    this.hush( true );
  },

  look() {
    this.later( null );
    const driver = Player.driver;
    if ( !this.on() || !driver || Player.loading || !driver.current() ) {
      if ( !this.on() ) {
        this.hush( false );
        this.release();
      }
      return;
    }
    if ( this.found.status !== "done" && Date.now() - this.askedAt > this.ASK_MS ) this.refresh();
    const place = this.place();
    this.fetchClips( place );
    if ( this.holding ) {
      this.wait( place );
      return;
    }
    if ( !driver.playing() ) return;
    const rate = driver.rate();
    const ahead = this.coveredTo( place ) - place;
    if ( !this.anyway && ahead < this.LEAST_MS * rate ) {
      this.hold( place );
      return;
    }
    const soon = place + ( this.AHEAD_MS + this.delay() ) * rate;
    const cut = this.cutAt( soon ) || this.cutAt( place );
    if ( cut || performance.now() > this.jumping ) this.hush( Boolean( cut ) );
    if ( cut && !this.cut ) this.mutedAt = { place: place , at: performance.now() };
    if ( !cut ) this.mutedAt = null;
    if ( this.mutedAt ) this.learn( place , rate );
    if ( cut && cut !== this.cut ) this.sound( cut , rate );
    this.cut = cut;
    // To the next edge, or a moment: the person may scrub in YouTube's player.
    const edge = cut ? cut.end - place : Math.min( ...this.found.cuts.filter( ( each ) => !each.clean && each.start > soon ).map( ( each ) => each.start - soon ) );
    this.later( Math.max( 5 , Math.min( this.TICK_MS , edge / rate ) ) );
  },

  // ---- The head start ----

  hold( place ) {
    this.holding = Date.now();
    this.hush( true );
    Player.driver.pause();
    this.askFor( place );
    if ( !Player.locked ) Player.touched();
    this.paint();
  },

  wait( place ) {
    const rate = Player.driver.rate();
    if ( this.anyway || this.coveredTo( place ) - place >= this.START_MS * rate ) {
      this.release();
      return;
    }
    if ( Player.driver.playing() ) Player.driver.pause();
    this.askFor( place );
    if ( this.stuck() && Date.now() - this.holding > this.PASS_MS && Date.now() - Player.touchedAt > this.PASS_MS && Player.hasNext() ) {
      Player.next( true );
      return;
    }
    this.paint();
    this.later( 250 );
  },

  release() {
    if ( !this.holding ) return;
    this.holding = 0;
    this.hush( this.on() && this.quietAt( this.place() ) );
    this.paint();
    if ( !Player.item || !Player.driver ) return;
    Player.driver.play();
    // The other devices waited for it, or went on without it.
    if ( Together.lead ) Together.acted( true );
  },

  // It will not get any further by itself.
  stuck() { return this.found.status === "failed" || ( !this.found.available && this.found.status !== "done" ); },

  // Has the server go on from here, unless it is on its way here already.
  async askFor( place ) {
    const near = this.askedFor !== null && place >= this.askedFor && this.coveredTo( this.askedFor ) >= place - 1000;
    if ( near || !this.found.available || this.found.status === "failed" ) return;
    this.askedFor = place;
    const item = this.item;
    try {
      const found = await Api.scanVideo( item.id , { at: Math.round( place ) } );
      // The playlist's rule is not in this answer.
      if ( item === this.item && this.found ) this.take( { ...found , on: this.found.on , because: this.found.because } );
    } catch ( error ) {
      if ( item === this.item ) this.askedFor = null;
    }
  },

  playAnyway() {
    this.ready();
    this.anyway = true;
    this.release();
  },

  // ---- Quiet, and the sound in its place ----

  hush( quiet ) { PlayerYouTube.hush( quiet ); },

  // In a tap.
  ready() {
    if ( !this.context && window.AudioContext ) this.context = new AudioContext();
    if ( this.context && this.context.state !== "running" ) this.context.resume().catch( () => {} );
  },

  clip( text ) {
    const key = this.found.voice + "|" + text;
    if ( !this.clips.has( key ) ) {
      const loading = Api.censorVoice( text , this.found.voice ).then( ( raw ) => new OfflineAudioContext( 1 , 1 , 44100 ).decodeAudioData( raw ) ).then( ( clip ) => { entry.sound = clip; } , () => { window.setTimeout( () => this.clips.delete( key ) , 30000 ); } );
      const entry = { sound: null , loading: loading };
      this.clips.set( key , entry );
    }
    return this.clips.get( key ).sound;
  },

  // The words of the next minute or so, and no more at once.
  fetchClips( place ) {
    if ( this.found.sound !== "voice" ) return;
    for ( const each of this.found.cuts ) if ( each.instead && !each.clean && each.end > place && each.start < place + this.CLIPS_MS ) this.clip( each.instead );
  },

  // As loud as the video is.
  level() {
    const now = Volume.locked() ? null : PlayerYouTube.volume();
    return now === null ? Volume.level / 100 : now / 100;
  },

  sound( cut , rate ) {
    this.silence();
    if ( this.found.sound === "silence" || !this.context || this.context.state !== "running" || Player.silent || PlayerYouTube.mutedByHand ) return;
    const seconds = ( ( cut.end - this.place() ) / rate - this.delay() ) / 1000;
    if ( seconds <= 0.02 ) return;
    const now = this.context.currentTime;
    const gain = this.context.createGain();
    gain.connect( this.context.destination );
    let source;
    if ( this.found.sound === "bleep" ) {
      source = this.context.createOscillator();
      source.frequency.value = 1000;
      const loud = this.level() * 0.12;
      gain.gain.setValueAtTime( 0 , now );
      gain.gain.linearRampToValueAtTime( loud , now + 0.01 );
      gain.gain.setValueAtTime( loud , now + Math.max( 0.01 , seconds - 0.01 ) );
      gain.gain.linearRampToValueAtTime( 0 , now + seconds );
    } else {
      const clip = cut.instead ? this.clip( cut.instead ) : null;
      if ( !clip ) return;
      source = this.context.createBufferSource();
      source.buffer = clip;
      source.playbackRate.value = Math.min( this.FASTEST , Math.max( 1 , clip.duration / seconds ) );
      gain.gain.value = this.level();
    }
    source.connect( gain );
    source.start( now );
    // A spoken word is said to its end.
    if ( this.found.sound === "bleep" ) source.stop( now + seconds );
    this.sounding = source;
  },

  silence() {
    if ( !this.sounding ) return;
    try { this.sounding.stop(); } catch ( error ) { /* it is over */ }
    this.sounding = null;
  },

  // ---- Drawing ----

  // What to say while it waits.
  words() {
    if ( this.found.status === "failed" ) return this.why( this.found );
    if ( !this.found.available ) return I18n.get( "censor.unavailable" );
    return I18n.get( this.found.status === "waiting" ? "censor.hold_waiting" : "censor.hold" );
  },

  paint() {
    Dom.show( Dom.get( "player-hold" ) , Boolean( this.holding ) );
    if ( this.holding ) Dom.text( Dom.get( "player-hold-words" ) , this.words() );
    Dom.show( Dom.get( "player-censor-box" ) , Boolean( this.found ) );
    if ( !this.found ) return;
    Dom.get( "player-censor" ).value = this.found.set_on;
    Dom.show( Dom.get( "player-words-button" ) , this.found.cuts.length > 0 );
  },
};

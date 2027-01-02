// YouTube's own player, for player.js. PlayerMedia (player_media.js) has the
// same methods for direct links, so the queue can go from one to the other.
//
// One iframe is kept for as long as the page is open: iPhone and iPad let a
// page start a video by itself only in a frame that was tapped before, so a
// new frame would ask for a new tap.
//
// YouTube's rules: the player is at least 200 by 200 pixels, and nothing may
// cover it. The buttons setting "over" does cover it, by the person's choice;
// "fold" and "always" do not. Its address is told where it is shown (referrerpolicy), or it
// refuses to play (error 153).
const PlayerYouTube = {
  api: null,
  player: null,
  ready: false,
  inline: true,
  // Whether the frame has none of YouTube's own buttons: ours are over it.
  bare: false,
  // Where the frame comes from. The second address is YouTube's player without
  // the person's sign-in, so YouTube's watch history does not get the video.
  HOSTS: { on: "https://www.youtube.com" , off: "https://www.youtube-nocookie.com" },
  host: "",
  // Whether anything has played in this frame yet.
  started: false,
  // Made ready ahead of the tap (see warmUp): "warming", then "warm".
  warmth: "",
  // Whether it is to go on with sound once it plays, and when that was done.
  wanted: false,
  soundAt: 0,
  // The browser would not even start it muted, as in Low Power Mode.
  refused: false,
  id: "",
  // What to do once the player is there: { id , at , play }.
  waiting: null,
  blockedTimer: null,
  // Muted for a bad word (censor.js), when that was last changed, and whether
  // it was muted in YouTube's own player before.
  hushed: false,
  hushedAt: 0,
  mutedByHand: false,
  heard: () => {},

  // The script finds the current build of the player and calls the global
  // below when it is ready.
  loadApi() {
    if ( this.api ) return this.api;
    this.api = new Promise( ( resolve , reject ) => {
      window.onYouTubeIframeAPIReady = () => resolve();
      const script = Dom.el( "script" , { attrs: { src: "https://www.youtube.com/iframe_api" } } );
      script.addEventListener( "error" , () => {
        this.api = null;
        script.remove();
        reject( new Error( I18n.get( "player.youtube_unreachable" ) ) );
      } );
      document.head.append( script );
    } );
    return this.api;
  },

  wantedHost() { return this.HOSTS[ PlayerPrefs.get( "history" ) ]; },
  moves() { return this.host !== this.wantedHost(); },

  // The history setting changed before the video first played: the new frame
  // waits as the old one did.
  move( item ) {
    const next = this.waiting;
    if ( next && next.id === item.id ) return this.load( item , next.at , next.play , this.inline );
    return Promise.resolve();
  },

  // inline is false for Apple's own fullscreen player, which only a new frame
  // can switch to.
  async load( item , at , play , inline ) {
    this.id = item.id;
    // A new frame has to be tapped again on an iPhone or iPad, so one that has
    // played stays as it is.
    const bare = inline && PlayerPrefs.get( "buttons" ) === "over";
    if ( this.player && this.bare !== bare && !( this.started && Player.apple() ) ) this.drop();
    // The history setting comes before that: the other address needs a new frame.
    if ( this.player && this.moves() ) this.drop();
    this.waiting = { id: item.id , at: at , play: play };
    if ( this.player && this.inline !== inline ) this.drop();
    this.inline = inline;
    if ( this.player ) {
      if ( this.ready ) this.start();
      return;
    }
    await this.loadApi();
    if ( this.player || !this.waiting ) return;
    this.bare = bare;
    // Asked again: it can have changed while the script loaded.
    const host = this.host = this.wantedHost();
    const query = new URLSearchParams( { enablejsapi: "1" , origin: window.location.origin , playsinline: inline ? "1" : "0" , rel: "0" , controls: bare ? "0" : "1" , start: String( Math.floor( this.waiting.at ) ) } );
    const frame = Dom.el( "iframe" , { attrs: {
      src: host + "/embed/" + encodeURIComponent( this.waiting.id ) + "?" + query,
      allow: "autoplay; fullscreen; encrypted-media; picture-in-picture",
      allowfullscreen: "",
      referrerpolicy: "strict-origin-when-cross-origin",
      title: I18n.get( "player.frame_title" ),
    } } );
    Dom.get( "player-youtube" ).replaceChildren( frame );
    const first = this.waiting.id;
    this.player = new YT.Player( frame , { host: host , events: {
      onReady: () => {
        this.ready = true;
        // The page was left in the middle of a word, and YouTube kept that.
        if ( this.hushed ) this.player.mute();
        else if ( Player.setting( "hushed" , "" ) ) this.player.unMute();
        Player.remember( "hushed" , this.hushed ? "1" : "" );
        this.heard( "other" );
        const next = this.waiting;
        if ( !next ) return;
        // The frame opened on this video at its place already.
        if ( next.id === first && !this.warms() ) {
          if ( next.play ) this.play();
        } else this.start();
      },
      onStateChange: ( event ) => this.onState( event.data ),
      onError: ( event ) => this.heard( "error" , event.data ),
      onAutoplayBlocked: () => {
        if ( this.warmth === "warming" ) this.coolDown();
        this.heard( "blocked" );
      },
    } } );
  },

  // iPhone and iPad refuse to start the first video of a frame until it is
  // tapped. Trying anyway spoils that tap: the video plays, but the one after
  // it is refused too. So the first one only waits.
  mustBeTapped() { return !this.started && Player.apple(); },

  // One tap for both sound and fullscreen. Safari counts a tap on this frame
  // for the frame alone, so our page could not go to fullscreen with it. A tap
  // on our page counts for the frame too, but only for about a second, which
  // is often over before YouTube has loaded the video. Without sound a video
  // may start at any time, though, and sound may come on after a tap anywhere
  // on the page. So the first one starts without: if it was asked for, the
  // sound comes on as it plays, and if not, it is paused at once and waits for
  // Player.startWarm, which is the tap.
  //
  // Only where there is fullscreen: elsewhere the tap on the frame is enough.
  warms() { return this.mustBeTapped() && this.inline && !this.refused && Player.canFullscreen(); },

  warmUp( next ) {
    this.warmth = "warming";
    this.wanted = next.play;
    this.player.mute();
    this.player.loadVideoById( { videoId: next.id , startSeconds: next.at } );
    // The glass goes over it.
    this.heard( "other" );
  },

  // The browser starts nothing with sound here, but does without.
  playSilent() {
    this.player.mute();
    this.player.playVideo();
  },

  // Its sound comes back, but not in the middle of a bad word.
  unMute() { if ( !this.hushed ) this.player.unMute(); },

  hush( quiet ) {
    if ( quiet === this.hushed ) return;
    // What the player tells is old for a moment after a change.
    if ( quiet && this.ready && !Player.silent && performance.now() - this.hushedAt > 2000 ) this.mutedByHand = this.player.isMuted();
    this.hushed = quiet;
    this.hushedAt = performance.now();
    if ( !this.ready ) return;
    Player.remember( "hushed" , quiet ? "1" : "" );
    if ( quiet ) {
      this.player.mute();
      return;
    }
    if ( Player.silent || this.warmth || this.mutedByHand ) return;
    // Started by an address and muted from the beginning, so no browser asked
    // for a click yet. Sound without one would pause it.
    if ( navigator.userActivation && !navigator.userActivation.hasBeenActive ) {
      Player.heldBack();
      return;
    }
    this.player.unMute();
  },

  // Only after a tap or a key: without one the browser pauses it.
  sound() {
    this.unMute();
    this.player.playVideo();
  },

  // The old way: the first tap has to be on the frame.
  coolDown() {
    this.warmth = "";
    this.refused = true;
    this.unMute();
  },

  // Only in a tap on our page.
  playWarm() {
    if ( this.warmth === "warming" ) {
      this.wanted = true;
      return;
    }
    this.warmth = "";
    this.unMute();
    this.player.playVideo();
    this.watchForBlock();
  },

  start() {
    const next = this.waiting;
    if ( this.warms() ) {
      this.warmUp( next );
      return;
    }
    const what = { videoId: next.id , startSeconds: next.at };
    if ( next.play && !this.mustBeTapped() ) {
      this.player.loadVideoById( what );
      this.watchForBlock();
    } else {
      this.player.cueVideoById( what );
      if ( next.play ) this.heard( "blocked" );
    }
  },

  onState( state ) {
    if ( this.warmth === "warming" ) {
      if ( state !== 1 ) return;
      if ( !this.wanted ) {
        this.player.pauseVideo();
        this.warmth = "warm";
        this.heard( "warm" );
        return;
      }
      this.warmth = "";
      this.soundAt = Date.now();
      this.unMute();
    }
    // Safari paused it for the sound: that needs one more tap after all.
    if ( state === 2 && this.soundAt > 0 && Date.now() - this.soundAt < 1000 ) {
      this.soundAt = 0;
      this.started = false;
      this.warmth = "warm";
      this.heard( "warm" );
      return;
    }
    if ( this.warmth === "warm" ) {
      if ( state !== 1 ) return;
      // Started with YouTube's own button.
      this.warmth = "";
      this.unMute();
    }
    if ( state === 1 ) this.started = true;
    if ( state === 1 || state === 3 ) window.clearTimeout( this.blockedTimer );
    if ( state === 0 ) this.heard( "ended" );
    else this.heard( state === 1 ? "playing" : state === 2 ? "paused" : "other" );
  },

  // Not every browser says it refused to start.
  watchForBlock() {
    window.clearTimeout( this.blockedTimer );
    this.blockedTimer = window.setTimeout( () => {
      if ( this.ready && [ -1 , 5 ].includes( this.player.getPlayerState() ) ) this.heard( "blocked" );
    } , 4000 );
  },

  play() {
    if ( !this.ready ) {
      if ( this.waiting ) this.waiting.play = true;
      return;
    }
    // Not in a tap, as when another device plays: it stays ready for one.
    if ( this.warmth ) return;
    if ( this.mustBeTapped() ) {
      this.heard( "blocked" );
      return;
    }
    this.player.playVideo();
    this.watchForBlock();
  },

  pause() {
    if ( this.waiting ) this.waiting.play = false;
    window.clearTimeout( this.blockedTimer );
    if ( this.ready ) this.player.pauseVideo();
  },

  seek( to ) { if ( this.ready ) this.player.seekTo( to , true ); },
  playing() { return this.ready && !this.warmth && this.player.getPlayerState() === 1; },
  // Not the same as not playing: it may be waiting for the network.
  paused() { return !this.ready || Boolean( this.warmth ) || [ 2 , 5 , 0 ].includes( this.player.getPlayerState() ); },
  time() { return this.ready ? this.player.getCurrentTime() || 0 : 0; },
  length() {
    if ( !this.ready ) return 0;
    const data = this.data();
    return data.isLive ? 0 : this.player.getDuration() || 0;
  },
  frame() { return Dom.get( "player-youtube" ).querySelector( "iframe" ); },
  // Null while the player cannot say.
  volume() {
    const now = this.ready ? this.player.getVolume() : null;
    return Number.isFinite( now ) ? now : null;
  },
  // Null until the video's list of captions is there.
  captions() {
    if ( !this.ready || !( this.player.getOptions() || [] ).includes( "captions" ) ) return null;
    return { all: this.player.getOption( "captions" , "tracklist" ) || [] , now: this.player.getOption( "captions" , "track" ) || {} };
  },
  setCaptions( track ) { this.player.setOption( "captions" , "track" , track ); },
  setVolume( level ) { this.player.setVolume( level ); },
  rate() { return this.ready ? this.player.getPlaybackRate() || 1 : 1; },
  setRate( rate ) { if ( this.ready ) this.player.setPlaybackRate( rate ); },

  // For a moment the player can still answer for the video before this one.
  current() {
    const id = this.data().video_id;
    return this.ready && ( !id || id === this.id );
  },

  data() {
    return ( this.ready && this.player.getVideoData && this.player.getVideoData() ) || {};
  },

  title() { return this.current() ? this.data().title || "" : ""; },
  channel() { return this.current() ? this.data().author || "" : ""; },

  stop() {
    this.waiting = null;
    window.clearTimeout( this.blockedTimer );
    if ( this.warmth ) this.unMute();
    this.warmth = "";
    if ( this.ready ) this.player.stopVideo();
  },

  drop() {
    window.clearTimeout( this.blockedTimer );
    this.player.destroy();
    this.player = null;
    this.ready = false;
    this.started = false;
    this.warmth = "";
  },
};

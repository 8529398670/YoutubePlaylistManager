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
  id: "",
  // What to do once the player is there: { id , at , play }.
  waiting: null,
  blockedTimer: null,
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
        this.heard( "other" );
        const next = this.waiting;
        if ( !next ) return;
        // The frame opened on this video at its place already.
        if ( next.id === first ) {
          if ( next.play ) this.play();
        } else this.start();
      },
      onStateChange: ( event ) => this.onState( event.data ),
      onError: ( event ) => this.heard( "error" , event.data ),
      onAutoplayBlocked: () => this.heard( "blocked" ),
    } } );
  },

  // iPhone and iPad refuse to start the first video of a frame until it is
  // tapped. Trying anyway spoils that tap: the video plays, but the one after
  // it is refused too. So the first one only waits.
  mustBeTapped() { return !this.started && Player.apple(); },

  start() {
    const next = this.waiting;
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
  playing() { return this.ready && this.player.getPlayerState() === 1; },
  // Not the same as not playing: it may be waiting for the network.
  paused() { return !this.ready || [ 2 , 5 , 0 ].includes( this.player.getPlayerState() ); },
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
    if ( this.ready ) this.player.stopVideo();
  },

  drop() {
    window.clearTimeout( this.blockedTimer );
    this.player.destroy();
    this.player = null;
    this.ready = false;
    this.started = false;
  },
};

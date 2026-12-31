// How loud each video plays, and its captions, for player.js. A level is a
// percentage of what the device is set to: no page can read or set the
// device's own volume. A video's own comes first, then the playlist's, then the
// person's (player_prefs.js).
//
// An iPhone does not let a page change the volume of a video at all
// (:volume-locked). There a direct link goes through the browser's sound mixer
// instead (PlayerMedia.soft), if its site allows that, and for a YouTube video
// the player says to turn it down.
//
// YouTube's Stable volume and Voice boost can only be switched from inside its
// frame, which the browser extension does (extension/sound.user.js).
const Volume = {
  FULL: 100,
  // To set: back to the usual (app/library/volumes.py).
  USUAL: -1,
  LEVELS: [ 100 , 80 , 60 , 40 , 20 ],
  // As many as one request takes.
  MOST: 5000,
  EFFECTS: [ "" , "stable" , "voice" , "off" ],
  CAPTIONS: [ "" , "on" , "off" ],
  // What the video that plays is set to itself. own is null where it is not.
  own: null,
  effect: "",
  captions: "",
  // Until when to look for the video's captions: they come after it began.
  captionsDue: 0,
  // When they were last told to stay off.
  captionsAt: 0,
  CAPTIONS_MS: 2000,
  // Whether they showed before the first video that was set to something, or
  // null. YouTube keeps the last choice for the next video.
  captionsBefore: null,
  // What YouTube's own volume was set to by hand, which the level is a part of.
  usual: null,
  // What was last set there, and when: the player tells the old one for a moment.
  put: null,
  putAt: 0,
  // Whether the last video asked for the device to be turned down.
  askedDown: false,
  reminded: false,
  // What the extension said it can do in this video, or null.
  helper: null,

  init() {
    const slider = Dom.get( "player-volume" );
    slider.addEventListener( "input" , () => this.use( Number( slider.value ) , this.effect ) );
    slider.addEventListener( "change" , () => this.save( Player.item.id , { volume: this.own } ) );
    const field = Dom.get( "player-volume-now" );
    field.addEventListener( "change" , () => {
      const level = this.read( field );
      if ( level === null ) return void this.paint( true );
      this.use( level , this.effect );
      this.save( Player.item.id , { volume: level } );
    } );
    Dom.onPress( Dom.get( "player-volume-usual" ) , () => {
      this.use( null , this.effect );
      return this.save( Player.item.id , { volume: this.USUAL } );
    } );
    const effect = Dom.get( "player-effect" );
    effect.replaceChildren( ...this.EFFECTS.map( ( each ) => Dom.el( "option" , { text: I18n.get( "player.effect_" + ( each || "usual" ) ) , attrs: { value: each } } ) ) );
    effect.addEventListener( "change" , () => {
      this.use( this.own , effect.value );
      this.save( Player.item.id , { effect: effect.value } );
      if ( effect.value && !this.helper ) Player.say( I18n.get( "player.effect_unheard" ) );
    } );
    const captions = Dom.get( "player-captions" );
    captions.replaceChildren( ...this.CAPTIONS.map( ( each ) => Dom.el( "option" , { text: I18n.get( "player.captions_" + ( each || "usual" ) ) , attrs: { value: each } } ) ) );
    captions.addEventListener( "change" , () => {
      this.captions = captions.value;
      this.captionsDue = Date.now() + 8000;
      this.useCaptions();
      this.save( Player.item.id , { captions: captions.value } );
    } );
    window.addEventListener( "message" , ( event ) => this.onHelper( event ) );
    Changes.watch( "volumes" , { refresh: () => this.refresh() } );
  },

  get level() {
    if ( this.own !== null ) return this.own;
    const usual = PlayerPrefs.get( "volume" );
    return usual === "" ? this.FULL : Number( usual );
  },

  // What a field says, as a whole percentage, or null where it says none.
  read( field ) {
    const level = field.value.trim() === "" ? NaN : Math.round( Number( field.value ) );
    return level >= 0 && level <= this.FULL ? level : null;
  },

  // Whether the extension ever answered in this browser.
  heard() { return Boolean( this.helper ) || Number( Player.setting( "helper" , "0" ) ) > 0; },

  // Whether the browser keeps pages from changing the volume.
  locked() {
    try {
      return Dom.get( "player-media" ).matches( ":volume-locked" );
    } catch ( error ) {
      return /iPhone|iPod/.test( navigator.userAgent );
    }
  },

  // The video's own setting, or else the playlist's or the person's.
  wanted( name ) { return this[ name ] || PlayerPrefs.get( name ); },

  prefsChanged() {
    this.captionsDue = Date.now() + 8000;
    this.captionsAt = 0;
    this.useCaptions();
    // The level may be the playlist's or the person's.
    this.use( this.own , this.effect );
  },

  // Another video is about to load.
  begin( place ) {
    this.own = place && place.volume_set ? place.volume : null;
    this.effect = place ? place.effect : "";
    this.captions = place ? place.captions : "";
    this.reminded = false;
    this.helper = null;
    this.apply();
    this.paint();
    // Before the tap too: Apple's fullscreen hides the page.
    const words = [];
    if ( this.byHand() && this.level < 100 ) words.push( this.downWords() );
    // YouTube draws them in the page, not in the video.
    if ( this.wanted( "captions" ) === "on" && Player.driver === PlayerYouTube && Player.screen() === "apple" ) words.push( I18n.get( "player.captions_apple" ) );
    if ( words.length > 0 ) Player.say( words.join( " " ) );
  },

  // Only the device's own buttons can turn down what plays.
  byHand() { return this.locked() && !( Player.driver === PlayerMedia && PlayerMedia.wantsSoft( Player.item ) ); },

  downWords() { return Managed.words( "player.turn_down" , { level: this.level } ); },

  use( own , effect ) {
    this.own = own;
    this.effect = effect;
    // On an iPhone a link has to change to the mixer first.
    if ( Player.driver === PlayerMedia && PlayerMedia.wantsSoft() !== PlayerMedia.soft && Player.item ) Player.reload();
    this.apply();
    this.tellHelper();
    this.paint();
  },

  async save( video , values ) {
    try {
      await Api.setVolume( video , values );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  // From the menu, for any videos: { volume , effect , captions }, or some of
  // them. Only a video on YouTube has the last two.
  async choose( videos , values ) {
    const ids = [ ...new Set( videos.filter( ( video ) => "volume" in values || !video.url ).map( ( video ) => video.id ) ) ];
    if ( ids.length === 0 ) return;
    const send = async ( field , rows , rest ) => {
      const before = [];
      for ( let from = 0 ; from < rows.length ; from += this.MOST ) before.push( ...( await Api.setSounds( { [ field ]: rows.slice( from , from + this.MOST ) , ...rest } ) ).before );
      // At once here, without waiting to hear of it.
      this.refresh();
      return before;
    };
    try {
      const before = await send( "videos" , ids , values );
      Undo.record( {
        label: ids.length === 1 ? I18n.get( "menu.sound_saved" ) : Managed.words( "menu.sound_saved_many" , { count: Videos.count( ids.length ) } ),
        toast: true,
        undo: () => send( "each" , before , {} ),
        redo: () => send( "videos" , ids , values ),
      } );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  // Set on another device, or in the menu.
  async refresh() {
    const item = Player.item;
    if ( !item ) return;
    let place;
    try {
      place = await Api.place( item.id );
    } catch ( error ) {
      return;
    }
    const held = [ "player-volume" , "player-volume-now" ].includes( ( document.activeElement || {} ).id );
    const own = place.volume_set ? place.volume : null;
    if ( Player.item === item && !held && ( own !== this.own || place.effect !== this.effect ) ) this.use( own , place.effect );
    if ( Player.item === item && place.captions !== this.captions ) {
      this.captions = place.captions;
      this.captionsDue = Date.now() + 8000;
      this.paint();
    }
  },

  apply() {
    if ( Player.driver === PlayerMedia ) PlayerMedia.setVolume( this.level );
    if ( Player.driver !== PlayerYouTube || this.locked() ) return;
    const now = PlayerYouTube.volume();
    if ( now === null ) return;
    if ( this.usual === null ) this.usual = Number( Player.setting( "volume" , String( now ) ) );
    const want = Math.round( this.usual * this.level / 100 );
    if ( now === want ) return;
    this.put = want;
    this.putAt = Date.now();
    PlayerYouTube.setVolume( want );
  },

  // The volume in YouTube's own player, changed by hand: the other videos
  // follow it.
  heed() {
    if ( Player.driver !== PlayerYouTube || this.usual === null || this.level === 0 || this.locked() || Date.now() - this.putAt < 2000 ) return;
    const now = PlayerYouTube.volume();
    if ( now === null || now === Math.round( this.usual * this.level / 100 ) ) return;
    this.usual = Math.min( 100 , Math.round( now * 100 / this.level ) );
    Player.remember( "volume" , String( this.usual ) );
  },

  // Off stays off for as long as the video plays: YouTube turns captions on by
  // itself, for a video in another language or as the account has it. The rest
  // is done once for each video.
  useCaptions() {
    if ( Player.driver !== PlayerYouTube ) return;
    const want = this.wanted( "captions" );
    if ( want === "off" ) {
      this.keepOff();
      return;
    }
    if ( !this.captionsDue ) return;
    if ( Date.now() > this.captionsDue ) this.captionsDue = 0;
    const found = PlayerYouTube.captions();
    if ( !found || found.all.length === 0 ) return;
    this.captionsDue = 0;
    const showed = this.captionsBefore;
    if ( want === "" && showed === null ) return;
    if ( showed === null ) this.captionsBefore = Boolean( found.now.languageCode );
    if ( want === "" ) this.captionsBefore = null;
    if ( want === "" && !showed ) PlayerYouTube.setCaptions( {} );
    else PlayerYouTube.setCaptions( { languageCode: this.language( found.all ) } );
  },

  // Said again and again, and not only when they show: the player goes on
  // naming a track after it was switched off, so what it says is no help.
  keepOff() {
    if ( Date.now() - this.captionsAt < this.CAPTIONS_MS ) return;
    this.captionsAt = Date.now();
    const found = PlayerYouTube.captions();
    if ( !found ) return;
    if ( this.captionsBefore === null ) this.captionsBefore = Boolean( found.now.languageCode );
    PlayerYouTube.setCaptions( {} );
  },

  // The browser's language, or English, or whatever there is.
  language( all ) {
    const start = ( code ) => code.toLowerCase().split( "-" )[ 0 ];
    for ( const want of [ ...navigator.languages , "en" ] ) {
      const hit = all.find( ( each ) => start( each.languageCode ) === start( want ) );
      if ( hit ) return hit.languageCode;
    }
    return all[ 0 ].languageCode;
  },

  // It plays.
  playing() {
    this.apply();
    if ( !this.reminded ) this.captionsDue = Date.now() + 8000;
    this.tellHelper();
    if ( this.reminded ) return;
    this.reminded = true;
    const down = this.byHand() && this.level < 100;
    if ( down ) Player.say( this.downWords() );
    else if ( this.askedDown ) Player.say( I18n.get( "player.turn_back" ) );
    this.askedDown = down;
  },

  // ---- The extension, inside YouTube's frame ----

  tellHelper() {
    const frame = Player.driver === PlayerYouTube && PlayerYouTube.frame();
    if ( frame && frame.contentWindow ) frame.contentWindow.postMessage( { for: "ytpm-sound" , effect: this.wanted( "effect" ) } , PlayerYouTube.host );
  },

  onHelper( event ) {
    const frame = PlayerYouTube.frame();
    if ( event.origin !== PlayerYouTube.host || !frame || event.source !== frame.contentWindow || !event.data || event.data.from !== "ytpm-sound" ) return;
    this.helper = { stable: event.data.stable === true , voice: event.data.voice === true };
    // For the Connections screen (connections.js).
    Player.remember( "helper" , String( Date.now() ) );
    this.paint();
  },

  // fresh: also over what was typed.
  paint( fresh ) {
    Dom.get( "player-volume" ).value = String( this.level );
    const field = Dom.get( "player-volume-now" );
    if ( fresh || document.activeElement !== field ) field.value = String( this.level );
    Dom.show( Dom.get( "player-volume-usual" ) , this.own !== null );
    const effect = Dom.get( "player-effect" );
    const can = this.helper;
    Dom.show( Dom.get( "player-effect-box" ) , Player.driver === PlayerYouTube );
    effect.value = this.effect;
    Dom.show( Dom.get( "player-captions-box" ) , Player.driver === PlayerYouTube );
    Dom.get( "player-captions" ).value = this.captions;
    [ ...effect.options ].forEach( ( each ) => { each.disabled = Boolean( can ) && ( ( each.value === "stable" && !can.stable ) || ( each.value === "voice" && !can.voice ) ); } );
  },
};

// How the player behaves: a person's own settings, and those of the playlist
// that plays, which come first (app/library/player.py). A video's own volume,
// captions and sound come before both (volume.js).
//
// The Player screen changes a person's own, and a playlist's are in its Edit
// form. The menus in the player itself change whichever of the two counts.
const PlayerPrefs = {
  // In the order they are shown. The first is what counts where nothing is set.
  // A volume is not one of a few: it is typed, as a percentage, or left empty.
  CHOICES: {
    volume: [ "" ],
    captions: [ "" , "on" , "off" ],
    effect: [ "" , "stable" , "voice" , "off" ],
    buttons: [ "over" , "fold" , "always" ],
    design: [ "calm" , "bar" , "big" ],
    fullscreen: [ "on" , "off" ],
    history: [ "on" , "off" ],
    together: [ "on" , "off" ],
    notices: [ "on" , "off" ],
    censor: [ "off" , "on" ],
  },
  mine: {},
  // Done once the server has answered the first time, or could not.
  loaded: null,

  init() {
    // What it was the last time, until the server has answered.
    try {
      this.mine = JSON.parse( Player.setting( "prefs" , "{}" ) ) || {};
    } catch ( error ) {
      this.mine = {};
    }
    Dom.show( Dom.get( "player-panel-screen" ) , true );
    Dom.get( "player-prefs" ).replaceChildren( ...Object.keys( this.CHOICES ).map( ( name ) => this.row( name ) ) );
    this.paint();
    Changes.watch( "volumes" , { refresh: () => this.load() } );
    this.loaded = this.load();
  },

  async load() {
    try {
      this.take( ( await Api.playerSettings() ).player );
    } catch ( error ) { /* as it was the last time */ }
  },

  take( mine ) {
    this.mine = mine;
    Player.remember( "prefs" , JSON.stringify( mine ) );
    this.paint();
    Player.prefsChanged();
  },

  ofList() { return ( Player.list && Player.list.player ) || {}; },

  get( name ) { return this.ofList()[ name ] || this.mine[ name ] || this.CHOICES[ name ][ 0 ]; },

  // From a menu in the player.
  async set( name , value ) {
    const list = Player.list;
    if ( !list || !this.ofList()[ name ] ) return this.save( name , value );
    list.player = { ...list.player , [ name ]: value };
    Player.prefsChanged();
    try {
      await Api.editList( list.id , { player: { [ name ]: value } } );
    } catch ( error ) {
      Player.say( Dom.worded( error ) );
    }
  },

  async save( name , value ) {
    this.take( { ...this.mine , [ name ]: value } );
    try {
      this.take( ( await Api.setPlayerSettings( { [ name ]: value } ) ).player );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      this.load();
    }
  },

  words( name , value ) {
    if ( name === "volume" && value ) return value + "%";
    return I18n.get( "prefs." + name + "_" + ( value || "usual" ) );
  },

  options( name ) { return this.CHOICES[ name ].map( ( each ) => ( { value: each , label: this.words( name , each ) } ) ); },

  // ---- The Player screen ----

  row( name ) {
    const id = "player-prefs-" + name;
    if ( name === "volume" ) return this.levelRow( id );
    const select = Dom.el( "select" , { class: "form-select" , attrs: { id: id , "aria-describedby": id + "-help" } , children: this.options( name ).map( ( each ) => Dom.el( "option" , { text: each.label , attrs: { value: each.value } } ) ) , on: { change: () => this.save( name , select.value ) } } );
    return Dom.el( "div" , { class: "mb-4" , children: [
      Dom.el( "label" , { class: "form-label" , text: I18n.get( "prefs." + name ) , attrs: { for: id } } ),
      select,
      Dom.el( "div" , { class: "form-text" , text: I18n.get( "prefs." + name + "_help" ) , attrs: { id: id + "-help" } } ),
    ] } );
  },

  levelRow( id ) {
    const field = Dom.el( "input" , { class: "form-control" , attrs: { id: id , type: "number" , min: "0" , max: "100" , step: "1" , inputmode: "numeric" , placeholder: "100" , "aria-describedby": id + "-help" } , on: { change: () => {
      const level = Volume.read( field );
      if ( level === null && ( field.value !== "" || field.validity.badInput ) ) return this.paint();
      return this.save( "volume" , level === null ? "" : String( level ) );
    } } } );
    return Dom.el( "div" , { class: "mb-4" , children: [
      Dom.el( "label" , { class: "form-label" , text: I18n.get( "prefs.volume" ) , attrs: { for: id } } ),
      Dom.el( "div" , { class: "input-group" , children: [ field , Dom.el( "span" , { class: "input-group-text" , text: "%" } ) ] } ),
      Dom.el( "div" , { class: "form-text" , text: I18n.get( "prefs.volume_help" ) , attrs: { id: id + "-help" } } ),
    ] } );
  },

  paint() { Object.keys( this.CHOICES ).forEach( ( name ) => { Dom.get( "player-prefs-" + name ).value = this.mine[ name ] || this.CHOICES[ name ][ 0 ]; } ); },

  // ---- A playlist's Edit form ----

  fields( list ) {
    return Object.keys( this.CHOICES ).map( ( name ) => {
      const now = this.words( name , this.mine[ name ] || this.CHOICES[ name ][ 0 ] );
      const own = ( list.player && list.player[ name ] ) || "";
      if ( name === "volume" ) return { name: "player_volume" , type: "number" , label: I18n.get( "prefs.volume_list" ) , help: Managed.words( "prefs.volume_as_mine" , { now: now } ) , value: own , min: 0 , max: 100 };
      // "" is taken: here it means as the person's own settings say.
      const options = this.options( name ).filter( ( each ) => each.value );
      return { name: "player_" + name , type: "select" , label: I18n.get( "prefs." + name ) , value: own , options: [ { value: "" , label: Managed.words( "prefs.as_mine" , { now: now } ) } , ...options ] };
    } );
  },

  // Takes the fields above out of what the form answered.
  split( values ) {
    const rest = { ...values , player: {} };
    Object.keys( this.CHOICES ).forEach( ( name ) => {
      const value = values[ "player_" + name ];
      rest.player[ name ] = value === null ? "" : String( value );
      delete rest[ "player_" + name ];
    } );
    return rest;
  },
};

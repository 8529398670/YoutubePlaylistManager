// Two cards on the Account screen: the person's own words for the AI that
// looks up real titles, and their MediaTracker, where the films and TV
// episodes they finish here are marked watched (app/titles/media_tracker.py).
//
// A key is typed here once. The server keeps it encrypted and never sends it
// back, so an empty field means it stays as it is.
const TitlesAccount = {
  // What each state of something finished is worded as, in language.yaml.
  // Undo is for one that arrived, and Send again for one that did not.
  UNDOABLE: [ "sent" ],
  AGAIN: [ "failed" , "missing" , "undone" ],

  init( me ) {
    if ( me.scope === "c" || me.viewing ) return;
    Dom.show( Dom.get( "titles-card" ) , true );
    Dom.show( Dom.get( "tracker-card" ) , true );
    Dom.onPress( Dom.get( "titles-instructions-save" ) , () => this.saveInstructions() );
    Dom.onPress( Dom.get( "tracker-save" ) , () => this.saveTracker() );
    Dom.onPress( Dom.get( "tracker-forget" ) , () => this.forgetKey() );
    Dom.onPress( Dom.get( "tracker-test" ) , () => this.test() );
    Dom.get( "tracker-on" ).addEventListener( "change" , ( event ) => this.changeTracker( { on: event.target.checked } ) );
    window.addEventListener( "nav" , () => { if ( Nav.current() === "account" ) this.refresh(); } );
    Changes.watch( Titles.TOPIC , { screen: "account" , refresh: () => this.refreshTracker() } );
    return Nav.current() === "account" ? this.refresh() : undefined;
  },

  refresh() {
    return Promise.all( [ this.refreshInstructions() , this.refreshTracker() ] );
  },

  // ---- Your words for the AI ----

  async refreshInstructions() {
    try {
      const found = await Api.titleSettings();
      const box = Dom.get( "titles-instructions" );
      if ( document.activeElement !== box ) box.value = found.instructions;
      Dom.show( Dom.get( "titles-no-ai" ) , !found.ai );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  async saveInstructions() {
    try {
      await Api.setTitleSettings( Dom.get( "titles-instructions" ).value.trim() );
      Dom.toast( I18n.get( "ui.saved" ) , "ok" );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
    await this.refreshInstructions();
  },

  // ---- MediaTracker ----

  async refreshTracker() {
    try {
      this.paint( await Api.mediaTracker() );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  paint( found ) {
    const address = Dom.get( "tracker-url" );
    if ( document.activeElement !== address ) address.value = found.url;
    Dom.text( Dom.get( "tracker-key-state" ) , I18n.get( found.key_set ? "titles.tracker_key_set" : "titles.tracker_key_not_set" ) );
    Dom.show( Dom.get( "tracker-forget" ) , found.key_set );
    Dom.get( "tracker-on" ).checked = found.on;
    Dom.get( "tracker-test" ).disabled = !found.url || !found.key_set;
    Dom.text( Dom.get( "tracker-since" ) , found.on && found.since ? Managed.words( "titles.tracker_since" , { when: new Date( found.since ).toLocaleString() } ) : "" );
    Dom.text( Dom.get( "tracker-error" ) , found.error ? Managed.words( "titles.tracker_failed" , { error: found.error } ) : "" );
    Dom.show( Dom.get( "tracker-error" ) , Boolean( found.error ) );
    Dom.show( Dom.get( "tracker-recent-box" ) , found.recent.length > 0 );
    Dom.get( "tracker-recent" ).replaceChildren( ...found.recent.map( ( row ) => this.row( row ) ) );
  },

  row( row ) {
    const buttons = [
      ...( this.UNDOABLE.includes( row.state ) ? [ this.button( "titles.tracker_undo" , row.video_id , () => this.run( () => Api.undoMediaTracker( row.video_id ) ) ) ] : [] ),
      ...( this.AGAIN.includes( row.state ) ? [ this.button( "titles.tracker_again" , row.video_id , () => this.run( () => Api.retryMediaTracker( row.video_id ) ) ) ] : [] ),
    ];
    return Dom.el( "div" , { class: "d-flex flex-wrap align-items-center gap-2 mb-2" , attrs: { "data-key": row.video_id } , children: [
      Dom.el( "div" , { class: "me-auto" , children: [
        Dom.el( "div" , { class: "fw-semibold text-break" , text: row.title } ),
        Dom.el( "div" , { class: "small text-body-secondary text-break" , text: [ I18n.get( "titles.state_" + row.state ) , row.why , Dom.ago( new Date( row.finished_at ) ) ].filter( Boolean ).join( " · " ) } ),
      ] } ),
      ...buttons,
    ] } );
  },

  button( key , title , run ) {
    return Dom.el( "button" , { class: "btn btn-sm btn-outline-secondary" , text: I18n.get( key ) , attrs: { type: "button" , "data-write": "" , "aria-label": I18n.get( key ) + ": " + title } , on: { click: run } } );
  },

  // One change to what was finished, drawn again from the answer.
  async run( work ) {
    try {
      this.paint( await work() );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      this.refreshTracker();
    }
  },

  async changeTracker( values ) {
    try {
      this.paint( await Api.setMediaTracker( values ) );
      Dom.toast( I18n.get( "ui.saved" ) , "ok" );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      this.refreshTracker();
    }
  },

  // The address, and the key if one was typed. The field is emptied once sent.
  async saveTracker() {
    const key = Dom.get( "tracker-key" );
    const values = { url: Dom.get( "tracker-url" ).value.trim() };
    if ( key.value.trim() ) values.key = key.value.trim();
    await this.changeTracker( values );
    key.value = "";
  },

  async forgetKey() {
    if ( !await Dom.confirm( I18n.get( "titles.tracker_forget_confirm" ) ) ) return;
    await this.changeTracker( { key: "" , on: false } );
  },

  async test() {
    try {
      const { error } = await Api.testMediaTracker();
      if ( error ) App.showError( Managed.words( "titles.tracker_failed" , { error: error } ) );
      else Dom.toast( I18n.get( "titles.tracker_works" ) , "ok" );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },
};

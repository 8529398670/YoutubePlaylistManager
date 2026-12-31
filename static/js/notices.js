// Notifications on the person's phone when a playlist starts, stops or
// finishes, by Pushover or iPB (app/models/notices.py): the card on the Account
// screen, and the owner's screen with the app tokens for everyone.
//
// A key is typed here once. The server keeps it encrypted and never sends it
// back, so an empty field in the form means it stays as it is.
const Notices = {
  KINDS: [ "started" , "stopped" , "finished" ],

  async init( me ) {
    if ( me.scope === "c" ) {
      if ( me.is_owner ) this.initOwner();
      return;
    }
    if ( me.viewing ) return;
    Dom.show( Dom.get( "notices-card" ) , true );
    this.KINDS.forEach( ( kind ) => Dom.get( "notices-" + kind ).addEventListener( "change" , ( event ) => this.save( { [ kind ]: event.target.checked } ) ) );
    Dom.get( "notices-wait" ).addEventListener( "change" , ( event ) => {
      if ( event.target.reportValidity() ) this.save( { wait: Number( event.target.value ) } );
    } );
    Dom.onPress( Dom.get( "notices-test" ) , () => this.test() );
    window.addEventListener( "nav" , () => { if ( Nav.current() === "account" ) this.refresh(); } );
    if ( Nav.current() === "account" ) await this.refresh();
  },

  word( name , words ) { return Managed.words( "notices." + name , words || {} ); },

  async refresh() {
    try {
      this.paint( await Api.notices() );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  async save( values ) {
    try {
      this.paint( await Api.setNotices( values ) );
      Dom.toast( this.word( "saved" ) , "ok" );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      this.refresh();
    }
  },

  paint( found ) {
    this.KINDS.forEach( ( kind ) => { Dom.get( "notices-" + kind ).checked = found[ kind ]; } );
    const wait = Dom.get( "notices-wait" );
    if ( document.activeElement !== wait ) wait.value = found.wait;
    Dom.get( "notices-services" ).replaceChildren( ...found.services.map( ( each ) => this.row( this.word( each.service ) , this.state( each ) , each.error , [
      this.button( each.user_set ? "change" : "set_up" , each.service , () => this.edit( each ) ),
      ...( each.user_set ? [ this.button( "forget" , each.service , () => this.forget( each.service ) ) ] : [] ),
    ] ) ) );
    Dom.get( "notices-test" ).disabled = !found.services.some( ( each ) => each.ready );
  },

  state( each ) {
    if ( each.ready ) return this.word( "ready" );
    return this.word( each.user_set ? "token_missing" : "not_set_up" );
  },

  row( name , state , error , buttons ) {
    return Dom.el( "div" , { class: "d-flex flex-wrap align-items-center gap-2 mb-3" , children: [
      Dom.el( "div" , { class: "me-auto" , children: [
        Dom.el( "div" , { class: "fw-semibold" , text: name } ),
        Dom.el( "div" , { class: "small text-body-secondary text-break" , text: state } ),
        ...( error ? [ Dom.el( "div" , { class: "small text-danger text-break" , text: this.word( "failed" , { error: error } ) } ) ] : [] ),
      ] } ),
      ...buttons,
    ] } );
  },

  button( name , service , run ) {
    const button = Dom.el( "button" , { class: "btn btn-sm " + ( name === "forget" ? "btn-outline-danger" : "btn-outline-secondary" ) , text: this.word( name ) , attrs: { type: "button" , "data-write": "" , "aria-label": this.word( name ) + ": " + this.word( service ) } } );
    Dom.onPress( button , run );
    return button;
  },

  secret( name , label , isSet , help ) {
    return { name: name , type: "password" , autocomplete: "new-password" , label: this.word( label ) , help: help , maxLength: 200 , placeholder: isSet ? this.word( "is_set" ) : "" };
  },

  // What was typed. An empty field is left as it is.
  typed( values , names ) { return Object.fromEntries( names.filter( ( name ) => ( values[ name ] || "" ).trim() ).map( ( name ) => [ name , values[ name ].trim() ] ) ); },

  async edit( each ) {
    const isIPB = each.service === "ipb";
    const done = await Dom.form( {
      title: this.word( each.service ),
      fields: [
        this.secret( "user" , "user_label" , each.user_set , this.word( "user_help_" + each.service ) ),
        this.secret( "token" , "token_label" , each.token_set , this.word( each.shared ? "token_help_shared" : "token_help" ) ),
        ...( isIPB ? [ { name: "url" , type: "url" , label: this.word( "url_label" ) , help: this.word( each.shared ? "url_help_shared" : "url_help" ) , value: each.url , maxLength: 500 , placeholder: "https://" } ] : [] ),
      ],
      save: async ( values ) => {
        const wanted = this.typed( values , [ "user" , "token" ] );
        if ( !each.user_set && !wanted.user ) throw new Error( this.word( "user_needed" ) );
        if ( isIPB ) wanted.url = ( values.url || "" ).trim();
        this.paint( await Api.setNoticeKeys( each.service , wanted ) );
      },
    } );
    if ( done ) Dom.toast( this.word( "saved" ) , "ok" );
  },

  async forget( service ) {
    if ( !await Dom.confirm( this.word( "forget_confirm" , { service: this.word( service ) } ) ) ) return;
    try {
      this.paint( await Api.setNoticeKeys( service , { user: "" , token: "" , ...( service === "ipb" ? { url: "" } : {} ) } ) );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  async test() {
    try {
      const { sent } = await Api.testNotices();
      const failed = sent.filter( ( each ) => each.error );
      if ( failed.length > 0 ) App.showError( failed.map( ( each ) => this.word( each.service ) + ": " + each.error ).join( " " ) );
      else Dom.toast( this.word( "test_sent" ) , "ok" );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
    this.refresh();
  },

  // ---- The owner's screen ----

  initOwner() {
    Dom.show( Dom.get( "notices-setup-panel" ) , true );
    window.addEventListener( "nav" , () => { if ( Nav.current() === "notices-setup" ) this.refreshOwner(); } );
  },

  async refreshOwner() {
    try {
      this.paintOwner( await Api.ownerNotices() );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  paintOwner( found ) {
    const rows = [ { service: "pushover" , set: found.pushover_set , url: "" } , { service: "ipb" , set: found.ipb_set , url: found.ipb_url } ];
    Dom.get( "notices-owner-services" ).replaceChildren( ...rows.map( ( each ) => this.row( this.word( each.service ) , [ this.word( each.set ? "owner_set" : "owner_not_set" ) , each.url ].filter( Boolean ).join( " · " ) , "" , [
      this.button( each.set ? "change" : "set_up" , each.service , () => this.editOwner( each ) ),
      ...( each.set ? [ this.button( "forget" , each.service , () => this.forgetOwner( each.service ) ) ] : [] ),
    ] ) ) );
  },

  async editOwner( each ) {
    const isIPB = each.service === "ipb";
    const done = await Dom.form( {
      title: this.word( each.service ),
      fields: [
        this.secret( "token" , "token_label" , each.set , this.word( "owner_token_help_" + each.service ) ),
        ...( isIPB ? [ { name: "url" , type: "url" , label: this.word( "url_label" ) , help: this.word( "url_help" ) , value: each.url , maxLength: 500 , placeholder: "https://" , required: true } ] : [] ),
      ],
      save: async ( values ) => {
        const wanted = this.typed( values , [ "token" ] );
        if ( !each.set && !wanted.token ) throw new Error( this.word( "token_needed" ) );
        if ( isIPB ) wanted.url = ( values.url || "" ).trim();
        this.paintOwner( await Api.setOwnerNotices( each.service , wanted ) );
      },
    } );
    if ( done ) Dom.toast( this.word( "saved" ) , "ok" );
  },

  async forgetOwner( service ) {
    if ( !await Dom.confirm( this.word( "owner_forget_confirm" , { service: this.word( service ) } ) ) ) return;
    try {
      this.paintOwner( await Api.setOwnerNotices( service , { token: "" , ...( service === "ipb" ? { url: "" } : {} ) } ) );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },
};

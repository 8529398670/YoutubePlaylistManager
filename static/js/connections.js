// The Connections screen: this person's YouTube channel, today's allowance,
// and for an admin the Google client and everyone's allowance.
//
// Google sends the browser back here with ?code= and ?state=. They are taken
// out of the address before anything else, then posted with this page's own
// session: see the server's app/youtube/oauth.py for why it works this way.
const Connections = {
  me: null,

  async init( me ) {
    this.me = me;
    Dom.show( Dom.get( "connections-panel" ) , true );
    Dom.onPress( Dom.get( "youtube-connect" ) , () => this.connect() );
    Dom.onPress( Dom.get( "youtube-reconnect" ) , () => this.connect() );
    Dom.onPress( Dom.get( "youtube-sync" ) , () => this.sync() );
    Dom.onPress( Dom.get( "youtube-disconnect" ) , () => this.disconnect() );
    if ( App.isAdmin( me ) ) {
      Dom.show( Dom.get( "google-client-card" ) , true );
      Dom.show( Dom.get( "allowances-card" ) , true );
      Dom.onSubmit( Dom.get( "google-client-form" ) , this.onClient.bind( this ) );
      Dom.get( "google-client-file" ).addEventListener( "change" , ( event ) => this.onClientFile( event.target ) );
      Dom.onPress( Dom.get( "google-redirect-copy" ) , () => Dom.copy( Dom.get( "google-redirect" ) ) );
      Dom.get( "allowance-mode" ).addEventListener( "change" , () => this.paintMode() );
      Dom.onSubmit( Dom.get( "allowance-form" ) , this.onDefault.bind( this ) );
    }
    const back = this.takeReturn();
    Changes.watch( "youtube" , { screen: "connections" , refresh: () => this.refresh() } );
    // The screen fills itself when it is opened (Changes), not here.
    if ( back ) await this.finish( back );
  },

  takeReturn() {
    const params = new URLSearchParams( window.location.search );
    if ( !params.has( "state" ) ) return null;
    window.history.replaceState( null , "" , window.location.pathname );
    return { code: params.get( "code" ) , state: params.get( "state" ) , error: params.get( "error" ) };
  },

  async finish( back ) {
    if ( back.error || !back.code ) {
      App.showError( I18n.get( "connections.refused" ) );
      return;
    }
    try {
      await Api.finishYouTube( back.code , back.state );
      Dom.toast( I18n.get( "connections.connected" ) , "ok" );
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  async connect() {
    try {
      const reply = await Api.connectYouTube();
      window.location.assign( reply.url );
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  async sync() {
    try {
      await Api.syncYouTube();
      Dom.toast( I18n.get( "connections.sync_started" ) , "ok" );
      await this.refresh();
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  async disconnect() {
    if ( !await Dom.confirm( I18n.get( "connections.disconnect_confirm" ) ) ) return;
    try {
      await Api.disconnectYouTube();
      await this.refresh();
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  async refresh() {
    try {
      const [ status , allowance ] = await Promise.all( [ Api.youtube() , Api.allowance() ] );
      this.paintChannel( status );
      this.paintAllowance( allowance );
      if ( App.isAdmin( this.me ) ) {
        Dom.text( Dom.get( "google-redirect" ) , status.redirect_uri );
        Dom.text( Dom.get( "google-client-state" ) , status.google_ready ? I18n.get( "connections.client_set" ).replace( "{id}" , () => status.client_id ) : I18n.get( "connections.client_missing" ) );
        await this.refreshPeople();
      }
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  paintChannel( status ) {
    const channel = status.channel;
    const revoked = Boolean( channel ) && channel.status === "revoked";
    Dom.show( Dom.get( "youtube-none" ) , !channel );
    Dom.show( Dom.get( "youtube-connect" ) , !channel && status.google_ready );
    Dom.show( Dom.get( "youtube-not-ready" ) , !channel && !status.google_ready );
    Dom.show( Dom.get( "youtube-channel" ) , Boolean( channel ) );
    if ( !channel ) return;
    Dom.swap( Dom.get( "youtube-picture" ) , Videos.picture( channel.thumbnail , "channel-picture" ) );
    Dom.text( Dom.get( "youtube-title" ) , channel.title );
    const synced = channel.syncing ? I18n.get( "connections.syncing" )
      : channel.synced_at ? I18n.get( "connections.synced" ).replace( "{when}" , Dom.ago( new Date( channel.synced_at ) ) ) : "";
    Dom.text( Dom.get( "youtube-synced" ) , synced );
    const words = I18n.get( "connections.facts" );
    Dom.text( Dom.get( "youtube-facts" ) , words
      .replace( "{subscriptions}" , Videos.count( status.subscriptions ) ).replace( "{playlists}" , Videos.count( status.playlists ) ).replace( "{videos}" , Videos.count( status.videos ) ) );
    Dom.text( Dom.get( "youtube-waiting" ) , status.waiting ? I18n.get( "connections.waiting" ).replace( "{count}" , Videos.count( status.waiting ) ) : "" );
    const problem = revoked ? I18n.get( "connections.revoked" ) : channel.sync_error;
    Dom.text( Dom.get( "youtube-problem" ) , problem );
    Dom.show( Dom.get( "youtube-problem" ) , Boolean( problem ) );
    Dom.show( Dom.get( "youtube-reconnect" ) , revoked );
    Dom.show( Dom.get( "youtube-sync" ) , !revoked );
  },

  paintAllowance( allowance ) {
    const mine = allowance.limit === null ? I18n.get( "connections.allowance_mine_open" ) : I18n.get( "connections.allowance_mine" );
    Dom.text( Dom.get( "allowance-mine" ) , mine.replace( "{used}" , Videos.count( allowance.used ) ).replace( "{limit}" , Videos.count( allowance.limit ) ) );
    const bar = Dom.get( "allowance-bar" );
    bar.max = allowance.google_limit;
    bar.value = allowance.google_used;
    Dom.text( Dom.get( "allowance-google" ) , I18n.get( "connections.allowance_google" )
      .replace( "{used}" , Videos.count( allowance.google_used ) ).replace( "{limit}" , Videos.count( allowance.google_limit ) )
      .replace( "{when}" , new Date( allowance.resets_at ).toLocaleTimeString( [] , { hour: "numeric" , minute: "2-digit" } ) ) );
  },

  // Google's download holds { "web": { "client_id" , "client_secret" , ... } }.
  // It is read here in the page; only the two values are sent, on Save.
  async onClientFile( input ) {
    const file = input.files[ 0 ];
    if ( !file ) return;
    let client = null;
    try {
      if ( file.size <= 20000 ) client = JSON.parse( await file.text() ).web;
    } catch ( error ) {
      client = null;
    }
    if ( !client || typeof client.client_id !== "string" || typeof client.client_secret !== "string" ) {
      input.value = "";
      App.showError( I18n.get( "connections.client_file_wrong" ) );
      return;
    }
    Dom.get( "google-client-id" ).value = client.client_id;
    Dom.get( "google-client-secret" ).value = client.client_secret;
    Dom.toast( I18n.get( "connections.client_file_read" ) , "ok" );
  },

  async onClient( event ) {
    event.preventDefault();
    const secret = Dom.get( "google-client-secret" );
    try {
      await Api.setGoogleClient( Dom.get( "google-client-id" ).value.trim() , secret.value.trim() );
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    event.target.reset();
    Dom.toast( I18n.get( "connections.client_saved" ) , "ok" );
    await this.refresh();
  },

  paintMode() {
    Dom.show( Dom.get( "allowance-units-field" ) , Dom.get( "allowance-mode" ).value === "fixed" );
  },

  async refreshPeople() {
    const found = await Api.allowances();
    if ( !Dom.get( "allowance-form" ).contains( document.activeElement ) ) {
      Dom.get( "allowance-mode" ).value = found.mode;
      Dom.get( "allowance-units" ).value = found.units || 2000;
      this.paintMode();
    }
    const rows = found.people.map( ( person ) => this.personRow( person ) );
    Dom.swap( Dom.get( "allowances-table" ).querySelector( "tbody" ) , ...rows );
    if ( rows.length === 0 ) Pager.empty( Dom.get( "allowances-table" ) );
    Pager.label( "allowances-table" );
  },

  personRow( person ) {
    const label = I18n.get( "connections.person_limit" ).replace( "{name}" , () => person.display_name );
    const select = Dom.el( "select" , { class: "form-select form-select-sm" , attrs: { "aria-label": label , "data-write": "" } } );
    const options = [ [ "default" , I18n.get( "connections.limit_default" ) ] , [ "unlimited" , I18n.get( "connections.limit_none" ) ] ];
    [ 500 , 1000 , 2000 , 5000 ].forEach( ( units ) => options.push( [ String( units ) , I18n.get( "connections.limit_units" ).replace( "{units}" , Videos.count( units ) ) ] ) );
    const now = !person.own ? "default" : person.limit === null ? "unlimited" : String( person.limit );
    if ( !options.some( ( option ) => option[ 0 ] === now ) ) options.push( [ now , I18n.get( "connections.limit_units" ).replace( "{units}" , Videos.count( person.limit ) ) ] );
    options.forEach( ( option ) => select.appendChild( Dom.el( "option" , { text: option[ 1 ] , attrs: { value: option[ 0 ] } } ) ) );
    select.value = now;
    const apply = async ( value ) => {
      const fixed = value !== "default" && value !== "unlimited";
      await Api.setPersonAllowance( person.user_id , fixed ? "fixed" : value , fixed ? Number( value ) : 0 );
      await this.refreshPeople();
    };
    select.addEventListener( "change" , async () => {
      const next = select.value;
      try {
        await Undo.run( { label: label , do: () => apply( next ) , undo: () => apply( now ) } );
      } catch ( error ) {
        select.value = now;
        App.showError( error.message );
      }
    } );
    return Dom.el( "tr" , { attrs: { "data-key": "allowance-" + person.user_id } , children: [
      Dom.el( "td" , { children: [ Dom.el( "div" , { text: person.display_name } ) , Dom.el( "div" , { class: "small text-body-secondary" , text: person.channel } ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , text: Videos.count( person.used ) } ),
      Dom.el( "td" , { children: [ select ] } ),
    ] } );
  },

  async onDefault( event ) {
    event.preventDefault();
    const mode = Dom.get( "allowance-mode" ).value;
    try {
      await Api.setDefaultAllowance( mode , mode === "fixed" ? Number( Dom.get( "allowance-units" ).value ) : 0 );
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    Undo.saved( event.target );
    Dom.toast( I18n.get( "connections.allowance_saved" ) , "ok" );
    document.activeElement.blur();
    await this.refresh();
  },
};

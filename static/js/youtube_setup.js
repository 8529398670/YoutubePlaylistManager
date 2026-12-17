// The owner's YouTube setup screen: the Google client everyone connects with,
// and how Google's daily units are shared. Both cover every instance, so the
// screen is the owner's control session's alone, like Instances.
const YouTubeSetup = {
  async init( me ) {
    if ( !me.is_owner || me.scope !== "c" ) return;
    Dom.show( Dom.get( "youtube-setup-panel" ) , true );
    Dom.onSubmit( Dom.get( "google-client-form" ) , this.onClient.bind( this ) );
    Dom.get( "google-client-file" ).addEventListener( "change" , ( event ) => this.onClientFile( event.target ) );
    Dom.onPress( Dom.get( "google-redirect-copy" ) , () => Dom.copy( Dom.get( "google-redirect" ) ) );
    Dom.get( "allowance-mode" ).addEventListener( "change" , () => this.paintMode() );
    Dom.onSubmit( Dom.get( "allowance-form" ) , this.onDefault.bind( this ) );
    window.addEventListener( "nav" , () => {
      if ( Nav.current() === "youtube-setup" ) this.refresh();
    } );
  },

  async refresh() {
    let found;
    try {
      found = await Api.youtubeSetup();
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    Dom.text( Dom.get( "google-redirect" ) , found.redirect_uri );
    Dom.text( Dom.get( "google-client-state" ) , found.client_id ? I18n.get( "youtube_setup.client_set" ).replace( "{id}" , () => found.client_id ) : I18n.get( "youtube_setup.client_missing" ) );
    Dom.text( Dom.get( "google-used" ) , I18n.get( "youtube_setup.google_used" )
      .replace( "{used}" , Videos.count( found.google_used ) ).replace( "{limit}" , Videos.count( found.google_limit ) )
      .replace( "{when}" , new Date( found.resets_at ).toLocaleTimeString( [] , { hour: "numeric" , minute: "2-digit" } ) ) );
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
      App.showError( I18n.get( "youtube_setup.client_file_wrong" ) );
      return;
    }
    Dom.get( "google-client-id" ).value = client.client_id;
    Dom.get( "google-client-secret" ).value = client.client_secret;
    Dom.toast( I18n.get( "youtube_setup.client_file_read" ) , "ok" );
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
    Dom.toast( I18n.get( "youtube_setup.client_saved" ) , "ok" );
    await this.refresh();
  },

  paintMode() {
    Dom.show( Dom.get( "allowance-units-field" ) , Dom.get( "allowance-mode" ).value === "fixed" );
  },

  personRow( person ) {
    const label = I18n.get( "youtube_setup.person_limit" ).replace( "{name}" , () => person.display_name );
    const select = Dom.el( "select" , { class: "form-select form-select-sm" , attrs: { "aria-label": label , "data-write": "" } } );
    const options = [ [ "default" , I18n.get( "youtube_setup.limit_default" ) ] , [ "unlimited" , I18n.get( "youtube_setup.limit_none" ) ] ];
    [ 500 , 1000 , 2000 , 5000 ].forEach( ( units ) => options.push( [ String( units ) , I18n.get( "youtube_setup.limit_units" ).replace( "{units}" , Videos.count( units ) ) ] ) );
    const now = !person.own ? "default" : person.limit === null ? "unlimited" : String( person.limit );
    if ( !options.some( ( option ) => option[ 0 ] === now ) ) options.push( [ now , I18n.get( "youtube_setup.limit_units" ).replace( "{units}" , Videos.count( person.limit ) ) ] );
    options.forEach( ( option ) => select.appendChild( Dom.el( "option" , { text: option[ 1 ] , attrs: { value: option[ 0 ] } } ) ) );
    select.value = now;
    const apply = async ( value ) => {
      const fixed = value !== "default" && value !== "unlimited";
      await Api.setPersonAllowance( person.iid , person.user_id , fixed ? "fixed" : value , fixed ? Number( value ) : 0 );
      await this.refresh();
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
    return Dom.el( "tr" , { attrs: { "data-key": "allowance-" + person.iid + "-" + person.user_id } , children: [
      Dom.el( "td" , { children: [ Dom.el( "div" , { text: person.display_name } ) , Dom.el( "div" , { class: "small text-body-secondary" , text: person.channel } ) ] } ),
      Dom.el( "td" , { text: person.instance } ),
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
    Dom.toast( I18n.get( "youtube_setup.allowance_saved" ) , "ok" );
    document.activeElement.blur();
    await this.refresh();
  },
};

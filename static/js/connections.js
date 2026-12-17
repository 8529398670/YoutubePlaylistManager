// The Connections screen: this person's YouTube channel and today's allowance.
// The Google client and everyone's limits are the owner's: youtube_setup.js.
//
// Google sends the browser back here with ?code= and ?state=. They are taken
// out of the address before anything else, then posted with this page's own
// session: see the server's app/youtube/oauth.py for why it works this way.
const Connections = {
  async init() {
    Dom.show( Dom.get( "connections-panel" ) , true );
    Dom.onPress( Dom.get( "youtube-connect" ) , () => this.connect() );
    Dom.onPress( Dom.get( "youtube-reconnect" ) , () => this.connect() );
    Dom.onPress( Dom.get( "youtube-sync" ) , () => this.sync() );
    Dom.onPress( Dom.get( "youtube-disconnect" ) , () => this.disconnect() );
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
};

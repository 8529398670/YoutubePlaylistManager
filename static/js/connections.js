// The Connections screen: this person's YouTube channel and today's allowance.
// The Google client and everyone's limits are the owner's: youtube_setup.js.
//
// Google sends the browser back here with ?code= and ?state=. They are taken
// out of the address before anything else, then posted with this page's own
// session: see the server's app/youtube/oauth.py for why it works this way.
const Connections = {
  // Whether comments were allowed, so connecting again asks for them again.
  comments: false,

  async init( me ) {
    Dom.show( Dom.get( "connections-panel" ) , true );
    Dom.onPress( Dom.get( "youtube-connect" ) , () => this.connect() );
    Dom.onPress( Dom.get( "youtube-reconnect" ) , () => this.connect( this.comments ) );
    Dom.onPress( Dom.get( "youtube-sync" ) , () => this.sync() );
    Dom.onPress( Dom.get( "youtube-disconnect" ) , () => this.disconnect() );
    Dom.show( Dom.get( "watch-setup" ) , me.api_keys_enabled !== false );
    Dom.onPress( Dom.get( "watch-code-button" ) , () => this.makeCode() );
    Dom.onPress( Dom.get( "watch-code-copy" ) , () => Dom.copy( Dom.get( "watch-code-value" ) ) );
    Dom.onPress( Dom.get( "watch-clear" ) , () => this.clearWatched() );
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

  async connect( comments ) {
    try {
      const reply = await Api.connectYouTube( comments );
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
      const [ status , allowance , watched ] = await Promise.all( [ Api.youtube() , Api.allowance() , Api.watched() ] );
      this.paintChannel( status );
      this.paintAllowance( allowance );
      this.paintWatched( watched );
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  // The code is this server's address and an API key of its own, so it is
  // listed, and can be revoked, with the others on Account.
  async makeCode() {
    try {
      const key = await Api.createKey( I18n.get( "connections.watch_key_name" ) , "user" , 365 );
      Dom.text( Dom.get( "watch-code-value" ) , window.location.origin + "/#" + key.credential );
      Dom.show( Dom.get( "watch-code-box" ) , true );
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  async clearWatched() {
    if ( !await Dom.confirm( I18n.get( "connections.watch_clear_confirm" ) ) ) return;
    try {
      await Api.clearWatched();
      await this.refresh();
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  // Whether the sound script or the extension answered the player here.
  paintSound() {
    const last = Number( Player.setting( "helper" , "0" ) );
    Dom.text( Dom.get( "sound-status" ) , last ? Managed.words( "connections.sound_works" , { when: Dom.ago( new Date( last ) ) } ) : I18n.get( "connections.sound_silent" ) );
  },

  paintWatched( watched ) {
    this.paintSound();
    const any = watched.videos + watched.estimated > 0;
    const words = !any ? I18n.get( "connections.watch_none" ) : I18n.get( "connections.watch_facts" )
      .replace( "{time}" , Videos.total( watched.seconds ) ).replace( "{count}" , Videos.count( watched.videos ) ).replace( "{estimated}" , Videos.count( watched.estimated ) ).replace( "{when}" , Dom.ago( new Date( watched.last_at ) ) );
    Dom.text( Dom.get( "watch-facts" ) , words );
    // A history from Google Takeout alone has no watch time.
    Dom.show( Dom.get( "watch-clear" ) , any || watched.history_days > 0 );
  },

  paintChannel( status ) {
    const channel = status.channel;
    const revoked = Boolean( channel ) && channel.status === "revoked";
    Dom.show( Dom.get( "youtube-none" ) , !channel );
    Dom.show( Dom.get( "youtube-connect" ) , !channel && status.google_ready );
    Dom.show( Dom.get( "youtube-not-ready" ) , !channel && !status.google_ready );
    Dom.show( Dom.get( "youtube-channel" ) , Boolean( channel ) );
    this.comments = Boolean( channel ) && channel.comments;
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

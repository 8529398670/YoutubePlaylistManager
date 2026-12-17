// The Library, Subscriptions and Playlists screens: what the last sync read
// from YouTube. All three follow the "youtube" topic, so they fill in while a
// first sync is still running.
const Library = {
  // The channel the Library is narrowed to, from a press on Subscriptions.
  channel: null,
  playlist: null,

  // Nothing is read here: opening a screen makes its watcher refresh, so a
  // page load only asks for the screen it shows.
  init() {
    [ "library-panel" , "subscriptions-panel" , "playlists-panel" ].forEach( ( id ) => Dom.show( Dom.get( id ) , true ) );
    Pager.sortable( "videos-table" , () => this.refreshVideos() );
    Pager.search( "videos-table" , "videos-search" , () => this.refreshVideos() );
    Dom.get( "videos-kind" ).addEventListener( "change" , () => this.refreshVideos() );
    Dom.get( "videos-length" ).addEventListener( "change" , () => this.refreshVideos() );
    Dom.onPress( Dom.get( "videos-channel-clear" ) , () => this.showChannel( null ) );
    Pager.sortable( "subscriptions-table" , () => this.refreshSubscriptions() );
    Pager.search( "subscriptions-table" , "subscriptions-search" , () => this.refreshSubscriptions() );
    Dom.onPress( Dom.get( "playlist-close" ) , () => this.closePlaylist() );
    Changes.watch( "youtube" , { screen: "library" , refresh: () => this.refreshVideos() } );
    Changes.watch( "youtube" , { screen: "subscriptions" , refresh: () => this.refreshSubscriptions() } );
    Changes.watch( "youtube" , { screen: "playlists" , refresh: () => this.refreshPlaylists() } );
  },

  videoParams() {
    const [ shortest , longest ] = Dom.get( "videos-length" ).value.split( "-" );
    return {
      ...Pager.params( "videos-table" ),
      kind: Dom.get( "videos-kind" ).value,
      min_seconds: shortest,
      max_seconds: longest,
      channel_id: this.channel ? this.channel.channel_id : "",
    };
  },

  async refreshVideos() {
    const params = this.videoParams();
    const page = await Pager.load( "videos-table" , "videos" , ( offset ) => Api.videos( offset , params ) ,
      ( video ) => Dom.get( "videos-table" ).querySelector( "tbody" ).appendChild( Videos.row( video ) ) );
    if ( page ) Dom.text( Dom.get( "videos-count" ) , I18n.get( "library.count" ).replace( "{count}" , page.total.toLocaleString() ) );
  },

  async showChannel( channel ) {
    this.channel = channel;
    Dom.show( Dom.get( "videos-channel" ) , Boolean( channel ) );
    Dom.text( Dom.get( "videos-channel-name" ) , channel ? channel.title : "" );
    if ( channel ) Nav.show( "library" );
    await this.refreshVideos();
  },

  async refreshSubscriptions() {
    const params = Pager.params( "subscriptions-table" );
    await Pager.load( "subscriptions-table" , "subscriptions" , ( offset ) => Api.subscriptions( offset , params ) , ( channel ) => {
      const open = Dom.el( "button" , { class: "btn btn-link p-0 text-start text-wrap" , text: channel.title , attrs: { type: "button" , "data-scroll": "free" } , on: { click: () => this.showChannel( channel ) } } );
      const known = I18n.get( "subscriptions.known" ).replace( "{known}" , Videos.count( channel.known ) ).replace( "{all}" , Videos.count( channel.video_count ) || "?" );
      Dom.get( "subscriptions-table" ).querySelector( "tbody" ).appendChild( Dom.el( "tr" , { attrs: { "data-key": channel.channel_id } , children: [
        Dom.el( "td" , { children: [ Dom.el( "div" , { class: "video" , children: [
          Videos.picture( channel.thumbnail , "channel-picture" ),
          Dom.el( "div" , { class: "video-words" , children: [ open , Dom.el( "div" , { class: "small text-body-secondary" , text: channel.handle } ) ] } ),
        ] } ) ] } ),
        Dom.el( "td" , { class: "text-nowrap" , text: known } ),
        Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( channel.newest ) ] } ),
        Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( channel.since ) ] } ),
      ] } ) );
    } );
  },

  async refreshPlaylists() {
    await Pager.load( "playlists-table" , "playlists" , ( offset ) => Api.playlists( offset ) , ( playlist ) => {
      const open = Dom.el( "button" , { class: "btn btn-link p-0 text-start text-wrap" , text: playlist.title , attrs: { type: "button" , "data-scroll": "free" } , on: { click: () => this.openPlaylist( playlist.id ) } } );
      Dom.get( "playlists-table" ).querySelector( "tbody" ).appendChild( Dom.el( "tr" , { attrs: { "data-key": playlist.id } , children: [
        Dom.el( "td" , { children: [ open ] } ),
        Dom.el( "td" , { class: "text-nowrap" , text: Videos.count( playlist.count ) } ),
        Dom.el( "td" , { text: I18n.get( "playlists.privacy_" + playlist.privacy ) || playlist.privacy } ),
        Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( playlist.synced_at ) ] } ),
      ] } ) );
    } );
    if ( this.playlist ) await this.fillPlaylist();
  },

  async openPlaylist( id ) {
    this.playlist = id;
    if ( await this.fillPlaylist() ) {
      Dom.show( Dom.get( "playlist-card" ) , true );
      Dom.reveal( Dom.get( "playlist-card" ) , "start" );
    }
  },

  async fillPlaylist() {
    const page = await Pager.load( "playlist-table" , "videos" , ( offset ) => Api.playlist( this.playlist , offset ) ,
      ( video ) => Dom.get( "playlist-table" ).querySelector( "tbody" ).appendChild( Videos.row( video ) ) );
    if ( !page ) {
      this.closePlaylist();
      return false;
    }
    Dom.text( Dom.get( "playlist-title" ) , page.playlist.title );
    Dom.text( Dom.get( "playlist-facts" ) , I18n.get( "playlists.facts" ).replace( "{count}" , page.total.toLocaleString() ).replace( "{length}" , Videos.total( page.seconds ) ) );
    return true;
  },

  closePlaylist() {
    this.playlist = null;
    Dom.show( Dom.get( "playlist-card" ) , false );
  },
};

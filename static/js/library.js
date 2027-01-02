// The Library, Subscriptions and Playlists screens: what the last sync read
// from YouTube. All three follow the "youtube" topic, so they fill in while a
// first sync is still running.
const Library = {
  // The channel the Library is narrowed to, from a press on Subscriptions.
  channel: null,
  // The playlist showing: the address it was opened at, and its id.
  playlist: { address: null , id: null },
  // The ticked videos and channels.
  videos: null,
  channels: null,

  // Nothing is read here: opening a screen makes its watcher refresh, so a
  // page load only asks for the screen it shows.
  init() {
    [ "library-panel" , "subscriptions-panel" , "playlists-panel" , "playlist-panel" ].forEach( ( id ) => Dom.show( Dom.get( id ) , true ) );
    Pager.sortable( "videos-table" , () => this.refreshVideos() );
    Pager.search( "videos-table" , "videos-search" , () => this.refreshVideos() );
    Dom.get( "videos-kind" ).addEventListener( "change" , () => this.refreshVideos() );
    Dom.get( "videos-length" ).addEventListener( "change" , () => this.refreshVideos() );
    Dom.get( "videos-since" ).addEventListener( "change" , () => this.refreshVideos() );
    Dom.get( "videos-until" ).addEventListener( "change" , () => this.refreshVideos() );
    Dom.onPress( Dom.get( "videos-channel-clear" ) , () => this.showChannel( null ) );
    Pager.sortable( "subscriptions-table" , () => this.refreshSubscriptions() );
    Pager.search( "subscriptions-table" , "subscriptions-search" , () => this.refreshSubscriptions() );
    this.videos = Picks.make( "videos-table" , "videos-picked" , async () => {
      // As many as one request takes.
      const found = [];
      for ( let offset = 0 ; offset !== null && found.length < 1000 ; ) {
        const page = await Api.videos( offset , this.videoParams() );
        found.push( ...page.videos.map( ( video ) => video.id ) );
        offset = page.next;
      }
      return found.slice( 0 , 1000 );
    } , { videos: async ( keys ) => keys.map( ( id ) => ( { id: id } ) ) , own: () => [] } );
    Dom.onPress( Dom.get( "videos-picked-list" ) , async () => {
      if ( await Lists.addTo( this.videos.keys().map( ( id ) => ( { id: id } ) ) ) ) this.videos.clear();
    } );
    Dom.onPress( Dom.get( "videos-picked-add" ) , async () => {
      if ( await Edits.addToPlaylist( this.videos.keys() ) ) this.videos.clear();
    } );
    this.channels = Picks.make( "subscriptions-table" , "subscriptions-picked" , async () =>
      ( await Picks.all( "subscriptions" , ( offset ) => Api.subscriptions( offset , Pager.params( "subscriptions-table" ) ) ) ).map( ( channel ) => channel.channel_id ) );
    Dom.onPress( Dom.get( "subscriptions-picked-remove" ) , () => this.unsubscribe() );
    Dom.onPress( Dom.get( "subscriptions-picked-censor" ) , () => this.censorChannels() );
    // A redraw while rows are ticked would fold "Load more" back up.
    Changes.watch( "youtube" , { screen: "library" , refresh: () => this.refreshVideos() , hold: () => this.videos.any() } );
    Changes.watch( "youtube" , { screen: "subscriptions" , refresh: () => this.refreshSubscriptions() , hold: () => this.channels.any() } );
    Changes.watch( "youtube" , { screen: "playlists" , refresh: () => this.refreshPlaylists() } );
    Changes.watch( "youtube" , { screen: "playlist" , refresh: () => this.refreshPlaylist() , hold: () => PlaylistTools.picks.any() || Drag.busy() } );
    // Another playlist's address is the same screen, which no watcher hears.
    window.addEventListener( "nav" , ( event ) => {
      if ( event.detail.screen === "playlist" && Nav.under() !== this.playlist.address ) this.refreshPlaylist();
    } );
  },

  videoParams() {
    const [ shortest , longest ] = Dom.get( "videos-length" ).value.split( "-" );
    return {
      ...Pager.params( "videos-table" ),
      kind: Dom.get( "videos-kind" ).value,
      min_seconds: shortest,
      max_seconds: longest,
      since: Dom.get( "videos-since" ).value,
      until: Dom.get( "videos-until" ).value,
      channel_id: this.channel ? this.channel.channel_id : "",
    };
  },

  async refreshVideos() {
    const params = this.videoParams();
    const page = await Pager.load( "videos-table" , "videos" , ( offset ) => Api.videos( offset , params ) ,
      ( video ) => {
        const row = Videos.row( video );
        row.prepend( this.videos.cell( video.id , video.title ) );
        const title = row.querySelector( ".video-title" );
        row.appendChild( Dom.el( "td" , { class: "text-end" , children: [ Dom.rowActions( video.title , [ Menu.plus( title ) , Menu.dots( title ) ] ) ] } ) );
        Dom.get( "videos-table" ).querySelector( "tbody" ).appendChild( row );
      } );
    if ( page ) Dom.text( Dom.get( "videos-count" ) , I18n.get( "library.count" ).replace( "{count}" , page.total.toLocaleString() ) );
  },

  async showChannel( channel ) {
    this.channel = channel;
    Dom.show( Dom.get( "videos-channel" ) , Boolean( channel ) );
    Dom.text( Dom.get( "videos-channel-name" ) , channel ? channel.title : "" );
    if ( channel ) Nav.show( "library" );
    await this.refreshVideos();
  },

  async unsubscribe() {
    const channels = this.channels.keys();
    if ( !await Dom.confirm( Managed.words( "subscriptions.remove_confirm" , { count: Videos.count( channels.length ) } ) ) ) return;
    if ( await Edits.run( () => Api.unsubscribe( channels ) ) ) this.channels.clear();
  },

  // Whether bad words are censored in all videos of the ticked channels.
  async censorChannels() {
    const channels = this.channels.keys();
    let now = "";
    try {
      if ( channels.length === 1 ) now = ( await Api.channelCensor( channels[ 0 ] ) ).on;
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      return;
    }
    const done = await Dom.form( {
      title: I18n.get( "censor.bad_words" ),
      fields: [ { name: "on" , type: "select" , label: Managed.words( "censor.of_channels" , { count: Videos.count( channels.length ) } ) , help: I18n.get( "censor.of_channels_help" ) , value: now , options: [ "" , "on" , "off" ].map( ( each ) => ( { value: each , label: I18n.get( "censor.on_" + ( each || "usual" ) ) } ) ) } ],
      save: async ( values ) => { for ( const channel of channels ) await Api.setChannelCensor( channel , values.on ); },
    } );
    if ( !done ) return;
    Dom.toast( I18n.get( "ui.saved" ) , "ok" );
    this.channels.clear();
  },

  async refreshSubscriptions() {
    const params = Pager.params( "subscriptions-table" );
    await Pager.load( "subscriptions-table" , "subscriptions" , ( offset ) => Api.subscriptions( offset , params ) , ( channel ) => {
      const open = Dom.el( "button" , { class: "btn btn-link p-0 text-start text-wrap" , text: channel.title , attrs: { type: "button" , "data-scroll": "free" } , on: { click: () => this.showChannel( channel ) } } );
      const known = I18n.get( "subscriptions.known" ).replace( "{known}" , Videos.count( channel.known ) ).replace( "{all}" , Videos.count( channel.video_count ) || "?" );
      Dom.get( "subscriptions-table" ).querySelector( "tbody" ).appendChild( Dom.el( "tr" , { attrs: { "data-key": channel.channel_id } , children: [
        this.channels.cell( channel.channel_id , channel.title ),
        Dom.el( "td" , { children: [ Dom.el( "div" , { class: "video" , children: [
          Videos.picture( channel.thumbnail , "channel-picture" ),
          Dom.el( "div" , { class: "video-words" , children: [ open , Dom.el( "div" , { class: "small text-body-secondary" , text: channel.handle } ) ] } ),
        ] } ) ] } ),
        Dom.el( "td" , { class: "text-nowrap" , text: known } ),
        Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( channel.newest ) ] } ),
        Dom.el( "td" , { class: "text-nowrap" , text: Videos.count( channel.plays ) } ),
        Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( channel.last_played && channel.last_played + "T12:00" , I18n.get( "subscriptions.never" ) ) ] } ),
        Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( channel.since ) ] } ),
      ] } ) );
    } );
  },

  async refreshPlaylists() {
    await Pager.load( "playlists-table" , "playlists" , ( offset ) => Api.playlists( offset ) , ( playlist ) => {
      const open = Dom.el( "a" , { text: playlist.title , attrs: { href: "/youtube-playlists/" + encodeURIComponent( playlist.slug ) , target: "_blank" , rel: "noopener" } , on: { click: ( event ) => this.openBehind( event ) } } );
      Dom.get( "playlists-table" ).querySelector( "tbody" ).appendChild( Dom.el( "tr" , { attrs: { "data-key": playlist.id } , children: [
        Dom.el( "td" , { children: [ open ] } ),
        Dom.el( "td" , { class: "text-nowrap" , text: Videos.count( playlist.count ) } ),
        Dom.el( "td" , { text: I18n.get( "playlists.privacy_" + playlist.privacy ) || playlist.privacy } ),
        Dom.el( "td" , { children: this.managedMark( playlist ) } ),
        Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( playlist.synced_at ) ] } ),
      ] } ) );
    } );
  },

  managedMark( playlist ) {
    if ( !playlist.managed ) return [];
    const next = playlist.refresh_at ? Managed.words( "playlists.refresh_at" , { when: Managed.clock( playlist.refresh_at ) } ) : I18n.get( "playlists.refresh_waits" );
    return [ Dom.badge( I18n.get( "playlists.managed" ) , playlist.refresh_at ? "success" : "warning" ) , Dom.el( "div" , { class: "small text-body-secondary" , text: next } ) ];
  },

  // A plain click opens the playlist in a tab behind this one, as a Cmd or
  // Ctrl click would, by making that click on a copy of the link. A browser
  // that does not let a page do that (Chrome) opens the tab in front instead.
  openBehind( event ) {
    if ( event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey ) return;
    event.preventDefault();
    const mac = /^(Mac|iP)/.test( navigator.platform );
    event.currentTarget.cloneNode( true ).dispatchEvent( new MouseEvent( "click" , { cancelable: true , view: window , metaKey: mac , ctrlKey: !mac } ) );
  },

  async refreshPlaylist() {
    const address = Nav.under();
    // By id once it is known, so a rename on YouTube does not lose the page.
    if ( this.playlist.address !== address ) {
      this.playlist = { address: address , id: null };
      Dom.clear( Dom.get( "playlist-table" ).querySelector( "tbody" ) );
      Dom.text( Dom.get( "playlist-title" ) , I18n.get( "playlists.one_heading" ) );
      Dom.text( Dom.get( "playlist-facts" ) , "" );
      Managed.leave( address );
      PlaylistTools.leave();
    }
    const name = this.playlist.id || address;
    const page = await Pager.load( "playlist-table" , "videos" , async ( offset ) => {
      // Together, since a managed playlist's rows can be pinned.
      const [ videos , found ] = await Promise.all( [ Api.playlist( name , offset ) , offset ? null : Api.managed( name ) ] );
      if ( found && this.playlist.address === address ) Managed.take( found.managed );
      if ( this.playlist.address === address ) PlaylistTools.now = videos.playlist;
      videos.videos.forEach( ( video , index ) => { video.entry = videos.entries[ index ]; } );
      return videos;
    } , ( video ) => {
      const row = Videos.row( video );
      // By entry, since a video can be in a playlist twice.
      row.dataset.key = row.dataset.entry = video.entry;
      row.prepend( PlaylistTools.picks.cell( video.entry , video.title , PlaylistTools.drag( video.entry ) ) );
      row.appendChild( Dom.el( "td" , { class: "text-end" , children: [ PlaylistTools.buttons( video , row.querySelector( ".video-title" ) ) ] } ) );
      Dom.get( "playlist-table" ).querySelector( "tbody" ).appendChild( row );
    } );
    if ( !page || Nav.current() !== "playlist" || this.playlist.address !== address ) return;
    this.playlist.id = page.playlist.id;
    // Renamed since it was opened: its address goes along, so a reload finds it.
    if ( page.playlist.slug !== address && address !== page.playlist.id ) {
      this.playlist.address = page.playlist.slug;
      window.history.replaceState( null , "" , "/youtube-playlists/" + encodeURIComponent( page.playlist.slug ) );
    }
    Dom.text( Dom.get( "playlist-title" ) , page.playlist.title );
    PlaylistTools.paint( page.playlist );
    const facts = [ I18n.get( "playlists.facts" ).replace( "{count}" , page.total.toLocaleString() ).replace( "{length}" , Videos.total( page.seconds ) ) ];
    if ( page.watched_seconds > 0 && page.seconds > 0 ) {
      facts.push( I18n.get( page.watched_estimated ? "playlists.facts_watched_about" : "playlists.facts_watched" ).replace( "{time}" , Videos.total( page.watched_seconds ) ).replace( "{percent}" , String( Math.min( 100 , Math.round( 100 * page.watched_seconds / page.seconds ) ) ) ) );
    }
    Dom.text( Dom.get( "playlist-facts" ) , facts.join( " " ) );
    Nav.announce( "playlist" );
    await Managed.paint( page.playlist.id );
  },
};

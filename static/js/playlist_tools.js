// Editing playlists: New and Merge on the Playlists screen, and on a
// playlist's own page its tools, the ticked videos, and dragging to reorder.
const PlaylistTools = {
  // The playlist showing, as the server has it.
  now: null,
  picks: null,
  // Makes the handle to drag a row by.
  drag: null,

  init() {
    Dom.onPress( Dom.get( "playlist-new" ) , () => this.create() );
    Dom.onPress( Dom.get( "playlist-merge" ) , () => this.merge() );
    Dom.onPress( Dom.get( "playlist-add" ) , () => this.addLinks() );
    Dom.onPress( Dom.get( "playlist-edit" ) , () => this.edit() );
    Dom.onPress( Dom.get( "playlist-cover" ) , () => this.cover() );
    Dom.onPress( Dom.get( "playlist-titles" ) , () => this.titles() );
    Dom.onPress( Dom.get( "playlist-sort" ) , () => this.sort() );
    Dom.onPress( Dom.get( "playlist-tidy" ) , () => this.tidy() );
    Dom.onPress( Dom.get( "playlist-split" ) , () => this.split() );
    Dom.onPress( Dom.get( "playlist-delete" ) , () => this.remove() );
    this.picks = Picks.make( "playlist-table" , "playlist-picked" , () => this.entries() , {
      youtube: false,
      videos: ( keys ) => this.videosOf( keys ),
      place: () => this.place(),
      own: ( keys ) => [
        { key: "tools.move_top" , icon: "arrow-bar-up" , run: () => this.moveAfter( keys , "" ) },
        { key: "tools.move_bottom" , icon: "arrow-bar-down" , run: () => this.moveToEnd( keys ) },
        { key: "tools.move" , icon: "arrow-down-up" , run: () => this.moveTo( keys ) },
        { key: "tools.send" , icon: "youtube" , run: () => this.send( keys ) },
        { key: "tools.remove" , icon: "trash" , run: () => this.takeOut( keys ) , danger: true },
      ],
    } );
    Dom.onPress( Dom.get( "playlist-picked-move" ) , () => this.moveTo( this.picks.keys() ) );
    Dom.onPress( Dom.get( "playlist-picked-send" ) , () => this.send( this.picks.keys() ) );
    Dom.onPress( Dom.get( "playlist-picked-remove" ) , () => this.takeOut( this.picks.keys() ) );
    this.drag = Drag.make( "playlist-table" , this.picks , ( moving , after ) => this.moveAfter( moving , after ) );
  },

  // Another playlist is about to show.
  leave() {
    this.now = null;
    this.picks.clear();
    Dom.show( Dom.get( "playlist-tools" ) , false );
    Dom.text( Dom.get( "playlist-about" ) , "" );
  },

  paint( playlist ) {
    this.now = playlist;
    Dom.text( Dom.get( "playlist-about" ) , playlist.description );
    Dom.show( Dom.get( "playlist-tools" ) , true );
    this.picks.paint();
  },

  title( key ) {
    return Managed.words( key , { title: this.now.title } );
  },

  // Every entry's id, in order.
  entries() {
    return Picks.all( "entries" , ( offset ) => Api.playlist( this.now.id , offset ) );
  },

  async videosOf( keys ) {
    const wanted = new Set( keys );
    const rows = await Picks.all( "rows" , async ( offset ) => {
      const page = await Api.playlist( this.now.id , offset );
      return { next: page.next , rows: page.videos.map( ( video , index ) => ( { video: video , entry: page.entries[ index ] } ) ) };
    } );
    return rows.filter( ( row ) => wanted.has( row.entry ) ).map( ( row ) => row.video );
  },

  privacyField( value ) {
    return { name: "privacy" , type: "select" , label: I18n.get( "playlists.table_privacy" ) , value: value , options: [ "private" , "unlisted" , "public" ].map( ( each ) => ( { value: each , label: I18n.get( "playlists.privacy_" + each ) } ) ) };
  },

  detailFields( playlist ) {
    return [
      { name: "title" , label: I18n.get( "tools.title" ) , value: playlist.title , required: true , maxLength: 150 },
      { name: "description" , type: "textarea" , label: I18n.get( "tools.description" ) , value: playlist.description , maxLength: 5000 },
      this.privacyField( playlist.privacy ),
    ];
  },

  create() {
    return Edits.form( {
      title: I18n.get( "tools.new_heading" ),
      submit: I18n.get( "tools.new_button" ),
      fields: this.detailFields( { title: "" , description: "" , privacy: "private" } ),
      save: ( values ) => Api.createPlaylist( values ),
    } );
  },

  async merge() {
    let playlists;
    try {
      playlists = await Edits.playlists();
    } catch ( error ) {
      Edits.failed( error );
      return;
    }
    await Edits.planned( {
      title: I18n.get( "tools.merge" ),
      fields: [
        { name: "playlists" , type: "checks" , long: true , label: I18n.get( "tools.merge_from" ) , options: playlists.map( ( each ) => ( { value: each.id , label: each.title } ) ) },
        ...Edits.targetFields( playlists , "tools.merge_to" ),
        { name: "delete" , type: "checkbox" , label: I18n.get( "tools.merge_delete" ) , help: I18n.get( "tools.merge_delete_help" ) },
      ],
      send: ( values ) => {
        if ( values.playlists.length === 0 ) throw new Error( I18n.get( "tools.merge_none" ) );
        return Api.mergePlaylists( { ...values , ...Edits.target( values ) } );
      },
    } );
  },

  // Video ids out of pasted links, one or many, however they are separated.
  idsIn( text ) {
    const found = [];
    text.split( /[\s,]+/ ).filter( Boolean ).forEach( ( word ) => {
      const link = /(?:[?&]v=|youtu\.be\/|\/shorts\/|\/live\/|\/embed\/)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])/.exec( word );
      if ( link ) found.push( link[ 1 ] );
      else if ( /^[A-Za-z0-9_-]{11}$/.test( word ) ) found.push( word );
      else throw new Error( Managed.words( "tools.link_unknown" , { link: word } ) );
    } );
    if ( found.length === 0 ) throw new Error( I18n.get( "tools.links_missing" ) );
    return Array.from( new Set( found ) );
  },

  addLinks() {
    const id = this.now.id;
    return Edits.form( {
      title: this.title( "tools.add_heading" ),
      submit: I18n.get( "edits.add_button" ),
      fields: [
        { name: "links" , type: "textarea" , label: I18n.get( "tools.links" ) , help: I18n.get( "tools.links_help" ) , required: true },
        Edits.whereField(),
      ],
      save: ( values ) => Api.addVideos( id , this.idsIn( values.links ) , values.where ),
    } );
  },

  edit() {
    const id = this.now.id;
    return Edits.form( {
      title: I18n.get( "tools.edit" ),
      fields: this.detailFields( this.now ),
      save: ( values ) => Api.editPlaylist( id , values ),
    } );
  },

  // Whether it shows real titles for films and TV. Not an edit on YouTube.
  async titles() {
    const id = this.now.id;
    const mode = await Titles.modeOf( id );
    if ( mode === null ) return;
    const saved = await Dom.form( {
      title: I18n.get( "titles.mode_label" ),
      fields: [ Titles.modeField( mode ) ],
      save: ( values ) => Api.setPlaylistTitles( id , values.titles_mode ),
    } );
    if ( saved ) Dom.toast( I18n.get( "ui.saved" ) , "ok" );
  },

  // Not an edit in the queue, so there is no undo to offer.
  async cover() {
    const id = this.now.id;
    const saved = await Dom.form( {
      title: I18n.get( "tools.cover" ),
      fields: [ { name: "file" , type: "file" , accept: "image/*" , label: I18n.get( "tools.cover_file" ) , help: I18n.get( "tools.cover_help" ) , required: true } ],
      save: async ( values ) => Api.setCover( id , await Pictures.read( values.file , 1080 , 1080 ) ),
    } );
    if ( saved ) Dom.toast( I18n.get( "tools.cover_saved" ) , "ok" );
  },

  async sort() {
    const id = this.now.id;
    // One shuffle, so that what is confirmed is what was shown.
    const seed = Math.floor( Math.random() * 2147483647 );
    const choices = [ "title-asc" , "title-desc" , "channel-asc" , "published-desc" , "published-asc" , "added-desc" , "added-asc" , "duration-asc" , "duration-desc" , "views-desc" , "watched-asc" , "watched-desc" , "reverse-asc" , "random-asc" ];
    await Edits.planned( {
      title: this.title( "tools.sort_heading" ),
      fields: [ { name: "order" , type: "select" , label: I18n.get( "tools.sort_by" ) , help: I18n.get( "tools.sort_help" ) , options: choices.map( ( each ) => ( { value: each , label: I18n.get( "tools.sort_" + each.replace( "-" , "_" ) ) } ) ) } ],
      send: ( { order , ...rest } ) => {
        const [ by , dir ] = order.split( "-" );
        return Api.sortPlaylist( id , { ...rest , by: by , dir: dir , seed: seed } );
      },
    } );
  },

  async tidy() {
    const id = this.now.id;
    await Edits.planned( {
      title: this.title( "tools.tidy_heading" ),
      fields: [
        { name: "what" , type: "checks" , label: I18n.get( "tools.tidy_what" ) , value: [ "duplicates" , "gone" ] , options: [ "duplicates" , "gone" , "watched" , "shorts" , "old" ].map( ( each ) => ( { value: each , label: I18n.get( "tools.tidy_" + each ) } ) ) },
        { name: "percent" , type: "number" , label: I18n.get( "tools.tidy_percent" ) , value: 90 , min: 10 , max: 100 , required: true },
        { name: "days" , type: "number" , label: I18n.get( "tools.tidy_days" ) , value: 365 , min: 1 , max: 10000 , required: true },
      ],
      send: ( values ) => {
        if ( values.what.length === 0 ) throw new Error( I18n.get( "tools.tidy_none" ) );
        return Api.tidyPlaylist( id , values );
      },
    } );
  },

  async split() {
    const id = this.now.id;
    await Edits.planned( {
      title: this.title( "tools.split_heading" ),
      fields: [
        { name: "by" , type: "select" , label: I18n.get( "tools.split_by" ) , options: [ "size" , "channel" ].map( ( each ) => ( { value: each , label: I18n.get( "tools.split_" + each ) } ) ) },
        { name: "size" , type: "number" , label: I18n.get( "tools.split_count" ) , help: I18n.get( "tools.split_count_help" ) , value: 50 , min: 1 , max: 5000 , required: true },
        { name: "keep" , type: "checkbox" , label: I18n.get( "tools.split_keep" ) , value: true },
      ],
      send: ( values ) => Api.splitPlaylist( id , values ),
    } );
  },

  async remove() {
    const id = this.now.id;
    if ( !await Dom.confirm( this.title( "tools.delete_confirm" ) ) ) return;
    if ( await Edits.run( () => Api.deletePlaylist( id ) ) ) Nav.show( "playlists" );
  },

  // -- a playlist's videos -----------------------------------------------------

  // Runs a change of the ticked videos, which are done with once it is accepted.
  async change( work ) {
    const done = await Edits.run( work );
    if ( done ) this.picks.clear();
    return done;
  },

  // Ticked in any order, they go in the order they have in the playlist.
  async inOrder( entries ) {
    if ( entries.length === 1 ) return entries;
    const wanted = new Set( entries );
    return ( await this.entries() ).filter( ( each ) => wanted.has( each ) );
  },

  moveAfter( entries , after ) {
    const id = this.now.id;
    return this.change( async () => Api.moveVideos( id , await this.inOrder( entries ) , after ) );
  },

  moveToEnd( entries ) {
    const id = this.now.id;
    return this.change( async () => {
      const all = await this.entries();
      const rest = all.filter( ( each ) => !entries.includes( each ) );
      return Api.moveVideos( id , all.filter( ( each ) => entries.includes( each ) ) , rest.length > 0 ? rest[ rest.length - 1 ] : "" );
    } );
  },

  async moveTo( entries ) {
    const id = this.now.id;
    const moved = await Edits.form( {
      title: I18n.get( "tools.move" ),
      submit: I18n.get( "tools.move_button" ),
      fields: [ { name: "place" , type: "number" , label: I18n.get( "tools.move_place" ) , help: I18n.get( "tools.move_help" ) , min: 1 , max: this.now.count , value: 1 , required: true } ],
      save: async ( values ) => {
        const all = await this.entries();
        const moving = all.filter( ( each ) => entries.includes( each ) );
        const rest = all.filter( ( each ) => !entries.includes( each ) );
        return Api.moveVideos( id , moving , values.place > 1 && rest.length > 0 ? rest[ Math.min( values.place - 2 , rest.length - 1 ) ] : "" );
      },
    } );
    if ( moved ) this.picks.clear();
  },

  async send( entries ) {
    const id = this.now.id;
    let playlists;
    try {
      playlists = ( await Edits.playlists() ).filter( ( each ) => each.id !== id );
    } catch ( error ) {
      Edits.failed( error );
      return;
    }
    const sent = await Edits.form( {
      title: Managed.words( "tools.send_heading" , { count: Videos.count( entries.length ) } ),
      submit: I18n.get( "tools.send_button" ),
      fields: [ ...Edits.targetFields( playlists ) , { name: "keep" , type: "checkbox" , label: I18n.get( "tools.send_keep" ) } ],
      save: async ( values ) => {
        const target = Edits.target( values );
        return Api.sendVideos( id , { ...target , entries: await this.inOrder( entries ) , keep: values.keep } );
      },
    } );
    if ( sent ) this.picks.clear();
  },

  async takeOut( entries ) {
    const id = this.now.id;
    if ( entries.length > 1 && !await Dom.confirm( Managed.words( "tools.remove_confirm" , { count: Videos.count( entries.length ) } ) ) ) return;
    await this.change( () => Api.removeVideos( id , entries ) );
  },

  // Where "More like this" is said.
  place() { return { id: this.now.id , name: this.now.title }; },

  // A row's buttons: Pin when the playlist is managed, and the menu.
  buttons( video , title ) {
    title.menu = { youtube: false , place: this.place() , own: [
      { key: "tools.move_top" , icon: "arrow-bar-up" , run: () => this.moveAfter( [ video.entry ] , "" ) },
      { key: "tools.move_bottom" , icon: "arrow-bar-down" , run: () => this.moveToEnd( [ video.entry ] ) },
      { key: "tools.move" , icon: "arrow-down-up" , run: () => this.moveTo( [ video.entry ] ) },
      { key: "tools.send" , icon: "youtube" , run: () => this.send( [ video.entry ] ) },
      { key: "tools.remove" , icon: "trash" , run: () => this.takeOut( [ video.entry ] ) , danger: true },
    ] };
    return Dom.rowActions( video.title , [ Managed.now ? Managed.pin( video ) : null , Menu.dots( title ) ] );
  },
};

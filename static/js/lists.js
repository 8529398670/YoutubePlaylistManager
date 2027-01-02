// The app's own playlists: the Playlists screen, with what is not finished and
// what was skipped, and a playlist's own page. Playing them is player.js.
//
// They live in this app only, but for one kept in sync (list_link.js). The ones
// on YouTube are library.js.
const Lists = {
  TOPIC: "lists",
  KINDS: [ "daily" , "watch" , "keep" ],
  STAYS: [ "" , "keep" , "watched" , "today" ],
  REASONS: [ "not_now" , "mood" , "seen" , "long" , "dull" , "never" ],
  // The playlist showing, as the server has it, and the address it was
  // opened at.
  now: null,
  address: null,
  picks: null,
  drag: null,
  // The one videos were last added to.
  chosen: "",

  init() {
    [ "lists-panel" , "list-panel" , "play-panel" ].forEach( ( id ) => Dom.show( Dom.get( id ) , true ) );
    Dom.onPress( Dom.get( "lists-new" ) , () => this.create() );
    Schedules.init();
    ListLink.init();
    Dom.onPress( Dom.get( "list-play" ) , () => Player.playList( this.now.slug ) );
    Dom.onPress( Dom.get( "list-play-next" ) , () => this.act( () => Player.enqueueList( this.now , true ) ) );
    Dom.onPress( Dom.get( "list-queue" ) , () => this.act( () => Player.enqueueList( this.now , false ) ) );
    Dom.onPress( Dom.get( "list-add" ) , () => this.addLinks() );
    Dom.onPress( Dom.get( "list-edit" ) , () => this.edit( this.now ) );
    Dom.onPress( Dom.get( "list-mix" ) , () => Mixes.edit( this.now ) );
    Dom.onPress( Dom.get( "list-make" ) , () => Mixes.make( this.now ) );
    Dom.onPress( Dom.get( "list-address" ) , () => this.showAddress( this.now ) );
    Dom.onPress( Dom.get( "list-delete" ) , () => this.remove( this.now ) );
    this.picks = Picks.make( "list-table" , "list-picked" , async () => ( await this.items() ).map( ( row ) => row.item ) , {
      videos: ( keys ) => this.videosOf( keys ),
      place: () => this.now,
      refused: async ( keys ) => ( await this.items() ).filter( ( row ) => row.why && keys.includes( row.item ) ).map( ( row ) => row.item ),
      own: ( keys ) => [
        { key: "tools.move_top" , icon: "arrow-bar-up" , run: async () => this.move( await this.inOrder( keys ) , "" ) },
        { key: "tools.move_bottom" , icon: "arrow-bar-down" , run: () => this.moveToEnd( keys ) },
        { key: "lists.stays" , icon: "pin" , run: () => this.stays( keys ) },
        { key: "lists.timing" , icon: "clock" , run: () => this.timing( keys ) },
        { key: "tools.remove" , icon: "trash" , run: () => this.takeOut( keys ) , danger: true },
      ],
    } );
    this.drag = Drag.make( "list-table" , this.picks , ( moving , after ) => this.move( moving , after ) );
    Dom.onPress( Dom.get( "list-picked-stays" ) , () => this.stays( this.picks.keys() ) );
    Dom.onPress( Dom.get( "list-picked-timing" ) , () => this.timing( this.picks.keys() ) );
    Dom.onPress( Dom.get( "list-picked-remove" ) , () => this.takeOut( this.picks.keys() ) );
    Dom.onPress( Dom.get( "list-picked-copy" ) , async () => {
      if ( await this.addTo( await this.videosOf( this.picks.keys() ) ) ) this.picks.clear();
    } );
    Changes.watch( this.TOPIC , { screen: "lists" , refresh: () => this.refresh() , hold: () => this.menuOpen() } );
    Changes.watch( this.TOPIC , { screen: "list" , refresh: () => this.refreshList() , hold: () => this.picks.any() || this.menuOpen() || Drag.busy() } );
    // Another playlist's address is the same screen, which no watcher hears.
    // And what was played since is not told as a change of the lists.
    window.addEventListener( "nav" , ( event ) => {
      if ( event.detail.screen === "list" && Nav.under() !== this.address ) this.refreshList();
      if ( event.detail.screen === "lists" ) Changes.watchers.filter( ( each ) => each.screen === "lists" ).forEach( ( each ) => Changes.mark( each ) );
    } );
  },

  button( key , press , look = "btn-outline-secondary" ) {
    return Dom.el( "button" , { class: "btn btn-sm " + look , text: I18n.get( key ) , attrs: { type: "button" , "data-write": "" } , on: { click: press } } );
  },

  // Runs one change, or says why it was refused.
  async act( change ) {
    try {
      await change();
      return true;
    } catch ( error ) {
      App.showError( error.message );
      return false;
    }
  },

  // A table drawn again would put another row under the pointer.
  menuOpen() { return Boolean( document.querySelector( ".view .dropdown-menu.show" ) ); },

  // ---- The Playlists screen ----

  refresh() {
    return Promise.all( [ this.refreshLists() , Schedules.refresh() , this.refreshUnfinished() , this.refreshSkipped() ] );
  },

  add( table , ...cells ) {
    const row = Dom.el( "tr" , { children: cells } );
    Dom.get( table ).querySelector( "tbody" ).appendChild( row );
    return row;
  },

  cell( text ) { return Dom.el( "td" , { class: "text-nowrap" , text: text } ); },

  refreshLists() {
    return Pager.load( "lists-table" , "lists" , ( offset ) => Api.lists( offset ) , ( list ) => {
      const play = Dom.el( "button" , { class: "btn btn-sm btn-primary" , attrs: { type: "button" , "aria-label": Managed.words( "lists.play_one" , { name: list.name } ) } , on: { click: () => Player.playList( list.slug ) } , children: [ Dom.el( "i" , { class: "bi bi-play-fill" , attrs: { "aria-hidden": "true" } } ) , Dom.el( "span" , { text: " " + I18n.get( "lists.play" ) } ) ] } );
      play.disabled = list.count === 0;
      const row = this.add( "lists-table" ,
        Dom.el( "td" , { children: [
          Dom.el( "a" , { text: list.name , attrs: { href: "/playlists/" + encodeURIComponent( list.slug ) } } ),
          Dom.el( "div" , { class: "small text-body-secondary" , text: "/play/" + list.slug } ),
        ] } ),
        Dom.el( "td" , { text: I18n.get( "lists.kind_" + list.kind ) } ),
        this.cell( Videos.count( list.count ) ),
        this.cell( Videos.total( list.seconds ) ),
        Dom.el( "td" , { class: "text-end" , children: [ Dom.rowActions( list.name , [
          play,
          ...( list.count > 0 ? [ this.button( "menu.play_next" , () => this.act( () => Player.enqueueList( list , true ) ) ) , this.button( "menu.queue" , () => this.act( () => Player.enqueueList( list , false ) ) ) ] : [] ),
          this.button( "lists.edit" , () => this.edit( list ) ),
          this.button( "lists.address" , () => this.showAddress( list ) ),
          this.button( "lists.delete" , () => this.remove( list ) , "btn-outline-danger" ),
        ] , 1 ) ] } ) );
      row.dataset.key = list.id;
    } );
  },

  refreshUnfinished() {
    return Pager.load( "unfinished-table" , "unfinished" , ( offset ) => Api.unfinished( offset ) , ( each ) => {
      const video = { ...each.video , url: each.url };
      this.add( "unfinished-table" , Dom.el( "td" , { children: [ Menu.beside( Videos.cell( video , video.channel_title , true ) ) ] } ) , this.cell( Videos.length( Math.floor( each.spot ) ) ) , Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( each.last_at ) ] } ) ).dataset.key = video.id;
    } );
  },

  refreshSkipped() {
    return Pager.load( "skipped-table" , "skipped" , ( offset ) => Api.skipped( offset ) , ( each ) => {
      const video = { ...each.video , url: each.url };
      const why = Dom.el( "select" , { class: "form-select form-select-sm w-auto" , attrs: { "aria-label": I18n.get( "skips.why_label" ) , "data-write": "" } , children: [ "" , ...this.REASONS ].map( ( reason ) => Dom.el( "option" , { text: I18n.get( reason ? "skips.why_" + reason : "skips.why_none" ) , attrs: { value: reason } } ) ) } );
      why.value = each.why;
      why.addEventListener( "change" , () => this.act( () => Api.explainSkip( video.id , why.value ) ) );
      this.add( "skipped-table",
        Dom.el( "td" , { children: [ Menu.beside( Videos.cell( video , video.channel_title , true ) ) ] } ),
        Dom.el( "td" , { children: [ why ] } ),
        Dom.el( "td" , { text: each.list_name } ),
        Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( each.at ) ] } ),
        Dom.el( "td" , { class: "text-end" , children: [ this.button( each.left ? "skips.put_back" : "skips.forget" , () => this.act( () => Api.undoSkip( video.id ) ) ) ] } ),
      ).dataset.key = video.id;
    } );
  },

  // ---- A playlist's own page ----

  // Ticked in any order, they come in the order they have in the playlist.
  async rowsOf( keys ) {
    const wanted = new Set( keys );
    return ( await this.items() ).filter( ( row ) => wanted.has( row.item ) );
  },

  async inOrder( keys ) { return ( await this.rowsOf( keys ) ).map( ( row ) => row.item ); },

  async videosOf( keys ) { return ( await this.rowsOf( keys ) ).map( ( row ) => ( { ...row.video , url: row.url } ) ); },

  items() { return Picks.all( "items" , ( offset ) => Api.list( this.now.id , offset , 1000 ) ); },

  async refreshList() {
    const address = Nav.under();
    if ( this.address !== address ) {
      this.address = address;
      this.now = null;
      this.picks.clear();
      Dom.clear( Dom.get( "list-table" ).querySelector( "tbody" ) );
      Dom.text( Dom.get( "list-title" ) , I18n.get( "lists.one_heading" ) );
      Dom.text( Dom.get( "list-facts" ) , "" );
      Dom.show( Dom.get( "list-tools" ) , false );
      Dom.show( Dom.get( "list-link-box" ) , false );
    }
    const name = this.now ? this.now.id : address;
    const page = await Pager.load( "list-table" , "items" , async ( offset ) => {
      try {
        const found = await Api.list( name , offset );
        if ( this.address === address ) this.take( found.playlist );
        return found;
      } catch ( error ) {
        if ( error.status === 404 && !this.now && await this.onYouTube( address ) ) return { items: [] , next: null , total: 0 };
        throw error;
      }
    } , ( row ) => this.paintItem( row ) );
    if ( !page || !page.playlist || this.address !== address ) return;
    Dom.text( Dom.get( "list-title" ) , page.playlist.name );
    const facts = [ Managed.words( "lists.facts" , { kind: I18n.get( "lists.kind_" + page.playlist.kind ) , count: Videos.count( page.total ) , length: Videos.total( page.playlist.seconds ) } ) ];
    if ( page.playlist.today > 0 ) facts.push( Managed.words( "lists.facts_today" , { count: Videos.count( page.playlist.today ) } ) );
    Dom.text( Dom.get( "list-facts" ) , facts.join( " " ) );
    Dom.show( Dom.get( "list-tools" ) , true );
    Dom.show( Dom.get( "list-make" ) , page.playlist.mix );
    ListLink.paint( page.playlist );
    Dom.get( "list-play" ).disabled = page.total === 0;
    this.picks.paint();
    Nav.announce( "list" );
  },

  take( list ) {
    this.now = list;
    // What a title in the table plays on: the whole playlist.
    Dom.get( "list-table" ).playerList = list;
    // Its address was changed since: a reload has to find it.
    if ( list.slug === this.address || this.address === list.id || Nav.current() !== "list" ) return;
    this.address = list.slug;
    window.history.replaceState( null , "" , "/playlists/" + encodeURIComponent( list.slug ) );
  },

  // YouTube's playlists had this address before.
  async onYouTube( name ) {
    try {
      await Api.playlist( name , 0 );
    } catch ( error ) {
      return false;
    }
    if ( Nav.current() !== "list" || Nav.under() !== name ) return true;
    window.history.replaceState( null , "" , "/youtube-playlists/" + encodeURIComponent( name ) );
    Nav.render();
    return true;
  },

  paintItem( row ) {
    const list = this.now;
    const video = { ...row.video , url: row.url };
    const words = Videos.cell( video , video.channel_title );
    const title = words.querySelector( ".video-title" );
    if ( title.playerItem ) {
      title.playerItem = Player.listItem( row );
      title.setAttribute( "href" , "/play/" + encodeURIComponent( list.slug ) );
    }
    const isNow = list.current === row.item;
    if ( isNow ) words.querySelector( ".video-words" ).appendChild( Dom.badge( I18n.get( "lists.here" ) , "primary" ) );
    if ( row.why ) words.querySelector( ".video-words" ).appendChild( Dom.el( "div" , { class: "small text-body-secondary" , text: Mixes.reason( row.why ) } ) );
    const timed = this.timingWords( row );
    if ( timed ) words.querySelector( ".video-words" ).appendChild( Dom.el( "div" , { class: "small text-body-secondary" , text: timed } ) );
    const one = [ row.item ];
    // What the mix put in goes at once when it is not wanted.
    title.menu = { place: list , refused: async () => ( row.why ? one : [] ) , own: [
      { key: "tools.move_top" , icon: "arrow-bar-up" , run: () => this.move( one , "" ) },
      { key: "tools.move_bottom" , icon: "arrow-bar-down" , run: () => this.moveToEnd( one ) },
      { key: "lists.stays" , icon: "pin" , run: () => this.stays( one , row ) },
      { key: "lists.timing" , icon: "clock" , run: () => this.timing( one , row ) },
      ...( row.url ? [ { key: "lists.rename_link" , icon: "pencil" , run: () => this.rename( row ) } ] : [] ),
      { key: "tools.remove" , icon: "trash" , run: () => this.takeOut( one ) , danger: true },
    ] };
    const line = this.add( "list-table",
      Dom.el( "td" , { children: [ words ] } ),
      this.cell( Videos.length( video.duration ) ),
      Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( video.published_at ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , children: Videos.watched( video ) } ),
      Dom.el( "td" , { class: "text-nowrap" , text: I18n.get( "lists.leaves_" + row.leaves ) } ),
      Dom.el( "td" , { class: "text-end" , children: [ Menu.dots( title ) ] } ) );
    line.dataset.key = line.dataset.entry = row.item;
    line.prepend( this.picks.cell( row.item , video.title , this.drag( row.item ) ) );
  },

  async move( items , after ) {
    const id = this.now.id;
    const done = await this.act( () => Api.moveItems( id , items , after ) );
    if ( done ) this.picks.clear();
    return done;
  },

  async moveToEnd( items ) {
    const id = this.now.id;
    if ( await this.act( async () => {
      const all = ( await this.items() ).map( ( row ) => row.item );
      const rest = all.filter( ( each ) => !items.includes( each ) );
      await Api.moveItems( id , all.filter( ( each ) => items.includes( each ) ) , rest.length > 0 ? rest[ rest.length - 1 ] : "" );
    } ) ) this.picks.clear();
  },

  // No question first: it can be put back.
  async takeOut( items ) {
    const id = this.now.id;
    if ( !await this.act( () => Api.removeItems( id , items ) ) ) return;
    this.picks.clear();
    Undo.record( {
      label: Managed.words( "lists.removed" , { count: Videos.count( items.length ) } ),
      toast: true,
      undo: () => Api.restoreItems( id , items ),
      redo: () => Api.removeItems( id , items ),
    } );
  },

  staysField( value ) {
    return { name: "stays" , type: "select" , label: I18n.get( "lists.stays_label" ) , value: value , options: this.STAYS.map( ( each ) => ( { value: each , label: I18n.get( "lists.stays_" + ( each || "list" ) ) } ) ) };
  },

  async stays( items , row ) {
    const id = this.now.id;
    if ( await Dom.form( {
      title: I18n.get( "lists.stays" ),
      fields: [ this.staysField( row ? row.stays : "keep" ) ],
      save: async ( values ) => { await Api.setStays( id , items , values.stays ); },
    } ) ) this.picks.clear();
  },

  // "1:02:03", "2:03" or "45" in seconds.
  readTime( text ) {
    if ( !text ) return 0;
    if ( !/^\d{1,6}(:[0-5]?\d){0,2}$/.test( text ) ) throw new Error( I18n.get( "lists.start_wrong" ) );
    return text.split( ":" ).reduce( ( sum , each ) => sum * 60 + Number( each ) , 0 );
  },

  timingWords( row ) {
    const parts = [];
    if ( row.limit > 0 ) parts.push( Managed.words( "lists.timed_limit" , { minutes: Videos.count( Math.max( 1 , Math.round( row.limit / 60 ) ) ) } ) );
    if ( row.from_time && row.to_time ) parts.push( Managed.words( "lists.timed_between" , { from: row.from_time , to: row.to_time } ) );
    else if ( row.from_time ) parts.push( Managed.words( "lists.timed_from" , { from: row.from_time } ) );
    else if ( row.to_time ) parts.push( Managed.words( "lists.timed_to" , { to: row.to_time } ) );
    if ( row.end_at > 0 ) parts.push( Managed.words( "lists.timed_part" , { from: Videos.length( row.start_at ) , to: Videos.length( row.end_at ) } ) );
    else if ( row.start_at > 0 ) parts.push( Managed.words( "lists.timed_start" , { time: Videos.length( row.start_at ) } ) );
    return parts.join( " · " );
  },

  async timing( items , row ) {
    const id = this.now.id;
    if ( await Dom.form( {
      title: I18n.get( "lists.timing" ),
      fields: [
        { name: "start" , label: I18n.get( "lists.start_at" ) , help: I18n.get( "lists.start_help" ) , value: row && row.start_at > 0 ? Videos.length( row.start_at ) : "" , maxLength: 12 },
        { name: "end" , label: I18n.get( "lists.end_at" ) , help: I18n.get( "lists.end_help" ) , value: row && row.end_at > 0 ? Videos.length( row.end_at ) : "" , maxLength: 12 },
        { name: "minutes" , type: "number" , label: I18n.get( "lists.limit" ) , help: I18n.get( "lists.limit_help" ) , value: row && row.limit > 0 ? Math.max( 1 , Math.round( row.limit / 60 ) ) : "" , min: 1 , max: 1440 },
        { name: "from" , type: "time" , label: I18n.get( "lists.from_time" ) , value: row ? row.from_time : "" },
        { name: "to" , type: "time" , label: I18n.get( "lists.to_time" ) , help: I18n.get( "lists.time_help" ) , value: row ? row.to_time : "" },
      ],
      save: async ( values ) => { await Api.setTiming( id , items , { limit: Math.round( ( values.minutes || 0 ) * 60 ) , start_at: this.readTime( values.start ) , end_at: this.readTime( values.end ) , from_time: values.from , to_time: values.to } ); },
    } ) ) this.picks.clear();
  },

  rename( row ) {
    const id = this.now.id;
    return Dom.form( {
      title: I18n.get( "lists.rename_link" ),
      fields: [ { name: "title" , label: I18n.get( "tools.title" ) , value: row.video.title , required: true , maxLength: 300 } ],
      save: async ( values ) => { await Api.renameItem( id , row.item , values.title ); },
    } );
  },

  // ---- Making and changing one ----

  kindField( value ) {
    return { name: "kind" , type: "select" , label: I18n.get( "lists.kind_label" ) , help: I18n.get( "lists.kind_help" ) , value: value , options: this.KINDS.map( ( each ) => ( { value: each , label: I18n.get( "lists.kind_" + each + "_long" ) } ) ) };
  },

  // YouTube's playlists to choose from. Without a connection there are none.
  async youtubeOptions( none ) {
    let found = [];
    try {
      found = await Edits.playlists();
    } catch ( error ) { /* the rest of the form works without them */ }
    return [ { value: "" , label: I18n.get( none ) } , ...found.map( ( each ) => ( { value: each.id , label: each.title } ) ) ];
  },

  async create() {
    const youtube = await this.youtubeOptions( "lists.copy_none" );
    const made = await Dom.form( {
      title: I18n.get( "lists.new" ),
      submit: I18n.get( "tools.new_button" ),
      fields: [
        { name: "name" , label: I18n.get( "lists.name" ) , required: true , maxLength: 150 },
        this.kindField( "keep" ),
        ...( youtube.length > 1 ? [ { name: "copy_of" , type: "select" , label: I18n.get( "lists.copy_of" ) , help: I18n.get( "lists.copy_help" ) , options: youtube , value: "" } ] : [] ),
      ],
      save: async ( values ) => ( await Api.createList( values ) ).playlist,
    } );
    if ( made ) Nav.go( "/playlists/" + encodeURIComponent( made.slug ) );
  },

  async edit( list ) {
    const youtube = await this.youtubeOptions( "lists.follow_none" );
    const titles = await Titles.modeOf( list.id );
    return Dom.form( {
      title: I18n.get( "lists.edit" ),
      groups: [ { label: I18n.get( "lists.one_heading" ) , fields: [
        { name: "title" , label: I18n.get( "lists.name" ) , value: list.name , required: true , maxLength: 150 },
        { name: "slug" , label: I18n.get( "lists.slug" ) , help: I18n.get( "lists.slug_help" ) , value: list.slug , required: true , maxLength: 60 },
        this.kindField( list.kind ),
        { name: "percent" , type: "number" , label: I18n.get( "lists.percent" ) , help: I18n.get( "lists.percent_help" ) , value: list.percent , min: 10 , max: 100 , required: true },
        { name: "clear_watched" , type: "checkbox" , label: I18n.get( "lists.clear_watched" ) , value: list.clear_watched },
      ] } , { label: I18n.get( "prefs.heading" ) , fields: [
        { name: "lock" , type: "checkbox" , label: I18n.get( "lists.lock" ) , help: I18n.get( "lists.lock_help" ) , value: list.lock },
        ...PlayerPrefs.fields( list ),
      ] } , { label: I18n.get( "lists.edit_more" ) , fields: [
        ...( youtube.length > 1 && !list.link ? [ { name: "follow" , type: "select" , label: I18n.get( "lists.follow" ) , help: I18n.get( "lists.follow_help" ) , options: youtube , value: list.follow } ] : [] ),
        ...( titles === null ? [] : [ Titles.modeField( titles ) ] ),
      ] } ].filter( ( group ) => group.fields.length > 0 ),
      save: async ( values ) => {
        const { titles_mode: mode , ...wanted } = values;
        await Api.editList( list.id , { ...PlayerPrefs.split( wanted ) , slug: wanted.slug.trim().toLowerCase() } );
        await Titles.saveMode( list.id , titles , mode );
      },
    } );
  },

  async remove( list ) {
    if ( !await this.act( () => Api.deleteList( list.id ) ) ) return;
    Undo.record( {
      label: Managed.words( "lists.deleted" , { name: list.name } ),
      toast: true,
      undo: () => Api.undeleteList( list.id ),
      redo: () => Api.deleteList( list.id ),
    } );
    if ( Nav.current() === "list" ) Nav.show( "lists" );
  },

  // The address to put on a Home Screen or in the bookmarks.
  showAddress( list ) {
    const own = window.location.origin + "/play/" + list.slug;
    const options = [
      { value: own , label: I18n.get( "lists.address_open" ) },
      { value: own + "/play" , label: I18n.get( "lists.address_play" ) },
    ].map( ( each ) => ( { ...each , label: each.label + ": " + each.value } ) );
    return Dom.form( {
      title: I18n.get( "lists.address" ),
      submit: I18n.get( "ui.copy" ),
      fields: [
        { name: "address" , type: "select" , label: I18n.get( "lists.address_label" ) , value: options[ 0 ].value , options: options , help: I18n.get( "lists.address_help" ) },
      ],
      save: async ( values ) => {
        await navigator.clipboard.writeText( values.address );
        Dom.toast( I18n.get( "lists.address_copied" ) , "ok" );
      },
    } );
  },

  // ---- Adding ----

  whereField() {
    return { name: "where" , type: "select" , label: I18n.get( "lists.where" ) , value: "" , options: [ "" , "next" , "top" , "end" , "sorted" ].map( ( each ) => ( { value: each , label: I18n.get( "lists.where_" + ( each || "usual" ) ) } ) ) };
  },

  addLinks() {
    const id = this.now.id;
    return Dom.form( {
      title: Managed.words( "tools.add_heading" , { title: this.now.name } ),
      submit: I18n.get( "edits.add_button" ),
      fields: [
        { name: "links" , type: "textarea" , label: I18n.get( "lists.links" ) , help: I18n.get( "lists.links_help" ) , required: true },
        this.whereField(),
        this.staysField( "" ),
      ],
      save: async ( values ) => {
        const links = values.links.split( /[\s,]+(?=https?:|[A-Za-z0-9_-]{11}(?:[\s,]|$))|\s+/ ).filter( Boolean );
        if ( links.length === 0 ) throw new Error( I18n.get( "tools.links_missing" ) );
        await this.send( id , links.map( ( link ) => ( { link: link } ) ) , values );
      },
    } );
  },

  // Says also what made room, so nobody wonders where yesterday's went. also
  // is what a screen does with it: { did , undone }.
  async send( id , videos , values , also = { did: async () => {} , undone: async () => {} } ) {
    const reply = await Api.addItems( id , { videos: videos , where: values.where , stays: values.stays } );
    const words = Managed.words( "lists.added" , { count: Videos.count( reply.added.length ) , name: reply.playlist.name } );
    await also.did();
    Undo.record( {
      label: reply.left.length > 0 ? words + " " + Managed.words( "lists.made_room" , { count: Videos.count( reply.left.length ) } ) : words,
      toast: true,
      undo: async () => {
        await Api.removeItems( id , reply.added );
        if ( reply.left.length > 0 ) await Api.restoreItems( id , reply.left );
        await also.undone();
      },
      redo: async () => {
        if ( reply.left.length > 0 ) await Api.removeItems( id , reply.left );
        await Api.restoreItems( id , reply.added );
        await also.did();
      },
    } );
  },

  // A video from any screen, for Api.addItems.
  linkOf( video ) { return { link: video.url || video.id , title: ( Videos.youtubeTitle( video ) || "" ).slice( 0 , 300 ) , channel: ( video.channel_title || "" ).slice( 0 , 300 ) }; },

  // Videos from any screen: { id , title , channel_title , url }.
  async addTo( videos , also ) {
    let found;
    try {
      found = await Cached.lists();
    } catch ( error ) {
      App.showError( error.message );
      return false;
    }
    const options = [ ...found.map( ( each ) => ( { value: each.id , label: each.name } ) ) , { value: "" , label: I18n.get( "edits.new_playlist" ) } ];
    const chosen = options.some( ( each ) => each.value === this.chosen ) ? this.chosen : options[ 0 ].value;
    return Boolean( await Dom.form( {
      title: Managed.words( "edits.add_heading" , { count: Videos.count( videos.length ) } ),
      submit: I18n.get( "edits.add_button" ),
      fields: [
        { name: "to" , type: "select" , label: I18n.get( "edits.to" ) , options: options , value: chosen },
        { name: "new_title" , label: I18n.get( "edits.new_title" ) , help: I18n.get( "edits.new_title_help" ) , maxLength: 150 },
        this.whereField(),
        this.staysField( "" ),
      ],
      save: async ( values ) => {
        if ( !values.to && !values.new_title ) throw new Error( I18n.get( "edits.title_needed" ) );
        const id = values.to || ( await Api.createList( { name: values.new_title , kind: "keep" } ) ).playlist.id;
        this.chosen = id;
        await this.send( id , videos.map( ( video ) => this.linkOf( video ) ) , values , also );
      },
    } ) );
  },
};

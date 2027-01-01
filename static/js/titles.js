// Real titles of films and TV episodes (app/titles/): what a video's menu can
// say about its title, and how the screens that show titles read them again.
// The finding is done by the server. The links beside a title are drawn by
// Videos.links. The Titles screen is titles_screen.js, the person's own cards
// titles_account.js, and the owner's screen titles_setup.js.
const Titles = {
  TOPIC: "titles",
  // Whether a playlist shows real titles: empty is films and TV.
  MODES: [ "" , "all" , "off" ],
  // Videos being looked up now, by id.
  finding: new Set(),

  init() {
    const shown = () => Menu.shown();
    [
      [ "library" , () => Library.refreshVideos() , () => shown() || Library.videos.any() ],
      [ "playlist" , () => Library.refreshPlaylist() , () => shown() || PlaylistTools.picks.any() ],
      [ "lists" , () => Lists.refresh() , shown ],
      [ "list" , () => Lists.refreshList() , () => shown() || Lists.picks.any() ],
      [ "today" , () => Today.refresh() , shown ],
      [ "history" , () => WatchHistory.refresh() , shown ],
      [ "insights" , () => Insights.refresh() , shown ],
    ].forEach( ( [ screen , refresh , hold ] ) => Changes.watch( this.TOPIC , { screen: screen , refresh: refresh , hold: hold } ) );
    // The video that plays, on whatever screen.
    Changes.watch( this.TOPIC , { refresh: () => Player.retitleNow() } );
  },

  // What agreed, in plain words.
  why( codes ) {
    const words = codes.filter( ( code ) => code !== "ai" ).map( ( code ) => I18n.get( "titles.why_" + code ) ).filter( Boolean );
    const lines = words.length > 0 ? [ Managed.words( "titles.why_line" , { list: words.join( ", " ) } ) ] : [];
    if ( codes.includes( "ai" ) ) lines.push( I18n.get( "titles.why_ai" ) );
    return lines.join( " " );
  },

  // A title with its year: 1953 - Name.
  nameYear( name , year ) {
    return year ? Managed.words( "titles.name_year" , { name: name , year: year } ) : name;
  },

  // ---- What a video's menu says (menu.js) ----

  // The lines of the menu's Real title page. now is what the server has of it.
  menuItems( video , now ) {
    const item = ( key , icon , run ) => ( { key: key , icon: icon , run: run , write: true } );
    const yours = now.status === "yours" || ( Boolean( video.real ) && video.real.by === "you" );
    return [ [
      ...( video.real ? [ { words: Managed.words( "titles.on_youtube" , { title: video.real.youtube_title } ) , still: true } ] : [] ),
      item( "titles.type" , "pencil" , () => this.type( video ) ),
      item( "titles.find" , "search" , () => this.find( video ) ),
      ...( video.real ? [ item( "titles.use_youtube" , "youtube" , () => this.say( video , { use: "youtube" } ) ) ] : [] ),
      ...( yours ? [ item( "titles.let_app" , "magic" , () => this.say( video , { use: "app" } ) ) ] : [] ),
    ] ];
  },

  // ---- Saying what the title is ----

  // Sends it. Answers the reply, what the title was before (for an undo) and
  // what was sent.
  async send( video , body ) {
    const before = await Api.title( video.id );
    return { reply: await Api.setTitle( video.id , body ) , before: before , body: body };
  },

  // What puts a title back as it was, or null where that is not simple.
  backOf( before ) {
    if ( before.status !== "yours" ) return { use: "app" };
    return before.video.real ? null : { use: "youtube" };
  },

  // It was changed: the player takes it, the screens follow by themselves
  // (init), and an undo is offered where it can be put back.
  done( video , sent ) {
    Player.retitle( sent.reply.title.video );
    const back = this.backOf( sent.before );
    if ( !back ) {
      Dom.toast( I18n.get( "ui.saved" ) , "ok" );
      return;
    }
    const apply = async ( body ) => { Player.retitle( ( await Api.setTitle( video.id , body ) ).title.video ); };
    Undo.record( { label: I18n.get( "titles.changed" ) , toast: true , undo: () => apply( back ) , redo: () => apply( sent.body ) } );
  },

  // One change from a menu or a row, with what goes wrong shown. Answers
  // whether it was made.
  async say( video , body ) {
    try {
      this.done( video , await this.send( video , body ) );
      return true;
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      return false;
    }
  },

  // The person types the title. Answers whether one was set.
  async type( video ) {
    let text = "";
    const sent = await Dom.form( {
      title: I18n.get( "titles.type_heading" ),
      submit: I18n.get( "titles.use_it" ),
      fields: [ { name: "title" , label: I18n.get( "titles.type_label" ) , help: I18n.get( "titles.type_help" ) , value: video.title , required: true , maxLength: 200 } ],
      save: ( values ) => {
        text = values.title;
        return this.send( video , { use: "typed" , title: values.title } );
      },
    } );
    if ( !sent ) return false;
    // Nothing was changed yet: several films have that name.
    if ( sent.reply.choices.length > 0 ) return this.choose( video , text , sent.reply.choices );
    this.done( video , sent );
    return true;
  },

  // Several films have the name that was typed: one of them, or as typed.
  async choose( video , text , choices ) {
    let picked = null;
    const buttons = choices.map( ( each ) => Dom.el( "button" , {
      class: "btn btn-outline-secondary text-start",
      attrs: { type: "button" },
      children: [
        Dom.el( "span" , { text: this.nameYear( each.name , each.year ) } ),
        Dom.el( "span" , { class: "small text-body-secondary ms-2" , text: I18n.get( "titles.kind_" + each.kind ) } ),
      ],
      on: { click: () => {
        picked = each;
        Dom.get( "form-modal-form" ).requestSubmit();
      } },
    } ) );
    const sent = await Dom.form( {
      title: I18n.get( "titles.choose_heading" ),
      submit: I18n.get( "titles.keep_typed" ),
      fields: [ { name: "choices" , type: "static" , element: Dom.el( "div" , { class: "title-picks" , children: [
        Dom.el( "p" , { class: "mb-1" , text: Managed.words( "titles.choose_help" , { title: text } ) } ),
        ...buttons,
      ] } ) } ],
      save: async () => {
        const chosen = picked;
        picked = null;
        return this.send( video , chosen ? { use: "typed" , title: chosen.imdb_id } : { use: "typed" , title: text , exact: true } );
      },
    } );
    if ( sent ) this.done( video , sent );
    return Boolean( sent );
  },

  // ---- Looking it up ----

  // It can take a minute, so the wait is told again until it is over.
  async find( video ) {
    if ( this.finding.has( video.id ) ) return;
    this.finding.add( video.id );
    const wait = () => Dom.toast( I18n.get( "titles.finding" ) , "ok" );
    wait();
    const timer = window.setInterval( wait , 3000 );
    let row;
    try {
      row = await Api.findTitle( video.id );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      return;
    } finally {
      window.clearInterval( timer );
      this.finding.delete( video.id );
    }
    Player.retitle( row.video );
    await this.found( video , row );
  },

  async found( video , row ) {
    if ( row.status === "sure" ) Dom.toast( Managed.words( "titles.found" , { title: row.title } ) , "ok" );
    else if ( row.status === "yours" ) Dom.toast( I18n.get( "titles.find_yours" ) , "ok" );
    else if ( row.status === "none" ) Dom.toast( I18n.get( "titles.find_none" ) , "ok" , { text: I18n.get( "titles.type_action" ) , run: () => this.type( video ) } );
    else await this.unsure( video , row );
  },

  // Found, but not sure enough to show it by itself.
  async unsure( video , row ) {
    const more = Dom.el( "a" , { attrs: { href: "/titles" } , text: I18n.get( "titles.see_screen" ) } );
    more.addEventListener( "click" , ( event ) => {
      event.preventDefault();
      bootstrap.Modal.getInstance( Dom.get( "form-modal" ) ).hide();
      Nav.go( "/titles" );
    } );
    const links = Videos.links( { id: video.id , title: row.title , real: row.found } );
    const sent = await Dom.form( {
      title: I18n.get( "titles.unsure_heading" ),
      submit: I18n.get( "titles.use_it" ),
      fields: [ { name: "about" , type: "static" , element: Dom.el( "div" , { children: [
        Dom.el( "p" , { class: "mb-1" , children: [ Dom.el( "span" , { class: "fw-semibold" , text: row.title } ) , ...( links ? [ links ] : [] ) ] } ),
        Dom.el( "p" , { class: "small text-body-secondary mb-1" , text: this.why( row.why ) } ),
        ...( row.reason ? [ Dom.el( "p" , { class: "small text-body-secondary mb-1" , text: row.reason } ) ] : [] ),
        Dom.el( "p" , { class: "mb-0" , children: [ more ] } ),
      ] } ) } ],
      save: () => this.send( video , { use: "found" } ),
    } );
    if ( sent ) this.done( video , sent );
  },

  // ---- Real titles by playlist ----

  // A playlist's setting, or null when it could not be read.
  async modeOf( playlist ) {
    try {
      const found = ( await Api.titleSettings() ).playlists.find( ( each ) => each.playlist === playlist );
      return found ? found.mode : "";
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      return null;
    }
  },

  // For the form of a playlist.
  modeField( mode ) {
    return {
      name: "titles_mode",
      type: "select",
      label: I18n.get( "titles.mode_label" ),
      help: I18n.get( "titles.mode_help" ),
      value: mode,
      options: this.MODES.map( ( each ) => ( { value: each , label: I18n.get( "titles.mode_" + ( each || "films" ) ) } ) ),
    };
  },

  // Sent only when it changed.
  async saveMode( playlist , was , mode ) {
    if ( was !== null && mode !== undefined && mode !== was ) await Api.setPlaylistTitles( playlist , mode );
  },
};

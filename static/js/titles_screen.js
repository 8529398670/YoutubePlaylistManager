// The Titles screen: the films and TV episodes the app found a real title for,
// in three lists. To review is what it found but was not sure of, Changed is
// what is shown under a real title now, and Not found is what it found
// nothing for. Each row has what the person can say about it (titles.js).
const TitlesScreen = {
  SHOWS: [ "review" , "changed" , "missing" ],
  show: "review",

  init( me ) {
    Dom.show( Dom.get( "titles-panel" ) , true );
    // The keys are on the owner's own screen, which an instance does not show.
    if ( me.kind === "owner" || me.is_owner ) {
      Dom.show( Dom.get( "titles-setup-row" ) , true );
      Dom.onPress( Dom.get( "titles-setup-button" ) , () => ( me.scope === "c" ? Nav.go( "/owner/titles" ) : Instances.handOff( Api.backToControl() , "/owner/titles" ) ) );
    }
    Dom.get( "titles-tabs" ).replaceChildren( ...this.SHOWS.map( ( show ) => Dom.el( "button" , {
      class: "btn btn-outline-secondary",
      attrs: { type: "button" , "data-show": show , "aria-pressed": String( show === this.show ) },
      on: { click: () => this.choose( show ) },
    } ) ) );
    this.paintTabs( null );
    Changes.watch( Titles.TOPIC , { screen: "titles" , refresh: () => this.refresh() , hold: () => Menu.shown() } );
  },

  choose( show ) {
    this.show = show;
    this.paintTabs( null );
    return this.refresh();
  },

  // counts is what the last load answered, or null before one.
  paintTabs( counts ) {
    Dom.all( "button" , Dom.get( "titles-tabs" ) ).forEach( ( button ) => {
      const show = button.dataset.show;
      button.classList.toggle( "active" , show === this.show );
      button.setAttribute( "aria-pressed" , String( show === this.show ) );
      Dom.text( button , counts ? Managed.words( "titles.tab_" + show + "_count" , { count: Videos.count( counts[ show ] ) } ) : I18n.get( "titles.tab_" + show ) );
    } );
  },

  async refresh() {
    const table = Dom.get( "titles-table" );
    table.setAttribute( "data-empty" , "titles.empty_" + this.show );
    const body = table.querySelector( "tbody" );
    const show = this.show;
    const page = await Pager.load( "titles-table" , "titles" , ( offset ) => Api.titles( offset , show ) , ( row ) => body.append( this.row( row ) ) );
    if ( !page || show !== this.show ) return;
    this.paintTabs( page );
    Dom.text( Dom.get( "titles-waiting" ) , Managed.words( "titles.waiting" , { count: Videos.count( page.waiting ) } ) );
    Dom.show( Dom.get( "titles-waiting" ) , page.waiting > 0 );
  },

  button( key , look , run ) {
    return Dom.el( "button" , { class: "btn btn-sm " + look , text: I18n.get( key ) , attrs: { type: "button" , "data-write": "" } , on: { click: run } } );
  },

  // The row draws again after a change that was made.
  async again( done ) {
    if ( await done ) await this.refresh();
  },

  row( row ) {
    const video = row.video;
    const words = Videos.cell( video , video.channel_title , true );
    if ( video.real ) words.querySelector( ".video-words" ).appendChild( Dom.el( "div" , { class: "small text-body-secondary" , text: Managed.words( "titles.on_youtube" , { title: video.real.youtube_title } ) } ) );
    const links = Videos.links( { id: video.id , title: row.title , real: row.found } );
    const suggested = [
      row.title ? Dom.el( "div" , { children: [ Dom.el( "span" , { class: "fw-semibold" , text: row.title } ) , ...( links ? [ links ] : [] ) ] } ) : Dom.el( "div" , { class: "text-body-secondary" , text: I18n.get( "titles.nothing_found" ) } ),
      ...( row.status === "yours" ? [ Dom.badge( I18n.get( "titles.yours" ) , "primary" ) ] : [] ),
      ...[ Titles.why( row.why ) , row.reason ].filter( Boolean ).map( ( text ) => Dom.el( "div" , { class: "small text-body-secondary" , text: text } ) ),
    ];
    const type = this.button( this.show === "missing" ? "titles.type" : "titles.type_another" , "btn-outline-secondary" , () => this.again( Titles.type( video ) ) );
    const buttons = {
      review: [
        this.button( "titles.use_this" , "btn-primary" , () => this.again( Titles.say( video , { use: "found" } ) ) ),
        type,
        this.button( "titles.not_this" , "btn-outline-secondary" , () => this.again( Titles.say( video , { use: "youtube" } ) ) ),
      ],
      changed: [
        this.button( "titles.use_youtube" , "btn-outline-secondary" , () => this.again( Titles.say( video , { use: "youtube" } ) ) ),
        type,
        ...( row.status === "yours" ? [ this.button( "titles.let_app" , "btn-outline-secondary" , () => this.again( Titles.say( video , { use: "app" } ) ) ) ] : [] ),
      ],
      missing: [
        this.button( "titles.find" , "btn-primary" , async () => { await Titles.find( video ); await this.refresh(); } ),
        type,
      ],
    }[ this.show ];
    const menu = words.querySelector( ".video-title" );
    return Dom.el( "tr" , { attrs: { "data-key": video.id } , children: [
      Dom.el( "td" , { children: [ words ] } ),
      Dom.el( "td" , { children: suggested } ),
      Dom.el( "td" , { class: "text-end" , children: [ Dom.rowActions( video.title , [ ...buttons , ...( menu.video ? [ Menu.dots( menu ) ] : [] ) ] , 3 ) ] } ),
    ] } );
  },
};

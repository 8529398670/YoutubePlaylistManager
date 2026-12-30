// The Find screen: YouTube's own search, and the videos this person liked.
// A search is one of the few a day everyone shares, so it runs when it is asked
// for and never while typing, and nothing here refreshes by itself.
const Discover = {
  // What is listed: { liked , query }, and the token of its next page.
  shown: null,
  next: null,

  init() {
    Dom.show( Dom.get( "find-panel" ) , true );
    Dom.onSubmit( Dom.get( "find-form" ) , async ( event ) => {
      event.preventDefault();
      await this.start( { liked: false , query: {
        q: Dom.get( "find-q" ).value.trim(),
        kind: Dom.get( "find-kind" ).value,
        order: Dom.get( "find-order" ).value,
        length: Dom.get( "find-length" ).value,
      } } );
    } );
    Dom.onPress( Dom.get( "find-liked" ) , () => this.start( { liked: true , query: {} } ) );
    Dom.onPress( Dom.get( "find-more" ) , () => this.load() );
  },

  async start( shown ) {
    this.shown = shown;
    this.next = null;
    await this.load();
  },

  async load() {
    const shown = this.shown;
    const page = this.next;
    let found;
    try {
      found = await ( shown.liked ? Api.liked( page ) : Api.searchYouTube( shown.query , page ) );
    } catch ( error ) {
      Edits.failed( error );
      return;
    }
    if ( shown !== this.shown ) return;
    this.next = found.next;
    const table = Dom.get( "find-table" );
    const rows = found.found.map( ( each ) => this.row( each ) );
    if ( page ) table.querySelector( "tbody" ).append( ...rows );
    else Dom.swap( table.querySelector( "tbody" ) , ...rows );
    if ( table.querySelector( "tbody" ).rows.length === 0 ) Pager.empty( table );
    Pager.label( "find-table" );
    Dom.text( Dom.get( "find-heading" ) , I18n.get( shown.liked ? "find.liked_heading" : "find.results_heading" ) );
    Dom.show( Dom.get( "find-results" ) , true );
    Dom.show( Dom.get( "find-more" ) , Boolean( this.next ) );
  },

  row( found ) {
    const row = Dom.el( "tr" , { attrs: { "data-key": found.id } , children: [
      Dom.el( "td" , { children: [ found.kind === "video" ? this.video( found ) : this.other( found ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( found.published_at ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , text: Videos.count( found.views ) } ),
    ] } );
    const subscribe = found.subscribed || !found.channel_id || found.kind === "playlist" ? null : Dom.el( "button" , {
      class: "btn btn-sm btn-outline-secondary",
      text: I18n.get( "find.subscribe" ),
      attrs: { type: "button" , "data-write": "" },
      on: { click: async () => {
        if ( !await Edits.run( () => Api.subscribe( [ found.channel_id ] ) ) ) return;
        found.subscribed = true;
        row.replaceWith( this.row( found ) );
        Pager.label( "find-table" );
      } },
    } );
    const title = row.querySelector( ".video-title" );
    const buttons = [ subscribe ];
    if ( title ) {
      title.menu = { liked: this.shown.liked };
      buttons.unshift( Dom.el( "button" , { class: "btn btn-sm btn-outline-secondary" , text: I18n.get( "lists.add_to" ) , attrs: { type: "button" , "data-write": "" } , on: { click: () => Lists.addTo( [ found ] ) } } ) );
      buttons.push( Menu.dots( title ) );
    }
    row.appendChild( Dom.el( "td" , { class: "text-end" , children: [ Dom.rowActions( found.title , buttons , 3 ) ] } ) );
    return row;
  },

  video( found ) {
    const line = [ found.channel_title , found.live ? I18n.get( "find.live" ) : "" , found.subscribed ? I18n.get( "find.subscribed" ) : "" ].filter( Boolean ).join( " · " );
    return Videos.cell( found , line , true );
  },

  // A channel or someone's playlist, linked to its page on YouTube.
  other( found ) {
    const channel = found.kind === "channel";
    const href = channel ? "https://www.youtube.com/channel/" + encodeURIComponent( found.id ) : "https://www.youtube.com/playlist?list=" + encodeURIComponent( found.id );
    return Dom.el( "div" , { class: "video" , children: [
      Videos.picture( found.thumbnail , channel ? "channel-picture" : "video-picture" ),
      Dom.el( "div" , { class: "video-words" , children: [
        Dom.el( "a" , { class: "video-title" , text: found.title , attrs: { href: href , target: "_blank" , rel: "noopener noreferrer" } } ),
        Dom.el( "div" , { class: "small text-body-secondary" , text: channel ? ( found.subscribed ? I18n.get( "find.subscribed" ) : "" ) : found.channel_title } ),
      ] } ),
    ] } );
  },
};

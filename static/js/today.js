// The Today screen: videos to say yes or no to, from the YouTube homepage and
// from subscriptions, and what the last refreshes changed.
const Today = {
  playlists: [],

  init() {
    Dom.show( Dom.get( "today-panel" ) , true );
    Changes.watch( "youtube" , { screen: "today" , refresh: () => this.refresh() } );
  },

  async refresh() {
    let today;
    try {
      today = await Api.suggestions();
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    // One whose rules keep it off this screen is offered only if all are.
    const offered = today.playlists.filter( ( each ) => each.homepage );
    this.playlists = offered.length > 0 ? offered : today.playlists;
    this.paintNotes( today );
    this.paintTarget();
    this.fill( "today-homepage-table" , today.homepage , ( video ) => this.row( video , "today.yes_button" ) );
    this.fill( "today-uploads-table" , today.uploads , ( video ) => this.row( video , "today.add_button" ) );
    this.fill( "today-runs-table" , today.runs , ( run ) => Managed.runRow( run , true , () => this.refresh() ) );
    const read = Dom.get( "today-homepage-at" );
    Dom.text( read , today.homepage_at ? Managed.words( "today.homepage_at" , { when: Dom.ago( new Date( today.homepage_at ) ) } ) : I18n.get( "today.homepage_never" ) );
  },

  fill( table , items , row ) {
    const element = Dom.get( table );
    const spot = Pager.focusSpot( element );
    Dom.swap( element.querySelector( "tbody" ) , ...items.map( row ) );
    if ( items.length === 0 ) Pager.empty( element );
    Pager.label( table );
    Pager.putBack( element , spot );
  },

  paintNotes( today ) {
    const notes = [];
    if ( today.playlists.length === 0 ) notes.push( this.note( "today.no_playlist" , {} , "/playlists" , "today.no_playlist_link" , "info" ) );
    today.playlists.filter( ( each ) => each.waiting ).forEach( ( each ) => notes.push(
      this.note( "today.waiting" , { playlist: each.title } , "/playlists/" + encodeURIComponent( each.playlist_id ) , "today.waiting_link" , "warning" ) ) );
    if ( today.playlists.length > 0 && !today.history_fresh ) notes.push( this.note( "today.history_old" , {} , "/connections" , "today.history_old_link" , "warning" ) );
    Dom.swap( Dom.get( "today-notes" ) , ...notes );
  },

  note( key , values , href , link , tone ) {
    return Dom.el( "p" , { class: "alert alert-" + tone , children: [
      Dom.el( "span" , { text: Managed.words( key , values ) + " " } ),
      Dom.el( "a" , { class: "alert-link" , text: I18n.get( link ) , attrs: { href: href } } ),
    ] } );
  },

  // Which playlist a yes goes to: asked only when there is more than one, and
  // kept while the screen is redrawn.
  paintTarget() {
    const select = Dom.get( "today-target" );
    const chosen = select.value;
    Dom.show( Dom.get( "today-target-box" ) , this.playlists.length > 1 );
    Dom.swap( select , ...this.playlists.map( ( each ) => Dom.el( "option" , { text: each.title , attrs: { value: each.playlist_id } } ) ) );
    const main = this.playlists.find( ( each ) => each.main ) || this.playlists[ 0 ];
    if ( main ) select.value = this.playlists.some( ( each ) => each.playlist_id === chosen ) ? chosen : main.playlist_id;
  },

  row( video , yes ) {
    const button = ( key , look , answer ) => Dom.el( "button" , {
      class: "btn btn-sm " + look,
      text: I18n.get( key ),
      attrs: { type: "button" , "data-write": "" },
      on: { click: () => this.answer( video , answer ) },
    } );
    const add = button( yes , "btn-primary" , true );
    add.disabled = this.playlists.length === 0;
    const line = [ video.channel_title , video.published_at ? Dom.ago( new Date( video.published_at ) ) : "" ].filter( Boolean ).join( " · " );
    return Dom.el( "tr" , { attrs: { "data-key": video.id } , children: [
      Dom.el( "td" , { children: [ Videos.cell( { ...video , kind: "video" } , line , true ) ] } ),
      Dom.el( "td" , { text: Managed.reason( video.reason ) } ),
      Dom.el( "td" , { class: "text-nowrap text-end" , children: [ Dom.rowActions( video.title , [ add , button( "today.no_button" , "btn-outline-secondary" , false ) ] ) ] } ),
    ] } );
  },

  async answer( video , yes ) {
    try {
      if ( yes ) {
        const target = this.playlists.find( ( each ) => each.playlist_id === Dom.get( "today-target" ).value );
        await Api.answerSuggestion( video.id , true , target.playlist_id );
        Dom.toast( Managed.words( "today.added" , { playlist: target.title } ) , "ok" );
      } else {
        await Undo.run( {
          label: I18n.get( "undo.suggestion_no" ),
          toast: true,
          do: () => Api.answerSuggestion( video.id , false , "" ),
          undo: async () => {
            await Api.forgetAnswer( video.id );
            await this.refresh();
          },
        } );
      }
      await this.refresh();
    } catch ( error ) {
      App.showError( error.message );
    }
  },
};

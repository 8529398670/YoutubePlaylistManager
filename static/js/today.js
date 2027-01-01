// The Today screen: videos to say yes or no to, from the YouTube homepage and
// from subscriptions, and what the last refreshes changed.
const Today = {
  playlists: [],
  targetKey: "today-target",

  init() {
    Dom.show( Dom.get( "today-panel" ) , true );
    Dom.get( "today-target" ).addEventListener( "change" , ( event ) => Player.remember( this.targetKey , event.target.value ) );
    Changes.watch( Lists.TOPIC , { screen: "today" , refresh: () => this.refresh() } );
    Changes.watch( "youtube" , { screen: "today" , refresh: () => this.refresh() } );
  },

  async refresh() {
    let today , learned , own;
    try {
      [ today , learned , own ] = await Promise.all( [ Api.suggestions() , Api.suggestionTrends() , Picks.all( "lists" , ( offset ) => Api.lists( offset ) ) ] );
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    // One whose rules keep it off this screen is offered only if all are.
    const offered = today.playlists.filter( ( each ) => each.homepage );
    this.playlists = [
      ...own.map( ( each ) => ( { playlist_id: each.id , title: each.name , slug: each.slug , own: true } ) ),
      ...( offered.length > 0 ? offered : today.playlists ),
    ];
    this.paintNotes( today );
    this.paintTarget();
    this.fill( "today-homepage-table" , today.homepage , ( video ) => this.row( video , "today.yes_button" ) );
    this.fill( "today-uploads-table" , today.uploads , ( video ) => this.row( video , "today.add_button" ) );
    this.fill( "today-runs-table" , today.runs , ( run ) => Managed.runRow( run , true , () => this.refresh() ) );
    this.fill( "today-trends-table" , learned.trends , ( trend ) => this.trendRow( trend ) );
    Dom.text( Dom.get( "today-trends-count" ) , Managed.words( "today.trends_count" , { added: learned.added , not_added: learned.not_added } ) );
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
    if ( this.playlists.length === 0 ) notes.push( this.note( "today.no_playlist" , {} , "/playlists" , "today.no_playlist_link" , "info" ) );
    today.playlists.filter( ( each ) => each.waiting ).forEach( ( each ) => notes.push(
      this.note( "today.waiting" , { playlist: each.title } , "/youtube-playlists/" + encodeURIComponent( each.playlist_id ) , "today.waiting_link" , "warning" ) ) );
    if ( today.playlists.length > 0 && !today.history_fresh ) notes.push( this.note( "today.history_old" , {} , "/connections" , "today.history_old_link" , "warning" ) );
    Dom.swap( Dom.get( "today-notes" ) , ...notes );
  },

  note( key , values , href , link , tone ) {
    return Dom.el( "p" , { class: "alert alert-" + tone , children: [
      Dom.el( "span" , { text: Managed.words( key , values ) + " " } ),
      Dom.el( "a" , { class: "alert-link" , text: I18n.get( link ) , attrs: { href: href } } ),
    ] } );
  },

  // Which playlist a yes goes to, one of the app's own or a managed one: what
  // was chosen last on this browser, or else the main managed one, or Now
  // Playing.
  paintTarget() {
    const select = Dom.get( "today-target" );
    const chosen = select.value || Player.setting( this.targetKey , "" );
    Dom.show( Dom.get( "today-target-box" ) , this.playlists.length > 0 );
    const group = ( key , own ) => {
      const some = this.playlists.filter( ( each ) => Boolean( each.own ) === own );
      return some.length === 0 ? [] : [ Dom.el( "optgroup" , { attrs: { label: I18n.get( key ) } , children: some.map( ( each ) => Dom.el( "option" , { text: each.title , attrs: { value: each.playlist_id } } ) ) } ) ];
    };
    Dom.swap( select , ...group( "today.target_own" , true ) , ...group( "today.target_youtube" , false ) );
    const main = this.playlists.find( ( each ) => each.main ) || this.playlists.find( ( each ) => each.slug === "now-playing" ) || this.playlists[ 0 ];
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
    const words = Videos.cell( { ...video , kind: "video" } , line , true );
    const title = words.querySelector( ".video-title" );
    // Added by its menu, it is answered as well.
    title.menu = { added: {
      did: async () => {
        await Api.answerSuggestion( video.id , true , this.above( video ) , { added: true } );
        await this.refresh();
      },
      undone: () => Api.forgetAnswer( video.id ),
    } };
    return Dom.el( "tr" , { attrs: { "data-key": video.id } , children: [
      Dom.el( "td" , { children: [ words ] } ),
      Dom.el( "td" , { text: Managed.reason( video.reason ) } ),
      Dom.el( "td" , { class: "text-nowrap text-end" , children: [ Dom.rowActions( video.title , [ add , button( "today.no_button" , "btn-outline-secondary" , false ) , Menu.plus( title ) , Menu.dots( title ) ] , 4 ) ] } ),
    ] } );
  },

  trendRow( trend ) {
    const label = trend.kind === "length" ? I18n.get( "today.length_" + trend.value ) : trend.label;
    return Dom.el( "tr" , { attrs: { "data-key": trend.kind + ":" + trend.value } , children: [
      Dom.el( "td" , { class: "text-break" , text: Managed.words( "today.trend_" + trend.kind , { value: label } ) } ),
      Dom.el( "td" , { text: I18n.get( trend.lean > 0 ? "today.trend_more" : "today.trend_less" ) } ),
      Dom.el( "td" , { text: Managed.words( "today.trend_counts" , { added: trend.added , not_added: trend.not_added } ) } ),
    ] } );
  },

  // The videos above this one in its table: seen, and left to answer this.
  above( video ) {
    const row = [ ...document.querySelectorAll( "#today-homepage-table tbody tr, #today-uploads-table tbody tr" ) ].find( ( each ) => each.dataset.key === video.id );
    if ( !row ) return [];
    const rows = [ ...row.parentElement.children ];
    return rows.slice( 0 , rows.indexOf( row ) ).map( ( each ) => each.dataset.key ).filter( Boolean );
  },

  // Says also what made room in a daily playlist, as Lists.send does.
  async addToOwn( video , target , where , passed ) {
    const id = target.playlist_id;
    const add = () => Api.answerSuggestion( video.id , true , passed , { list: id , where: where } );
    let reply = await add();
    const words = Managed.words( "today.added" , { playlist: target.title } );
    Undo.record( {
      label: reply.left.length > 0 ? words + " " + Managed.words( "lists.made_room" , { count: Videos.count( reply.left.length ) } ) : words,
      toast: true,
      undo: async () => {
        await Api.removeItems( id , reply.added );
        if ( reply.left.length > 0 ) await Api.restoreItems( id , reply.left );
        await Api.forgetAnswer( video.id );
      },
      redo: async () => { reply = await add(); },
    } );
  },

  async answer( video , yes ) {
    const passed = this.above( video );
    try {
      if ( yes ) {
        const target = this.playlists.find( ( each ) => each.playlist_id === Dom.get( "today-target" ).value );
        const where = Dom.get( "today-where" ).value;
        if ( target.own ) await this.addToOwn( video , target , where , passed );
        else {
          await Api.answerSuggestion( video.id , true , passed , { playlist_id: target.playlist_id , where: where } );
          Dom.toast( Managed.words( "today.added" , { playlist: target.title } ) , "ok" );
        }
      } else {
        await Undo.run( {
          label: I18n.get( "undo.suggestion_no" ),
          toast: true,
          do: () => Api.answerSuggestion( video.id , false , passed ),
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

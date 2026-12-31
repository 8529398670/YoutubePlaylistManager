// Keeping one of the app's own playlists in sync with one on YouTube
// (app/lists/linking.py): the form, and the line on the playlist's page that
// says how it stands.
const ListLink = {
  WAYS: [ "both" , "in" , "out" ],

  init() {
    Dom.onPress( Dom.get( "list-link" ) , () => this.edit( Lists.now ) );
    Dom.onPress( Dom.get( "list-sync" ) , () => this.sync( false ) );
    Dom.onPress( Dom.get( "list-sync-anyway" ) , () => this.sync( true ) );
  },

  words( name , words ) { return Managed.words( "linking." + name , words || {} ); },

  paint( list ) {
    const link = list.link;
    Dom.show( Dom.get( "list-link-box" ) , Boolean( link ) );
    if ( !link ) return;
    const state = [ this.words( "state_" + link.way , { title: link.title } ) ];
    if ( link.paused ) state.push( this.words( "paused_" + link.paused , { count: Videos.count( link.removing ) } ) );
    else if ( link.waiting ) state.push( this.words( "waiting" ) );
    Dom.text( Dom.get( "list-link-state" ) , state.join( " " ) );
    Dom.get( "list-link-box" ).classList.toggle( "alert-warning" , Boolean( link.paused ) );
    Dom.get( "list-link-box" ).classList.toggle( "alert-secondary" , !link.paused );
    Dom.show( Dom.get( "list-sync-anyway" ) , link.paused.startsWith( "many_" ) );
  },

  async sync( anyway ) {
    const id = Lists.now.id;
    const button = Dom.get( anyway ? "list-sync-anyway" : "list-sync" );
    button.disabled = true;
    try {
      const { playlist } = await Api.syncList( id , anyway );
      if ( Lists.now && Lists.now.id === id ) this.paint( playlist );
      if ( playlist.link && !playlist.link.paused ) Dom.toast( this.words( playlist.link.waiting ? "sending" : "synced" ) , "ok" );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
    button.disabled = false;
  },

  async edit( list ) {
    const youtube = await Lists.youtubeOptions( "linking.none" );
    if ( youtube.length < 2 ) {
      App.showError( this.words( "no_youtube" ) );
      return;
    }
    const link = list.link;
    let wanted = null;
    const chosen = await Dom.form( {
      title: this.words( "heading" ),
      submit: this.words( "continue" ),
      fields: [
        { name: "playlist" , type: "select" , label: this.words( "playlist" ) , options: youtube , value: link ? link.playlist : "" },
        { name: "way" , type: "select" , label: this.words( "way" ) , help: this.words( "way_help" ) , value: link ? link.way : "both" , options: this.WAYS.map( ( each ) => ( { value: each , label: this.words( "way_" + each ) } ) ) },
      ],
      save: async ( values ) => {
        wanted = { playlist: values.playlist , way: values.way };
        if ( wanted.playlist ) wanted.plan = await Api.linkList( list.id , { ...wanted , preview: true } );
      },
    } );
    if ( !chosen || !wanted ) return;
    const { plan , ...values } = wanted;
    // Nothing to end, or it is so already.
    if ( link ? link.playlist === values.playlist && link.way === values.way : !values.playlist ) return;
    if ( !await Dom.confirm( plan ? this.question( values , plan , youtube ) : this.words( "end_confirm" , { title: link.title } ) ) ) return;
    try {
      const { playlist } = await Api.linkList( list.id , values );
      if ( Lists.now && Lists.now.id === list.id ) this.paint( playlist );
      Dom.toast( this.words( plan ? "started" : "ended" ) , "ok" );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  question( values , plan , youtube ) {
    const title = youtube.find( ( each ) => each.value === values.playlist ).label;
    const parts = [ this.words( "confirm" , { title: title } ) ];
    if ( values.way !== "out" ) parts.push( this.words( "confirm_here" , { count: Videos.count( plan.here ) } ) );
    if ( values.way !== "in" ) {
      parts.push( this.words( "confirm_there" , { count: Videos.count( plan.there ) , units: Videos.count( plan.units ) , left: Videos.count( plan.units_left ) } ) );
      if ( plan.units > plan.units_left ) parts.push( I18n.get( "edits.plan_days" ) );
      parts.push( this.words( "confirm_leaves" ) );
    }
    return parts.join( " " );
  },
};

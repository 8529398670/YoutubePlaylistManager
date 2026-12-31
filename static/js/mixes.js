// How the app's own playlists fill themselves: the Mix dialog of a playlist,
// why a video was chosen, and what a person says about a video from its menu.
const Mixes = {
  KINDS: [ "music" , "vlog" , "podcast" , "asmr" , "tv" , "movie" , "learning" , "other" ],
  STYLES: [ "mixed" , "calm" , "spread" , "shows" ],

  init() { window.addEventListener( "nav" , ( event ) => { if ( [ "lists" , "list" , "play" ].includes( event.detail.screen ) ) this.tellZone(); } ); },

  // A day begins at the person's own hour. Told once by each browser, and
  // again when it moves.
  async tellZone() {
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
    if ( !zone || this.told === zone || document.querySelector( "[data-view-only]" ) ) return;
    this.told = zone;
    try {
      await Api.setTimezone( zone );
    } catch ( error ) { /* the next opening tells it again */ }
  },

  kindWord( kind ) { return I18n.get( "mixes.kind_" + kind ); },

  reason( why ) {
    const parts = [ Managed.words( "mixes.why_" + why.code , { percent: why.percent } ) ];
    if ( why.trend ) parts.push( I18n.get( "managed.trend_" + why.trend ) );
    else if ( why.plays > 0 && why.code !== "episode" ) parts.push( Managed.words( "mixes.why_channel" , { plays: why.plays , finishes: why.finishes } ) );
    return [ this.kindWord( why.kind ) , ...parts ].join( " · " );
  },

  // ---- The dialog ----

  learned( mix ) {
    return Dom.el( "details" , { children: [
      Dom.el( "summary" , { text: I18n.get( "mixes.learned_heading" ) } ),
      Dom.el( "ul" , { class: "small mb-0 mt-2" , children: [ ...mix.learned ].sort( ( a , b ) => b.share - a.share ).map( ( each ) => Dom.el( "li" , { children: [
        Dom.el( "div" , { text: Managed.words( "mixes.learned_line" , { ...each , kind: this.kindWord( each.kind ) } ) } ),
        Dom.el( "div" , { class: "text-body-secondary" , text: each.channels.slice( 0 , 4 ).map( ( channel ) => channel.title || channel.id ).join( ", " ) } ),
      ] } ) ) } ),
    ] } );
  },

  stepFields( mix , step , n ) {
    const at = String( n + 1 );
    const kinds = step ? step.kinds : [];
    const channels = new Map( mix.learned.filter( ( each ) => kinds.length === 0 || kinds.includes( each.kind ) ).flatMap( ( each ) => each.channels ).map( ( each ) => [ each.id , each.title || each.id ] ) );
    if ( step && step.channel && !channels.has( step.channel ) ) channels.set( step.channel , step.channel );
    return [
      { name: "kinds" + n , type: "checks" , label: step ? Managed.words( "mixes.step" , { n: at } ) : I18n.get( "mixes.step_new" ) , value: kinds , options: this.KINDS.map( ( kind ) => ( { value: kind , label: this.kindWord( kind ) } ) ) },
      { name: "count" + n , type: "number" , label: Managed.words( "mixes.step_count" , { n: at } ) , help: step ? Managed.words( "mixes.step_count_help" , { count: step.learned } ) : "" , value: step && step.count > 0 ? step.count : "" , min: 1 , max: 20 },
      { name: "channel" + n , type: "select" , label: Managed.words( "mixes.step_channel" , { n: at } ) , value: step ? step.channel : "" , options: [ { value: "" , label: I18n.get( "mixes.step_channel_learned" ) } , ...[ ...channels ].map( ( [ id , title ] ) => ( { value: id , label: title } ) ) ] },
    ];
  },

  async edit( list ) {
    let mix;
    try {
      mix = await Api.mix( list.id );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      return null;
    }
    const daily = list.kind === "daily";
    // One empty part more, to add one; a part with nothing ticked goes.
    const steps = mix.steps.length < 8 ? [ ...mix.steps , null ] : mix.steps;
    return Dom.form( {
      title: I18n.get( "mixes.settings" ),
      fields: [
        { name: "on" , type: "checkbox" , label: I18n.get( "mixes.on" ) , help: I18n.get( "mixes.on_help" ) , value: true },
        { name: "learned" , type: "static" , element: this.learned( mix ) },
        { name: "size" , type: "number" , label: I18n.get( "mixes.size" ) , help: Managed.words( daily ? "mixes.size_help_daily" : "mixes.size_help" , { count: mix.learned_size } ) , value: mix.size || "" , min: 1 , max: 50 },
        { name: "hour" , type: "select" , label: I18n.get( "mixes.hour" ) , help: I18n.get( "mixes.hour_help" ) , value: String( mix.hour ) , options: Array.from( { length: 24 } , ( _ , hour ) => ( { value: String( hour ) , label: String( hour ).padStart( 2 , "0" ) + ":00" } ) ) },
        ...( daily ? [ { name: "keepers" , type: "number" , label: I18n.get( "mixes.keepers" ) , help: I18n.get( "mixes.keepers_help" ) , value: mix.keepers , min: 0 , max: 10 } ] : [] ),
        { name: "style" , type: "select" , label: I18n.get( "mixes.style" ) , value: mix.style , options: this.STYLES.map( ( each ) => ( { value: each , label: I18n.get( "mixes.style_" + each ) } ) ) },
        ...steps.flatMap( ( step , n ) => this.stepFields( mix , step , n ) ),
      ],
      save: async ( values ) => {
        if ( !values.on ) return void await Api.setMix( list.id , { on: false } );
        const chosen = steps.map( ( _ , n ) => ( { kinds: values[ "kinds" + n ] , count: values[ "count" + n ] || 0 , channel: values[ "channel" + n ] } ) ).filter( ( step ) => step.kinds.length > 0 );
        if ( chosen.length === 0 ) throw new Error( I18n.get( "mixes.step_missing" ) );
        await Api.setMix( list.id , { on: true , style: values.style , size: values.size || 0 , hour: Number( values.hour ) , ...( daily ? { keepers: values.keepers || 0 } : {} ) , steps: chosen } );
      },
    } );
  },

  async make( list ) {
    try {
      const made = await Api.makeMix( list.id );
      Dom.toast( made.count > 0 ? Managed.words( "mixes.made" , { count: Videos.count( made.count ) } ) : I18n.get( "mixes.made_none" ) , "ok" );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  // ---- From the menu of a video ----

  // place: the playlist it is said in, { id , name }, where it counts most.
  // With refused, what a mix put in that playlist goes at once when it is not
  // wanted: it answers the items. Undoing takes back all of it. Answers
  // whether it was said.
  async say( videos , say , place , refused ) {
    const on = videos.filter( ( video ) => !video.url );
    if ( on.length === 0 ) return false;
    const list = place ? place.id : "";
    const ids = [ ...new Set( on.map( ( video ) => video.id ) ) ];
    const send = ( word ) => ( ids.length === 1 ? Api.sayTaste( on[ 0 ] , word , list ) : Api.sayTastes( ids , word , list ) );
    try {
      const items = say === "less" && place && refused ? await refused() : [];
      const run = async () => {
        await send( say );
        if ( items.length > 0 ) await Api.removeItems( list , items );
      };
      await run();
      const words = Managed.words( "mixes.said_" + say + ( place ? "_in" : "" ) , { name: place ? place.name : "" } );
      Undo.record( {
        label: ids.length === 1 ? words : Managed.words( "mixes.said_many" , { count: Videos.count( ids.length ) , words: words } ),
        toast: true,
        undo: async () => {
          await send( "" );
          if ( items.length > 0 ) await Api.restoreItems( list , items );
        },
        redo: run,
      } );
      return true;
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      return false;
    }
  },

  async setKind( video , kind , whole ) {
    try {
      const now = await Api.setKind( video.id , kind , whole );
      if ( !kind ) return void Dom.toast( I18n.get( "mixes.kind_forgotten" ) , "ok" );
      const words = { kind: this.kindWord( kind ) , channel: now.channel_title };
      if ( whole || !now.channel_title ) Dom.toast( Managed.words( whole ? "mixes.kind_said_channel" : "mixes.kind_said" , words ) , "ok" );
      else Dom.toast( Managed.words( "mixes.kind_said" , words ) , "ok" , { text: Managed.words( "mixes.kind_whole" , words ) , run: () => this.setKind( video , kind , true ) } );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },
};

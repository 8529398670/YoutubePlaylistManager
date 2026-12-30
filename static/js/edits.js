// Changing YouTube from a screen. Every change is an edit in the server's
// queue: it is made in the background, listed on the Edits screen, and can be
// undone there. This file is that screen, and what the other screens share:
// saying an edit has started, showing a plan before a big one, choosing a
// playlist, and ticking rows.
const Edits = {
  // The edits whose changes are folded out, by id.
  open: new Set(),
  // The playlist chosen last, offered first the next time.
  chosen: null,

  init() {
    Dom.show( Dom.get( "edits-panel" ) , true );
    Changes.watch( "youtube" , { screen: "edits" , refresh: () => this.refresh() } );
  },

  // YouTube's reason in plain words, or as it came.
  why( reason ) {
    const known = I18n.get( "edits.why_" + reason );
    if ( known ) return known;
    return /^[A-Za-z]+$/.test( reason ) ? Managed.words( "edits.why_other" , { reason: reason } ) : reason;
  },

  failed( error ) {
    const said = /^YouTube answered \d+: (\w+)$/.exec( error.message );
    App.showError( said ? this.why( said[ 1 ] ) : error.message );
  },

  said( reply ) {
    if ( !reply.edit ) {
      Dom.toast( I18n.get( "edits.nothing" ) , "ok" );
      return;
    }
    Dom.toast( I18n.get( "edits.started" ) , "ok" , { text: I18n.get( "edits.show" ) , run: () => Nav.show( "edits" ) } );
  },

  // Asks for one change. Answers whether it was accepted.
  async run( work ) {
    try {
      this.said( await work() );
      return true;
    } catch ( error ) {
      this.failed( error );
      return false;
    }
  },

  // The same from a form: save answers the server's reply.
  async form( options ) {
    const reply = await Dom.form( options );
    if ( reply ) this.said( reply );
    return Boolean( reply );
  },

  // A change of many videos: its form, then what it would do, then doing it.
  // send gets the form's values with preview or plan added.
  async planned( options ) {
    let asked = null;
    const reply = await Dom.form( {
      title: options.title,
      fields: options.fields,
      submit: I18n.get( "edits.preview_button" ),
      save: ( values ) => {
        asked = values;
        return options.send( { ...values , preview: true } );
      },
    } );
    if ( !reply ) return false;
    if ( reply.plan.total === 0 ) {
      Dom.toast( I18n.get( "edits.nothing" ) , "ok" );
      return false;
    }
    return this.form( {
      title: options.title,
      submit: I18n.get( "edits.confirm_button" ),
      fields: [ { name: "shown" , type: "static" , element: this.planView( reply.plan ) } ],
      save: () => options.send( { ...asked , plan: reply.plan.name } ),
    } );
  },

  planView( plan ) {
    const facts = [ Managed.words( "edits.plan_facts" , { count: Videos.count( plan.total ) , units: Videos.count( plan.units ) , left: Videos.count( plan.units_left ) } ) ];
    if ( plan.units > plan.units_left ) facts.push( I18n.get( "edits.plan_days" ) );
    const more = plan.total - plan.changes.length;
    return Dom.el( "div" , { children: [
      Dom.el( "p" , { text: facts.join( " " ) } ),
      Dom.el( "ul" , { class: "list-unstyled small form-checks-long mb-0" , attrs: { tabindex: "0" } , children: plan.changes.map( ( change ) => this.changeItem( change ) ) } ),
      ...( more > 0 ? [ Dom.el( "p" , { class: "small text-body-secondary mt-2 mb-0" , text: Managed.words( "edits.more" , { count: Videos.count( more ) } ) } ) ] : [] ),
    ] } );
  },

  changeItem( change ) {
    const title = change.video_id
      ? Dom.el( "a" , { text: change.title , attrs: { href: Videos.url( change.video_id ) , target: "_blank" , rel: "noopener noreferrer" } } )
      : Dom.el( "span" , { text: change.title } );
    const notes = [];
    if ( change.video_id && change.playlist ) notes.push( change.playlist );
    if ( change.why ) notes.push( I18n.get( "edits.tidy_" + change.why ) );
    if ( change.state === "same" ) notes.push( I18n.get( "edits.state_same" ) );
    if ( change.error ) notes.push( this.why( change.error ) );
    return Dom.el( "li" , { class: "mb-1" , children: [
      Dom.el( "span" , { text: I18n.get( "edits.do_" + change.do ) + " " } ),
      title,
      Dom.el( "span" , { class: "text-body-secondary" , text: notes.map( ( note ) => " · " + note ).join( "" ) } ),
    ] } );
  },

  // -- the screen --------------------------------------------------------------

  async refresh() {
    await Pager.load( "edits-table" , "edits" , ( offset ) => Api.edits( offset ) ,
      ( edit ) => Dom.get( "edits-table" ).querySelector( "tbody" ).appendChild( this.row( edit ) ) );
  },

  facts( edit ) {
    const facts = [ Managed.words( "edits.made" , { made: Videos.count( edit.made ) , count: Videos.count( edit.total ) } ) ];
    if ( edit.left ) facts.push( Managed.words( "edits.left" , { count: Videos.count( edit.left ) } ) );
    if ( edit.refused ) facts.push( Managed.words( "edits.refused" , { count: Videos.count( edit.refused ) } ) );
    return facts.join( " " );
  },

  row( edit ) {
    const more = edit.total - edit.changes.length;
    const details = Dom.el( "details" , { children: [
      Dom.el( "summary" , { text: this.facts( edit ) } ),
      Dom.el( "ul" , { class: "list-unstyled small mt-2 mb-0" , children: [
        ...edit.changes.map( ( change ) => this.changeItem( change ) ),
        ...( more > 0 ? [ Dom.el( "li" , { text: Managed.words( "edits.more" , { count: Videos.count( more ) } ) } ) ] : [] ),
      ] } ),
    ] } );
    details.open = this.open.has( edit.id );
    details.addEventListener( "toggle" , () => {
      if ( details.open ) this.open.add( edit.id );
      else this.open.delete( edit.id );
    } );
    const problem = edit.error ? [ Dom.el( "div" , { class: "small" , text: this.why( edit.error ) } ) ] : [];
    if ( edit.retry_at && edit.state === "waiting" ) problem.push( Dom.el( "div" , { class: "small text-body-secondary" , text: Managed.words( "edits.goes_on" , { when: Managed.clock( edit.retry_at ) } ) } ) );
    return Dom.el( "tr" , { attrs: { "data-key": edit.id } , children: [
      Dom.el( "td" , { children: [ Dom.el( "strong" , { text: [ I18n.get( "edits.kind_" + edit.kind ) , edit.about ].filter( Boolean ).join( ": " ) } ) , details , ...problem ] } ),
      Dom.el( "td" , { children: [ this.badge( edit ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( edit.at ) ] } ),
      Dom.el( "td" , { class: "text-nowrap text-end" , children: this.controls( edit ) } ),
    ] } );
  },

  badge( edit ) {
    if ( edit.undone_by ) return Dom.badge( I18n.get( "edits.state_undone" ) );
    const tones = { waiting: "info" , done: "success" , stopped: "warning" };
    return Dom.badge( I18n.get( edit.stopping ? "edits.state_stopping" : "edits.state_" + edit.state ) , tones[ edit.state ] );
  },

  controls( edit ) {
    const button = ( key , press ) => Dom.el( "button" , { class: "btn btn-sm btn-outline-secondary" , text: I18n.get( key ) , attrs: { type: "button" , "data-write": "" } , on: { click: press } } );
    if ( edit.state === "waiting" && !edit.stopping ) return [ button( "edits.stop" , () => this.stop( edit ) ) ];
    return edit.can_undo ? [ button( "edits.undo" , () => this.undo( edit ) ) ] : [];
  },

  async stop( edit ) {
    try {
      await Api.stopEdit( edit.id );
      await this.refresh();
    } catch ( error ) {
      this.failed( error );
    }
  },

  async undo( edit ) {
    const asks = { delete: "edits.undo_delete_confirm" , create: "edits.undo_create_confirm" };
    if ( !await Dom.confirm( I18n.get( asks[ edit.kind ] || "edits.undo_confirm" ) ) ) return;
    if ( await this.run( () => Api.undoEdit( edit.id ) ) ) await this.refresh();
  },

  // -- choosing a playlist -----------------------------------------------------

  async playlists() {
    const found = [];
    let offset = 0;
    while ( offset !== null && offset !== undefined ) {
      const page = await Api.playlists( offset );
      found.push( ...page.playlists );
      offset = page.next;
    }
    return found;
  },

  // The fields that name one of the playlists or a new one.
  targetFields( playlists , label = "edits.to" ) {
    const options = playlists.map( ( each ) => ( { value: each.id , label: each.title } ) ).concat( { value: "" , label: I18n.get( "edits.new_playlist" ) } );
    return [
      { name: "to" , type: "select" , label: I18n.get( label ) , options: options , value: options.some( ( each ) => each.value === this.chosen ) ? this.chosen : options[ 0 ].value },
      { name: "new_title" , label: I18n.get( "edits.new_title" ) , help: I18n.get( "edits.new_title_help" ) , maxLength: 150 },
    ];
  },

  // A title typed next to a playlist means nothing, so it is not sent.
  target( values ) {
    this.chosen = values.to;
    if ( !values.to && !values.new_title ) throw new Error( I18n.get( "edits.title_needed" ) );
    return { to: values.to , new_title: values.to ? "" : values.new_title };
  },

  async addToPlaylist( videos ) {
    let playlists;
    try {
      playlists = await this.playlists();
    } catch ( error ) {
      this.failed( error );
      return false;
    }
    return this.form( {
      title: Managed.words( "edits.add_heading" , { count: Videos.count( videos.length ) } ),
      submit: I18n.get( "edits.add_button" ),
      fields: [ ...this.targetFields( playlists ) , { name: "top" , type: "checkbox" , label: I18n.get( "edits.top" ) } ],
      save: ( values ) => {
        const target = this.target( values );
        return target.to ? Api.addVideos( target.to , videos , values.top ) : Api.createPlaylist( { title: target.new_title , videos: videos } );
      },
    } );
  },

  // Buttons for a video's row menu, on any list of videos.
  videoButtons( video , liked ) {
    const button = ( key , press ) => Dom.el( "button" , { class: "btn btn-sm btn-outline-secondary" , text: I18n.get( key ) , attrs: { type: "button" , "data-write": "" , "data-key": key } , on: { click: press } } );
    return [
      button( "lists.add_to" , () => Lists.addTo( [ video ] ) ),
      button( "edits.add_to" , () => this.addToPlaylist( [ video.id ] ) ),
      button( liked ? "edits.unlike" : "edits.like" , () => this.run( () => Api.rateVideos( [ video.id ] , liked ? "none" : "like" , video.title ) ) ),
    ];
  },
};

// Rows that can be ticked, and the bar that acts on them. The bar shows while
// anything is ticked: its .pick-count is filled in here, and a .pick-clear
// button unticks everything.
//
//   Picks.make( "videos-table" , "videos-picked" , () => every key there is )
//
// What is ticked is kept by key, so it outlives a redraw and "Load more".
const Picks = {
  make( table , bar , everything ) {
    const element = Dom.get( table );
    const holder = Dom.get( bar );
    const chosen = new Set();
    let last = null;
    const boxes = () => Dom.all( "tbody .pick-box" , element );
    const top = Dom.el( "input" , { class: "form-check-input" , attrs: { type: "checkbox" , "aria-label": I18n.get( "edits.pick_all" ) } } );
    element.querySelector( "thead tr" ).prepend( Dom.el( "th" , { class: "pick-cell" , attrs: { scope: "col" , "data-write": "" } , children: [ top ] } ) );

    const paint = () => {
      boxes().forEach( ( box ) => { box.checked = chosen.has( box.value ); } );
      top.checked = chosen.size > 0;
      Dom.show( holder , chosen.size > 0 );
      Dom.text( holder.querySelector( ".pick-count" ) , Managed.words( "edits.picked" , { count: Videos.count( chosen.size ) } ) );
    };
    const clear = () => {
      chosen.clear();
      last = null;
      paint();
    };
    top.addEventListener( "change" , async () => {
      if ( !top.checked ) return clear();
      top.disabled = true;
      try {
        ( await everything() ).forEach( ( key ) => chosen.add( key ) );
      } catch ( error ) {
        Edits.failed( error );
      } finally {
        top.disabled = false;
        paint();
      }
    } );
    Dom.onPress( holder.querySelector( ".pick-clear" ) , clear );

    // The first cell of a row. Shift takes everything from the last one ticked.
    const cell = ( key , label , ...before ) => {
      const box = Dom.el( "input" , { class: "form-check-input pick-box" , attrs: { type: "checkbox" , value: key , "aria-label": Managed.words( "edits.pick" , { title: label } ) } } );
      box.checked = chosen.has( key );
      box.addEventListener( "click" , ( event ) => {
        const all = boxes().map( ( each ) => each.value );
        const from = event.shiftKey && last !== null ? all.indexOf( last ) : -1;
        const to = all.indexOf( key );
        const run = from < 0 ? [ key ] : all.slice( Math.min( from , to ) , Math.max( from , to ) + 1 );
        run.forEach( ( each ) => box.checked ? chosen.add( each ) : chosen.delete( each ) );
        last = key;
        paint();
      } );
      return Dom.el( "td" , { class: "pick-cell" , attrs: { "data-write": "" } , children: [ ...before , box ] } );
    };
    return { cell , clear , paint , keys: () => Array.from( chosen ) , has: ( key ) => chosen.has( key ) , any: () => chosen.size > 0 };
  },

  // Every item of a paged list, for "tick all".
  async all( field , fetchPage ) {
    const found = [];
    let offset = 0;
    while ( offset !== null && offset !== undefined ) {
      const page = await fetchPage( offset );
      found.push( ...page[ field ] );
      offset = page.next;
    }
    return found;
  },
};

// Dragging a table's rows to reorder them. Each row has data-entry. Answers a
// function that makes the handle for a row's first cell.
//
//   const grip = Drag.make( "list-table" , picks , ( moving , after ) => ... );
//
// A ticked row takes the other ticked ones along. after is the entry they go
// below, "" for the top.
const Drag = {
  make( table , picks , moved ) {
    const element = Dom.get( table );
    const body = element.querySelector( "tbody" );
    let dragged = null;

    const mark = ( row , under ) => {
      Dom.all( ".drop-over, .drop-under" , element ).forEach( ( each ) => each.classList.remove( "drop-over" , "drop-under" ) );
      if ( row ) row.classList.add( under ? "drop-under" : "drop-over" );
    };
    const spot = ( event ) => {
      const row = dragged ? event.target.closest( "tr[data-entry]" ) : null;
      if ( !row ) return null;
      event.preventDefault();
      const box = row.getBoundingClientRect();
      return { row: row , under: event.clientY > box.top + box.height / 2 };
    };
    body.addEventListener( "dragover" , ( event ) => {
      const found = spot( event );
      if ( found ) mark( found.row , found.under );
    } );
    body.addEventListener( "drop" , ( event ) => {
      const found = spot( event );
      if ( !found ) return;
      const moving = picks.has( dragged ) ? picks.keys() : [ dragged ];
      const rows = Dom.all( "tr[data-entry]" , body ).map( ( row ) => row.dataset.entry );
      let at = rows.indexOf( found.row.dataset.entry ) - ( found.under ? 0 : 1 );
      // Dropped next to one that moves as well: the nearest above that stays.
      while ( at >= 0 && moving.includes( rows[ at ] ) ) at -= 1;
      mark( null );
      moved( moving , at >= 0 ? rows[ at ] : "" );
    } );

    return ( entry ) => {
      const grip = Dom.el( "span" , { class: "row-grip" , attrs: { draggable: "true" , title: I18n.get( "tools.drag" ) , "aria-hidden": "true" } , children: [ Dom.el( "i" , { class: "bi bi-grip-vertical" } ) ] } );
      grip.addEventListener( "dragstart" , ( event ) => {
        dragged = entry;
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData( "text/plain" , "" );
        event.dataTransfer.setDragImage( grip.closest( "tr" ) , 0 , 0 );
      } );
      grip.addEventListener( "dragend" , () => {
        dragged = null;
        mark( null );
      } );
      return grip;
    };
  },
};

// A picture chosen from the computer, cropped to a shape and made small enough
// to send: base64 of a JPEG, without the data: in front.
const Pictures = {
  largest: 990000,

  async read( file , width , height ) {
    if ( !file ) throw new Error( I18n.get( "edits.picture_missing" ) );
    let image;
    try {
      image = await createImageBitmap( file );
    } catch ( error ) {
      throw new Error( I18n.get( "edits.picture_unreadable" ) );
    }
    const scale = Math.max( width / image.width , height / image.height );
    const canvas = Dom.el( "canvas" );
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext( "2d" );
    context.fillStyle = "#fff";
    context.fillRect( 0 , 0 , width , height );
    context.drawImage( image , ( width - image.width * scale ) / 2 , ( height - image.height * scale ) / 2 , image.width * scale , image.height * scale );
    for ( const quality of [ 0.92 , 0.85 , 0.75 , 0.6 , 0.4 ] ) {
      const data = canvas.toDataURL( "image/jpeg" , quality ).split( "," )[ 1 ];
      if ( data.length <= this.largest ) return data;
    }
    throw new Error( I18n.get( "edits.picture_unreadable" ) );
  },
};

// A managed playlist: the cards on its page (switch, status, rules, preview
// and log), and how a reason and a refresh are worded, which the Today screen
// uses too.
const Managed = {
  // The playlist showing, as the server has it; null when it is not managed.
  now: null,
  // The playlist showing: its id once it is known, and before that its address.
  name: null,
  // Whether the preview is open, and what it last said.
  previewing: false,
  shown: null,
  // The refreshes whose changes are folded out, by id.
  open: new Set(),

  init() {
    Dom.onPress( Dom.get( "managed-start" ) , () => this.start() );
    Dom.onPress( Dom.get( "managed-stop" ) , () => this.stop() );
    Dom.onPress( Dom.get( "managed-main" ) , () => this.act( () => Api.setManagedRules( this.name , { main: true } ) ) );
    Dom.onPress( Dom.get( "managed-refresh" ) , () => this.act( () => Api.refreshManaged( this.name ) ) );
    Dom.onPress( Dom.get( "managed-rules" ) , () => this.editRules() );
    Dom.onPress( Dom.get( "managed-preview" ) , () => this.togglePreview() );
    Dom.onPress( Dom.get( "managed-approve" ) , () => this.approve() );
  },

  // Runs one change and draws the page again, or says why it was refused.
  async act( change ) {
    try {
      await change();
      await Library.refreshPlaylist();
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  words( key , values ) {
    return Object.entries( values || {} ).reduce( ( text , [ name , value ] ) => text.replace( "{" + name + "}" , () => String( value ) ) , I18n.get( key ) );
  },

  // Left out when zero, so a reason is worded with the zeros put back.
  reason( reason ) {
    const why = this.words( "managed.reason_" + reason.code , { percent: 0 , days: 0 , plays: 0 , finishes: 0 , ...reason } );
    return reason.trend ? why + ". " + I18n.get( "managed.trend_" + reason.trend ) : why;
  },

  clock( value ) {
    return new Date( value ).toLocaleString( undefined , { weekday: "long" , hour: "numeric" , minute: "2-digit" } );
  },

  // Another playlist is about to show.
  leave( address ) {
    this.now = null;
    this.name = address;
    this.previewing = false;
    this.shown = null;
    Dom.show( Dom.get( "managed-card" ) , false );
    Dom.show( Dom.get( "managed-preview-card" ) , false );
    Dom.show( Dom.get( "managed-log-card" ) , false );
  },

  // Before the videos are drawn, so each row knows whether it can be pinned.
  take( managed ) {
    this.now = managed && managed.on ? managed : null;
  },

  waits() {
    return Boolean( this.now ) && ( !this.now.approved || this.now.waiting !== "" );
  },

  async paint( id ) {
    this.name = id;
    const now = this.now;
    Dom.show( Dom.get( "managed-card" ) , true );
    Dom.show( Dom.get( "managed-off" ) , !now );
    Dom.show( Dom.get( "managed-on" ) , Boolean( now ) );
    if ( now ) this.paintStatus( now );
    if ( this.waits() ) this.previewing = true;
    if ( !now ) this.previewing = false;
    await Promise.all( [ this.paintPreview() , this.paintLog() ] );
  },

  paintStatus( now ) {
    const lines = [];
    if ( now.busy ) lines.push( I18n.get( "managed.busy" ) );
    else if ( !this.waits() && now.refresh_at ) lines.push( this.words( "managed.next" , { when: this.clock( now.refresh_at ) } ) );
    if ( now.refreshed_at ) lines.push( this.words( "managed.last" , { when: Dom.ago( new Date( now.refreshed_at ) ) } ) );
    if ( now.main ) lines.push( I18n.get( "managed.is_main" ) );
    Dom.text( Dom.get( "managed-status" ) , lines.join( " " ) );
    Dom.text( Dom.get( "managed-summary" ) , this.summary( now.rules ) );
    const notes = [];
    if ( now.error ) notes.push( this.note( this.words( "managed.error" , { error: now.error } ) , "danger" ) );
    if ( !now.busy && this.waits() ) notes.push( this.note( I18n.get( now.approved ? "managed.waiting_many" : "managed.waiting_first" ) , "warning" ) );
    if ( !now.history_fresh && now.rules.removals && now.rules.left_days > 0 ) notes.push( this.note( I18n.get( "managed.history_old" ) , "warning" ) );
    if ( now.sorted_by_youtube ) notes.push( this.note( I18n.get( "managed.sorted_by_youtube" ) , "secondary" ) );
    Dom.swap( Dom.get( "managed-notes" ) , ...notes );
    Dom.show( Dom.get( "managed-refresh" ) , !this.waits() );
    // Open anyway while it waits to be approved.
    Dom.show( Dom.get( "managed-preview" ) , !this.waits() );
    Dom.get( "managed-refresh" ).disabled = now.busy;
    Dom.show( Dom.get( "managed-main" ) , !now.main );
  },

  note( text , tone ) {
    return Dom.el( "p" , { class: "alert alert-" + tone + " mt-3 mb-0" , text: text } );
  },

  summary( rules ) {
    const parts = [];
    if ( !rules.removals ) parts.push( I18n.get( "managed.sum_keeps" ) );
    else if ( rules.left_days > 0 ) parts.push( this.words( "managed.sum_removes_left" , { percent: rules.finished , days: rules.left_days } ) );
    else parts.push( this.words( "managed.sum_removes" , { percent: rules.finished } ) );
    if ( rules.subscriptions && rules.adds > 0 ) parts.push( this.words( "managed.sum_adds" , { count: rules.adds , each: rules.per_channel } ) );
    else parts.push( I18n.get( "managed.sum_adds_none" ) );
    return parts.join( " " );
  },

  start() {
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
    return this.act( () => Api.switchManaged( this.name , true , zone ) );
  },

  async stop() {
    const name = this.name;
    const zone = this.now.rules.timezone;
    if ( !await Dom.confirm( I18n.get( "managed.stop_confirm" ) ) ) return;
    await this.act( () => Api.switchManaged( name , false , zone ) );
  },

  // Every subscription, for choosing channels.
  async channels() {
    const found = [];
    let offset = 0;
    while ( offset !== null && offset !== undefined ) {
      const page = await Api.subscriptions( offset , { sort: "title" , dir: "asc" } );
      found.push( ...page.subscriptions );
      offset = page.next;
    }
    return found.map( ( channel ) => ( { value: channel.channel_id , label: channel.title } ) );
  },

  async editRules() {
    const rules = this.now.rules;
    const name = this.name;
    let channels;
    try {
      channels = await this.channels();
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    // A channel no longer subscribed to stays in the rules unless unticked.
    rules.channels.filter( ( id ) => !channels.some( ( each ) => each.value === id ) ).forEach( ( id ) => channels.push( { value: id , label: id } ) );
    const zones = typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf( "timeZone" ) : [];
    if ( !zones.includes( rules.timezone ) ) zones.unshift( rules.timezone );
    const field = ( key , type , value , more ) => ( { name: key , type: type , value: value , label: I18n.get( "managed.rule_" + key ) , help: I18n.get( "managed.rule_" + key + "_help" ) , ...more } );
    const saved = await Dom.form( {
      title: I18n.get( "managed.rules_heading" ),
      fields: [
        field( "at" , "time" , rules.at , { required: true } ),
        field( "timezone" , "select" , rules.timezone , { options: zones.map( ( zone ) => ( { value: zone , label: zone.replace( /_/g , " " ) } ) ) } ),
        field( "removals" , "checkbox" , rules.removals ),
        field( "finished" , "number" , rules.finished , { required: true , min: 10 , max: 100 } ),
        field( "left_days" , "number" , rules.left_days , { required: true , min: 0 , max: 365 } ),
        field( "subscriptions" , "checkbox" , rules.subscriptions ),
        field( "adds" , "number" , rules.adds , { required: true , min: 0 , max: 50 } ),
        field( "per_channel" , "number" , rules.per_channel , { required: true , min: 1 , max: 50 } ),
        field( "picky" , "checkbox" , rules.picky ),
        field( "homepage" , "checkbox" , rules.homepage ),
        field( "shortest" , "number" , rules.shortest / 60 || null , { min: 0 , max: 1000 } ),
        field( "longest" , "number" , rules.longest / 60 || null , { min: 0 , max: 1000 } ),
        field( "words" , "text" , rules.words.join( ", " ) , { maxLength: 1000 } ),
        field( "channels" , "checks" , rules.channels , { options: channels , long: true } ),
      ],
      save: ( values ) => Api.setManagedRules( name , {
        ...values,
        at: values.at.slice( 0 , 5 ),
        shortest: Math.round( ( values.shortest || 0 ) * 60 ),
        longest: Math.round( ( values.longest || 0 ) * 60 ),
        words: values.words.split( "," ).map( ( word ) => word.trim() ).filter( Boolean ),
      } ),
    } );
    if ( saved ) await Library.refreshPlaylist();
  },

  async togglePreview() {
    this.previewing = !this.previewing;
    await this.paintPreview();
    if ( this.previewing ) Dom.reveal( Dom.get( "managed-preview-card" ) );
  },

  async paintPreview() {
    const card = Dom.get( "managed-preview-card" );
    // While a refresh runs, what it would do is what it is doing.
    if ( !this.previewing || !this.now || this.now.busy ) {
      Dom.show( card , false );
      return;
    }
    const name = this.name;
    let plan;
    try {
      plan = await Api.previewManaged( name );
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    if ( name !== this.name || !this.now ) return;
    this.shown = plan;
    Dom.text( Dom.get( "managed-preview-facts" ) , this.words( "managed.preview_facts" , {
      remove: plan.remove.length.toLocaleString() , add: plan.add.length.toLocaleString() ,
      before: plan.count.toLocaleString() , after: ( plan.count - plan.remove.length + plan.add.length ).toLocaleString() ,
    } ) );
    const held = Dom.get( "managed-preview-held" );
    Dom.show( held , plan.held > 0 );
    Dom.text( held , this.words( "managed.preview_held" , { count: plan.held } ) );
    this.fill( "managed-remove-table" , plan.remove );
    this.fill( "managed-add-table" , plan.add );
    Dom.show( Dom.get( "managed-approve" ) , this.waits() );
    Dom.show( card , true );
  },

  fill( table , videos ) {
    const element = Dom.get( table );
    Dom.swap( element.querySelector( "tbody" ) , ...videos.map( ( video ) => Dom.el( "tr" , { attrs: { "data-key": video.id } , children: [
      Dom.el( "td" , { children: [ Menu.beside( Videos.cell( { ...video , kind: "video" } , video.channel_title , true ) ) ] } ),
      Dom.el( "td" , { text: this.reason( video.reason ) } ),
    ] } ) ) );
    if ( videos.length === 0 ) Pager.empty( element );
    Pager.label( table );
  },

  // Only what is on the screen is approved: a video that became due since
  // stays until the next refresh.
  async approve() {
    // The playlist asked about, even if another is showing by the answer.
    const name = this.name;
    const videos = this.shown.remove.map( ( video ) => video.id );
    if ( !await Dom.confirm( this.words( "managed.approve_confirm" , { remove: videos.length , add: this.shown.add.length } ) ) ) return;
    this.previewing = false;
    await this.act( () => Api.approveManaged( name , videos ) );
  },

  async paintLog() {
    const card = Dom.get( "managed-log-card" );
    const name = this.name;
    const page = await Pager.load( "managed-log-table" , "runs" , ( offset ) => Api.managedLog( name , offset ) ,
      ( run ) => Dom.get( "managed-log-table" ).querySelector( "tbody" ).appendChild( this.runRow( run , false , () => Library.refreshPlaylist() ) ) );
    if ( page && name === this.name ) Dom.show( card , Boolean( this.now ) || page.total > 0 );
  },

  pin( video ) {
    const pinned = this.now.pinned.includes( video.id );
    const label = I18n.get( pinned ? "managed.unpin" : "managed.pin" );
    return Dom.el( "button" , {
      class: "btn btn-sm " + ( pinned ? "btn-primary" : "btn-outline-secondary" ),
      attrs: { type: "button" , title: label , "aria-label": label + ": " + video.title , "aria-pressed": String( pinned ) , "data-write": "" },
      children: [ Dom.el( "i" , { class: "bi " + ( pinned ? "bi-pin-angle-fill" : "bi-pin-angle" ) , attrs: { "aria-hidden": "true" } } ) ],
      on: { click: () => this.act( () => Api.pinVideo( this.name , video.id , !pinned ) ) },
    } );
  },

  // One refresh as a table row: what it did, its changes folded away, and
  // Undo. named says which playlist, for a list of several.
  runRow( run , named , refresh ) {
    const made = run.changes.filter( ( change ) => !change.error );
    const count = ( kind ) => made.filter( ( change ) => change.do === kind ).length;
    const facts = [];
    if ( count( "remove" ) ) facts.push( this.words( "managed.run_removed" , { count: count( "remove" ) } ) );
    if ( count( "add" ) ) facts.push( this.words( "managed.run_added" , { count: count( "add" ) } ) );
    if ( run.changes.length > made.length ) facts.push( this.words( "managed.run_refused" , { count: run.changes.length - made.length } ) );
    if ( run.left ) facts.push( this.words( "managed.run_left" , { count: run.left } ) );
    const details = Dom.el( "details" , { children: [
      Dom.el( "summary" , { text: facts.join( " " ) } ),
      Dom.el( "ul" , { class: "list-unstyled small mt-2 mb-0" , children: run.changes.map( ( change ) => this.changeItem( change ) ) } ),
    ] } );
    details.open = this.open.has( run.id );
    details.addEventListener( "toggle" , () => {
      if ( details.open ) this.open.add( run.id );
      else this.open.delete( run.id );
    } );
    const under = [ I18n.get( "managed.run_" + run.kind ) , named ? run.playlist_title : "" ].filter( Boolean ).join( " · " );
    return Dom.el( "tr" , { attrs: { "data-key": run.id } , children: [
      Dom.el( "td" , { children: [ details , Dom.el( "div" , { class: "small text-body-secondary" , text: under } ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( run.at ) ] } ),
      Dom.el( "td" , { class: "text-nowrap text-end" , children: [ this.undoControl( run , made.length > 0 , refresh ) ] } ),
    ] } );
  },

  changeItem( change ) {
    const why = change.error || this.reason( change.reason );
    return Dom.el( "li" , { class: "mb-1" , children: [
      Dom.el( "span" , { text: I18n.get( "managed.did_" + change.do ) + " " } ),
      Dom.el( "a" , { text: change.title , attrs: { href: Videos.url( change.video_id ) , target: "_blank" , rel: "noopener noreferrer" } } ),
      Dom.el( "span" , { class: "text-body-secondary" , text: " · " + why + ( change.undone || change.lost ? " · " + I18n.get( change.lost ? "managed.lost" : "managed.undone" ) : "" ) } ),
    ] } );
  },

  undoControl( run , made , refresh ) {
    if ( run.undone_at ) return Dom.badge( I18n.get( "managed.undone" ) );
    if ( run.undoing ) return Dom.badge( I18n.get( "managed.undoing" ) );
    if ( !made ) return Dom.el( "span" );
    return Dom.el( "button" , {
      class: "btn btn-sm btn-outline-secondary",
      text: I18n.get( "managed.undo" ),
      attrs: { type: "button" , "data-write": "" },
      on: { click: async () => {
        if ( !await Dom.confirm( I18n.get( "managed.undo_confirm" ) ) ) return;
        try {
          await Api.undoManaged( run.playlist_id , run.id );
          await refresh();
        } catch ( error ) {
          App.showError( error.message );
        }
      } },
    } );
  },
};

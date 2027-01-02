// The two screens with the bad words (app/censor/lists.py): the owner's, for
// every instance (/owner/censor, the control session's alone), and everybody's
// own (/bad-words). They are one thing with two places to save. A person has the
// owner's words, and the owner those that come with the app (config/censor.yaml),
// and only what is changed is kept.
//
// A Modal token is typed here once. The server keeps it encrypted and never
// sends it back.
class CensorPlace {
  constructor( options ) {
    // prefix: of the ids in index.html. person: whether it is somebody's own.
    Object.assign( this , options );
    this.now = null;
    this.looking = "";
  }

  init() {
    Dom.show( Dom.get( this.prefix + "-panel" ) , true );
    this.build();
    window.addEventListener( "nav" , () => { if ( Nav.current() === this.screen ) this.refresh(); } );
    return Nav.current() === this.screen ? this.refresh() : undefined;
  }

  word( name , values ) { return Managed.words( "censor." + name , values || {} ); }

  async run( work , quiet ) {
    try {
      this.now = await work();
      this.paint();
      if ( !quiet ) Dom.toast( I18n.get( "ui.saved" ) , "ok" );
      return true;
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      if ( !quiet ) this.refresh();
      return false;
    }
  }

  refresh() { return this.run( this.load , true ); }
  save( values ) { return this.run( () => this.set( values ) ); }

  // ---- The parts of the screen ----

  card( heading , about , children ) {
    return Dom.el( "section" , { class: "card" , attrs: { "data-no-track": "" } , children: [ Dom.el( "div" , { class: "card-body" , children: [
      Dom.el( "h3" , { class: "card-title" , text: this.word( heading ) } ),
      ...( about ? [ Dom.el( "p" , { class: "text-body-secondary" , text: this.word( about ) } ) ] : [] ),
      ...children,
    ] } ) ] } );
  }

  labeled( name , control , help ) {
    control.id = this.prefix + "-" + name;
    const about = help ? Dom.el( "div" , { class: "form-text" , text: this.word( help ) , attrs: { id: control.id + "-help" } } ) : null;
    if ( about ) control.setAttribute( "aria-describedby" , about.id );
    return Dom.el( "div" , { class: "mb-3" , children: [ Dom.el( "label" , { class: "form-label" , text: this.word( name ) , attrs: { for: control.id } } ) , control , ...( about ? [ about ] : [] ) ] } );
  }

  select( change ) { return Dom.el( "select" , { class: "form-select" , attrs: { "data-write": "" } , on: { change: ( event ) => change( event.target.value ) } } ); }

  check( name , label , change ) {
    const id = this.prefix + "-" + name;
    const input = Dom.el( "input" , { class: "form-check-input" , attrs: { type: "checkbox" , id: id , "data-write": "" } , on: { change: () => change( input.checked ) } } );
    return { input: input , element: Dom.el( "div" , { class: "form-check mb-2" , children: [ input , Dom.el( "label" , { class: "form-check-label" , attrs: { for: id } , children: [ label ] } ) ] } ) };
  }

  button( key , run , look ) { return Dom.el( "button" , { class: "btn " + ( look || "btn-outline-secondary" ) , text: this.word( key ) , attrs: { type: "button" , "data-write": "" } , on: { click: run } } ); }

  build() {
    this.groups = Dom.el( "div" , { class: "mb-3" } );
    this.sound = this.select( ( value ) => this.save( { sound: value } ) );
    this.voice = this.select( ( value ) => this.save( { voice: value } ) );
    this.search = Dom.el( "input" , { class: "form-control" , attrs: { type: "search" , autocomplete: "off" , spellcheck: "false" } , on: { input: () => { this.looking = this.search.value.trim().toLowerCase(); this.paintWords(); } } } );
    this.words = Dom.el( "div" );
    this.add = Dom.el( "textarea" , { class: "form-control" , attrs: { rows: "4" , spellcheck: "false" , placeholder: this.word( "add_example" ) , "data-write": "" } } );
    this.allow = Dom.el( "textarea" , { class: "form-control" , attrs: { rows: "3" , spellcheck: "false" , placeholder: "Moby Dick" , "data-write": "" } } );
    this.modal = Dom.el( "div" );
    const col = ( child ) => Dom.el( "div" , { class: "col-sm-6" , children: [ child ] } );
    Dom.get( this.prefix + "-body" ).replaceChildren(
      this.card( "what" , this.person ? "what_mine" : "what_all" , [
        this.groups,
        Dom.el( "div" , { class: "row" , children: [ col( this.labeled( "sound" , this.sound ) ) , col( this.labeled( "voice" , this.voice ) ) ] } ),
      ] ),
      this.card( "own" , "" , [
        this.labeled( "add" , this.add , "add_help" ),
        this.labeled( "allow" , this.allow , "allow_help" ),
        this.button( "save_words" , ( event ) => Dom.busy( event.currentTarget , () => this.saveWords() ) , "btn-primary" ),
      ] ),
      this.card( "list" , "list_about" , [ this.labeled( "search" , this.search ) , this.words ] ),
      this.card( "modal" , "modal_about" , [ this.modal ] ),
    );
  }

  // ---- What they show ----

  // Empty: nothing of one's own, so the usual one.
  fill( select , values , now , usual , name ) {
    const label = ( value ) => this.word( name + "_" + value );
    select.replaceChildren( ...[ "" , ...values ].map( ( value ) => Dom.el( "option" , { text: value ? label( value ) : this.word( this.person ? "same_as" : "app_has" , { value: label( usual ) } ) , attrs: { value: value } } ) ) );
    select.value = now;
  }

  paint() {
    const now = this.now;
    this.groups.replaceChildren( ...now.groups.map( ( group ) => {
      const label = Dom.el( "span" , { children: [ Dom.el( "span" , { text: this.word( "group_" + group.name ) } ) , Dom.el( "span" , { class: "small text-body-secondary d-block" , text: this.word( "group_" + group.name + "_about" ) } ) ] } );
      const check = this.check( "group-" + group.name , label , ( on ) => this.save( { groups: Object.fromEntries( now.groups.map( ( each ) => [ each.name , each.name === group.name ? on : each.on , each.usual ] ).filter( ( [ , mine , usual ] ) => mine !== usual ) ) } ) );
      check.input.checked = group.on;
      return check.element;
    } ) );
    this.fill( this.sound , [ "voice" , "bleep" , "silence" ] , now.sound , now.usual_sound , "sound" );
    this.fill( this.voice , [ "woman" , "man" ] , now.voice , now.usual_voice , "voice" );
    if ( document.activeElement !== this.add ) this.add.value = now.add.map( ( each ) => each.words.join( ", " ) + ( each.instead ? " = " + each.instead : "" ) ).join( "\n" );
    if ( document.activeElement !== this.allow ) this.allow.value = now.allow.join( "\n" );
    this.paintWords();
    this.paintModal();
  }

  saveWords() {
    const lines = ( field ) => field.value.split( "\n" ).map( ( line ) => line.trim() ).filter( Boolean );
    const add = lines( this.add ).map( ( line ) => {
      const [ words , ...instead ] = line.split( "=" );
      return { words: words.split( "," ).map( ( each ) => each.trim() ).filter( Boolean ) , instead: instead.join( "=" ).trim() };
    } ).filter( ( each ) => each.words.length > 0 );
    return this.save( { add: add , allow: lines( this.allow ) } );
  }

  // ---- The list of words ----

  paintWords() {
    if ( !this.now ) return;
    const found = this.now.words.filter( ( each ) => each.words.toLowerCase().includes( this.looking ) );
    const shown = found.slice( 0 , CensorSettings.SHOWN );
    Dom.swap( this.words , ...shown.map( ( each ) => this.wordRow( each ) ) , ...( found.length > shown.length ? [ Dom.el( "p" , { class: "small text-body-secondary mb-0" , text: this.word( "list_more" , { count: Videos.count( found.length - shown.length ) } ) } ) ] : [] ) , ...( found.length === 0 ? [ Dom.el( "p" , { class: "mb-0" , text: this.word( "list_none" ) } ) ] : [] ) );
  }

  wordRow( each ) {
    const now = this.now;
    const check = Dom.el( "input" , { class: "form-check-input mt-0" , attrs: { type: "checkbox" , "aria-label": this.word( "censor_word" , { word: each.words } ) , "data-write": "" } } );
    check.checked = !now.off.includes( each.words );
    check.addEventListener( "change" , () => this.save( { off: check.checked ? now.off.filter( ( word ) => word !== each.words ) : [ ...now.off , each.words ] } ) );
    const own = Object.hasOwn( now.instead , each.words );
    const input = Dom.el( "input" , { class: "form-control form-control-sm" , attrs: { type: "text" , maxlength: "60" , autocomplete: "off" , placeholder: each.usual || this.word( "nothing" ) , "aria-label": this.word( "instead_of" , { word: each.words } ) , "data-write": "" } } );
    input.value = own ? now.instead[ each.words ] || "-" : "";
    input.addEventListener( "change" , () => {
      const instead = { ...now.instead };
      const typed = input.value.trim();
      if ( typed === "" ) delete instead[ each.words ];
      else instead[ each.words ] = typed === "-" ? "" : typed;
      return this.save( { instead: instead } );
    } );
    return Dom.el( "div" , { class: "censor-word" , children: [ check , Dom.el( "span" , { class: "text-break" , text: each.words } ) , input ] } );
  }

  // ---- Modal ----

  paintModal() {
    const now = this.now;
    const line = ( text , look ) => Dom.el( "p" , { class: look || "" , text: text } );
    const parts = [ line( this.word( now.modal_set ? "modal_set" : this.person && now.modal_shared ? "modal_shared" : "modal_not_set" ) ) ];
    if ( now.modal_error ) parts.push( line( this.word( "modal_failed" , { error: now.modal_error } ) , "text-danger text-break" ) );
    if ( this.person && !now.modal_set && now.modal_shared ) {
      parts.push( line( this.word( "modal_used" , { used: Videos.count( now.minutes_used ) , limit: Videos.count( now.minutes ) } ) , "small text-body-secondary" ) );
    }
    if ( this.person && ( now.modal_set || now.modal_shared ) ) {
      const use = this.check( "modal-use" , Dom.el( "span" , { text: this.word( "modal_use" ) } ) , ( on ) => this.save( { modal: on ? "" : "off" } ) );
      use.input.checked = now.modal !== "off";
      parts.push( use.element );
    }
    if ( !this.person ) {
      const share = this.check( "modal-share" , Dom.el( "span" , { text: this.word( "modal_share" ) } ) , ( on ) => this.save( { share: on } ) );
      share.input.checked = now.share;
      const minutes = Dom.el( "input" , { class: "form-control" , attrs: { type: "number" , min: "0" , max: "10000" , step: "10" , "data-write": "" } , on: { change: () => { if ( minutes.value !== "" && minutes.validity.valid ) this.save( { minutes: Number( minutes.value ) } ); } } } );
      minutes.value = now.minutes;
      parts.push( share.element , Dom.el( "div" , { class: "row" , children: [ Dom.el( "div" , { class: "col-sm-6" , children: [ this.labeled( "minutes" , minutes , "minutes_help" ) ] } ) ] } ) );
    }
    parts.push( Dom.el( "div" , { class: "d-flex flex-wrap gap-2" , children: [
      this.button( now.modal_set ? "modal_change" : "modal_enter" , () => this.enterToken() ),
      ...( now.modal_set ? [ this.button( "modal_forget" , () => this.forgetToken() , "btn-outline-danger" ) ] : [] ),
    ] } ) );
    Dom.swap( this.modal , ...parts );
  }

  async enterToken() {
    const done = await Dom.form( {
      title: this.word( "modal" ),
      fields: [
        { name: "id" , type: "text" , autocomplete: "off" , label: this.word( "modal_id" ) , help: this.word( "modal_id_help" ) , maxLength: 200 , placeholder: "ak-" , required: true },
        { name: "secret" , type: "password" , autocomplete: "off" , label: this.word( "modal_secret" ) , maxLength: 200 , placeholder: "as-" , required: true },
      ],
      save: async ( values ) => {
        this.now = await this.setModal( values.id , values.secret );
        this.paint();
      },
    } );
    // Nothing typed stays in the page.
    Dom.clear( Dom.get( "form-modal-fields" ) );
    if ( done ) Dom.toast( I18n.get( "ui.saved" ) , "ok" );
  }

  async forgetToken() {
    if ( await Dom.confirm( this.word( "modal_forget_confirm" ) ) ) await this.run( () => this.setModal( "" , "" ) );
  }
}

const CensorSettings = {
  // How many words are drawn at once. Typing finds the others.
  SHOWN: 30,

  init( me ) {
    if ( me.scope === "c" ) {
      if ( !me.is_owner ) return undefined;
      return new CensorPlace( {
        prefix: "censor-owner" , screen: "censor-setup" , person: false,
        load: () => Api.ownerCensor() , set: ( values ) => Api.setOwnerCensor( values ) , setModal: ( id , secret ) => Api.setOwnerCensorModal( id , secret ),
      } ).init();
    }
    if ( me.viewing ) return undefined;
    Dom.show( Dom.get( "censor-settings-link" ) , true );
    return new CensorPlace( {
      prefix: "censor-mine" , screen: "bad-words" , person: true,
      load: () => Api.censorSettings() , set: ( values ) => Api.setCensorSettings( values ) , setModal: ( id , secret ) => Api.setCensorModal( id , secret ),
    } ).init();
  },
};

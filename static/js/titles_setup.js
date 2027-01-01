// The owner's Real titles screen: the AI services that help find the title of
// a film or episode, how they are used, and the free helpers (film databases,
// YouTube comments, a web search). It covers every instance, so it is the
// control session's alone, like Notifications (app/routes/titles.py).
//
// A key is typed here once. The server keeps it encrypted and never sends it
// back, so an empty field means it stays as it is, and a field is emptied once
// it is sent.
const TitlesSetup = {
  AI: [ "claude" , "openai" , "gemini" , "muse" ],
  HELPERS: [ "tmdb" , "omdb" , "youtube" , "search" ],
  // The models a key can use, as its test listed them, by service.
  models: {},
  // What the server has, as it last answered.
  now: null,

  init( me ) {
    if ( me.scope !== "c" || !me.is_owner ) return;
    Dom.show( Dom.get( "titles-setup-panel" ) , true );
    Dom.onSubmit( Dom.get( "titles-owner-form" ) , () => this.save() );
    window.addEventListener( "nav" , () => { if ( Nav.current() === "titles-setup" ) this.refresh(); } );
  },

  word( name , values ) { return Managed.words( "titles." + name , values || {} ); },

  async refresh() {
    try {
      this.paint( await Api.ownerTitles() );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  // ---- How they are used ----

  paint( found ) {
    this.now = found;
    const form = Dom.get( "titles-owner-form" );
    if ( !form.contains( document.activeElement ) ) {
      [ "service" , "ai_when" , "format" , "per_day" , "steps" , "instructions" ].forEach( ( name ) => { Dom.get( "titles-owner-" + name ).value = found[ name ]; } );
    }
    Dom.text( Dom.get( "titles-owner-used" ) , this.word( "used_today" , { used: Videos.count( found.used_today ) , limit: Videos.count( found.per_day ) , read: Videos.count( found.tokens_read ) , wrote: Videos.count( found.tokens_written ) } ) );
    const keys = Object.fromEntries( found.keys.map( ( each ) => [ each.name , each ] ) );
    Dom.get( "titles-ai-services" ).replaceChildren( ...this.AI.map( ( name ) => this.service( keys[ name ] ) ) );
    Dom.get( "titles-helpers" ).replaceChildren( ...this.HELPERS.map( ( name ) => this.helper( keys[ name ] ) ) );
  },

  async save() {
    const number = ( name ) => Number( Dom.get( "titles-owner-" + name ).value );
    const value = ( name ) => Dom.get( "titles-owner-" + name ).value;
    try {
      this.paint( await Api.setOwnerTitles( {
        service: value( "service" ) , ai_when: value( "ai_when" ) , format: value( "format" ) ,
        per_day: number( "per_day" ) , steps: number( "steps" ) , instructions: value( "instructions" ).trim() ,
      } ) );
      Dom.toast( I18n.get( "ui.saved" ) , "ok" );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  // ---- Keys ----

  // A line with what it is, its state and its buttons. more goes under them.
  row( name , about , each , more , buttons ) {
    return Dom.el( "div" , { class: "d-flex flex-wrap align-items-start gap-2 mb-3" , children: [
      Dom.el( "div" , { class: "me-auto" , children: [
        Dom.el( "div" , { class: "fw-semibold" , text: this.word( "name_" + name ) } ),
        Dom.el( "div" , { class: "small text-body-secondary text-break" , text: [ about , this.word( each.is_set ? "key_set" : "key_not_set" ) ].filter( Boolean ).join( " " ) } ),
        ...( each.error ? [ Dom.el( "div" , { class: "small text-danger text-break" , text: this.word( "failed" , { error: each.error } ) } ) ] : [] ),
        ...more,
      ] } ),
      ...buttons,
    ] } );
  },

  button( key , name , run , look ) {
    return Dom.el( "button" , { class: "btn btn-sm " + ( look || "btn-outline-secondary" ) , text: this.word( key ) , attrs: { type: "button" , "aria-label": this.word( key ) + ": " + this.word( "name_" + name ) } , on: { click: run } } );
  },

  keyButtons( each ) {
    return [
      this.button( each.is_set ? "change_key" : "set_key" , each.name , () => this.editKey( each ) ),
      ...( each.is_set ? [ this.button( "forget_key" , each.name , () => this.forgetKey( each ) , "btn-outline-danger" ) ] : [] ),
      this.button( "test" , each.name , () => this.test( each ) ),
    ];
  },

  // An AI service: its key, and the model to ask.
  service( each ) {
    const list = Dom.el( "datalist" , { attrs: { id: "titles-models-" + each.name } , children: ( this.models[ each.name ] || [] ).map( ( model ) => Dom.el( "option" , { attrs: { value: model } } ) ) } );
    const model = Dom.el( "input" , {
      class: "form-control form-control-sm",
      attrs: { id: "titles-model-" + each.name , type: "text" , list: list.id , maxlength: "100" , autocomplete: "off" , spellcheck: "false" , placeholder: each.usual_model , "aria-label": this.word( "model_label" ) + ": " + this.word( "name_" + each.name ) },
    } );
    model.value = each.model;
    model.addEventListener( "change" , () => this.saveModel( each.name , model ) );
    return this.row( each.name , "" , each , [
      Dom.el( "div" , { class: "mt-1" , children: [ Dom.el( "label" , { class: "small" , text: this.word( "model_label" ) , attrs: { for: "titles-model-" + each.name } } ) , model , list ] } ),
      ...( each.name === "claude" ? [ Dom.el( "div" , { class: "small text-body-secondary mt-1" , text: this.word( "claude_note" ) } ) ] : [] ),
    ] , this.keyButtons( each ) );
  },

  // A free helper: what it is for, its key, and for the web search its address.
  helper( each ) {
    const search = each.name === "search";
    return this.row( each.name , this.word( "about_" + each.name ) , each , search ? [
      Dom.el( "div" , { class: "small text-break" , text: this.now.search_url ? this.word( "search_address" , { address: this.now.search_url } ) : this.word( "search_no_address" ) } ),
    ] : [] , [
      ...( search ? [ this.button( "set_address" , each.name , () => this.editAddress() ) ] : [] ),
      ...this.keyButtons( each ),
    ] );
  },

  async saveModel( name , input ) {
    try {
      this.paint( await Api.setOwnerTitleKey( name , { model: input.value.trim() } ) );
      Dom.toast( I18n.get( "ui.saved" ) , "ok" );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      this.refresh();
    }
  },

  async editKey( each ) {
    const done = await Dom.form( {
      title: this.word( "name_" + each.name ),
      fields: [ { name: "key" , type: "password" , autocomplete: "off" , label: this.word( "key_label" ) , help: this.word( each.is_set ? "key_help_change" : "key_help" ) , maxLength: 400 , required: true } ],
      save: async ( values ) => { this.paint( await Api.setOwnerTitleKey( each.name , { key: values.key } ) ); },
    } );
    // Nothing typed stays in the page.
    Dom.clear( Dom.get( "form-modal-fields" ) );
    if ( done ) Dom.toast( I18n.get( "ui.saved" ) , "ok" );
  },

  async forgetKey( each ) {
    if ( !await Dom.confirm( this.word( "forget_confirm" , { name: this.word( "name_" + each.name ) } ) ) ) return;
    try {
      this.paint( await Api.setOwnerTitleKey( each.name , { key: "" } ) );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
  },

  // The web search's address. Another address forgets the key it had.
  async editAddress() {
    const done = await Dom.form( {
      title: this.word( "name_search" ),
      fields: [ { name: "url" , type: "url" , label: this.word( "address_label" ) , help: this.word( "address_help" ) , value: this.now.search_url , maxLength: 500 , placeholder: "https://" } ],
      save: async ( values ) => { this.paint( await Api.setOwnerTitles( { search_url: values.url } ) ); },
    } );
    if ( done ) Dom.toast( I18n.get( "ui.saved" ) , "ok" );
  },

  async test( each ) {
    try {
      const found = await Api.testOwnerTitleKey( each.name );
      if ( found.models.length > 0 ) this.models[ each.name ] = found.models;
      if ( found.error ) App.showError( this.word( "failed_test" , { name: this.word( "name_" + each.name ) , error: found.error } ) );
      else Dom.toast( this.word( found.models.length > 0 ? "test_models" : "test_works" , { count: found.models.length } ) , "ok" );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
    await this.refresh();
  },
};

// The two screens with the settings for real titles: the owner's, for every
// instance (/owner/titles, the control session's alone, like Notifications),
// and everybody's own (/titles/settings). They are one thing with two places
// to save. A person has the owner's settings and keys until they set their
// own, so there every setting has one more choice: the same as the owner.
//
// A key is typed here once. The server keeps it encrypted and never sends it
// back, so an empty field means it stays as it is, and a field is emptied once
// it is sent.
class TitlesPlace {
  constructor( options ) {
    // prefix: of the ids in index.html. person: whether it is somebody's own.
    Object.assign( this , options );
    // What the server has, as it last answered.
    this.now = null;
  }

  init() {
    Dom.show( Dom.get( this.prefix + "-panel" ) , true );
    Dom.onSubmit( this.field( "form" ) , ( event ) => {
      event.preventDefault();
      return this.save();
    } );
    window.addEventListener( "nav" , () => { if ( Nav.current() === this.screen ) this.refresh(); } );
    return Nav.current() === this.screen ? this.refresh() : undefined;
  }

  field( name ) { return Dom.get( this.prefix + "-" + name ); }

  word( name , values ) { return Managed.words( "titles." + name , values || {} ); }

  // One request, drawn from its answer. Answers whether it worked.
  async run( work , quiet ) {
    try {
      this.paint( await work() );
      if ( !quiet ) Dom.toast( I18n.get( "ui.saved" ) , "ok" );
      return true;
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
      if ( !quiet ) this.refresh();
      return false;
    }
  }

  refresh() { return this.run( this.load , true ); }

  // ---- How they are used ----

  paint( found ) {
    this.now = found;
    const form = this.field( "form" );
    if ( !form.contains( document.activeElement ) ) this.fill( found );
    if ( this.person ) {
      Dom.text( this.field( "asks" ) , this.asks( found ) );
      Dom.show( this.field( "paid" ) , found.own_ai_key );
    }
    Dom.text( this.field( "used" ) , this.word( "used_today" , { used: Videos.count( found.used_today ) , limit: Videos.count( found.settings.per_day ) , read: Videos.count( found.tokens_read ) , wrote: Videos.count( found.tokens_written ) } ) );
    const keys = Object.fromEntries( found.keys.map( ( each ) => [ each.name , each ] ) );
    Dom.swap( this.field( "services" ) , ...TitlesSetup.AI.map( ( name ) => this.service( keys[ name ] ) ) );
    Dom.swap( this.field( "helpers" ) , ...TitlesSetup.HELPERS.map( ( name ) => this.helper( keys[ name ] ) ) );
  }

  // Which AI looks things up for this person, and whose key it is.
  asks( found ) {
    if ( !found.asks ) return this.word( "no_ai" );
    const key = found.keys.find( ( each ) => each.name === found.asks );
    return this.word( found.own_ai_key ? "asks_own" : "asks_owners" , { name: this.word( "name_" + found.asks ) , model: key.asks_model } );
  }

  fill( found ) {
    [ "service" , "ai_when" , "format" ].forEach( ( name ) => {
      const select = this.field( name );
      if ( this.person ) {
        let same = select.querySelector( "option[data-same]" );
        if ( !same ) {
          same = Dom.el( "option" , { attrs: { value: "same" , "data-same": "" } } );
          select.prepend( same );
        }
        const theirs = Array.from( select.options ).find( ( option ) => option !== same && option.value === found.owners[ name ] );
        Dom.text( same , this.word( "same_as" , { value: theirs ? theirs.textContent : "" } ) );
      }
      select.value = this.person && !found.own.includes( name ) ? "same" : found.settings[ name ];
    } );
    [ "per_day" , "steps" ].forEach( ( name ) => {
      const input = this.field( name );
      input.value = this.person && !found.own.includes( name ) ? "" : found.settings[ name ];
      if ( this.person ) input.placeholder = this.word( "same_as" , { value: found.owners[ name ] } );
    } );
    this.field( "instructions" ).value = found.instructions;
  }

  save() {
    const values = { instructions: this.field( "instructions" ).value.trim() };
    const inherit = [];
    [ "service" , "ai_when" , "format" ].forEach( ( name ) => {
      const value = this.field( name ).value;
      if ( this.person && value === "same" ) inherit.push( name );
      else values[ name ] = value;
    } );
    [ "per_day" , "steps" ].forEach( ( name ) => {
      const value = this.field( name ).value.trim();
      if ( this.person && value === "" ) inherit.push( name );
      else values[ name ] = Number( value );
    } );
    if ( this.person ) values.inherit = inherit;
    return this.run( () => this.set( values ) );
  }

  // ---- Keys ----

  state( each ) {
    if ( each.is_set ) return this.word( this.person ? "key_own" : "key_set" );
    return this.word( each.shared ? "key_shared" : "key_not_set" );
  }

  // A line with what it is, its state and its buttons. more goes under them.
  row( name , about , each , more , buttons ) {
    return Dom.el( "div" , { class: "mb-4" , attrs: { "data-key": name } , children: [
      Dom.el( "div" , { class: "d-flex flex-wrap align-items-start gap-2" , children: [
        Dom.el( "div" , { class: "me-auto" , children: [
          Dom.el( "div" , { class: "fw-semibold" , text: this.word( "name_" + name ) } ),
          Dom.el( "div" , { class: "small text-body-secondary text-break" , text: [ about , this.state( each ) ].filter( Boolean ).join( " " ) } ),
          ...( each.error ? [ Dom.el( "div" , { class: "small text-danger text-break" , text: this.word( "failed" , { error: each.error } ) } ) ] : [] ),
        ] } ),
        ...buttons,
      ] } ),
      ...more,
    ] } );
  }

  button( key , name , run , look ) {
    return Dom.el( "button" , { class: "btn btn-sm " + ( look || "btn-outline-secondary" ) , text: this.word( key ) , attrs: { type: "button" , "data-write": "" , "aria-label": this.word( key ) + ": " + this.word( "name_" + name ) } , on: { click: run } } );
  }

  keyButtons( each ) {
    return [
      this.button( each.is_set ? "change_key" : each.shared ? "use_own_key" : "set_key" , each.name , () => this.editKey( each ) ),
      ...( each.is_set ? [
        this.button( "test" , each.name , ( event ) => Dom.busy( event.currentTarget , () => this.test( each ) ) ),
        this.button( "forget_key" , each.name , () => this.forgetKey( each ) , "btn-outline-danger" ),
      ] : [] ),
    ];
  }

  // An AI service: its key, and how it is asked. With the owner's key that is
  // the owner's to say, since they pay for it.
  service( each ) {
    const note = ( text , look ) => Dom.el( "div" , { class: "small mt-1 text-break " + ( look || "text-body-secondary" ) , text: text } );
    if ( !each.is_set ) return this.row( each.name , "" , each , each.shared ? [ note( this.word( "shared_model" , { model: this.labelOf( each , each.asks_model ) } ) ) ] : [] , this.keyButtons( each ) );
    return this.row( each.name , "" , each , [
      Dom.el( "div" , { class: "row g-2 mt-0" , children: [
        this.column( each , "model" , "col-md-5" , this.modelSelect( each ) ),
        this.column( each , "effort" , "col-sm-6 col-md-4" , this.effortSelect( each ) ),
        this.column( each , "length" , "col-sm-6 col-md-3" , this.lengthInput( each ) ),
      ] } ),
      Dom.el( "div" , { class: "d-flex flex-wrap align-items-center gap-2 mt-1" , children: [
        Dom.el( "span" , { class: "small text-body-secondary" , text: each.models_at ? this.word( "models_checked" , { count: each.models.length , when: Dom.ago( new Date( each.models_at ) ) } ) : this.word( each.models_error ? "models_none" : "models_unknown" ) } ),
        this.button( "refresh_models" , each.name , ( event ) => Dom.busy( event.currentTarget , () => this.run( () => this.list( each.name ) , true ) ) , "btn-link p-0" ),
      ] } ),
      ...( each.models_error ? [ note( this.word( "models_failed" , { error: each.models_error } ) , "text-danger" ) ] : [] ),
      ...( each.name === "claude" ? [ note( this.word( "claude_note" ) ) ] : [] ),
    ] , this.keyButtons( each ) );
  }

  column( each , part , look , control ) {
    control.id = this.prefix + "-" + part + "-" + each.name;
    return Dom.el( "div" , { class: look , children: [
      Dom.el( "label" , { class: "form-label small mb-1" , text: this.word( part + "_label" ) , attrs: { for: control.id } } ) , control,
    ] } );
  }

  labelOf( each , id ) {
    const known = each.models.find( ( model ) => model.id === id );
    return known ? known.label : id;
  }

  // options is a list of [ value , text ]. What is chosen is always in it.
  select( options , chosen , change ) {
    const select = Dom.el( "select" , { class: "form-select form-select-sm" , attrs: { "data-write": "" } , children: options.map( ( [ value , text ] ) => Dom.el( "option" , { text: text , attrs: { value: value } } ) ) } );
    select.value = chosen;
    select.addEventListener( "change" , () => change( select.value ) );
    return select;
  }

  // One setting of a service. "same" takes the owner's again.
  put( each , part , value ) {
    if ( value === "same" ) return this.run( () => this.set( { inherit: [ each.name + "_" + part ] } ) );
    return this.run( () => this.setKey( each.name , { [ part ]: value } ) );
  }

  modelSelect( each ) {
    const known = each.models.map( ( model ) => [ model.id , model.label === model.id ? model.id : model.label + " (" + model.id + ")" ] );
    const options = [
      ...( this.person ? [ [ "same" , this.word( "same" ) ] ] : [] ),
      [ "" , this.word( "model_newest" , { model: this.labelOf( each , each.newest_model ) } ) ],
      ...( each.model && !known.some( ( [ id ] ) => id === each.model ) ? [ [ each.model , each.model ] ] : [] ),
      ...known,
      [ "other" , this.word( "model_other" ) ],
    ];
    const chosen = each.model === null ? "same" : each.model;
    const select = this.select( options , chosen , async ( value ) => {
      if ( value !== "other" ) return this.put( each , "model" , value );
      select.value = chosen;
      return this.typeModel( each );
    } );
    return select;
  }

  async typeModel( each ) {
    const done = await Dom.form( {
      title: this.word( "name_" + each.name ),
      fields: [ { name: "model" , type: "text" , label: this.word( "model_label" ) , help: this.word( "model_other_help" ) , value: each.model || "" , maxLength: 100 , required: true } ],
      save: async ( values ) => { this.paint( await this.setKey( each.name , { model: values.model.trim() } ) ); },
    } );
    if ( done ) Dom.toast( I18n.get( "ui.saved" ) , "ok" );
  }

  effortSelect( each ) {
    const model = each.models.find( ( known ) => known.id === each.asks_model );
    const levels = model ? [ ...model.efforts ] : [ "low" , "medium" , "high" ];
    if ( each.effort && !levels.includes( each.effort ) ) levels.push( each.effort );
    return this.select( [
      ...( this.person ? [ [ "same" , this.word( "same" ) ] ] : [] ),
      [ "" , this.word( "effort_usual" ) ],
      ...levels.map( ( level ) => [ level , this.word( "effort_" + level ) ] ),
    ] , each.effort === null ? "same" : each.effort , ( value ) => this.put( each , "effort" , value ) );
  }

  // Empty is the same as the owner for a person, and automatic for the owner.
  lengthInput( each ) {
    const input = Dom.el( "input" , { class: "form-control form-control-sm" , attrs: { type: "number" , min: "0" , max: "64000" , step: "1000" , "data-write": "" , placeholder: this.word( this.person ? "same" : "length_usual" ) } } );
    input.value = each.length === null || ( each.length === 0 && !this.person ) ? "" : each.length;
    input.addEventListener( "change" , () => {
      if ( input.validity.badInput ) return undefined;
      const value = input.value.trim();
      return this.put( each , "length" , value === "" && this.person ? "same" : Number( value ) );
    } );
    return input;
  }

  // A free helper: what it is for, its key, and for the web search its address.
  helper( each ) {
    const search = each.name === "search";
    const url = this.now.search_url;
    return this.row( each.name , this.word( "about_" + each.name ) , each , search && ( url || !each.shared ) ? [
      Dom.el( "div" , { class: "small text-break" , text: url ? this.word( "search_address" , { address: url } ) : this.word( "search_no_address" ) } ),
    ] : [] , [
      ...( search ? [ this.button( "set_address" , each.name , () => this.editAddress() ) ] : [] ),
      ...this.keyButtons( each ),
    ] );
  }

  async editKey( each ) {
    const done = await Dom.form( {
      title: this.word( "name_" + each.name ),
      fields: [ { name: "key" , type: "password" , autocomplete: "off" , label: this.word( "key_label" ) , help: this.word( each.is_set ? "key_help_change" : "key_help" ) , maxLength: 400 , required: true } ],
      save: async ( values ) => { this.paint( await this.setKey( each.name , { key: values.key } ) ); },
    } );
    // Nothing typed stays in the page.
    Dom.clear( Dom.get( "form-modal-fields" ) );
    if ( done ) Dom.toast( I18n.get( "ui.saved" ) , "ok" );
  }

  async forgetKey( each ) {
    if ( !await Dom.confirm( this.word( "forget_confirm" , { name: this.word( "name_" + each.name ) } ) ) ) return;
    await this.run( () => this.setKey( each.name , { key: "" } ) , true );
  }

  // The web search's address. Another address forgets the key it had.
  async editAddress() {
    const done = await Dom.form( {
      title: this.word( "name_search" ),
      fields: [ { name: "url" , type: "url" , label: this.word( "address_label" ) , help: this.word( "address_help" ) , value: this.now.search_url , maxLength: 500 , placeholder: "https://" } ],
      save: async ( values ) => { this.paint( await this.setAddress( values.url ) ); },
    } );
    if ( done ) Dom.toast( I18n.get( "ui.saved" ) , "ok" );
  }

  async test( each ) {
    try {
      const found = await this.tryKey( each.name );
      if ( found.error ) App.showError( this.word( "failed_test" , { name: this.word( "name_" + each.name ) , error: found.error } ) );
      else Dom.toast( this.word( "test_works" ) , "ok" );
    } catch ( error ) {
      App.showError( Dom.worded( error ) );
    }
    await this.refresh();
  }
}

const TitlesSetup = {
  AI: [ "claude" , "openai" , "gemini" , "muse" ],
  HELPERS: [ "tmdb" , "omdb" , "youtube" , "search" ],

  init( me ) {
    if ( me.scope === "c" ) {
      if ( !me.is_owner ) return undefined;
      return new TitlesPlace( {
        prefix: "titles-owner" , screen: "titles-setup" , person: false,
        load: () => Api.ownerTitles() , set: ( values ) => Api.setOwnerTitles( values ) , setKey: ( name , values ) => Api.setOwnerTitleKey( name , values ),
        setAddress: ( url ) => Api.setOwnerTitles( { search_url: url } ) , tryKey: ( name ) => Api.testOwnerTitleKey( name ) , list: ( name ) => Api.listOwnerTitleModels( name ),
      } ).init();
    }
    if ( me.viewing ) return undefined;
    // The owner's own are on another screen, which an instance does not show.
    if ( me.kind === "owner" || me.is_owner ) {
      Dom.show( Dom.get( "titles-to-owner" ) , true );
      Dom.onPress( Dom.get( "titles-to-owner-button" ) , () => Instances.handOff( Api.backToControl() , "/owner/titles" ) );
    }
    return new TitlesPlace( {
      prefix: "titles-mine" , screen: "titles-settings" , person: true,
      load: () => Api.titleSettings() , set: ( values ) => Api.setTitleSettings( values ) , setKey: ( name , values ) => Api.setTitleKey( name , values ),
      setAddress: ( url ) => Api.setTitleKey( "search" , { url: url } ) , tryKey: ( name ) => Api.testTitleKey( name ) , list: ( name ) => Api.listTitleModels( name ),
    } ).init();
  },
};

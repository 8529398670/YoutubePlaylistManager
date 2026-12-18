// The Import screen's second card: restore from an export of this app. A file
// is checked first (a dry run that writes nothing), and only the Import button
// that follows sends it for real. The Google Takeout card is takeout.js.
const DataImport = {
  parts: [ "themes" , "shortcuts" , "files" , "history" , "watched" , "playlists" , "subscriptions" ],
  file: null,

  init() {
    Dom.show( Dom.get( "import-panel" ) , true );
    // The Export screen is only text and a link, so it is shown from here.
    Dom.show( Dom.get( "export-panel" ) , true );
    Takeout.init();
    const input = Dom.get( "bundle-file" );
    input.addEventListener( "change" , async () => {
      this.reset();
      const file = input.files[ 0 ];
      if ( !file ) return;
      input.disabled = true;
      try {
        await this.check( file );
      } finally {
        input.disabled = false;
      }
    } );
    Dom.onPress( Dom.get( "bundle-import" ) , () => this.run() );
  },

  say( words ) {
    Dom.text( Dom.get( "bundle-status" ) , words );
  },

  reset() {
    this.file = null;
    this.say( "" );
    Dom.show( Dom.get( "bundle-result" ) , false );
  },

  // What a file starts with says what it is, whatever it is called.
  async kind( file ) {
    const start = new Uint8Array( await file.slice( 0 , 4 ).arrayBuffer() );
    if ( start[ 0 ] === 0x1f && start[ 1 ] === 0x8b ) return "gzip";
    // A zip, or the JSON or HTML of a Takeout history.
    if ( ( start[ 0 ] === 0x50 && start[ 1 ] === 0x4b ) || [ 0x5b , 0x7b , 0x3c , 0xef ].includes( start[ 0 ] ) ) return "takeout";
    return "other";
  },

  async check( file ) {
    const kind = await this.kind( file );
    if ( kind !== "gzip" ) return this.say( I18n.get( kind === "takeout" ? "import.bundle_zip" : "import.bundle_unknown" ) );
    this.say( I18n.get( "import.bundle_checking" ) );
    try {
      const report = await Api.importBundle( file , true );
      this.file = file;
      this.say( I18n.get( "import.bundle_ready" ).replace( "{name}" , report.exported_by ) );
      this.show( report );
      const any = report.parts.some( ( part ) => part.imported + part.merged > 0 );
      if ( !any ) this.say( I18n.get( "import.bundle_none" ) );
      Dom.show( Dom.get( "bundle-import" ) , any );
    } catch ( error ) {
      this.say( Dom.worded( error ) );
    }
  },

  async run() {
    if ( !this.file ) return;
    this.say( I18n.get( "import.bundle_importing" ) );
    try {
      const report = await Api.importBundle( this.file , false );
      this.show( report );
      Dom.show( Dom.get( "bundle-import" ) , false );
      this.say( I18n.get( "import.bundle_done" ).replace( "{name}" , report.exported_by ) );
      this.file = null;
      Dom.get( "bundle-file" ).value = "";
    } catch ( error ) {
      this.say( Dom.worded( error ) );
    }
  },

  show( report ) {
    const body = Dom.get( "bundle-table" ).querySelector( "tbody" );
    // The parts in the order of the list above, then any a newer app adds.
    const order = ( name ) => this.parts.includes( name ) ? this.parts.indexOf( name ) : this.parts.length;
    const rows = report.parts.slice().sort( ( a , b ) => order( a.name ) - order( b.name ) ).map( ( part ) => {
      const name = I18n.get( "import.part_" + part.name ) || part.name;
      const cell = Dom.el( "td" , { children: [ Dom.el( "div" , { text: name } ) ] } );
      if ( part.clashes.length > 0 ) cell.append( Dom.el( "div" , { class: "small text-body-secondary" , text: I18n.get( "import.clashes" ).replace( "{names}" , part.clashes.join( ", " ) ) } ) );
      return Dom.el( "tr" , { children: [
        cell,
        Dom.el( "td" , { text: part.imported.toLocaleString() } ),
        Dom.el( "td" , { text: part.merged.toLocaleString() } ),
        Dom.el( "td" , { text: part.skipped.toLocaleString() } ),
      ] } );
    } );
    body.replaceChildren( ...rows );
    Pager.label( "bundle-table" );
    const left = Dom.get( "bundle-left" );
    left.replaceChildren();
    if ( report.not_transferred.length > 0 ) {
      left.append( Dom.el( "div" , { class: "fw-semibold" , text: I18n.get( "import.not_transferred_heading" ) } ) );
      report.not_transferred.forEach( ( each ) => left.append( Dom.el( "div" , { text: each.name + ": " + each.reason } ) ) );
    }
    Dom.show( Dom.get( "bundle-result" ) , true );
  },
};

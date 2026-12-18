// Reads the watch history out of a Google Takeout export, here in the browser,
// and sends it to the app in pieces. The export is the .zip Google makes, or
// the watch-history file from inside it, as JSON or as HTML.
const Takeout = {
  BATCH: 1000,
  // HTML entries parsed before the page gets a turn.
  CELLS: 500,

  init() {
    const input = Dom.get( "takeout-file" );
    input.addEventListener( "change" , async () => {
      const files = Array.from( input.files );
      if ( files.length === 0 ) return;
      input.disabled = true;
      try {
        // An export of this app starts like any gzip file; it has its own card.
        const start = new Uint8Array( await files[ 0 ].slice( 0 , 2 ).arrayBuffer() );
        if ( start[ 0 ] === 0x1f && start[ 1 ] === 0x8b ) return this.say( "takeout_gzip" );
        await this.load( files );
      } finally {
        input.value = "";
        input.disabled = false;
      }
    } );
  },

  say( name , values ) {
    const words = Object.entries( values || {} ).reduce( ( text , [ key , value ] ) => text.replace( "{" + key + "}" , value.toLocaleString() ) , I18n.get( "history." + name ) );
    Dom.text( Dom.get( "takeout-status" ) , words );
  },

  async load( files ) {
    this.say( "takeout_reading" );
    try {
      const playings = [];
      let found = false;
      // Google splits a big export, and only one of the pieces has the history.
      for ( const file of files ) {
        const text = await this.open( file );
        if ( text === null ) continue;
        found = true;
        for ( const each of await this.read( text ) ) playings.push( each );
      }
      if ( !found ) return this.say( "takeout_missing" );
      if ( playings.length === 0 ) return this.say( "takeout_empty" );
      await this.send( playings );
    } catch ( error ) {
      // What the server says is worded already. Anything else is the file.
      if ( error.status || error.message === I18n.get( "errors.network" ) ) Dom.text( Dom.get( "takeout-status" ) , error.message );
      else this.say( "takeout_unreadable" );
    }
  },

  async send( playings ) {
    playings.sort( ( a , b ) => a.at - b.at );
    const last = playings[ playings.length - 1 ].day;
    for ( let from = 0; from < playings.length; ) {
      let to = Math.min( from + this.BATCH , playings.length );
      // A day goes in one piece when it fits.
      if ( to < playings.length ) {
        let cut = to;
        while ( cut > from && playings[ cut ].day === playings[ cut - 1 ].day ) cut -= 1;
        if ( cut > from ) to = cut;
      }
      this.say( "takeout_sending" , { done: from , count: playings.length } );
      await this.sendPiece( playings.slice( from , to ) , to === playings.length ? last : "" );
      from = to;
    }
    this.say( "takeout_done" , { count: playings.length , first: this.dateWords( playings[ 0 ].at ) , last: this.dateWords( playings[ playings.length - 1 ].at ) } );
  },

  // A long history is more pieces than the server takes from anyone in a
  // minute, so a refused one waits its turn.
  async sendPiece( piece , completeTo ) {
    for ( let tries = 1; ; tries += 1 ) {
      try {
        return await Api.sendTakeout( piece , completeTo );
      } catch ( error ) {
        if ( error.status !== 429 || tries >= 30 ) throw error;
        await new Promise( ( done ) => setTimeout( done , 5000 ) );
      }
    }
  },

  dateWords( at ) {
    return new Date( at * 1000 ).toLocaleDateString( [] , { dateStyle: "medium" } );
  },

  // The watch history's text, or null if the file is an export without it.
  async open( file ) {
    const start = new Uint8Array( await file.slice( 0 , 4 ).arrayBuffer() );
    if ( start[ 0 ] !== 0x50 || start[ 1 ] !== 0x4b ) return file.text();
    const entry = ( await this.zipEntries( file ) ).find( ( each ) => /(^|\/)watch-history\.(json|html)$/i.test( each.name ) );
    return entry ? this.unzip( file , entry ) : null;
  },

  // What a .zip holds, from the list at its end. Only that list is read, so
  // an export full of videos is no slower.
  async zipEntries( file ) {
    const tailAt = Math.max( 0 , file.size - 65557 );
    const tail = new DataView( await file.slice( tailAt ).arrayBuffer() );
    let end = tail.byteLength - 22;
    while ( end >= 0 && tail.getUint32( end , true ) !== 0x06054b50 ) end -= 1;
    if ( end < 0 ) throw new Error( "not a whole zip" );
    let size = tail.getUint32( end + 12 , true );
    let from = tail.getUint32( end + 16 , true );
    if ( from === 0xffffffff || size === 0xffffffff ) {
      // Over 4 GB, the real numbers are in a record of their own.
      const at = Number( tail.getBigUint64( end - 20 + 8 , true ) );
      const big = new DataView( await file.slice( at , at + 56 ).arrayBuffer() );
      size = Number( big.getBigUint64( 40 , true ) );
      from = Number( big.getBigUint64( 48 , true ) );
    }
    const list = new DataView( await file.slice( from , from + size ).arrayBuffer() );
    const entries = [];
    for ( let at = 0; at + 46 <= list.byteLength && list.getUint32( at , true ) === 0x02014b50; ) {
      const [ nameSize , extraSize , noteSize ] = [ 28 , 30 , 32 ].map( ( place ) => list.getUint16( at + place , true ) );
      const entry = {
        name: new TextDecoder().decode( new Uint8Array( list.buffer , at + 46 , nameSize ) ) ,
        method: list.getUint16( at + 10 , true ) , packed: list.getUint32( at + 20 , true ) , from: list.getUint32( at + 42 , true ) ,
      };
      this.bigSizes( list , at , nameSize , extraSize , entry );
      entries.push( entry );
      at += 46 + nameSize + extraSize + noteSize;
    }
    return entries;
  },

  bigSizes( list , at , nameSize , extraSize , entry ) {
    const unpacked = list.getUint32( at + 24 , true );
    const end = at + 46 + nameSize + extraSize;
    for ( let extra = at + 46 + nameSize; extra + 4 <= end; extra += 4 + list.getUint16( extra + 2 , true ) ) {
      if ( list.getUint16( extra , true ) !== 1 ) continue;
      let place = extra + 4;
      const next = () => { place += 8; return Number( list.getBigUint64( place - 8 , true ) ); };
      if ( unpacked === 0xffffffff ) next();
      if ( entry.packed === 0xffffffff ) entry.packed = next();
      if ( entry.from === 0xffffffff ) entry.from = next();
    }
  },

  async unzip( file , entry ) {
    const head = new DataView( await file.slice( entry.from , entry.from + 30 ).arrayBuffer() );
    const from = entry.from + 30 + head.getUint16( 26 , true ) + head.getUint16( 28 , true );
    const packed = file.slice( from , from + entry.packed );
    if ( entry.method === 0 ) return packed.text();
    if ( entry.method !== 8 ) throw new Error( "unknown compression" );
    return new Response( packed.stream().pipeThrough( new DecompressionStream( "deflate-raw" ) ) ).text();
  },

  async read( text ) {
    return /^\s*\[/.test( text.slice( 0 , 100 ).replace( "\ufeff" , "" ) ) ? this.readJson( text.replace( "\ufeff" , "" ) ) : this.readHtml( text );
  },

  readJson( text ) {
    return JSON.parse( text ).map( ( each ) => {
      // An ad is in the file like any video, and not on YouTube's own page.
      if ( ( each.details || [] ).some( ( detail ) => detail.name === "From Google Ads" ) ) return null;
      const channel = ( each.subtitles || [] )[ 0 ] || {};
      return this.playing( each.titleUrl , each.title , channel.name , channel.url , Date.parse( each.time ) );
    } ).filter( Boolean );
  },

  async readHtml( text ) {
    const cells = text.split( /(?=<div class="outer-cell)/ ).slice( 1 );
    const found = [];
    let undated = 0;
    for ( let from = 0; from < cells.length; from += this.CELLS ) {
      const page = new DOMParser().parseFromString( cells.slice( from , from + this.CELLS ).join( "" ) , "text/html" );
      for ( const cell of page.querySelectorAll( ".outer-cell" ) ) {
        if ( /From Google Ads/.test( cell.querySelector( ".mdl-typography--caption" )?.textContent || "" ) ) continue;
        const body = cell.querySelector( ".content-cell" );
        const [ video , channel ] = body ? body.querySelectorAll( "a" ) : [];
        if ( !video ) continue;
        // The time is the last words of the entry.
        const words = Array.from( body.childNodes ).filter( ( node ) => node.nodeType === Node.TEXT_NODE && node.textContent.trim() );
        const time = words.length > 0 ? this.timeOf( words[ words.length - 1 ].textContent ) : NaN;
        if ( Number.isNaN( time ) ) undated += 1;
        const row = this.playing( video.getAttribute( "href" ) , video.textContent , channel && channel.textContent , channel && channel.getAttribute( "href" ) , time );
        if ( row ) found.push( row );
      }
      this.say( "takeout_reading" );
      await new Promise( ( done ) => setTimeout( done ) );
    }
    // In another language the months cannot be read. Better none than some.
    if ( undated > found.length ) throw new Error( "no dates" );
    return found;
  },

  // "Dec 10, 2026, 3:04:05 PM EST". The browser knows few zones by name; any
  // other is taken as this computer's own.
  timeOf( words ) {
    const text = words.replace( /\s+/g , " " ).trim();
    const time = Date.parse( text );
    return Number.isNaN( time ) ? Date.parse( text.replace( / [A-Z]{2,5}$/ , "" ) ) : time;
  },

  // One playing as the server takes it, or null for what is not a video: a
  // post, or a video that is gone and has no link.
  playing( link , title , channel , channelLink , time ) {
    const id = /[?&]v=([A-Za-z0-9_-]{1,20})(?:[&#]|$)/.exec( link || "" ) || /\/shorts\/([A-Za-z0-9_-]{1,20})/.exec( link || "" );
    if ( !id || !( time > 0 ) ) return null;
    const name = ( title || "" ).trim().replace( /^Watched\s+/ , "" );
    const date = new Date( time );
    const channelId = /\/channel\/([A-Za-z0-9_-]{1,64})/.exec( channelLink || "" );
    return {
      video_id: id[ 1 ] , at: Math.floor( time / 1000 ) ,
      day: [ date.getFullYear() , String( date.getMonth() + 1 ).padStart( 2 , "0" ) , String( date.getDate() ).padStart( 2 , "0" ) ].join( "-" ) ,
      // A private or deleted video has its address for a title.
      title: /^https?:\/\//.test( name ) ? "" : name.slice( 0 , 200 ) , channel: ( channel || "" ).trim().slice( 0 , 200 ) , channel_id: channelId ? channelId[ 1 ] : "" ,
    };
  },
};

// The playlists to choose from, kept so a menu or a form opens at once.
//
//   await Cached.lists()     your own playlists
//   await Cached.youtube()   those on YouTube
//
// The last answer is kept in memory and in this browser, for this account
// only, and forgotten on signing out. When something has changed since, a
// fresh one is asked for, but waited for no longer than WAIT_MS: after that
// the last one is shown, and the fresh one is there the next time. For
// choosing from only: a screen that shows playlists reads them itself.
const Cached = {
  PREFIX: "cached-",
  WAIT_MS: 400,
  KINDS: {
    lists: { topic: "lists" , field: "lists" , fetch: ( offset ) => Api.lists( offset ) },
    youtube: { topic: "youtube" , field: "playlists" , fetch: ( offset ) => Api.playlists( offset ) },
  },
  // kind -> { rows , due , asking }
  held: {},
  // Whose browser storage it may use: "" is nobody's.
  owner: "",

  init( me ) {
    // Whoever looks through a view link leaves nothing behind.
    this.owner = me.viewing ? "" : ( me.scope || "" ) + "-" + me.id;
    this.sweep( this.owner );
    Object.keys( this.KINDS ).forEach( ( kind ) => {
      this.held[ kind ] = { rows: this.stored( kind ) , due: true , asking: null };
      Changes.watch( this.KINDS[ kind ].topic , { refresh: () => { this.held[ kind ].due = true; } } );
    } );
    const ahead = () => Object.keys( this.KINDS ).forEach( ( kind ) => { this.refresh( kind ).catch( () => {} ); } );
    if ( window.requestIdleCallback ) window.requestIdleCallback( ahead , { timeout: 5000 } );
    else window.setTimeout( ahead , 2000 );
  },

  lists() { return this.get( "lists" ); },

  youtube() { return this.get( "youtube" ); },

  async get( kind ) {
    const held = this.held[ kind ];
    // With no stream, nothing would have said that it changed.
    if ( held.rows && !held.due && Changes.connected ) return held.rows;
    const fresh = this.refresh( kind );
    if ( !held.rows ) return fresh;
    const last = held.rows;
    return Promise.race( [
      fresh.catch( () => last ),
      new Promise( ( done ) => { window.setTimeout( () => done( last ) , this.WAIT_MS ); } ),
    ] );
  },

  refresh( kind ) {
    const held = this.held[ kind ];
    // One already on its way may have been read before the change.
    if ( held.asking && !held.due ) return held.asking;
    held.due = false;
    const asking = Picks.all( this.KINDS[ kind ].field , this.KINDS[ kind ].fetch ).then( ( rows ) => {
      if ( held.asking === asking ) {
        held.rows = rows;
        held.asking = null;
        this.store( kind , rows );
      }
      return rows;
    } , ( error ) => {
      if ( held.asking === asking ) {
        held.asking = null;
        held.due = true;
      }
      throw error;
    } );
    held.asking = asking;
    return asking;
  },

  name( kind ) { return this.PREFIX + this.owner + "-" + kind; },

  stored( kind ) {
    if ( !this.owner ) return null;
    try {
      const rows = JSON.parse( window.localStorage.getItem( this.name( kind ) ) );
      return Array.isArray( rows ) ? rows : null;
    } catch ( error ) {
      return null;
    }
  },

  store( kind , rows ) {
    if ( !this.owner ) return;
    try {
      window.localStorage.setItem( this.name( kind ) , JSON.stringify( rows ) );
    } catch ( error ) { /* storage blocked or full: it is still in memory */ }
  },

  // Forgets what is in this browser, but for one account's.
  sweep( but ) {
    try {
      Object.keys( window.localStorage ).forEach( ( key ) => {
        if ( key.startsWith( this.PREFIX ) && !( but && key.startsWith( this.PREFIX + but + "-" ) ) ) window.localStorage.removeItem( key );
      } );
    } catch ( error ) { /* storage blocked: nothing was kept */ }
  },

  forget() {
    this.owner = "";
    this.sweep( "" );
  },
};

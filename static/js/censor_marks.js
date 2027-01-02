// How far the censoring of each video in a list is: censored, being scanned,
// waiting, or not possible. Videos.cell leaves an empty place for it, and this
// fills the places on the screen that shows, all with one question to the
// server, and again whenever the server says that something changed.
const CensorMarks = {
  // How many the server takes at once.
  MOST: 100,
  ICONS: { censored: "shield-check" , scanned: "shield" , listening: "ear" , waiting: "hourglass-split" , wanted: "shield-slash" , failed: "exclamation-triangle" },
  // What the server said last, so that a list drawn again does not flicker.
  known: new Map(),
  timer: null,
  // Counts the questions: a late answer to an old one is dropped.
  asked: 0,

  init() {
    Changes.watch( "censor" , { refresh: () => this.soon() } );
    window.addEventListener( "nav" , () => this.soon() );
  },

  mark( id ) {
    // A direct link (app/lists/store.py) cannot be listened to.
    if ( !/^[A-Za-z0-9_-]{11}$/.test( id ) ) return Dom.el( "span" , { class: "censor-mark" } );
    this.soon();
    return Dom.el( "div" , { class: "censor-mark" , attrs: { "data-video": id } } );
  },

  // A list is drawn row by row, often just when its screen opens: that is one
  // question.
  soon() {
    if ( this.timer ) return;
    this.timer = window.setTimeout( () => {
      this.timer = null;
      this.refresh();
    } , 50 );
  },

  // The places on the screen that shows, by the playlist they are in: that can
  // say whether its videos are censored.
  places() {
    const found = new Map();
    document.querySelectorAll( ".view[data-view=\"" + Nav.current() + "\"] .censor-mark[data-video]" ).forEach( ( place ) => {
      const table = place.closest( "table" );
      const playlist = table && table.playerList ? table.playerList.id : "";
      if ( !found.has( playlist ) ) found.set( playlist , [] );
      found.get( playlist ).push( place );
    } );
    return found;
  },

  async refresh() {
    const asked = this.asked += 1;
    await Promise.all( [ ...this.places() ].map( async ( [ playlist , places ] ) => {
      places.forEach( ( place ) => this.paint( place , this.known.get( playlist + " " + place.dataset.video ) ) );
      const ids = [ ...new Set( places.map( ( place ) => place.dataset.video ) ) ];
      for ( let at = 0; at < ids.length; at += this.MOST ) {
        let found;
        try {
          found = await Api.videosCensor( ids.slice( at , at + this.MOST ) , playlist );
        } catch ( error ) {
          // They are extra: the list itself is there, and the next change asks again.
          return;
        }
        if ( asked !== this.asked ) return;
        found.videos.forEach( ( each ) => this.known.set( playlist + " " + each.video_id , each ) );
      }
      places.forEach( ( place ) => this.paint( place , this.known.get( playlist + " " + place.dataset.video ) ) );
    } ) );
  },

  // Nothing is said of a video that nobody wants censored or asked about.
  state( found ) {
    if ( !found ) return "";
    if ( found.status === "done" ) return found.on ? "censored" : "scanned";
    if ( found.status === "none" ) return found.on ? "wanted" : "";
    return found.status;
  },

  paint( place , found ) {
    const state = this.state( found );
    const words = state ? I18n.get( "censor.mark_" + state ).replace( "{percent}" , String( found.percent ) ) : "";
    if ( place.textContent === words && ( place.dataset.state || "" ) === state ) return;
    place.dataset.state = state;
    if ( !state ) {
      place.replaceChildren();
      place.removeAttribute( "title" );
      return;
    }
    place.title = I18n.get( state === "failed" ? "censor.why_" + ( found.why || "error" ) : "censor.mark_" + state + "_about" );
    place.replaceChildren( Dom.el( "i" , { class: "bi bi-" + this.ICONS[ state ] , attrs: { "aria-hidden": "true" } } ) , Dom.el( "span" , { text: words } ) );
  },
};

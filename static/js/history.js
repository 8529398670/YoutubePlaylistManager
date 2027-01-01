// The History screen: what this person watched, from their Google Takeout
// file and the browser extension, by day or video by video, and the dialog
// with one video's every play (Insights opens the same one).
const WatchHistory = {
  // How each choice of "Sort by" is sent to the server.
  SORTS: {
    plays: { sort: "plays" , dir: "desc" },
    last: { sort: "last" , dir: "desc" },
    first: { sort: "first" , dir: "asc" },
    days: { sort: "days" , dir: "desc" },
    watch_time: { sort: "watch_time" , dir: "desc" },
    title: { sort: "title" , dir: "asc" },
  },
  MODE_KEY: "history.mode",
  mode: "day",
  opening: false,

  init() {
    Dom.show( Dom.get( "history-panel" ) , true );
    Pager.search( "history-table" , "history-search" , () => this.refresh() );
    Pager.searches[ "history-videos-table" ] = Dom.get( "history-search" );
    this.mode = this.remembered();
    Dom.get( "history-mode" ).value = this.mode;
    this.paintMode();
    Dom.get( "history-mode" ).addEventListener( "change" , () => {
      this.mode = Dom.get( "history-mode" ).value;
      try {
        window.localStorage.setItem( this.MODE_KEY , this.mode );
      } catch ( error ) {
        // A browser that keeps nothing starts on the days each time.
      }
      this.paintMode();
      this.refresh();
    } );
    [ "history-kind" , "history-since" , "history-until" , "history-sort" ].forEach( ( id ) => Dom.get( id ).addEventListener( "change" , () => this.refresh() ) );
    Changes.watch( "youtube" , { screen: "history" , refresh: () => this.refresh() } );
  },

  remembered() {
    try {
      return window.localStorage.getItem( this.MODE_KEY ) === "video" ? "video" : "day";
    } catch ( error ) {
      return "day";
    }
  },

  paintMode() {
    const videos = this.mode === "video";
    Dom.show( Dom.get( "history-day-box" ) , !videos );
    Dom.show( Dom.get( "history-video-box" ) , videos );
    Dom.show( Dom.get( "history-sort-box" ) , videos );
  },

  refresh() {
    return this.mode === "video" ? this.refreshVideos() : this.refreshDays();
  },

  params() {
    return { q: Dom.get( "history-search" ).value.trim() , kind: Dom.get( "history-kind" ).value , since: Dom.get( "history-since" ).value , until: Dom.get( "history-until" ).value };
  },

  // What narrows the list, for Pager to tell "nothing here" from "no match".
  narrow( table , params ) {
    Pager.filters[ table ] = params.kind || params.since || params.until ? { kind: params.kind , since: params.since , until: params.until } : {};
  },

  async refreshDays() {
    const params = this.params();
    this.narrow( "history-table" , params );
    const body = Dom.get( "history-table" ).querySelector( "tbody" );
    const page = await Pager.load( "history-table" , "entries" , ( offset ) => Api.history( offset , params ) , ( entry ) => {
      const last = body.lastElementChild;
      if ( !last || last.dataset.day !== entry.day ) body.append( this.heading( entry.day ) );
      body.append( this.row( entry ) );
    } );
    if ( page ) Dom.text( Dom.get( "history-count" ) , I18n.get( "history.count" ).replace( "{count}" , page.total.toLocaleString() ) );
  },

  async refreshVideos() {
    const params = { ...this.params() , ...this.SORTS[ Dom.get( "history-sort" ).value ] };
    this.narrow( "history-videos-table" , params );
    const body = Dom.get( "history-videos-table" ).querySelector( "tbody" );
    const page = await Pager.load( "history-videos-table" , "videos" , ( offset ) => Api.historyVideos( offset , params ) , ( entry ) => body.append( this.videoRow( entry ) ) );
    if ( page ) Dom.text( Dom.get( "history-count" ) , I18n.get( "history.count_videos" ).replace( "{count}" , page.total.toLocaleString() ) );
  },

  // "2026-12-31" as YouTube says it: today, yesterday, or the date.
  dayName( day ) {
    const [ year , month , date ] = day.split( "-" ).map( Number );
    const then = new Date( year , month - 1 , date );
    const now = new Date();
    const back = Math.round( ( new Date( now.getFullYear() , now.getMonth() , now.getDate() ) - then ) / 86400000 );
    if ( back === 0 ) return I18n.get( "history.today" );
    if ( back === 1 ) return I18n.get( "history.yesterday" );
    return then.toLocaleDateString( [] , { weekday: "long" , month: "long" , day: "numeric" , ...( year === now.getFullYear() ? {} : { year: "numeric" } ) } );
  },

  heading( day ) {
    return Dom.el( "tr" , { class: "history-day" , attrs: { "data-day": day } , children: [
      Dom.el( "th" , { text: this.dayName( day ) , attrs: { scope: "rowgroup" , colspan: "3" } } ),
    ] } );
  },

  // Each time it was started that day, the latest on top.
  times( entry ) {
    return entry.plays.map( ( play ) => new Date( play ) ).reverse().map( ( time ) => Dom.el( "div" , { children: [
      Dom.el( "time" , { text: time.toLocaleTimeString( [] , { hour: "numeric" , minute: "2-digit" } ) , attrs: { datetime: time.toISOString() , title: time.toLocaleString() } } ),
    ] } ) );
  },

  row( entry ) {
    return this.openable( Dom.el( "tr" , { attrs: { "data-day": entry.day , "data-key": entry.day + " " + entry.video.id } , children: [
      Dom.el( "td" , { children: [ Menu.beside( Videos.cell( entry.video , entry.video.channel_title , true ) ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , children: Videos.watched( entry.video ) } ),
      Dom.el( "td" , { class: "text-nowrap" , children: this.times( entry ) } ),
    ] } ) , entry.video.id );
  },

  videoRow( entry ) {
    const estimated = !entry.measured && entry.watch_seconds > 0;
    const time = Dom.el( "td" , { class: "text-nowrap" , text: ( estimated ? "~" : "" ) + Charts.duration( entry.watch_seconds ) } );
    if ( estimated ) time.setAttribute( "title" , I18n.get( "history.time_estimated" ) );
    return this.openable( Dom.el( "tr" , { attrs: { "data-key": entry.video.id } , children: [
      Dom.el( "td" , { children: [ Menu.beside( Videos.cell( entry.video , entry.video.channel_title , true ) ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , text: entry.plays.toLocaleString() } ),
      Dom.el( "td" , { class: "text-nowrap" , text: entry.days.toLocaleString() } ),
      Dom.el( "td" , { class: "text-nowrap" , children: [ this.moment( entry.last ) ] } ),
      time,
    ] } ) , entry.video.id );
  },

  // A row that opens the video's history when it is pressed anywhere but on a
  // link, and when Enter is pressed on the row itself.
  openable( row , id ) {
    row.classList.add( "history-row" );
    row.setAttribute( "tabindex" , "0" );
    row.addEventListener( "click" , ( event ) => {
      if ( !event.target.closest( "a, button" ) ) this.openVideo( id );
    } );
    row.addEventListener( "keydown" , ( event ) => {
      if ( event.key === "Enter" && event.target === row ) this.openVideo( id );
    } );
    return row;
  },

  // A first or last time: how long ago when the clock time is known, or the
  // day alone when the history never had one.
  moment( value ) {
    if ( /^\d{4}-\d{2}-\d{2}$/.test( value || "" ) ) return Dom.el( "span" , { text: Charts.date( value ) } );
    return Dom.when( value );
  },

  fullMoment( value ) {
    if ( /^\d{4}-\d{2}-\d{2}$/.test( value || "" ) ) return Charts.date( value );
    return new Date( value ).toLocaleString( [] , { dateStyle: "medium" , timeStyle: "short" } );
  },

  // The dialog: the video, its figures, plays per month, and every play.
  async openVideo( id ) {
    if ( this.opening ) return;
    this.opening = true;
    const returnTo = document.activeElement;
    try {
      const detail = await Api.historyVideo( id );
      const element = Dom.get( "video-modal" );
      Dom.text( Dom.get( "video-modal-title" ) , detail.video.title || detail.video.id );
      Dom.get( "video-modal-body" ).replaceChildren( ...this.detail( detail ) );
      element.addEventListener( "hidden.bs.modal" , () => {
        if ( returnTo && returnTo.isConnected ) returnTo.focus( { preventScroll: true } );
      } , { once: true } );
      bootstrap.Modal.getOrCreateInstance( element ).show();
    } catch ( error ) {
      App.showError( error.status === 404 ? I18n.get( "history.detail_load_failed" ) : error.message );
    } finally {
      this.opening = false;
    }
  },

  detail( detail ) {
    const progress = Videos.watched( detail.video );
    const time = detail.watch_seconds > 0 && !detail.measured
      ? I18n.get( "history.tile_time_estimated" ).replace( "{time}" , Charts.duration( detail.watch_seconds ) )
      : Charts.duration( detail.watch_seconds );
    const look = "col-6 col-md-4";
    const tiles = [
      Charts.tile( I18n.get( "history.tile_plays" ) , detail.plays.toLocaleString() , "" , look ),
      Charts.tile( I18n.get( "history.tile_days" ) , detail.days.toLocaleString() , "" , look ),
      Charts.tile( I18n.get( "history.tile_time" ) , time , "" , look ),
      Charts.tile( I18n.get( "history.tile_first" ) , this.fullMoment( detail.first ) , "" , "col-6" ),
      Charts.tile( I18n.get( "history.tile_last" ) , this.fullMoment( detail.last ) , "" , "col-6" ),
    ];
    if ( progress.length > 0 ) tiles.push( Charts.tile( I18n.get( "history.tile_progress" ) , Dom.el( "div" , { children: progress } ) , "" , look ) );
    const parts = [
      Menu.beside( Videos.cell( detail.video , detail.video.channel_title , true ) ),
      Dom.el( "div" , { class: "row g-2 mt-2" , children: tiles } ),
    ];
    if ( detail.months.length > 0 ) {
      parts.push( Dom.el( "h3" , { class: "h6 mt-4" , text: I18n.get( "history.chart_months" ) } ) , Charts.monthBars( detail.months ) );
    }
    parts.push( Dom.el( "h3" , { class: "h6 mt-4" , text: I18n.get( "history.playings_heading" ) } ) , this.playings( detail.playings ) );
    return parts;
  },

  // Every play, newest first, under a line for each day.
  playings( playings ) {
    const list = Dom.el( "div" , { class: "history-playings" , attrs: { tabindex: "0" , role: "region" , "aria-label": I18n.get( "history.playings_heading" ) } } );
    let times = null;
    let day = "";
    playings.forEach( ( play ) => {
      if ( play.day !== day ) {
        day = play.day;
        times = Dom.el( "div" , { class: "d-flex flex-wrap gap-2 text-body-secondary" } );
        list.append( Dom.el( "div" , { class: "mb-2" , children: [ Dom.el( "div" , { class: "fw-semibold" , text: this.dayName( day ) } ) , times ] } ) );
      }
      if ( !play.at ) {
        times.append( Dom.el( "span" , { text: I18n.get( "history.time_unknown" ) } ) );
        return;
      }
      const at = new Date( play.at );
      times.append( Dom.el( "time" , { text: at.toLocaleTimeString( [] , { hour: "numeric" , minute: "2-digit" } ) , attrs: { datetime: at.toISOString() , title: at.toLocaleString() } } ) );
    } );
    return list;
  },
};

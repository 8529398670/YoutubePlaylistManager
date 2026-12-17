// The History screen: what this person watched, from their Google
// Takeout file and the browser extension, under a heading for each day.
const WatchHistory = {
  init() {
    Dom.show( Dom.get( "history-panel" ) , true );
    Pager.search( "history-table" , "history-search" , () => this.refresh() );
    Takeout.init();
    Dom.get( "history-kind" ).addEventListener( "change" , () => this.refresh() );
    Dom.get( "history-until" ).addEventListener( "change" , () => this.refresh() );
    Changes.watch( "youtube" , { screen: "history" , refresh: () => this.refresh() } );
  },

  params() {
    return { ...Pager.params( "history-table" ) , kind: Dom.get( "history-kind" ).value , until: Dom.get( "history-until" ).value };
  },

  async refresh() {
    const params = this.params();
    Pager.filters[ "history-table" ] = params.kind || params.until ? { kind: params.kind , until: params.until } : {};
    const body = Dom.get( "history-table" ).querySelector( "tbody" );
    const page = await Pager.load( "history-table" , "entries" , ( offset ) => Api.history( offset , params ) , ( entry ) => {
      const last = body.lastElementChild;
      if ( !last || last.dataset.day !== entry.day ) body.append( this.heading( entry.day ) );
      body.append( this.row( entry ) );
    } );
    if ( page ) Dom.text( Dom.get( "history-count" ) , I18n.get( "history.count" ).replace( "{count}" , page.total.toLocaleString() ) );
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
    return Dom.el( "tr" , { attrs: { "data-day": entry.day , "data-key": entry.day + " " + entry.video.id } , children: [
      Dom.el( "td" , { children: [ Videos.cell( entry.video , entry.video.channel_title , true ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , children: Videos.watched( entry.video ) } ),
      Dom.el( "td" , { class: "text-nowrap" , children: this.times( entry ) } ),
    ] } );
  },
};

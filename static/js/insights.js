// The Insights screen: what the watch history adds up to. The server does the
// counting; this draws it as figures, two charts and two top lists.
const Insights = {
  turn: 0,

  init() {
    Dom.show( Dom.get( "insights-panel" ) , true );
    [ "insights-range" , "insights-kind" ].forEach( ( id ) => Dom.get( id ).addEventListener( "change" , () => this.refresh() ) );
    Changes.watch( "youtube" , { screen: "insights" , refresh: () => this.refresh() } );
  },

  // 2026-12-31 for this many days back, in this computer's own calendar.
  daysAgo( days ) {
    const then = new Date();
    then.setDate( then.getDate() - days );
    return [ then.getFullYear() , String( then.getMonth() + 1 ).padStart( 2 , "0" ) , String( then.getDate() ).padStart( 2 , "0" ) ].join( "-" );
  },

  params() {
    const range = Dom.get( "insights-range" ).value;
    return {
      kind: Dom.get( "insights-kind" ).value ,
      since: range === "all" ? "" : this.daysAgo( Number( range ) ) ,
      // Minutes ahead of UTC, so the hours and days are the reader's own.
      tz_offset: -new Date().getTimezoneOffset() ,
    };
  },

  async refresh() {
    const turn = this.turn += 1;
    let data;
    try {
      data = await Api.historyInsights( this.params() );
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    // An older answer arriving late is dropped.
    if ( turn !== this.turn ) return;
    Dom.show( Dom.get( "insights-empty" ) , data.plays === 0 );
    Dom.show( Dom.get( "insights-content" ) , data.plays > 0 );
    if ( data.plays === 0 ) return;
    this.tiles( data );
    Dom.get( "insights-months" ).replaceChildren( ...( data.months.length > 0 ? [ Charts.monthBars( data.months ) ] : [] ) );
    Dom.get( "insights-heatmap" ).replaceChildren( Charts.heatmap( data.hours ) );
    Dom.text( Dom.get( "insights-heat-note" ) , I18n.get( "insights.heat_note" ).replace( "{count}" , data.timed_plays.toLocaleString() ) );
    this.videos( data.top_videos );
    this.channels( data.top_channels );
  },

  days( count ) {
    return count === 1 ? I18n.get( "insights.day" ) : I18n.get( "insights.days" ).replace( "{count}" , count.toLocaleString() );
  },

  tiles( data ) {
    const word = ( key ) => I18n.get( "insights." + key );
    const streak = data.longest_streak;
    const share = data.watch_seconds > 0 ? Math.round( 100 * data.measured_seconds / data.watch_seconds ) : 0;
    Dom.get( "insights-tiles" ).replaceChildren(
      Charts.tile( word( "tile_plays" ) , data.plays.toLocaleString() ) ,
      Charts.tile( word( "tile_videos" ) , data.videos.toLocaleString() ) ,
      Charts.tile( word( "tile_rewatched" ) , data.rewatched.toLocaleString() ) ,
      Charts.tile( word( "tile_channels" ) , data.channels.toLocaleString() ) ,
      Charts.tile( word( "tile_time" ) , Charts.duration( data.watch_seconds ) , data.watch_seconds > 0 ? word( "tile_time_sub" ).replace( "{percent}" , String( share ) ) : "" ) ,
      Charts.tile( word( "tile_active" ) , data.active_days.toLocaleString() ) ,
      Charts.tile( word( "tile_longest" ) , this.days( streak.days ) , streak.days > 0 ? word( "range_sub" ).replace( "{start}" , Charts.date( streak.start ) ).replace( "{end}" , Charts.date( streak.end ) ) : "" ) ,
      Charts.tile( word( "tile_current" ) , this.days( data.current_streak ) ) ,
      Charts.tile( word( "tile_busiest" ) , data.busiest_day ? Charts.date( data.busiest_day ) : "–" , data.busiest_day ? word( "tile_busiest_sub" ).replace( "{plays}" , data.busiest_day_plays.toLocaleString() ) : "" ) ,
    );
  },

  rank( number ) {
    return Dom.el( "td" , { class: "text-body-secondary" , text: number } );
  },

  videos( videos ) {
    const body = Dom.get( "insights-videos" ).querySelector( "tbody" );
    body.replaceChildren( ...videos.map( ( entry , index ) => WatchHistory.openable( Dom.el( "tr" , { attrs: { "data-key": entry.video.id } , children: [
      this.rank( index + 1 ),
      Dom.el( "td" , { children: [ Menu.beside( Videos.cell( entry.video , entry.video.channel_title , true ) ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , text: entry.plays.toLocaleString() } ),
      Dom.el( "td" , { class: "text-nowrap" , text: Charts.duration( entry.watch_seconds ) } ),
    ] } ) , entry.video.id ) ) );
    Pager.label( "insights-videos" );
  },

  channels( channels ) {
    const body = Dom.get( "insights-channels" ).querySelector( "tbody" );
    body.replaceChildren( ...channels.map( ( entry , index ) => {
      const name = entry.channel || I18n.get( "insights.no_channel" );
      const link = entry.channel_id
        ? Dom.el( "a" , { text: name , attrs: { href: "https://www.youtube.com/channel/" + encodeURIComponent( entry.channel_id ) , target: "_blank" , rel: "noopener noreferrer" } } )
        : Dom.el( "span" , { text: name } );
      return Dom.el( "tr" , { children: [
        this.rank( index + 1 ),
        Dom.el( "td" , { children: [ link ] } ),
        Dom.el( "td" , { class: "text-nowrap" , text: entry.plays.toLocaleString() } ),
        Dom.el( "td" , { class: "text-nowrap" , text: entry.videos.toLocaleString() } ),
        Dom.el( "td" , { class: "text-nowrap" , text: Charts.duration( entry.seconds ) } ),
      ] } );
    } ) );
    Pager.label( "insights-channels" );
  },
};

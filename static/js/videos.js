// How a video and a channel are drawn, shared by every screen that lists them.
const Videos = {
  // 3723 seconds is "1:02:03".
  length( seconds ) {
    if ( seconds === null || seconds === undefined ) return "";
    const parts = [ Math.floor( seconds / 3600 ) , Math.floor( seconds / 60 ) % 60 , seconds % 60 ];
    if ( parts[ 0 ] === 0 ) parts.shift();
    return parts.map( ( part , index ) => index === 0 ? String( part ) : String( part ).padStart( 2 , "0" ) ).join( ":" );
  },

  // 5400 seconds is "1 h 30 min": a total, where the seconds do not matter.
  total( seconds ) {
    const minutes = Math.round( seconds / 60 );
    if ( minutes < 60 ) return I18n.get( "videos.minutes" ).replace( "{minutes}" , String( minutes ) );
    return I18n.get( "videos.hours" ).replace( "{hours}" , Math.floor( minutes / 60 ).toLocaleString() ).replace( "{minutes}" , String( minutes % 60 ) );
  },

  count( value ) {
    return value === null || value === undefined ? "" : value.toLocaleString();
  },

  url( id ) {
    return "https://www.youtube.com/watch?v=" + encodeURIComponent( id );
  },

  // Only YouTube's own picture hosts load (the content policy), so anything
  // else is left out rather than shown broken.
  picture( src , className ) {
    if ( !/^https:\/\/(i\.ytimg\.com|yt3\.ggpht\.com|yt3\.googleusercontent\.com)\//.test( src || "" ) ) {
      return Dom.el( "span" , { class: className , attrs: { "aria-hidden": "true" } } );
    }
    return Dom.el( "img" , { class: className , attrs: { src: src , alt: "" , loading: "lazy" , decoding: "async" , referrerpolicy: "no-referrer" } } );
  },

  // The picture with the length in its corner and how far the video got along
  // its foot, as YouTube draws it.
  still( video ) {
    const seen = video.watched;
    const got = seen ? Math.max( seen.percent || 0 , seen.estimate || 0 ) : 0;
    return Dom.el( "span" , { class: "video-still" , children: [
      this.picture( video.thumbnail , "video-picture" ),
      ...( video.duration ? [ Dom.el( "span" , { class: "video-length" , text: this.length( video.duration ) } ) ] : [] ),
      ...( got > 0 ? [ Dom.el( "progress" , { class: "video-got" , attrs: { max: "100" , value: String( got ) , "aria-hidden": "true" } } ) ] : [] ),
    ] } );
  },

  // What YouTube calls a video: a film or episode shown under its real title
  // keeps it in real.youtube_title. What is sent back to the server is that.
  youtubeTitle( video ) { return video.real ? video.real.youtube_title : video.title; },

  // Small icon links next to the title of a film or episode, to read about it.
  // A link is drawn only for an address that starts with https://.
  LINKS: [
    { field: "imdb" , icon: "ticket-perforated" , key: "titles.link_imdb" },
    { field: "parents_guide" , icon: "shield-exclamation" , key: "titles.link_parents" },
    { field: "apple_tv" , icon: "apple" , key: "titles.link_apple" },
    { field: "wikipedia" , icon: "wikipedia" , key: "titles.link_wikipedia" },
  ],

  // Answers a span of links, or null when there are none.
  links( video ) {
    const real = video.real;
    if ( !real ) return null;
    const found = this.LINKS.filter( ( each ) => /^https:\/\//.test( real[ each.field ] || "" ) ).map( ( each ) => {
      const name = I18n.get( each.key );
      const label = I18n.get( "titles.link_label" ).replace( "{name}" , () => name ).replace( "{title}" , () => video.title || video.id );
      const link = Dom.el( "a" , {
        class: "real-link",
        attrs: { href: real[ each.field ] , target: "_blank" , rel: "noopener noreferrer" , "aria-label": label , title: name },
        children: [ Dom.el( "i" , { class: "bi bi-" + each.icon , attrs: { "aria-hidden": "true" } } ) ],
      } );
      // Not the row's own press: it must not start the video or open its details.
      link.addEventListener( "click" , ( event ) => event.stopPropagation() );
      return link;
    } );
    return found.length === 0 ? null : Dom.el( "span" , { class: "real-links" , children: found } );
  },

  // A direct link (app/lists/store.py) that no playlist remembers has no
  // address any more.
  lost( video ) { return /^f-[0-9a-f]{16}$/.test( video.id ) && !video.url; },

  // The picture, the title as a link to the player, and a line under it. still
  // draws the length and progress on the picture, for a list with no column
  // for them.
  cell( video , line , still ) {
    // One that is private, deleted or not out yet can only be looked at on YouTube.
    const lost = this.lost( video );
    const plays = !video.gone && !lost && video.kind !== "upcoming";
    const title = Dom.el( lost ? "span" : "a" , {
      class: "video-title",
      text: video.title || video.id,
      attrs: lost ? {} : plays ? { href: Player.path( video.id ) } : { href: this.url( video.id ) , target: "_blank" , rel: "noopener noreferrer" },
    } );
    // For its menu (menu.js).
    if ( !lost ) title.video = video;
    if ( plays ) {
      title.playerItem = Player.itemOf( video );
      title.addEventListener( "click" , () => Player.choose( title ) );
    }
    const under = [ line ];
    if ( video.gone || lost ) under.push( I18n.get( "videos.gone" ) );
    else if ( video.kind !== "video" ) under.push( I18n.get( "videos.kind_" + video.kind ) );
    const picture = still ? this.still( video ) : this.picture( video.thumbnail , "video-picture" );
    // For a mouse or a finger. The title is the link for everything else.
    picture.addEventListener( "click" , () => title.click() );
    return Dom.el( "div" , { class: "video" , children: [
      picture,
      Dom.el( "div" , { class: "video-words" , children: [
        title,
        ...[ this.links( video ) ].filter( Boolean ),
        Dom.el( "div" , { class: "small text-body-secondary" , text: under.filter( Boolean ).join( " · " ) } ),
        ...( plays ? [ CensorMarks.mark( video.id ) ] : [] ),
      ] } ),
    ] } );
  },

  // How long it was watched and how much of it was seen, or nothing.
  watched( video ) {
    const seen = video.watched;
    if ( !seen ) return [];
    if ( seen.seconds === 0 ) return seen.estimate ? [ this.estimate( seen.estimate , "videos.estimate" , "" ) , this.watchedBar( seen.estimate ) ] : [];
    const time = this.length( seen.seconds );
    if ( seen.percent === null ) return [ Dom.el( "div" , { text: time } ) ];
    const words = I18n.get( "videos.watched" ).replace( "{time}" , time ).replace( "{percent}" , String( seen.percent ) );
    const lines = [ Dom.el( "div" , { text: words } ) , this.watchedBar( seen.percent ) ];
    // Watched further somewhere the extension could not see, like a phone.
    if ( seen.estimate > seen.percent + 5 ) lines.push( this.estimate( seen.estimate , "videos.estimate_further" , "small text-body-secondary" ) );
    return lines;
  },

  estimate( percent , words , look ) {
    return Dom.el( "div" , { class: look , text: I18n.get( words ).replace( "{percent}" , String( percent ) ) , attrs: { title: I18n.get( "videos.estimate_title" ) } } );
  },

  watchedBar( percent ) {
    return Dom.el( "progress" , { class: "watched-bar" , attrs: { max: "100" , value: String( percent ) , "aria-hidden": "true" } } );
  },

  row( video ) {
    return Dom.el( "tr" , { attrs: { "data-key": video.id } , children: [
      Dom.el( "td" , { children: [ this.cell( video , video.channel_title ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , text: this.length( video.duration ) } ),
      Dom.el( "td" , { class: "text-nowrap" , children: this.watched( video ) } ),
      Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( video.published_at ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , text: this.count( video.views ) } ),
    ] } );
  },
};

// The My channel screen: this person's own uploads, a new upload, and the
// comments on their videos. It is read from YouTube when the screen is first
// opened and on Refresh, not on every change, because each read costs units.
const Channel = {
  loaded: false,
  // The next page of each list, as YouTube names it.
  nextUploads: null,
  nextComments: null,
  // The upload under way, so it can be cancelled.
  sending: null,

  init() {
    Dom.show( Dom.get( "channel-panel" ) , true );
    Dom.onPress( Dom.get( "channel-refresh" ) , () => this.refresh() );
    Dom.onPress( Dom.get( "uploads-more" ) , () => this.loadUploads( this.nextUploads ) );
    Dom.onPress( Dom.get( "comments-more" ) , () => this.loadComments( this.nextComments ) );
    Dom.onPress( Dom.get( "comments-allow" ) , () => Connections.connect( true ) );
    Dom.onSubmit( Dom.get( "comments-form" ) , async ( event ) => {
      event.preventDefault();
      await this.loadComments( null );
    } );
    Dom.onSubmit( Dom.get( "upload-form" ) , async ( event ) => {
      event.preventDefault();
      await this.upload();
    } );
    Dom.onPress( Dom.get( "upload-cancel" ) , () => {
      if ( this.sending ) this.sending.abort();
    } );
    window.addEventListener( "beforeunload" , ( event ) => {
      if ( this.sending ) event.preventDefault();
    } );
    window.addEventListener( "nav" , ( event ) => {
      if ( event.detail.screen === "channel" && !this.loaded ) this.refresh();
    } );
  },

  async refresh() {
    let status;
    try {
      status = await Api.youtube();
    } catch ( error ) {
      Edits.failed( error );
      return;
    }
    const ready = Boolean( status.channel ) && status.channel.status !== "revoked";
    this.loaded = ready;
    Dom.show( Dom.get( "channel-none" ) , !ready );
    Dom.show( Dom.get( "channel-cards" ) , ready );
    if ( !ready ) return;
    const comments = status.channel.comments;
    Dom.show( Dom.get( "comments-off" ) , !comments );
    Dom.show( Dom.get( "comments-on" ) , comments );
    await Promise.all( [ this.loadUploads( null ) , comments ? this.loadComments( null ) : null ] );
  },

  // Puts a page of rows in a table, after those there when it is a later page.
  fill( table , rows , later , more , next ) {
    const element = Dom.get( table );
    const body = element.querySelector( "tbody" );
    if ( later ) body.append( ...rows );
    else Dom.swap( body , ...rows );
    if ( body.rows.length === 0 ) Pager.empty( element );
    Pager.label( table );
    Dom.show( Dom.get( more ) , Boolean( next ) );
  },

  button( key , press , look = "btn-outline-secondary" ) {
    return Dom.el( "button" , { class: "btn btn-sm " + look , text: I18n.get( key ) , attrs: { type: "button" , "data-write": "" } , on: { click: press } } );
  },

  // -- uploads -----------------------------------------------------------------

  async loadUploads( page ) {
    try {
      const found = await Api.uploads( page );
      this.nextUploads = found.next;
      this.fill( "uploads-table" , found.uploads.map( ( video ) => this.uploadRow( video ) ) , Boolean( page ) , "uploads-more" , found.next );
    } catch ( error ) {
      Edits.failed( error );
    }
  },

  uploadRow( video ) {
    const privacy = I18n.get( "playlists.privacy_" + video.privacy ) || video.privacy;
    const when = video.publish_at ? Managed.words( "channel.publishes" , { when: new Date( video.publish_at ).toLocaleString() } ) : "";
    const words = Videos.cell( { ...video , kind: "video" } , when , true );
    const title = words.querySelector( ".video-title" );
    title.menu = { own: [ { key: "channel.thumbnail" , icon: "image" , run: () => this.thumbnail( video ) } ] };
    return Dom.el( "tr" , { attrs: { "data-key": video.id } , children: [
      Dom.el( "td" , { children: [ words ] } ),
      Dom.el( "td" , { text: privacy } ),
      Dom.el( "td" , { class: "text-nowrap" , children: [ Dom.when( video.published_at ) ] } ),
      Dom.el( "td" , { class: "text-nowrap" , text: Videos.count( video.views ) } ),
      Dom.el( "td" , { class: "text-nowrap" , text: Videos.count( video.likes ) } ),
      Dom.el( "td" , { class: "text-nowrap" , text: Videos.count( video.comments ) } ),
      Dom.el( "td" , { class: "text-end" , children: [ Dom.rowActions( video.title , [ this.button( "channel.edit" , () => this.edit( video ) ) , Menu.dots( title ) ] ) ] } ),
    ] } );
  },

  tags( text ) {
    return text.split( "," ).map( ( tag ) => tag.trim() ).filter( Boolean );
  },

  async edit( video ) {
    const saved = await Dom.form( {
      title: I18n.get( "channel.edit" ),
      fields: [
        { name: "title" , label: I18n.get( "channel.title" ) , value: video.title , required: true , maxLength: 100 },
        { name: "description" , type: "textarea" , label: I18n.get( "channel.about" ) , value: video.description , maxLength: 5000 },
        { name: "tags" , label: I18n.get( "channel.tags" ) , help: I18n.get( "channel.tags_help" ) , value: video.tags.join( ", " ) },
        PlaylistTools.privacyField( video.privacy ),
      ],
      // Only what was changed is sent, so what YouTube has stays otherwise.
      save: ( values ) => {
        const wanted = { ...values , tags: this.tags( values.tags ) };
        const changed = Object.fromEntries( Object.entries( wanted ).filter( ( [ name , value ] ) => JSON.stringify( value ) !== JSON.stringify( video[ name ] ) ) );
        return Object.keys( changed ).length > 0 ? Api.editUpload( video.id , changed ) : true;
      },
    } );
    if ( !saved ) return;
    Dom.toast( I18n.get( "ui.saved" ) , "ok" );
    await this.loadUploads( null );
  },

  async thumbnail( video ) {
    const saved = await Dom.form( {
      title: I18n.get( "channel.thumbnail" ),
      fields: [ { name: "file" , type: "file" , accept: "image/*" , label: I18n.get( "tools.cover_file" ) , help: I18n.get( "channel.thumbnail_help" ) , required: true } ],
      save: async ( values ) => Api.setThumbnail( video.id , await Pictures.read( values.file , 1280 , 720 ) ),
    } );
    if ( saved ) Dom.toast( I18n.get( "channel.thumbnail_saved" ) , "ok" );
  },

  // The server opens the upload; the file then goes from here to Google.
  async upload() {
    const file = Dom.get( "upload-file" ).files[ 0 ];
    if ( !file ) {
      App.showError( I18n.get( "channel.file_missing" ) );
      return;
    }
    const type = file.type || "application/octet-stream";
    const bar = Dom.get( "upload-bar" );
    const status = Dom.get( "upload-status" );
    try {
      const opened = await Api.startUpload( {
        title: Dom.get( "upload-title" ).value.trim(),
        description: Dom.get( "upload-about" ).value,
        tags: this.tags( Dom.get( "upload-tags" ).value ),
        privacy: Dom.get( "upload-privacy" ).value,
        made_for_kids: Dom.get( "upload-kids" ).checked,
        notify: Dom.get( "upload-notify" ).checked,
        size: file.size,
        type: type,
      } );
      bar.value = 0;
      Dom.text( status , "" );
      Dom.show( Dom.get( "upload-progress" ) , true );
      const result = await this.sendFile( opened.url , file , type , ( done ) => {
        bar.value = done;
        Dom.text( status , Managed.words( "channel.uploading" , { percent: Math.floor( 100 * done ) } ) );
      } );
      if ( result === "cancelled" ) {
        Dom.toast( I18n.get( "channel.cancelled" ) , "ok" );
        return;
      }
      Dom.toast( I18n.get( "channel.uploaded" ) , "ok" );
      Dom.get( "upload-form" ).reset();
      await this.loadUploads( null );
    } catch ( error ) {
      Edits.failed( error );
    } finally {
      Dom.show( Dom.get( "upload-progress" ) , false );
    }
  },

  // XMLHttpRequest, since fetch does not say how much of a body has gone.
  sendFile( url , file , type , progress ) {
    return new Promise( ( resolve , reject ) => {
      const request = new XMLHttpRequest();
      const end = ( settle , value ) => () => {
        this.sending = null;
        settle( value );
      };
      const failed = end( reject , new Error( I18n.get( "channel.upload_failed" ) ) );
      request.upload.addEventListener( "progress" , ( event ) => {
        if ( event.lengthComputable ) progress( event.loaded / event.total );
      } );
      request.addEventListener( "load" , () => ( request.status >= 200 && request.status < 300 ? end( resolve , "sent" ) : failed )() );
      request.addEventListener( "error" , failed );
      request.addEventListener( "abort" , end( resolve , "cancelled" ) );
      request.open( "PUT" , url );
      request.setRequestHeader( "Content-Type" , type );
      this.sending = request;
      request.send( file );
    } );
  },

  // -- comments ----------------------------------------------------------------

  async loadComments( page ) {
    const held = Dom.get( "comments-show" ).value === "held";
    try {
      const found = await Api.comments( { held: held ? "true" : "" , q: Dom.get( "comments-q" ).value.trim() } , page );
      this.nextComments = found.next;
      this.fill( "comments-table" , found.threads.map( ( thread ) => this.threadRow( thread , held ) ) , Boolean( page ) , "comments-more" , found.next );
    } catch ( error ) {
      Edits.failed( error );
    }
  },

  words( comment ) {
    return Dom.el( "div" , { class: "video align-items-start mb-2" , children: [
      Videos.picture( comment.picture , "channel-picture" ),
      Dom.el( "div" , { class: "video-words" , children: [
        Dom.el( "strong" , { text: comment.author + " " } ),
        Dom.el( "span" , { class: "small text-body-secondary" , children: [ Dom.when( comment.at ) ] } ),
        Dom.el( "div" , { class: "comment-text" , text: comment.text } ),
      ] } ),
    ] } );
  },

  threadRow( thread , held ) {
    const comment = thread.comment;
    const hidden = thread.reply_count - thread.replies.length;
    const link = Videos.url( thread.video_id ) + "&lc=" + encodeURIComponent( comment.id );
    const act = ( key , what , ask , look ) => this.button( key , () => this.moderate( comment.id , what , ask ) , look );
    return Dom.el( "tr" , { attrs: { "data-key": comment.id } , children: [
      Dom.el( "td" , { children: [
        this.words( comment ),
        Dom.el( "div" , { class: "ms-5" , children: [
          ...thread.replies.map( ( reply ) => this.words( reply ) ),
          ...( hidden > 0 ? [ Dom.el( "p" , { class: "small text-body-secondary mb-1" , text: Managed.words( "channel.more_replies" , { count: Videos.count( hidden ) } ) } ) ] : [] ),
        ] } ),
        Dom.el( "a" , { class: "small" , text: I18n.get( "channel.on_youtube" ) , attrs: { href: link , target: "_blank" , rel: "noopener noreferrer" } } ),
      ] } ),
      Dom.el( "td" , { class: "text-end" , attrs: { "data-write": "" } , children: [ Dom.rowActions( comment.author , [
        held ? act( "channel.publish" , "publish" , "" ) : null,
        thread.can_reply && !held ? this.button( "channel.reply" , () => this.reply( comment ) ) : null,
        comment.mine
          ? act( "channel.delete" , "delete" , "channel.delete_confirm" , "btn-outline-danger" )
          : act( "channel.reject" , "reject" , "channel.reject_confirm" , "btn-outline-danger" ),
      ] ) ] } ),
    ] } );
  },

  async reply( comment ) {
    const sent = await Dom.form( {
      title: Managed.words( "channel.reply_heading" , { name: comment.author } ),
      submit: I18n.get( "channel.reply" ),
      fields: [ { name: "text" , type: "textarea" , label: I18n.get( "channel.reply_text" ) , help: I18n.get( "channel.reply_help" ) , maxLength: 10000 , required: true } ],
      save: ( values ) => Api.replyToComment( comment.id , values.text ),
    } );
    if ( sent ) await this.loadComments( null );
  },

  async moderate( id , what , ask ) {
    if ( ask && !await Dom.confirm( I18n.get( ask ) ) ) return;
    try {
      await Api.moderateComment( id , what );
      await this.loadComments( null );
    } catch ( error ) {
      Edits.failed( error );
    }
  },
};

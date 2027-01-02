// Every call to the server goes through here, so the things that are easy to
// forget -- sending the cookie, attaching the CSRF token, turning a non-2xx
// response into a real Error -- happen once instead of at each call site.
const Api = {
  csrfToken: null,

  async request( path , options ) {
    const settings = options || {};
    let response;
    try {
      response = await fetch( path , {
        method: settings.method || "GET",
        // The session cookie is the only credential; without this an
        // authenticated request silently arrives as an anonymous one.
        credentials: "same-origin",
        headers: settings.headers || { "Content-Type": "application/json" },
        body: settings.raw || ( settings.body ? JSON.stringify( settings.body ) : undefined ),
        // Goes out even when the page is being left.
        keepalive: Boolean( settings.keepalive ),
      } );
    } catch ( networkError ) {
      // Never reached the server, so only the browser can log it. Its own
      // words for this ("Failed to fetch") mean nothing to anyone reading them.
      Track.failed( path , 0 );
      throw new Error( I18n.get( "errors.network" ) || networkError.message );
    }

    // Which build answered: a page left open across a deploy hears about it
    // here (fresh.js). Not every page loads fresh.js.
    if ( typeof Fresh !== "undefined" ) Fresh.heard( response.headers.get( "X-App-Version" ) );

    let payload = {};
    try {
      payload = await response.json();
    } catch ( parseError ) {
      payload = {};
    }

    if ( !response.ok ) {
      if ( response.status >= 500 ) Track.failed( path , response.status );
      // 401 only ever means "no session": a wrong password is a 400 and a
      // wrong code a 403. Api.me() reports it instead, for the page to decide.
      if ( response.status === 401 && path !== "/api/me" && App.currentUser ) this.sessionEnded();
      const error = new Error( this.failureText( payload , response ) );
      error.status = response.status;
      // The whole body, for callers that need more than the code (the
      // Settings screen's problems list, a 409's current version).
      error.payload = payload;
      throw error;
    }
    return payload;
  },

  // The session is gone (it expired, or was signed out from another device), so
  // nothing on this page can work. Say so, rather than leaving every button to
  // fail one at a time.
  sessionEnded() {
    if ( typeof Cached !== "undefined" ) Cached.forget();
    window.location.replace( "/signed-out/ended" );
  },

  // A failure on the server's side comes with a reference, which is the one
  // thing that lets whoever reads it out be matched to a line in the log.
  failureText( payload , response ) {
    const text = payload.error || response.statusText;
    if ( !payload.request_id ) return text;
    const worded = I18n.get( "errors.reference" );
    return worded ? worded.replace( "{reference}" , payload.request_id ) : text;
  },

  // Any state-changing call carries the per-session CSRF token in the body.
  // Wrapping it here means a new endpoint cannot forget it.
  async post( path , body ) {
    return this.request( path , {
      method: "POST",
      body: Object.assign( {} , body || {} , { csrf_token: this.csrfToken } ),
    } );
  },

  async me() {
    try {
      const payload = await this.request( "/api/me" );
      this.csrfToken = payload.csrf_token;
      return payload;
    } catch ( error ) {
      if ( error.status === 401 ) return { authenticated: false };
      throw error;
    }
  },

  // The one POST with no CSRF token: there is no session yet to hold one.
  // The server guards it by requiring this JSON body instead -- see the
  // login route on the server side.
  login( credential ) {
    return this.request( "/api/login" , { method: "POST" , body: { credential: credential } } );
  },

  // What the signed-out page needs: whether passwords are on, and the salt.
  loginOptions() { return this.request( "/api/login/options" ); },

  // Signing in by password, and giving the code an account with two-factor
  // on is asked for. No session yet, so the same rule as login().
  passwordLogin( username , digest ) {
    return this.request( "/api/login/password" , { method: "POST" , body: { username: username , password_digest: digest } } );
  },
  finishSignIn( challenge , code ) {
    return this.request( "/api/login/two-factor" , { method: "POST" , body: { challenge: challenge , code: code } } );
  },

  // Invite links: no session yet either, so the same JSON-body rule as
  // login() applies. The credential always goes in the body.
  joinInfo( credential )                { return this.request( "/api/join/info" , { method: "POST" , body: { credential: credential } } ); },
  joinMatch( credential , name )        { return this.request( "/api/join/match" , { method: "POST" , body: { credential: credential , display_name: name } } ); },
  joinCreate( credential , name )       { return this.request( "/api/join/create" , { method: "POST" , body: { credential: credential , display_name: name } } ); },
  joinClaim( credential , userId , pin ) {
    return this.request( "/api/join/claim" , { method: "POST" , body: { credential: credential , user_id: userId , pin: pin || "" } } );
  },

  // expect is the name the caller believes is stored. The server refuses
  // with a 409 when it is not, so an undo never overwrites a rename made
  // somewhere else in the meantime.
  rename( displayName , expect ) {
    const body = { display_name: displayName };
    if ( expect !== undefined ) body.expect = expect;
    return this.post( "/api/account/rename" , body );
  },
  setPin( pin )                { return this.post( "/api/account/pin" , { pin: pin } ); },
  // The whole set of changed keys; {} puts them all back. See shortcuts.js.
  setShortcuts( shortcuts )    { return this.post( "/api/account/shortcuts" , { shortcuts: shortcuts } ); },
  // Your whole list of themes (null: back to the defaults), the built-in
  // themes it has seen and the one you use; or only the one you use. See theme.js.
  setThemes( themes , id , builtins ) { return this.post( "/api/account/themes" , { themes: themes , theme_id: id , builtins: builtins || 0 } ); },
  setTheme( id )               { return this.post( "/api/account/theme" , { theme_id: id } ); },
  // The themes everyone without their own list sees; null is the built-in ones.
  themeDefaults()              { return this.request( "/api/admin/theme-defaults" ); },
  setThemeDefaults( themes , builtins ) { return this.post( "/api/admin/theme-defaults" , { themes: themes , builtins: builtins || 0 } ); },
  // digest is what password.js derived; the password itself is never sent.
  // An empty digest removes the password.
  setPassword( username , digest , code ) {
    return this.post( "/api/account/password" , { username: username , password_digest: digest , code: code } );
  },
  startTwoFactor()             { return this.post( "/api/account/two-factor/start" ); },
  confirmTwoFactor( code )     { return this.post( "/api/account/two-factor/confirm" , { code: code } ); },
  disableTwoFactor( code )     { return this.post( "/api/account/two-factor/disable" , { code: code } ); },
  // options is LoginLinks.body: how often and how long the link works.
  createMyLoginLink( options ) { return this.post( "/api/account/login-link" , options ); },
  cancelMyLoginLink()          { return this.post( "/api/account/login-link/cancel" ); },
  logout() {
    if ( typeof Cached !== "undefined" ) Cached.forget();
    return this.post( "/api/logout" );
  },
  // The one POST with no CSRF token, like login: opening a view link spends it.
  // auto is the page opening it with no button pressed; a link not made for
  // that answers 409 and spends nothing.
  openView( credential , auto ) {
    const body = { credential: credential };
    if ( auto ) body.auto = true;
    return this.request( "/api/view" , { method: "POST" , body: body } );
  },
  // View links: this account shown read-only to whoever holds the link.
  // options is ViewLinks.body: label, uses and expiry, with defaults left out.
  viewLinks()                  { return this.request( "/api/account/view-links" ); },
  createViewLink( options )    { return this.post( "/api/account/view-links" , options ); },
  revokeViewLink( linkId )     { return this.post( "/api/account/view-links/" + encodeURIComponent( linkId ) + "/revoke" ); },
  userViewLinks( userId )      { return this.request( "/api/admin/users/" + userId + "/view-links" ); },
  createUserViewLink( userId , options ) { return this.post( "/api/admin/users/" + userId + "/view-links" , options ); },
  revokeUserViewLink( userId , linkId ) {
    return this.post( "/api/admin/users/" + userId + "/view-links/" + encodeURIComponent( linkId ) + "/revoke" );
  },
  // Mirrors (admin only): one account's data kept copied into another's.
  mirrors( userId )            { return this.request( "/api/admin/mirrors" + this.query( { user_id: userId } ) ); },
  createMirror( fromUserId , toUserId , twoWay , onNameClash ) {
    return this.post( "/api/admin/mirrors" , { from_user_id: fromUserId , to_user_id: toUserId , two_way: twoWay , on_name_clash: onNameClash } );
  },
  syncMirror( mirrorId )       { return this.post( "/api/admin/mirrors/" + encodeURIComponent( mirrorId ) + "/sync" ); },
  deleteMirror( mirrorId , removeCopies ) {
    return this.post( "/api/admin/mirrors/" + encodeURIComponent( mirrorId ) + "/delete" , { remove_copies: removeCopies } );
  },
  listTeam( offset )           { return this.request( "/api/team" + this.query( { offset: offset } ) ); },
  // params is what Pager.params answers: the table's sort and search, or nothing.
  listUsers( offset , params ) { return this.request( "/api/admin/users" + this.query( { offset: offset , ...params } ) ); },
  userSessions( userId , offset ) { return this.request( "/api/admin/users/" + userId + "/sessions" + this.query( { offset: offset } ) ); },
  revokeUserSession( userId , sessionId ) {
    return this.post( "/api/admin/users/" + userId + "/sessions/" + encodeURIComponent( sessionId ) + "/revoke" );
  },
  createUser( name , role , options ) { return this.post( "/api/admin/users" , Object.assign( { display_name: name , role: role } , options ) ); },
  renameUser( userId , name , expect ) { return this.post( "/api/admin/users/" + userId + "/rename" , { display_name: name , expect: expect } ); },
  setUserRole( userId , role ) { return this.post( "/api/admin/users/" + userId + "/role" , { role: role } ); },
  setUserExpiry( userId , expiresAt ) { return this.post( "/api/admin/users/" + userId + "/expiry" , { expires_at: expiresAt } ); },
  reissueLogin( userId , options ) { return this.post( "/api/admin/users/" + userId + "/reissue-login" , options ); },
  cancelLoginLink( userId )    { return this.post( "/api/admin/users/" + userId + "/cancel-login-link" ); },
  setDisabled( userId , flag ) { return this.post( "/api/admin/users/" + userId + "/disabled" , { disabled: flag } ); },
  revokeAccess( userId )       { return this.post( "/api/admin/users/" + userId + "/revoke-access" ); },
  deleteUser( userId )         { return this.post( "/api/admin/users/" + userId + "/delete" ); },
  resetTwoFactor( userId )     { return this.post( "/api/admin/users/" + userId + "/reset-two-factor" ); },
  setPasswordAccess( userId , allowed ) {
    return this.post( "/api/owner/users/" + userId + "/password-access" , { allowed: allowed } );
  },
  listInvites( offset , params ) { return this.request( "/api/admin/invite-links" + this.query( { offset: offset , ...params } ) ); },
  createInvite( label , maxUses , days , role ) {
    return this.post( "/api/admin/invite-links" , { label: label , max_uses: maxUses , days: days , role: role || "user" } );
  },
  renameInvite( linkId , label , expect ) {
    return this.post( "/api/admin/invite-links/" + encodeURIComponent( linkId ) + "/rename" , { label: label , expect: expect } );
  },
  // days left out keeps the expiry.
  setInviteLimits( linkId , maxUses , days ) {
    return this.post( "/api/admin/invite-links/" + encodeURIComponent( linkId ) + "/limits" , days === null ? { max_uses: maxUses } : { max_uses: maxUses , days: days } );
  },
  switchOnInvite( linkId )     { return this.post( "/api/admin/invite-links/" + encodeURIComponent( linkId ) + "/switch-on" ); },
  revokeInvite( linkId )       { return this.post( "/api/admin/invite-links/" + encodeURIComponent( linkId ) + "/revoke" ); },
  deleteInvite( linkId )       { return this.post( "/api/admin/invite-links/" + encodeURIComponent( linkId ) + "/delete" ); },
  restoreInvite( linkId )      { return this.post( "/api/admin/invite-links/" + encodeURIComponent( linkId ) + "/restore" ); },

  // API keys. createKey's expiresInDays is passed through as-is including null,
  // because the server reads absent as "use the default" and 0 as "never
  // expires" -- collapsing them here would lose the distinction.
  listKeys( offset , params )  { return this.request( "/api/keys" + this.query( { offset: offset , ...params } ) ); },
  createKey( name , role , expiresInDays ) {
    return this.post( "/api/keys" , { name: name , role: role , expires_in_days: expiresInDays } );
  },
  // expect is the name it is replacing: see Undo in the frontend reference.
  renameKey( keyId , name , expect ) {
    return this.post( "/api/keys/" + encodeURIComponent( keyId ) + "/rename" , { name: name , expect: expect } );
  },
  setKeyExpiry( keyId , days ) {
    return this.post( "/api/keys/" + encodeURIComponent( keyId ) + "/expiry" , { expires_in_days: days } );
  },
  // Whether one of your own keys may make a login link for your account.
  setKeySignIn( keyId , on ) {
    return this.post( "/api/keys/" + encodeURIComponent( keyId ) + "/sign-in" , { may_sign_in: on } );
  },
  // Whether one of the owner's own admin keys may mint keys for other
  // accounts (an outside admin tool such as ProjectPortal). Owner only.
  setKeyMintKeys( keyId , on ) {
    return this.post( "/api/keys/" + encodeURIComponent( keyId ) + "/mint-keys" , { may_mint_keys: on } );
  },
  revokeKey( keyId )           { return this.post( "/api/keys/" + encodeURIComponent( keyId ) + "/revoke" ); },
  deleteKey( keyId )           { return this.post( "/api/keys/" + encodeURIComponent( keyId ) + "/delete" ); },
  restoreKey( keyId )          { return this.post( "/api/keys/" + encodeURIComponent( keyId ) + "/restore" ); },
  listAllKeys( offset , params ) { return this.request( "/api/admin/keys" + this.query( { offset: offset , ...params } ) ); },
  createKeyFor( userId , name , role , expiresInDays ) {
    return this.post( "/api/admin/keys" , { user_id: userId , name: name , role: role , expires_in_days: expiresInDays } );
  },
  renameAnyKey( keyId , name , expect ) {
    return this.post( "/api/admin/keys/" + encodeURIComponent( keyId ) + "/rename" , { name: name , expect: expect } );
  },
  setAnyKeyExpiry( keyId , days ) {
    return this.post( "/api/admin/keys/" + encodeURIComponent( keyId ) + "/expiry" , { expires_in_days: days } );
  },
  revokeAnyKey( keyId )        { return this.post( "/api/admin/keys/" + encodeURIComponent( keyId ) + "/revoke" ); },
  deleteAnyKey( keyId )        { return this.post( "/api/admin/keys/" + encodeURIComponent( keyId ) + "/delete" ); },
  restoreAnyKey( keyId )       { return this.post( "/api/admin/keys/" + encodeURIComponent( keyId ) + "/restore" ); },

  // The owner's Instances screen (spec 14-instances.md): the control
  // session's alone, a 404 to anyone else.
  instances()                  { return this.request( "/api/owner/instances" ); },
  ownerStorage()               { return this.request( "/api/owner/storage" ); },
  createInstance( name , adminName ) {
    return this.post( "/api/owner/instances" , adminName ? { name: name , admin_name: adminName } : { name: name } );
  },
  instancePath( iid , verb )   { return "/api/owner/instances/" + encodeURIComponent( iid ) + "/" + verb; },
  renameInstance( iid , name ) { return this.post( this.instancePath( iid , "rename" ) , { name: name } ); },
  setInstanceLimits( iid , limits ) { return this.post( this.instancePath( iid , "limits" ) , limits ); },
  setInstanceOverrides( iid , overrides ) { return this.post( this.instancePath( iid , "auth-overrides" ) , overrides ); },
  instanceAccounts( iid )      { return this.request( this.instancePath( iid , "accounts" ) ); },
  setInstanceAdmin( iid , userId , on ) { return this.post( this.instancePath( iid , "admins" ) , { user_id: userId , on: on } ); },
  archiveInstance( iid )       { return this.post( this.instancePath( iid , "archive" ) ); },
  restoreInstance( iid )       { return this.post( this.instancePath( iid , "restore" ) ); },
  enterInstance( iid )         { return this.post( this.instancePath( iid , "enter" ) ); },
  backToControl()              { return this.post( "/api/owner/control" ); },
  endLegacyCredentials()       { return this.post( "/api/owner/instances/legacy-credentials/end" ); },
  // The export is a file, not JSON: a refusal still is.
  async exportInstance( iid , includeKey ) {
    const response = await fetch( this.instancePath( iid , "export" ) , {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify( { include_key: includeKey , csrf_token: this.csrfToken } ),
    } );
    if ( !response.ok ) {
      let payload = {};
      try {
        payload = await response.json();
      } catch ( parseError ) { /* no body to read */ }
      const error = new Error( this.failureText( payload , response ) );
      error.status = response.status;
      throw error;
    }
    return response.blob();
  },

  // The one stream a page keeps open to hear what changed (changes.js).
  changesPath( topics )        { return "/api/changes" + this.query( { topics: topics } ); },

  // The activity log (owner only; the server answers anyone else with 404).
  // q is the search box as typed; the server parses it.
  logDays( query ) {
    return this.request( "/api/owner/logs/days" + this.query( { q: query } ) );
  },
  logDay( date , query , before ) {
    return this.request( "/api/owner/logs/days/" + encodeURIComponent( date ) + this.query( { q: query , before: before } ) );
  },
  logStreamPath()              { return "/api/owner/logs/stream"; },
  logDownloadPath( date )      { return "/api/owner/logs/days/" + encodeURIComponent( date ) + "/download"; },
  deleteLogDay( date )         { return this.post( "/api/owner/logs/days/" + encodeURIComponent( date ) + "/delete" ); },
  pruneLogs()                  { return this.post( "/api/owner/logs/prune" ); },
  ipNames()                    { return this.request( "/api/owner/logs/ip-names" ); },
  setIpName( target , name )   { return this.post( "/api/owner/logs/ip-names" , { target: target , name: name } ); },
  deleteIpName( target )       { return this.post( "/api/owner/logs/ip-names/delete" , { target: target } ); },

  // Files. A piece's body is the file's own bytes, so unlike every other POST
  // its CSRF token goes in a header.
  // YouTube: the connection, the library read from it, and the allowance.
  youtube()                    { return this.request( "/api/youtube" ); },
  connectYouTube( comments )   { return this.post( "/api/youtube/connect" , { comments: Boolean( comments ) } ); },
  finishYouTube( code , state ) { return this.post( "/api/youtube/connect/finish" , { code: code , state: state } ); },
  disconnectYouTube()          { return this.post( "/api/youtube/disconnect" ); },
  syncYouTube()                { return this.post( "/api/youtube/sync" ); },
  notices()                    { return this.request( "/api/notices" ); },
  setNotices( values )         { return this.post( "/api/notices" , values ); },
  setNoticeKeys( service , values ) { return this.post( "/api/notices/keys/" + service , values ); },
  testNotices()                { return this.post( "/api/notices/test" ); },
  ownerNotices()               { return this.request( "/api/owner/notices" ); },
  setOwnerNotices( service , values ) { return this.post( "/api/owner/notices/" + service , values ); },
  // Real titles of films and TV, and the person's MediaTracker.
  titles( offset , show )      { return this.request( "/api/titles" + this.query( { offset: offset , show: show } ) ); },
  title( id )                  { return this.request( "/api/titles/" + encodeURIComponent( id ) ); },
  setTitle( id , values )      { return this.post( "/api/titles/" + encodeURIComponent( id ) , values ); },
  findTitle( id )              { return this.post( "/api/titles/" + encodeURIComponent( id ) + "/find" ); },
  titleSettings()              { return this.request( "/api/title-settings" ); },
  setTitleSettings( values )   { return this.post( "/api/title-settings" , values ); },
  setTitleKey( name , values ) { return this.post( "/api/title-settings/keys/" + name , values ); },
  testTitleKey( name )         { return this.post( "/api/title-settings/keys/" + name + "/test" ); },
  listTitleModels( name )      { return this.post( "/api/title-settings/keys/" + name + "/models" ); },
  setPlaylistTitles( playlist , mode ) { return this.post( "/api/title-settings/playlists/" + encodeURIComponent( playlist ) , { mode: mode } ); },
  mediaTracker()               { return this.request( "/api/media-tracker" ); },
  setMediaTracker( values )    { return this.post( "/api/media-tracker" , values ); },
  testMediaTracker()           { return this.post( "/api/media-tracker/test" ); },
  undoMediaTracker( id )       { return this.post( "/api/media-tracker/" + encodeURIComponent( id ) + "/undo" ); },
  retryMediaTracker( id )      { return this.post( "/api/media-tracker/" + encodeURIComponent( id ) + "/retry" ); },
  ownerTitles()                { return this.request( "/api/owner/titles" ); },
  setOwnerTitles( values )     { return this.post( "/api/owner/titles" , values ); },
  setOwnerTitleKey( name , values ) { return this.post( "/api/owner/titles/keys/" + name , values ); },
  testOwnerTitleKey( name )    { return this.post( "/api/owner/titles/keys/" + name + "/test" ); },
  listOwnerTitleModels( name ) { return this.post( "/api/owner/titles/keys/" + name + "/models" ); },
  youtubeSetup()               { return this.request( "/api/owner/youtube" ); },
  setGoogleClient( id , secret ) { return this.post( "/api/owner/youtube/client" , { client_id: id , client_secret: secret } ); },
  allowance()                  { return this.request( "/api/youtube/allowance" ); },
  setDefaultAllowance( mode , units ) { return this.post( "/api/owner/youtube/allowances/default" , { mode: mode , units: units } ); },
  setPersonAllowance( iid , userId , mode , units ) { return this.post( "/api/owner/youtube/allowances/" + iid + "/" + userId , { mode: mode , units: units } ); },
  videos( offset , params )    { return this.request( "/api/library/videos" + this.query( { offset: offset , ...params } ) ); },
  subscriptions( offset , params ) { return this.request( "/api/subscriptions" + this.query( { offset: offset , ...params } ) ); },
  playlists( offset )          { return this.request( "/api/playlists" + this.query( { offset: offset } ) ); },
  playlist( id , offset , limit ) { return this.request( "/api/playlists/" + encodeURIComponent( id ) + this.query( { offset: offset , ...( limit ? { limit: limit } : {} ) } ) ); },

  // Changes on YouTube, made in the background as edits (edits.js).
  playlistPath( id , rest )    { return "/api/playlists/" + encodeURIComponent( id ) + rest; },
  createPlaylist( values )     { return this.post( "/api/playlists" , values ); },
  editPlaylist( id , values )  { return this.post( this.playlistPath( id , "/edit" ) , values ); },
  deletePlaylist( id )         { return this.post( this.playlistPath( id , "/delete" ) ); },
  addVideos( id , videos , where ) { return this.post( this.playlistPath( id , "/videos/add" ) , { videos: videos , where: where || "usual" } ); },
  removeVideos( id , entries ) { return this.post( this.playlistPath( id , "/videos/remove" ) , { entries: entries } ); },
  moveVideos( id , entries , after ) { return this.post( this.playlistPath( id , "/videos/move" ) , { entries: entries , after: after } ); },
  sendVideos( id , values )    { return this.post( this.playlistPath( id , "/videos/send" ) , values ); },
  tidyPlaylist( id , values )  { return this.post( this.playlistPath( id , "/tidy" ) , values ); },
  sortPlaylist( id , values )  { return this.post( this.playlistPath( id , "/sort" ) , values ); },
  splitPlaylist( id , values ) { return this.post( this.playlistPath( id , "/split" ) , values ); },
  mergePlaylists( values )     { return this.post( "/api/playlists/merge" , values ); },
  edits( offset )              { return this.request( "/api/edits" + this.query( { offset: offset } ) ); },
  stopEdit( id )               { return this.post( "/api/edits/" + encodeURIComponent( id ) + "/stop" ); },
  undoEdit( id )               { return this.post( "/api/edits/" + encodeURIComponent( id ) + "/undo" ); },
  subscribe( channels )        { return this.post( "/api/subscriptions/add" , { channel_ids: channels } ); },
  unsubscribe( channels )      { return this.post( "/api/subscriptions/remove" , { channel_ids: channels } ); },
  rateVideos( videos , rating , title ) { return this.post( "/api/youtube/rate" , { videos: videos , rating: rating , title: ( title || "" ).slice( 0 , 200 ) } ); },

  // Read from YouTube at once: search, likes, and the person's own channel.
  searchYouTube( params , page ) { return this.request( "/api/youtube/search" + this.query( { ...params , page: page || "" } ) ); },
  liked( page )                { return this.request( "/api/youtube/liked" + this.query( { page: page || "" } ) ); },
  setCover( id , image )       { return this.post( this.playlistPath( id , "/cover" ) , { image: image } ); },
  uploads( page )              { return this.request( "/api/channel/uploads" + this.query( { page: page || "" } ) ); },
  startUpload( values )        { return this.post( "/api/channel/uploads" , values ); },
  editUpload( id , values )    { return this.post( "/api/channel/uploads/" + encodeURIComponent( id ) + "/edit" , values ); },
  setThumbnail( id , image )   { return this.post( "/api/channel/uploads/" + encodeURIComponent( id ) + "/thumbnail" , { image: image } ); },
  comments( params , page )    { return this.request( "/api/channel/comments" + this.query( { ...params , page: page || "" } ) ); },
  replyToComment( id , text )  { return this.post( "/api/channel/comments/reply" , { comment_id: id , text: text } ); },
  moderateComment( id , what ) { return this.post( "/api/channel/comments/moderate" , { comment_id: id , do: what } ); },

  // Playlists the app refreshes every day, and the videos it suggests.
  managedPath( id , rest )     { return "/api/playlists/" + encodeURIComponent( id ) + "/managed" + ( rest || "" ); },
  managed( id )                { return this.request( this.managedPath( id ) ); },
  switchManaged( id , on , timezone ) { return this.post( this.managedPath( id ) , { on: on , timezone: timezone } ); },
  setManagedRules( id , rules ) { return this.post( this.managedPath( id , "/rules" ) , rules ); },
  previewManaged( id )         { return this.request( this.managedPath( id , "/preview" ) ); },
  approveManaged( id , remove ) { return this.post( this.managedPath( id , "/approve" ) , { remove: remove } ); },
  refreshManaged( id )         { return this.post( this.managedPath( id , "/refresh" ) ); },
  pinVideo( id , video , on )  { return this.post( this.managedPath( id , "/pin" ) , { video_id: video , on: on } ); },
  managedLog( id , offset )    { return this.request( this.managedPath( id , "/log" ) + this.query( { offset: offset } ) ); },
  undoManaged( id , run )      { return this.post( this.managedPath( id , "/undo" ) , { run_id: run } ); },
  suggestions()                { return this.request( "/api/suggestions" ); },
  suggestionTrends()           { return this.request( "/api/suggestions/trends" ); },
  // list: one of the app's own playlists, instead of a managed one.
  answerSuggestion( video , yes , passed , more ) { return this.post( "/api/suggestions/answer" , { video_id: video , yes: yes , passed: passed , ...more } ); },
  forgetAnswer( video )        { return this.post( "/api/suggestions/forget" , { video_id: video } ); },

  // The history, from Google Takeout and the browser extension, and how much
  // of each video was watched.
  history( offset , params )   { return this.request( "/api/history" + this.query( { offset: offset , ...params } ) ); },
  historyVideos( offset , params ) { return this.request( "/api/history/videos" + this.query( { offset: offset , ...params } ) ); },
  historyVideo( id )           { return this.request( "/api/history/videos/" + encodeURIComponent( id ) ); },
  historyInsights( params )    { return this.request( "/api/history/insights" + this.query( params || {} ) ); },
  // An export of this app, sent as its own bytes like a file's piece. dryRun
  // only reports what would come in.
  importBundle( file , dryRun ) {
    return this.request( "/api/account/import" + this.query( { dry_run: dryRun ? "true" : "false" } ) , {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" , "X-CSRF-Token": this.csrfToken },
      raw: file,
    } );
  },
  sendTakeout( playings , completeTo ) { return this.post( "/api/watched/takeout" , { playings: playings , complete_to: completeTo } ); },
  // The app's own playlists, and what was skipped or not finished.
  listPath( name , rest )      { return "/api/lists/" + encodeURIComponent( name ) + ( rest || "" ); },
  lists( offset )              { return this.request( "/api/lists" + this.query( { offset: offset } ) ); },
  list( name , offset , limit ) { return this.request( this.listPath( name ) + this.query( { offset: offset , limit: limit } ) ); },
  createList( values )         { return this.post( "/api/lists" , values ); },
  linkList( name , values )    { return this.post( this.listPath( name , "/link" ) , values ); },
  syncList( name , anyway )    { return this.post( this.listPath( name , "/sync" ) , { anyway: anyway } ); },
  editList( name , values )    { return this.post( this.listPath( name , "/edit" ) , values ); },
  deleteList( name )           { return this.post( this.listPath( name , "/delete" ) ); },
  undeleteList( id )           { return this.post( this.listPath( id , "/undelete" ) ); },
  openList( name , timezone )  { return this.post( this.listPath( name , "/open" ) , { timezone: timezone || "" } ); },
  // What an address plays, one part after another (app/lists/schedules.py).
  playPath( name , more )      { return "/api/play/" + encodeURIComponent( name ) + ( more || "" ); },
  playing( name )              { return this.request( this.playPath( name ) ); },
  goOn( name , run , how , played ) { return this.post( this.playPath( name , "/on" ) , { run: run , how: how , played: Math.max( 0 , played || 0 ) } ); },
  partPlayed( name , run , played ) { return this.post( this.playPath( name , "/played" ) , { run: run , played: played } ); },
  queueLists( name , lists , first ) { return this.post( this.playPath( name , "/queue" ) , { lists: lists , first: first } ); },
  unqueueLists( name , waiting ) { return this.post( this.playPath( name , "/queue/remove" ) , { waiting: waiting } ); },
  schedules( offset )          { return this.request( "/api/schedules" + this.query( { offset: offset } ) ); },
  createSchedule( values )     { return this.post( "/api/schedules" , values ); },
  editSchedule( id , values )  { return this.post( "/api/schedules/" + encodeURIComponent( id ) + "/edit" , values ); },
  deleteSchedule( id )         { return this.post( "/api/schedules/" + encodeURIComponent( id ) + "/delete" ); },
  undeleteSchedule( id )       { return this.post( "/api/schedules/" + encodeURIComponent( id ) + "/undelete" ); },
  playingItem( name , item )   { return this.post( this.listPath( name , "/playing" ) , { item: item } ); },
  addItems( name , values )    { return this.post( this.listPath( name , "/items/add" ) , values ); },
  removeItems( name , items )  { return this.post( this.listPath( name , "/items/remove" ) , { items: items } ); },
  restoreItems( name , items ) { return this.post( this.listPath( name , "/items/restore" ) , { items: items } ); },
  moveItems( name , items , after ) { return this.post( this.listPath( name , "/items/move" ) , { items: items , after: after } ); },
  setStays( name , items , stays ) { return this.post( this.listPath( name , "/items/stays" ) , { items: items , stays: stays } ); },
  renameItem( name , item , title ) { return this.post( this.listPath( name , "/items/rename" ) , { item: item , title: title } ); },
  setTiming( name , items , values ) { return this.post( this.listPath( name , "/items/timing" ) , { ...values , items: items } ); },
  // Several devices in step (player_together.js).
  waitTogether( name , device , label , mark ) { return this.request( this.listPath( name , "/together" ) + this.query( { device: device , label: label , mark: mark } ) ); },
  sayTogether( name , values ) { return this.post( this.listPath( name , "/together" ) , values ); },
  leaveTogether( name , device ) { return this.request( this.listPath( name , "/together/leave" ) , { method: "POST" , body: { device: device , csrf_token: this.csrfToken } , keepalive: true } ); },
  // How a playlist fills itself, and what teaches it (mixes.js).
  mix( name )                  { return this.request( this.listPath( name , "/mix" ) ); },
  setMix( name , values )      { return this.post( this.listPath( name , "/mix" ) , values ); },
  makeMix( name )              { return this.post( this.listPath( name , "/mix/make" ) ); },
  kindOf( video )              { return this.request( "/api/kinds" + this.query( { video: video } ) ); },
  setKind( video , kind , whole ) { return this.post( "/api/kinds" , { video: video , kind: kind , whole_channel: Boolean( whole ) } ); },
  sayTaste( video , say , list ) { return this.post( "/api/taste/" + encodeURIComponent( video.id ) , { say: say , list: list , title: ( Videos.youtubeTitle( video ) || "" ).slice( 0 , 300 ) , channel: ( video.channel_title || "" ).slice( 0 , 300 ) } ); },
  sayTastes( videos , say , list ) { return this.post( "/api/taste" , { videos: videos , say: say , list: list } ); },
  setTimezone( zone )          { return this.post( "/api/timezone" , { timezone: zone } ); },
  skipItem( name , item , at ) { return this.post( this.listPath( name , "/skip" ) , { item: item , at: Math.max( 0 , at || 0 ) } ); },
  skipped( offset )            { return this.request( "/api/skipped" + this.query( { offset: offset } ) ); },
  explainSkip( video , why )   { return this.post( "/api/skipped/" + encodeURIComponent( video ) + "/why" , { why: why } ); },
  undoSkip( video )            { return this.post( "/api/skipped/" + encodeURIComponent( video ) + "/undo" ); },
  unfinished( offset )         { return this.request( "/api/unfinished" + this.query( { offset: offset } ) ); },
  // Where each video was left, and what the player played (player.js).
  place( video )               { return this.request( "/api/places/" + encodeURIComponent( video ) ); },
  playerSettings()             { return this.request( "/api/player" ); },
  setPlayerSettings( values )  { return this.post( "/api/player" , values ); },
  // videos: ids that all get the volume, effect and captions beside them.
  // each: videos that get their own.
  setSounds( values )          { return this.post( "/api/volumes" , values ); },
  setVolume( video , values )  { return this.post( "/api/volumes/" + encodeURIComponent( video ) , values ); },
  // Bad words in a video (censor.js), and what is one (censor_settings.js).
  videoCensor( video , playlist )      { return this.request( "/api/censor/videos/" + encodeURIComponent( video ) + this.query( { playlist: playlist || undefined } ) ); },
  setVideoCensor( video , values )     { return this.post( "/api/censor/videos/" + encodeURIComponent( video ) , values ); },
  // videos: ids that all get the on and sound beside them. each: videos that
  // get their own.
  // {videos: [{video_id, on, status, why, percent}]}, for at most 100.
  videosCensor( videos , playlist )    { return this.request( "/api/censor/videos" + this.query( { videos: videos.join( "," ) , playlist: playlist || undefined } ) ); },
  setVideosCensor( values )            { return this.post( "/api/censor/videos" , values ); },
  scanVideo( video , options )         { return this.post( "/api/censor/videos/" + encodeURIComponent( video ) + "/scan" , options ); },
  markCut( video , at , clean )        { return this.post( "/api/censor/videos/" + encodeURIComponent( video ) + "/mark" , { at: at , clean: clean } ); },
  channelCensor( channel )             { return this.request( "/api/censor/channels/" + encodeURIComponent( channel ) ); },
  setChannelCensor( channel , on )     { return this.post( "/api/censor/channels/" + encodeURIComponent( channel ) , { on: on } ); },
  censorSettings()                     { return this.request( "/api/censor/settings" ); },
  setCensorSettings( values )          { return this.post( "/api/censor/settings" , values ); },
  setCensorModal( id , secret )        { return this.post( "/api/censor/settings/modal" , { id: id , secret: secret } ); },
  ownerCensor()                        { return this.request( "/api/owner/censor" ); },
  setOwnerCensor( values )             { return this.post( "/api/owner/censor" , values ); },
  setOwnerCensorModal( id , secret )   { return this.post( "/api/owner/censor/modal" , { id: id , secret: secret } ); },
  // A spoken word, as the bytes of an MP3.
  async censorVoice( text , voice ) {
    const response = await fetch( "/api/censor/voice" + this.query( { text: text , voice: voice } ) , { credentials: "same-origin" } );
    if ( !response.ok ) throw new Error( String( response.status ) );
    return response.arrayBuffer();
  },
  sendPlaces( reports , leaving ) {
    return this.request( "/api/places" , { method: "POST" , body: { reports: reports , csrf_token: this.csrfToken } , keepalive: leaving } );
  },
  watched()                    { return this.request( "/api/watched" ); },
  clearWatched()               { return this.post( "/api/watched/clear" ); },

  files( offset , params )     { return this.request( "/api/files" + this.query( { offset: offset , ...params } ) ); },
  allFiles( offset , params )  { return this.request( "/api/admin/files" + this.query( { offset: offset , ...params } ) ); },
  storage()                    { return this.request( "/api/account/storage" ); },
  allStorage()                 { return this.request( "/api/admin/storage" ); },
  createFile( name , size , type ) { return this.post( "/api/files" , { name: name , size: size , type: type } ); },
  sendFileChunk( id , index , piece ) {
    return this.request( "/api/files/" + encodeURIComponent( id ) + "/chunks/" + index , {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" , "X-CSRF-Token": this.csrfToken },
      raw: piece,
    } );
  },
  finishFile( id )             { return this.post( "/api/files/" + encodeURIComponent( id ) + "/finish" ); },
  renameFile( id , name , expect ) {
    return this.post( "/api/files/" + encodeURIComponent( id ) + "/rename" , { name: name , expect: expect } );
  },
  renameAnyFile( id , name , expect ) {
    return this.post( "/api/admin/files/" + encodeURIComponent( id ) + "/rename" , { name: name , expect: expect } );
  },
  deleteFile( id )             { return this.post( "/api/files/" + encodeURIComponent( id ) + "/delete" ); },
  restoreFile( id )            { return this.post( "/api/files/" + encodeURIComponent( id ) + "/restore" ); },
  deleteAnyFile( id )          { return this.post( "/api/admin/files/" + encodeURIComponent( id ) + "/delete" ); },
  restoreAnyFile( id )         { return this.post( "/api/admin/files/" + encodeURIComponent( id ) + "/restore" ); },
  fileDownloadPath( id )       { return "/api/files/" + encodeURIComponent( id ) + "/download"; },
  anyFileDownloadPath( id )    { return "/api/admin/files/" + encodeURIComponent( id ) + "/download"; },

  // Webhooks (owner only). A test is queued, not sent, by the time this answers.
  webhooks( offset , params )  { return this.request( "/api/owner/webhooks" + this.query( { offset: offset , ...params } ) ); },
  webhookEvents()              { return this.request( "/api/owner/webhooks/events" ); },
  createWebhook( name , url , events ) {
    return this.post( "/api/owner/webhooks" , { name: name , url: url , events: events } );
  },
  setWebhookEnabled( id , flag ) { return this.post( "/api/owner/webhooks/" + encodeURIComponent( id ) + "/enabled" , { enabled: flag } ); },
  renameWebhook( id , name , expect ) {
    return this.post( "/api/owner/webhooks/" + encodeURIComponent( id ) + "/rename" , { name: name , expect: expect } );
  },
  // target and expect are each { url , events }.
  setWebhookTarget( id , target , expect ) {
    return this.post( "/api/owner/webhooks/" + encodeURIComponent( id ) + "/target" , { url: target.url , events: target.events , expect: expect } );
  },
  rotateWebhookSecret( id )    { return this.post( "/api/owner/webhooks/" + encodeURIComponent( id ) + "/rotate-secret" ); },
  deleteWebhook( id )          { return this.post( "/api/owner/webhooks/" + encodeURIComponent( id ) + "/delete" ); },
  restoreWebhook( id )         { return this.post( "/api/owner/webhooks/" + encodeURIComponent( id ) + "/restore" ); },
  testWebhook( id )            { return this.post( "/api/owner/webhooks/" + encodeURIComponent( id ) + "/test" ); },
  webhookDeliveries( id , offset ) {
    return this.request( "/api/owner/webhooks/" + encodeURIComponent( id ) + "/deliveries" + this.query( { offset: offset } ) );
  },

  resendDelivery( id , deliveryId ) {
    return this.post( "/api/owner/webhooks/" + encodeURIComponent( id ) + "/deliveries/" + encodeURIComponent( deliveryId ) + "/resend" );
  },

  // Background jobs (owner only). A run outlives the call that starts it.
  jobs()                       { return this.request( "/api/owner/jobs" ); },
  runJob( name )               { return this.post( "/api/owner/jobs/" + encodeURIComponent( name ) + "/run" ); },

  // Where this account is signed in.
  sessions( offset )           { return this.request( "/api/account/sessions" + this.query( { offset: offset } ) ); },
  labelSession( sessionId , label , expect ) {
    return this.post( "/api/account/sessions/" + encodeURIComponent( sessionId ) + "/label" , { label: label , expect: expect } );
  },
  revokeSession( sessionId )   { return this.post( "/api/account/sessions/" + encodeURIComponent( sessionId ) + "/revoke" ); },
  revokeOtherSessions()        { return this.post( "/api/account/sessions/revoke-others" ); },

  // config.yaml as the Settings screen (owner only). version is the one
  // settings() returned; the server refuses a save against any other.
  settings()                   { return this.request( "/api/owner/settings" ); },
  saveSettings( version , changes ) {
    return this.post( "/api/owner/settings" , { version: version , changes: changes } );
  },

  // "?a=1&b=2" from the fields that have a value, or "" when none do.
  query( fields ) {
    const params = new URLSearchParams();
    Object.entries( fields ).forEach( function ( entry ) {
      if ( entry[ 1 ] !== undefined && entry[ 1 ] !== null && entry[ 1 ] !== "" ) params.set( entry[ 0 ] , String( entry[ 1 ] ) );
    } );
    const text = params.toString();
    return text ? "?" + text : "";
  },
};

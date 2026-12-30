// ==UserScript==
// @name        YouTube Playlist Manager: sound
// @description Lets the app's player switch YouTube's Stable volume and Voice boost.
// @match       https://www.youtube.com/embed/*
// @match       https://www.youtube-nocookie.com/embed/*
// @version     1.6.0
// @updateURL   https://raw.githubusercontent.com/8529398670/YoutubePlaylistManager/master/extension/sound.user.js
// @downloadURL https://raw.githubusercontent.com/8529398670/YoutubePlaylistManager/master/extension/sound.user.js
// @grant       none
// @inject-into page
// @run-at      document-start
// ==/UserScript==

// Installed copies update from GitHub, and only when @version goes up.

// Runs inside YouTube's embedded player, among the page's own scripts. The
// app's player (static/js/volume.js) says what it wants, and hears what this
// video offers. It can switch these two settings and nothing else.
( () => {
  const ON = 1;
  const OFF = 2;
  // YouTube keeps a choice for the videos after it. What it was before the
  // app's first one is kept here, to go back to.
  const KEPT = "ytpm-sound-before";
  let turn = 0;

  const player = () => {
    const found = document.querySelector( "#movie_player" );
    return found && typeof found.setDrcUserPreference === "function" ? found : null;
  };
  const hasStable = ( it ) => Boolean( it.hasDrcAudioTrack && it.hasDrcAudioTrack() );
  const hasVoice = ( it ) => Boolean( it.getVoiceBoostState && it.setVoiceBoostUserPreference && it.getVoiceBoostState() === 0 );

  function kept() {
    try {
      return JSON.parse( localStorage.getItem( KEPT ) );
    } catch ( error ) {
      return null;
    }
  }

  function keep( value ) {
    try {
      if ( value ) localStorage.setItem( KEPT , JSON.stringify( value ) );
      else localStorage.removeItem( KEPT );
    } catch ( error ) { /* storage blocked: only this once */ }
  }

  function set( it , stable , voice ) {
    if ( hasVoice( it ) && it.getVoiceBoostUserPreference() !== voice ) it.setVoiceBoostUserPreference( voice );
    if ( hasStable( it ) && it.getDrcUserPreference() !== stable ) it.setDrcUserPreference( stable );
  }

  function use( it , effect ) {
    const before = kept();
    if ( effect === "" ) {
      if ( before ) set( it , before.stable , before.voice );
      keep( null );
      return;
    }
    if ( !before ) keep( { stable: it.getDrcUserPreference() , voice: it.getVoiceBoostUserPreference ? it.getVoiceBoostUserPreference() : 0 } );
    if ( effect === "voice" && !hasVoice( it ) ) return;
    set( it , effect === "stable" ? ON : OFF , effect === "voice" ? ON : OFF );
  }

  window.addEventListener( "message" , ( event ) => {
    const said = event.data;
    if ( event.source !== window.parent || !said || said.for !== "ytpm-sound" || ![ "" , "stable" , "voice" , "off" ].includes( said.effect ) ) return;
    const mine = turn += 1;
    let tries = 20;
    const go = () => {
      if ( mine !== turn ) return;
      const it = player();
      if ( !it ) {
        if ( tries -= 1 ) window.setTimeout( go , 250 );
        return;
      }
      use( it , said.effect );
      event.source.postMessage( { from: "ytpm-sound" , stable: hasStable( it ) , voice: hasVoice( it ) } , event.origin );
    };
    go();
  } );
} )();

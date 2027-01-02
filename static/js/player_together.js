// Devices of one person that have the same address open play in step
// (app/lists/together.py): play, pause, a jump or another video on one is done
// on all of them. Devices on different ones have nothing to do with each other.
// An address is a playlist's or a schedule's, and what it plays may change from
// one playlist to the next (Player.part): the others go there too.
//
// The server holds one state per playlist: the item, the place, whether it
// plays. What a person does here is said to it (say); what is heard from it is
// done here (apply). One device leads, the one that acted last. The others go
// where it is: their own waits for the network move nobody, and what they play
// is not reported, or it would count twice.
//
// player.js calls opened, acted and tick; everything else begins here.
const Together = {
  // One open player, not one browser: two tabs are two devices.
  id: "",
  list: null,
  // The last state heard or said, with place as it was at `at`.
  state: null,
  version: 0,
  mark: "",
  // Alone, or the one the others follow.
  lead: true,
  others: [],
  // Until then, what happens here is our own doing.
  quietUntil: 0,
  // This one went on to the next video by itself, a moment before the leader.
  aheadUntil: 0,
  // Something was heard while a video was still loading.
  owed: false,
  // Whether it really played since it was last to start. iPhone and iPad may
  // refuse to, until someone taps: that is no pause for the others.
  ran: false,
  ranAt: 0,
  startedAt: 0,
  START_MS: 5000,
  // How many of our own words are under way: what is heard meanwhile is old.
  saying: 0,
  // How long an answer takes to get here, in seconds.
  way: 0.05,
  offs: [],
  // How far behind a jump lands, learned from the ones before.
  lag: 0,
  corrected: false,
  NEAR_SECONDS: 0.35,
  near: 0.35,

  // What was chosen on this device: "on", "off", or "" for as the playlist's
  // settings say, or else the person's.
  own() { return Player.setting( "together" , "" ); },

  on() { return ( this.own() || PlayerPrefs.get( "together" ) ) !== "off"; },

  // Whether it is to be in step may have changed. Leaving stops nobody else.
  sync() {
    if ( !this.on() ) {
      if ( this.list ) this.leave();
    } else if ( !this.list && Player.part && Player.item ) {
      // The others are asked first: this one goes to them.
      this.join( Player.part , true ).then( ( others ) => ( others ? this.apply() : this.acted( false ) ) );
    }
  },

  // ---- Coming and going ----

  // yields: the others know better than this one what is on. Answers their
  // state, or null.
  async join( list , yields ) {
    if ( this.list && this.list.id === list.id ) return null;
    this.leave();
    if ( !this.on() ) return null;
    this.id = this.id || Player.newId();
    this.list = list;
    if ( !yields ) {
      // What was chosen here is said once it opens (opened).
      this.listen( list );
      return null;
    }
    const began = performance.now();
    try {
      const reply = await Api.waitTogether( list.id , this.id , Player.device() , "" );
      if ( this.list !== list ) return null;
      this.way = Math.min( 1 , ( performance.now() - began ) / 2000 );
      this.take( reply );
    } catch ( error ) { /* it plays on its own until the server is back */ }
    if ( this.list !== list ) return null;
    this.listen( list );
    return this.state;
  },

  leave() {
    const list = this.list;
    window.clearTimeout( this.timer );
    this.timer = null;
    this.list = null;
    this.state = null;
    this.version = 0;
    this.mark = "";
    this.others = [];
    this.owed = false;
    this.jumped = false;
    this.aheadUntil = 0;
    this.offs = [];
    this.ran = false;
    this.startedAt = 0;
    this.setLead( true );
    if ( list ) Api.leaveTogether( list.id , this.id ).catch( () => {} );
  },

  // The page goes. Should it come back, listen goes on.
  goodbye() { if ( this.list ) Api.leaveTogether( this.list.id , this.id ).catch( () => {} ); },

  async listen( list ) {
    let wait = 1000;
    while ( this.list === list ) {
      // Paused in a hidden page: it does not start to sound out of nowhere.
      if ( document.hidden && !( Player.driver && Player.driver.playing() ) ) {
        await this.shown();
        continue;
      }
      try {
        const reply = await Api.waitTogether( list.id , this.id , Player.device() , this.mark );
        wait = 1000;
        if ( this.list !== list ) return;
        // What we just said is newer than this.
        if ( this.saying > 0 ) {
          await this.pause( 100 );
          continue;
        }
        const before = this.version;
        this.take( reply );
        if ( this.version !== before ) this.apply();
      } catch ( error ) {
        if ( error.status === 404 ) return;
        await this.pause( wait );
        wait = Math.min( wait * 2 , 30000 );
      }
    }
  },

  pause( ms ) { return new Promise( ( resolve ) => window.setTimeout( resolve , ms ) ); },

  shown() {
    return new Promise( ( resolve ) => {
      const look = () => {
        if ( document.hidden ) return;
        document.removeEventListener( "visibilitychange" , look );
        window.clearInterval( timer );
        resolve();
      };
      // Or it began to play: a page can do that while hidden, on a computer.
      const timer = window.setInterval( () => {
        if ( !this.list || ( Player.driver && Player.driver.playing() ) ) {
          document.removeEventListener( "visibilitychange" , look );
          window.clearInterval( timer );
          resolve();
        }
      } , 1000 );
      document.addEventListener( "visibilitychange" , look );
    } );
  },

  take( reply ) {
    this.mark = reply.mark;
    this.others = reply.others;
    this.setLead( reply.lead || reply.others.length === 0 );
    if ( reply.version !== this.version ) {
      this.version = reply.version;
      this.state = reply.item ? { item: reply.item , place: reply.place + ( reply.playing ? this.way * reply.rate : 0 ) , playing: reply.playing , rate: reply.rate , played: reply.played , at: performance.now() } : null;
      this.near = this.NEAR_SECONDS;
      this.offs = [];
    }
    Player.paint();
  },

  setLead( lead ) {
    if ( lead === this.lead ) return;
    // What was played so far is still this one's to tell.
    if ( !lead ) Player.report( true );
    this.lead = lead;
    Player.freshRun();
  },

  // Where the video should be now.
  expected() {
    const state = this.state;
    return state.playing ? state.place + ( performance.now() - state.at ) / 1000 * state.rate : state.place;
  },

  quiet( ms ) { this.quietUntil = Math.max( this.quietUntil , performance.now() + ms ); },

  // It is to play from now on.
  starts() {
    this.ran = false;
    this.ranAt = -1;
    this.startedAt = performance.now();
  },

  // ---- What was done here ----

  // A video was opened. auto: the one before it was over.
  opened( item , at , plays , auto ) {
    if ( !this.list || !item.entry || !plays ) return;
    this.owed = false;
    this.starts();
    if ( auto && !this.lead ) {
      this.aheadUntil = performance.now() + 5000;
      return;
    }
    this.say( { item: item.entry , place: at , playing: true , played: Player.spent } );
  },

  // It paused, played, jumped or changed its speed: maybe someone's doing,
  // maybe ours. A moment later it is clear which.
  acted( jumped ) {
    if ( !this.list ) return;
    this.jumped = this.jumped || Boolean( jumped );
    window.clearTimeout( this.timer );
    this.timer = window.setTimeout( () => this.tell() , 350 );
  },

  tell() {
    this.timer = null;
    const driver = Player.driver;
    // Waiting for the censor is nobody's pause: the others find out for
    // themselves, and it says where it is once it goes on.
    if ( !this.list || !driver || !Player.item || Player.loading || Censor.holding ) return;
    if ( this.owed ) {
      this.apply();
      return;
    }
    const left = this.quietUntil - performance.now();
    if ( left > 0 ) {
      this.timer = window.setTimeout( () => this.tell() , left + 50 );
      return;
    }
    const jumped = this.jumped;
    this.jumped = false;
    const plays = !driver.paused();
    // The phone was locked, or the page put away: the others play on.
    if ( !plays && document.hidden ) return;
    const state = this.state;
    if ( !plays && state && state.playing && !this.ran ) return;
    if ( !state && !plays ) return;
    if ( state && state.item === Player.item.entry && state.playing === plays && Math.abs( state.rate - driver.rate() ) < 0.01 && !( jumped && Math.abs( this.expected() - driver.time() ) > 1 ) ) return;
    this.say( {} );
  },

  async say( more ) {
    const list = this.list;
    const driver = Player.driver;
    const state = { item: Player.item.entry , place: Math.max( 0 , driver ? driver.time() : 0 ) , playing: Boolean( driver ) && !driver.paused() , rate: Number( Player.setting( "rate" , "1" ) ) , played: Player.spent , ...more };
    if ( !more.slip ) {
      this.setLead( true );
      this.aheadUntil = 0;
    }
    this.state = { ...state , at: performance.now() };
    this.offs = [];
    this.saying += 1;
    try {
      const began = performance.now();
      const reply = await Api.sayTogether( list.id , { device: this.id , label: Player.device() , ...state } );
      if ( this.list !== list ) return;
      this.way = Math.min( 1 , this.way * 0.7 + ( performance.now() - began ) / 2000 * 0.3 );
      if ( this.saying > 1 ) return;
      // Someone else was quicker: the last one counts.
      const mine = reply.item === state.item && reply.playing === state.playing;
      this.take( reply );
      if ( !mine ) this.apply();
    } catch ( error ) {
      // Said again with the next thing that happens.
    } finally {
      this.saying -= 1;
    }
  },

  // ---- What was done on another one ----

  async apply() {
    const state = this.state;
    if ( !state || !this.list ) return;
    this.owed = false;
    const here = Player.item && Player.item.entry === state.item;
    if ( !here || ( Player.loading && !Player.starting && state.playing ) ) {
      let item = Player.queue.find( ( each ) => each.entry === state.item );
      if ( !item ) {
        await Player.refreshQueue();
        item = Player.queue.find( ( each ) => each.entry === state.item );
      }
      if ( state !== this.state ) return;
      if ( !item ) {
        // It went on to another playlist. Once for each word heard, should it
        // not be there either.
        if ( this.sought !== state ) Player.openList( Player.part.id , state.playing );
        this.sought = state;
        return;
      }
      this.quiet( 1500 );
      if ( state.playing ) this.starts();
      Player.spent = state.played;
      Player.open( item , { play: state.playing , at: this.expected() , followed: true } );
      return;
    }
    if ( Player.loading ) {
      this.owed = Player.starting;
      return;
    }
    const driver = Player.driver;
    this.quiet( 2000 );
    Player.spent = state.played;
    if ( Math.abs( driver.rate() - state.rate ) > 0.01 ) driver.setRate( state.rate );
    if ( !state.playing ) driver.pause();
    if ( Math.abs( this.expected() - driver.time() ) > 0.6 ) this.goTo( this.expected() + ( state.playing ? this.lag : 0 ) );
    if ( state.playing && driver.paused() && !Censor.holding ) {
      this.starts();
      driver.play();
    }
  },

  goTo( place ) {
    this.quiet( 1500 );
    this.offs = [];
    Player.follow( place );
  },

  // Four times a second.
  tick() {
    const driver = Player.driver;
    const state = this.state;
    if ( !this.list || !state || !Player.item ) return;
    if ( !this.ran && driver && !Player.loading && driver.playing() ) {
      this.ran = this.ranAt >= 0 && driver.time() > this.ranAt;
      this.ranAt = driver.time();
    }
    // It leads and cannot start: one that plays has to, or nobody reports.
    if ( !this.ran && this.lead && state.playing && this.others.length > 0 && this.startedAt > 0 && performance.now() - this.startedAt > this.START_MS ) {
      this.startedAt = 0;
      Api.leaveTogether( this.list.id , this.id ).catch( () => {} );
    }
    if ( Player.loading || this.timer || this.saying > 0 || performance.now() < this.quietUntil ) return;
    if ( state.item !== Player.item.entry ) {
      if ( this.aheadUntil === 0 || performance.now() < this.aheadUntil ) return;
      // The leader never came after: it is stuck, or gone.
      this.aheadUntil = 0;
      this.say( {} );
      return;
    }
    if ( !state.playing || !driver.playing() ) {
      this.offs = [];
      return;
    }
    this.offs.push( this.expected() - driver.time() );
    if ( this.offs.length < 8 ) return;
    // The middle one of two seconds: YouTube tells its place in steps.
    const off = this.offs.sort( ( a , b ) => a - b )[ 4 ];
    this.offs = [];
    if ( this.lead && ( this.others.length === 0 || Math.abs( off ) < 6 ) ) {
      if ( Math.abs( off ) > 1 ) this.say( { slip: true , playing: true } );
      return;
    }
    if ( this.corrected ) {
      this.corrected = false;
      this.lag = Math.min( 3 , Math.max( 0 , this.lag + off ) );
      // A device that cannot do better is left alone sooner or later.
      this.near = Math.min( 2.5 , this.near * 1.3 );
    }
    if ( Math.abs( off ) <= this.near ) return;
    this.corrected = true;
    this.goTo( this.expected() + this.lag );
  },

  // Whether a pause is what the others want, also while this one is locked.
  pausedByOthers() { return Boolean( this.list && this.state && !this.state.playing && !this.lead ); },

  words() { return this.list && this.others.length > 0 ? Managed.words( "player.with" , { devices: this.others.join( ", " ) } ) : ""; },
};

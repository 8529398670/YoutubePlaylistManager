// The clock of censor.js, in a worker of its own. A browser slows the timers of
// a page that is not in front to one a second, and there a word would slip
// through. It leaves a worker's alone.
let timer = null;
self.onmessage = ( event ) => {
  clearTimeout( timer );
  timer = event.data === null ? null : setTimeout( () => self.postMessage( null ) , event.data );
};

// A small local HTTP target for the reference scripts of the k6 session: node target.js <port>
//   /ok               200 "ok"
//   /status/<code>    that status
//   /slow/<ms>        200 after that many milliseconds
//   /flaky/<n>        503 for every n-th request to this path, 200 otherwise
//   /count            how many requests each path has had, as JSON
const http = require( 'http' );
const counts = {};
http.createServer( ( req, res ) => {
	const path = req.url.split( '?' )[ 0 ];
	counts[ path ] = ( counts[ path ] || 0 ) + 1;
	const m = path.match( /^\/(status|slow|flaky)\/(\d+)$/ );
	const send = ( code, body ) => { res.writeHead( code, { 'Content-Type': 'text/plain' } ); res.end( body ); };
	if ( path === '/count' ) { return send( 200, JSON.stringify( counts ) ); }
	if ( m && m[ 1 ] === 'status' ) { return send( +m[ 2 ], 'status ' + m[ 2 ] ); }
	if ( m && m[ 1 ] === 'slow' ) { return setTimeout( () => send( 200, 'slow' ), +m[ 2 ] ); }
	if ( m && m[ 1 ] === 'flaky' ) { return send( counts[ path ] % +m[ 2 ] === 0 ? 503 : 200, 'flaky' ); }
	send( path === '/ok' ? 200 : 404, path === '/ok' ? 'ok' : 'not found' );
} ).listen( +process.argv[ 2 ], '127.0.0.1' );

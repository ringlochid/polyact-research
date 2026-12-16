// Helpers of the reference scripts of the wp-calypso session.
//   cart()            the shopping-cart package, bundled once from its TypeScript source with the repository's own
//                     esbuild into /tmp/cart/shopping-cart.js (the package has no CommonJS build in the container;
//                     the repository itself is not changed)
//   makeEndpoint(..)  a stand-in for the cart endpoint: getCart(key) and setCart(key, requestCart). It keeps one cart
//                     per key in /tmp/cart/carts.json (so that a cart outlives one script, as on the real server),
//                     records every call, and can hold an answer back until the script releases it, fail a request,
//                     or answer with something other than what was asked. A setCart replaces the cart's products
//                     with the ones it was sent, as the real endpoint does.
const { execSync } = require( 'child_process' );
const fs = require( 'fs' );
const DIR = '/tmp/cart';
const STORE = DIR + '/carts.json';
function cart() {
	const out = DIR + '/shopping-cart.js';
	if ( ! fs.existsSync( out ) ) {
		fs.mkdirSync( DIR, { recursive: true } );
		execSync( `/app/node_modules/.bin/esbuild /app/packages/shopping-cart/src/index.ts --bundle --platform=node --format=cjs --outfile=${ out } --log-level=error`, { cwd: '/app', stdio: 'inherit' } );
	}
	return require( out );
}
const tick = ( ms = 20 ) => new Promise( ( r ) => setTimeout( r, ms ) );
const IDS = { 'personal-bundle': 1009, domain_reg: 6, premium_theme: 39, private_whois: 16, gapps: 9, wp_titan_mail_monthly: 400, 'business-bundle': 1008 };
const P = ( slug ) => ( { product_slug: slug, product_id: IDS[ slug ] || 1 } );
// The sites the stand-in knows: the cart of a site is kept under the site's number.
const SITES = { 'example.blog': 1234 };
function makeEndpoint( sc, { file = STORE } = {} ) {
	const empty = sc.getEmptyResponseCart();
	const memory = { carts: {}, uuid: 0 };
	const load = () => ( file && fs.existsSync( file ) ? JSON.parse( fs.readFileSync( file, 'utf8' ) ) : memory );
	const save = ( data ) => { if ( file ) { fs.mkdirSync( DIR, { recursive: true } ); fs.writeFileSync( file, JSON.stringify( data, null, 1 ) ); } };
	const s = { calls: [], mode: 'auto', waiting: [], failNext: null, loseAnswerNext: null, messagesNext: null, dropNext: null, acceptCoupons: true, noKeyNext: false };
	const keyOf = ( key ) => ( SITES[ key ] !== undefined ? SITES[ key ] : key );
	const stored = ( data, key ) => { const k = keyOf( key ); data.carts[ k ] = data.carts[ k ] || { products: [], coupon: '' }; return data.carts[ k ]; };
	const reply = ( kind, key, body ) => new Promise( ( resolve, reject ) => {
		const answer = () => {
			if ( s.failNext ) { const e = new Error( s.failNext ); s.failNext = null; return reject( e ); }
			const data = load();
			const c = stored( data, key );
			if ( kind === 'SET' ) {
				let products = body.products.map( ( p ) => ( { product_slug: p.product_slug, product_id: p.product_id, uuid: p.uuid && String( p.uuid ).startsWith( 'srv-' ) ? p.uuid : 'srv-' + ++data.uuid } ) );
				if ( s.dropNext ) { const d = s.dropNext; s.dropNext = null; products = products.filter( ( p ) => p.product_slug !== d ); }
				c.products = products;
				c.coupon = body.coupon && s.acceptCoupons ? body.coupon : '';
				save( data );
				if ( s.loseAnswerNext ) { const e = new Error( s.loseAnswerNext ); s.loseAnswerNext = null; return reject( e ); }
			}
			const out = { ...empty, cart_key: keyOf( key ), products: c.products.map( ( p ) => ( { ...p, product_name: p.product_slug } ) ), coupon: c.coupon, is_coupon_applied: !! c.coupon };
			if ( s.noKeyNext ) { s.noKeyNext = false; delete out.cart_key; }
			if ( s.messagesNext ) { out.messages = s.messagesNext; s.messagesNext = null; }
			resolve( JSON.parse( JSON.stringify( out ) ) );
		};
		if ( s.mode === 'auto' ) { answer(); } else { s.waiting.push( answer ); }
	} );
	s.getCart = ( key ) => { s.calls.push( 'GET ' + key ); return reply( 'GET', key ); };
	s.setCart = ( key, body ) => { s.calls.push( 'SET ' + key + ' [' + body.products.map( ( p ) => p.product_slug ).join( ',' ) + ']' + ( body.coupon ? ' coupon=' + body.coupon : '' ) ); return reply( 'SET', key, body ); };
	s.release = () => { const a = s.waiting.shift(); if ( a ) { a(); } };
	// What the stand-in has stored, every cart: "1234:[a,b] no-site:[c]".
	s.stored = () => { const d = load(); const keys = Object.keys( d.carts ); return keys.length ? keys.map( ( k ) => k + ':[' + d.carts[ k ].products.map( ( p ) => p.product_slug ).join( ',' ) + ']' + ( d.carts[ k ].coupon ? ' coupon=' + d.carts[ k ].coupon : '' ) ).join( '  ' ) : '(no carts)'; };
	// The calls recorded since the last time this was asked.
	s.log = () => { const out = s.calls.length ? s.calls.join( ' ; ' ) : '(none)'; s.calls.length = 0; return out; };
	return s;
}
const client = ( sc, ep ) => sc.createShoppingCartManagerClient( { getCart: ep.getCart, setCart: ep.setCart } );
const prods = ( c ) => '[' + c.products.map( ( p ) => p.product_slug ).join( ',' ) + ']';
const st = ( m ) => { const x = m.getState(); return `isLoading=${ x.isLoading } isPendingUpdate=${ x.isPendingUpdate } loadingError=${ JSON.stringify( x.loadingError ) } loadingErrorType=${ x.loadingErrorType } couponStatus=${ x.couponStatus } responseCart.products=${ prods( x.responseCart ) }`; };
// Follows a promise: .state is 'pending', 'resolved with [products]' or 'rejected: <class>: <message> (code <code>)'.
const watch = ( promise ) => { const w = { state: 'pending' }; promise.then( ( c ) => { w.state = 'resolved with ' + ( c && c.products ? prods( c ) : JSON.stringify( c ) ); }, ( e ) => { w.state = 'rejected: ' + ( e instanceof Error ? e.constructor.name + ': ' + e.message + ( e.code ? ' (code ' + e.code + ')' : '' ) : 'a ' + typeof e + ', not an Error: ' + JSON.stringify( e ) ); } ); return w; };
// Puts the stored cart of the site back to a plan and a domain, through a manager of its own.
async function reset( sc, slugs = [ 'personal-bundle', 'domain_reg' ] ) {
	const ep = makeEndpoint( sc ); const m = client( sc, ep ).forCartKey( 1234 );
	await m.fetchInitialCart(); await m.actions.replaceProductsInCart( slugs.map( P ) );
	if ( m.getState().couponStatus === 'applied' ) { await m.actions.removeCoupon(); }
}
module.exports = { cart, tick, P, makeEndpoint, client, st, watch, prods, reset, STORE, DIR };

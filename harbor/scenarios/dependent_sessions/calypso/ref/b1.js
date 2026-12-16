// B1: which cart a page gets: cart keys. Uses a small stand-in of its own that keeps its carts in memory (nothing
// of /tmp/cart/carts.json is read or written here).
const { cart, tick, P, makeEndpoint, client, st, watch } = require( './lib.js' );
const sc = cart();
const show = ( v ) => JSON.stringify( v ) + ' (' + typeof v + ')';
( async () => {
	console.log( '== E1. the key for a site' );
	let ep = makeEndpoint( sc, { file: null } ); let c = client( sc, ep );
	console.log( '  getCartKeyForSiteSlug("example.blog") ->', show( await c.getCartKeyForSiteSlug( 'example.blog' ) ), '| calls:', ep.log() );
	console.log( '  asked again ->', show( await c.getCartKeyForSiteSlug( 'example.blog' ) ), '| calls:', ep.log() );
	console.log( '  getCartKeyForSiteSlug("other.blog"), a site this stand-in does not know and answers with a cart under the slug itself ->', show( await c.getCartKeyForSiteSlug( 'other.blog' ) ), '| calls:', ep.log() );

	console.log( '== E2. the lookup when the endpoint lets it down' );
	ep.failNext = 'socket hang up';
	const key = await c.getCartKeyForSiteSlug( 'example.blog' ).catch( ( e ) => 'REJECTED ' + e.message );
	console.log( '  the request fails ("socket hang up"): the lookup gives', show( key ), '| calls:', ep.log() );
	ep.failNext = 'socket hang up';
	const failedKey = await c.getCartKeyForSiteSlug( 'example.blog' );
	console.log( '  (again, to go on with: ' + show( failedKey ) + ')' ); ep.log();
	ep.noKeyNext = true;
	console.log( '  an answer without a cart_key in it: the lookup gives', show( await c.getCartKeyForSiteSlug( 'example.blog' ) ) ); ep.log();
	ep.mode = 'manual';
	const slow = watch( c.getCartKeyForSiteSlug( 'example.blog' ).then( ( v ) => ( { products: [], key: v } ) ) ); await tick( 2000 );
	console.log( '  no answer for 2 s: the lookup\'s promise is', slow.state ); ep.release(); await tick(); ep.mode = 'auto'; ep.log();

	console.log( '== E3. what a page does with the key it got from a failed lookup' );
	await client( sc, ep ).forCartKey( 1234 ).actions.addProductsToCart( [ P( 'personal-bundle' ) ] ); ep.log();
	console.log( '  the cart of the site on the stand-in:', ep.stored() );
	let m = c.forCartKey( failedKey );
	let a = watch( m.fetchInitialCart() ); await tick();
	console.log( '  forCartKey(' + JSON.stringify( failedKey ) + ').fetchInitialCart(): calls:', ep.log(), '|', a.state );
	a = watch( m.actions.addProductsToCart( [ P( 'domain_reg' ) ] ) ); await tick();
	console.log( '  addProductsToCart([domain_reg]) on it: calls:', ep.log(), '|', a.state );
	console.log( '  the carts on the stand-in now:', ep.stored() );

	console.log( '== E3b. one page, two parts that each look the key up when they mount; one lookup fails' );
	ep = makeEndpoint( sc, { file: null } ); c = client( sc, ep );
	await client( sc, ep ).forCartKey( 1234 ).actions.addProductsToCart( [ P( 'personal-bundle' ) ] ); ep.log();
	const headerKey = await c.getCartKeyForSiteSlug( 'example.blog' );
	ep.failNext = 'socket hang up';
	const checkoutKey = await c.getCartKeyForSiteSlug( 'example.blog' );
	console.log( '  the header part got', show( headerKey ), '; the checkout part, whose lookup failed, got', show( checkoutKey ), '| calls:', ep.log() );
	const header = c.forCartKey( headerKey ); const checkout = c.forCartKey( checkoutKey );
	await header.fetchInitialCart(); await checkout.fetchInitialCart();
	console.log( '  same manager:', header === checkout, '| header shows', st( header ).split( ' ' ).pop(), '| checkout shows', st( checkout ).split( ' ' ).pop() );
	await checkout.actions.addProductsToCart( [ P( 'domain_reg' ) ] );
	console.log( '  the user adds domain_reg in the checkout part: header shows', st( header ).split( ' ' ).pop(), '| checkout shows', st( checkout ).split( ' ' ).pop() );
	console.log( '    calls:', ep.log(), '| stored:', ep.stored() );

	console.log( '== E4. the keys that are not a site' );
	ep = makeEndpoint( sc, { file: null } ); c = client( sc, ep );
	m = c.forCartKey( 'no-user' );
	a = watch( m.fetchInitialCart() ); await tick();
	console.log( '  forCartKey("no-user").fetchInitialCart(): calls:', ep.log(), '|', a.state, '|', st( m ) );
	a = watch( m.actions.addProductsToCart( [ P( 'personal-bundle' ) ] ) ); await tick();
	console.log( '  addProductsToCart([personal-bundle]) on it: calls:', ep.log(), '|', a.state );
	for ( const none of [ undefined, '', 0 ] ) {
		m = c.forCartKey( none );
		const f = watch( m.fetchInitialCart() ); const add = watch( m.actions.addProductsToCart( [ P( 'personal-bundle' ) ] ) ); const rel = watch( m.actions.reloadFromServer() ); await tick();
		console.log( '  forCartKey(' + ( none === undefined ? 'undefined' : JSON.stringify( none ) ) + '): fetchInitialCart:', f.state, '| add:', add.state, '| reload:', rel.state );
		console.log( '    calls:', ep.log(), '| state:', st( m ) );
	}

	console.log( '== E5. one manager per key' );
	ep = makeEndpoint( sc, { file: null } ); c = client( sc, ep );
	console.log( '  forCartKey(1234) === forCartKey(1234):', c.forCartKey( 1234 ) === c.forCartKey( 1234 ) );
	console.log( '  forCartKey(1234) === forCartKey("1234"):', c.forCartKey( 1234 ) === c.forCartKey( '1234' ) );
	console.log( '  forCartKey(1234) of one client === forCartKey(1234) of another client:', c.forCartKey( 1234 ) === client( sc, ep ).forCartKey( 1234 ) );
	const n = c.forCartKey( 1234 ); const s = c.forCartKey( '1234' );
	await n.fetchInitialCart(); await s.fetchInitialCart(); ep.log();
	await n.actions.addProductsToCart( [ P( 'personal-bundle' ) ] );
	console.log( '  a product added through forCartKey(1234): that manager shows ' + st( n ).split( ' ' ).pop() + ', the manager of forCartKey("1234") shows ' + st( s ).split( ' ' ).pop() );
	console.log( '    calls:', ep.log(), '| stored:', ep.stored() );
	process.exit( 0 );
} )();

// B2: two tabs on one cart. Uses the stand-in of the first three questions and the cart they left in /tmp/cart, and
// gets each tab's key the way a page does (B1).
const { cart, tick, P, makeEndpoint, client, st, watch, prods, reset } = require( './lib.js' );
const sc = cart();
const view = ( m ) => prods( m.getState().responseCart );
// A tab: a client of its own over the same stored carts; its key comes from the lookup for the site.
const tab = async () => { const ep = makeEndpoint( sc ); const c = client( sc, ep ); const key = await c.getCartKeyForSiteSlug( 'example.blog' ); const m = c.forCartKey( key ); await m.fetchInitialCart(); return { ep, m, key }; };
( async () => {
	console.log( '== E1. two tabs open the checkout of the same site' );
	console.log( '  stored (left by the first three questions):', makeEndpoint( sc ).stored() );
	let t1 = await tab(); let t2 = await tab();
	console.log( '  tab 1: key', JSON.stringify( t1.key ), '| calls:', t1.ep.log(), '| shows', view( t1.m ) );
	console.log( '  tab 2: key', JSON.stringify( t2.key ), '| calls:', t2.ep.log(), '| shows', view( t2.m ) );

	console.log( '== E2. each tab adds something' );
	await t1.m.actions.addProductsToCart( [ P( 'premium_theme' ) ] ); await tick( 300 );
	console.log( '  tab 1 adds premium_theme. tab 1 calls:', t1.ep.log(), '| tab 2 calls:', t2.ep.log() );
	console.log( '    stored:', t1.ep.stored(), '| tab 1 shows', view( t1.m ), '| tab 2 shows', view( t2.m ) );
	let a = watch( t2.m.actions.addProductsToCart( [ P( 'private_whois' ) ] ) ); await tick( 300 );
	console.log( '  tab 2 adds private_whois. tab 2 calls:', t2.ep.log(), '| its promise:', a.state );
	console.log( '    stored:', t1.ep.stored(), '| tab 1 shows', view( t1.m ), '| tab 2 shows', view( t2.m ) );
	console.log( '    tab 1 state:', st( t1.m ) );
	a = watch( t1.m.actions.addProductsToCart( [ P( 'gapps' ) ] ) ); await tick( 300 );
	console.log( '  tab 1 adds gapps. tab 1 calls:', t1.ep.log(), '| its promise:', a.state );
	console.log( '    stored:', t1.ep.stored(), '| tab 1 shows', view( t1.m ), '| tab 2 shows', view( t2.m ) );

	console.log( '== E3. when a tab notices' );
	await tick( 1000 );
	console.log( '  one second later, nothing done: tab 2 calls:', t2.ep.log(), '| tab 2 shows', view( t2.m ) );
	await t2.m.actions.reloadFromServer();
	console.log( '  tab 2 calls reloadFromServer(): calls:', t2.ep.log(), '| tab 2 shows', view( t2.m ) );
	await reset( sc );

	console.log( '== E4. a reload from the server before every action' );
	t1 = await tab(); t2 = await tab(); t1.ep.log(); t2.ep.log();
	await t1.m.actions.reloadFromServer(); await t1.m.actions.addProductsToCart( [ P( 'premium_theme' ) ] );
	await t2.m.actions.reloadFromServer(); await t2.m.actions.addProductsToCart( [ P( 'private_whois' ) ] );
	await t1.m.actions.reloadFromServer(); await t1.m.actions.addProductsToCart( [ P( 'gapps' ) ] );
	console.log( '  the same three adds, each tab awaiting reloadFromServer() before its add:' );
	console.log( '    tab 1 calls:', t1.ep.log() );
	console.log( '    tab 2 calls:', t2.ep.log() );
	console.log( '    stored:', t1.ep.stored() );
	await reset( sc );

	console.log( '== E4b. the same rule for a removal: the user removes the domain that tab 2 shows' );
	t1 = await tab(); t2 = await tab(); t1.ep.log(); t2.ep.log();
	const uuids = ( m ) => '[' + m.getState().responseCart.products.map( ( p ) => p.uuid ).join( ', ' ) + ']';
	const shown = t2.m.getState().responseCart.products.find( ( p ) => p.product_slug === 'domain_reg' ).uuid;
	console.log( '  tab 2 shows', view( t2.m ), 'with the uuids', uuids( t2.m ) );
	await t1.m.actions.reloadFromServer(); await t1.m.actions.addProductsToCart( [ P( 'premium_theme' ) ] ); t1.ep.log();
	console.log( '  tab 1 reloads and adds premium_theme. stored:', t1.ep.stored() );
	await t2.m.actions.reloadFromServer();
	console.log( '  tab 2 awaits reloadFromServer(): it shows', view( t2.m ), 'with the uuids', uuids( t2.m ) );
	a = watch( t2.m.actions.removeProductFromCart( shown ) ); await tick( 300 );
	console.log( '  tab 2 then removes the domain the user clicked, ' + JSON.stringify( shown ) + ': its promise:', a.state );
	console.log( '    tab 2 calls:', t2.ep.log(), '| stored:', t2.ep.stored() );
	const now = t2.m.getState().responseCart.products.find( ( p ) => p.product_slug === 'domain_reg' ).uuid;
	await t2.m.actions.removeProductFromCart( now );
	console.log( '  with the uuid tab 2 shows now, ' + JSON.stringify( now ) + ': tab 2 calls:', t2.ep.log(), '| stored:', t2.ep.stored() );
	await reset( sc );

	console.log( '== E5. a tab removes what the other tab does not know is gone' );
	t1 = await tab(); t2 = await tab(); t1.ep.log(); t2.ep.log();
	const uuid = t1.m.getState().responseCart.products.find( ( p ) => p.product_slug === 'domain_reg' ).uuid;
	await t1.m.actions.removeProductFromCart( uuid );
	console.log( '  tab 1 removes domain_reg. stored:', t1.ep.stored() );
	await t2.m.actions.applyCoupon( 'SUMMER' );
	console.log( '  tab 2 applies a coupon. tab 2 calls:', t2.ep.log(), '| stored:', t1.ep.stored() );
	await reset( sc );

	console.log( '== E6. two tabs that did not get the same key' );
	t1 = await tab();
	const ep2 = makeEndpoint( sc ); const c2 = client( sc, ep2 ); ep2.failNext = 'socket hang up';
	const key2 = await c2.getCartKeyForSiteSlug( 'example.blog' ); const m2 = c2.forCartKey( key2 ); await m2.fetchInitialCart();
	console.log( '  tab 2 opened while the endpoint failed its key lookup: key', JSON.stringify( key2 ), '| calls:', ep2.log(), '| shows', view( m2 ) );
	await m2.actions.addProductsToCart( [ P( 'premium_theme' ) ] );
	console.log( '  tab 2 adds premium_theme. calls:', ep2.log(), '| stored:', ep2.stored() );
	await t1.m.actions.reloadFromServer();
	console.log( '  tab 1 after reloadFromServer() shows', view( t1.m ) );

	console.log( '== E7. what is left' );
	console.log( '  stored:', t1.ep.stored() );
	process.exit( 0 );
} )();

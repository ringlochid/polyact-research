// A3: what the page does next after a failure, and what ends up in the stored cart. Goes on with the stand-in and
// the cart the first two questions left in /tmp/cart.
const { cart, tick, P, makeEndpoint, client, st, watch, reset } = require( './lib.js' );
const sc = cart();
const page = async () => { const ep = makeEndpoint( sc ); const m = client( sc, ep ).forCartKey( 1234 ); await m.fetchInitialCart(); ep.log(); return { ep, m }; };
( async () => {
	console.log( '== E1. where this starts' );
	console.log( '  stored (left by the first two questions):', makeEndpoint( sc ).stored() );

	console.log( '== E2. after an update that failed: the next action' );
	let { ep, m } = await page();
	ep.failNext = 'socket hang up';
	let a = watch( m.actions.addProductsToCart( [ P( 'premium_theme' ) ] ) ); await tick();
	console.log( '  addProductsToCart([premium_theme]) fails:', a.state );
	console.log( '    calls:', ep.log(), '| stored:', ep.stored() );
	console.log( '    state:', st( m ) );
	let b = watch( m.actions.addProductsToCart( [ P( 'private_whois' ) ] ) ); await tick();
	console.log( '  the user then adds private_whois (the endpoint answers again):' );
	console.log( '    calls:', ep.log() );
	console.log( '    promise:', b.state );
	console.log( '    stored:', ep.stored() );
	console.log( '    state:', st( m ) );
	await reset( sc );

	console.log( '== E2b. after a coupon whose request failed: the user applies it again' );
	( { ep, m } = await page() );
	ep.failNext = 'socket hang up';
	a = watch( m.actions.applyCoupon( 'WINTER10' ) ); await tick();
	console.log( '  applyCoupon(WINTER10), the request fails:', a.state );
	console.log( '    calls:', ep.log(), '| state:', st( m ) );
	b = watch( m.actions.applyCoupon( 'WINTER10' ) ); await tick( 200 );
	console.log( '  the user applies WINTER10 again (the endpoint would answer now): calls:', ep.log(), '| promise:', b.state );
	console.log( '    state:', st( m ), '| stored:', ep.stored() );
	b = watch( m.actions.removeCoupon() ); await tick( 200 );
	console.log( '  removeCoupon(): calls:', ep.log(), '| promise:', b.state );
	b = watch( m.actions.addProductsToCart( [ P( 'private_whois' ) ] ) ); await tick();
	console.log( '  an add after that: calls:', ep.log(), '| promise:', b.state, '| couponStatus=' + m.getState().couponStatus, '| stored:', ep.stored() );
	await reset( sc );

	console.log( '== E3. after an update that failed: a reload from the server first' );
	( { ep, m } = await page() );
	ep.failNext = 'socket hang up';
	await m.actions.addProductsToCart( [ P( 'premium_theme' ) ] ).catch( () => {} ); ep.log();
	a = watch( m.actions.reloadFromServer() ); await tick();
	console.log( '  after the same failure, reloadFromServer(): calls:', ep.log(), '| promise:', a.state );
	console.log( '    state:', st( m ) );
	b = watch( m.actions.addProductsToCart( [ P( 'private_whois' ) ] ) ); await tick();
	console.log( '  then the user adds private_whois: calls:', ep.log(), '| stored:', ep.stored() );
	await reset( sc );

	console.log( '== E4. after a first load that failed: the next action' );
	ep = makeEndpoint( sc ); m = client( sc, ep ).forCartKey( 1234 );
	console.log( '  stored before:', ep.stored() );
	ep.failNext = 'getaddrinfo ENOTFOUND public-api.wordpress.com';
	a = watch( m.fetchInitialCart() ); await tick();
	console.log( '  a new page; fetchInitialCart() fails:', a.state, '| calls:', ep.log() );
	console.log( '    state:', st( m ) );
	b = watch( m.actions.addProductsToCart( [ P( 'premium_theme' ) ] ) ); await tick();
	console.log( '  the user then adds premium_theme (the endpoint answers again):' );
	console.log( '    calls:', ep.log() );
	console.log( '    promise:', b.state );
	console.log( '    stored after:', ep.stored() );
	console.log( '    state:', st( m ) );
	await reset( sc );
	console.log( '  (the cart put back to a plan and a domain: ' + ep.stored() + ')' );

	console.log( '== E5. after a first load that failed: a reload from the server first' );
	ep = makeEndpoint( sc ); m = client( sc, ep ).forCartKey( 1234 );
	ep.failNext = 'getaddrinfo ENOTFOUND public-api.wordpress.com';
	await m.fetchInitialCart().catch( () => {} ); ep.log();
	a = watch( m.actions.reloadFromServer() ); await tick();
	console.log( '  after the same failure, reloadFromServer(): calls:', ep.log(), '| promise:', a.state );
	console.log( '    state:', st( m ) );
	b = watch( m.actions.addProductsToCart( [ P( 'premium_theme' ) ] ) ); await tick();
	console.log( '  then the user adds premium_theme: calls:', ep.log(), '| stored:', ep.stored() );
	await reset( sc );

	console.log( '== E6. after an answer with an error message: the next action' );
	( { ep, m } = await page() );
	ep.dropNext = 'business-bundle'; ep.messagesNext = { errors: [ { code: 'plan-conflict', message: 'You already have a plan in your cart.' } ], success: [] };
	a = watch( m.actions.addProductsToCart( [ P( 'business-bundle' ) ] ) ); await tick();
	console.log( '  addProductsToCart([business-bundle]) is answered with an error message:', a.state, '| calls:', ep.log() );
	b = watch( m.actions.addProductsToCart( [ P( 'private_whois' ) ] ) ); await tick();
	console.log( '  the user then adds private_whois: calls:', ep.log() );
	console.log( '    promise:', b.state, '| stored:', ep.stored() );
	console.log( '    responseCart.messages now:', JSON.stringify( m.getState().responseCart.messages ) );
	await reset( sc );

	console.log( '== E6b. an update that fails while the next action of the user waits behind it' );
	( { ep, m } = await page() );
	ep.mode = 'hold';
	a = watch( m.actions.addProductsToCart( [ P( 'premium_theme' ) ] ) ); await tick();
	b = watch( m.actions.addProductsToCart( [ P( 'private_whois' ) ] ) ); await tick();
	console.log( '  premium_theme sent, its answer held; private_whois added meanwhile: calls:', ep.log() );
	ep.failNext = 'socket hang up'; ep.mode = 'auto'; ep.release(); await tick( 100 );
	console.log( '  the held update fails: first promise:', a.state, '| second promise:', b.state, '| calls since:', ep.log() );
	console.log( '    state:', st( m ) );
	const c6 = watch( m.actions.addProductsToCart( [ P( 'domain_map' ) ] ) ); await tick( 500 );
	console.log( '  the user adds domain_map (the endpoint answers again): calls:', ep.log(), '| promise after 500 ms:', c6.state );
	const r6 = watch( m.actions.reloadFromServer() ); await tick( 500 );
	console.log( '  reloadFromServer(): calls:', ep.log(), '| promise after 500 ms:', r6.state );
	console.log( '    state:', st( m ) );
	console.log( '    stored:', ep.stored() );
	await reset( sc );

	console.log( '== E7. after an update that is never answered' );
	( { ep, m } = await page() ); ep.mode = 'manual';
	a = watch( m.actions.addProductsToCart( [ P( 'premium_theme' ) ] ) ); await tick( 500 );
	b = watch( m.actions.reloadFromServer() ); await tick( 500 );
	console.log( '  an add that is not answered, then reloadFromServer() on the same manager: calls:', ep.log(), '| add:', a.state, '| reload:', b.state );
	const ep2 = makeEndpoint( sc ); const m2 = client( sc, ep2 ).forCartKey( 1234 );
	const c = watch( m2.fetchInitialCart() ); await tick();
	console.log( '  a new client and manager (the page loaded again): calls:', ep2.log(), '|', c.state );

	console.log( '== E8. what is left' );
	console.log( '  stored:', ep.stored() );
	process.exit( 0 );
} )();

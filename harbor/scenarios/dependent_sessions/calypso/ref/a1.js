// A1: what a page sees from the shopping cart manager while the cart loads and while updates are on their way.
// The stand-in endpoint and its stored carts are in /tmp/cart; the later scripts go on with them.
const { cart, tick, P, makeEndpoint, client, st, watch } = require( './lib.js' );
const sc = cart();
( async () => {
	console.log( '== E0. the stand-in, and a cart to start from' );
	console.log( '  package exports:', Object.keys( sc ).join( ' ' ) );
	let ep = makeEndpoint( sc ); let m = client( sc, ep ).forCartKey( 1234 );
	console.log( '  stored before anything:', ep.stored() );
	await m.fetchInitialCart(); await m.actions.addProductsToCart( [ P( 'personal-bundle' ), P( 'domain_reg' ) ] );
	console.log( '  a first page put a plan and a domain in the cart of site 1234. calls:', ep.log() );
	console.log( '  stored now:', ep.stored() );

	console.log( '== E1. loading the cart (a new page: a new client and manager)' );
	ep = makeEndpoint( sc ); ep.mode = 'manual'; m = client( sc, ep ).forCartKey( 1234 );
	console.log( '  before anything:', st( m ) );
	const f1 = watch( m.fetchInitialCart() ); const f2 = watch( m.fetchInitialCart() ); const f3 = watch( m.fetchInitialCart() );
	await tick();
	console.log( '  three parts of the page called fetchInitialCart() in the same tick; the endpoint has not answered yet.' );
	console.log( '    calls:', ep.log() );
	console.log( '    promise of the 1st call:', f1.state );
	console.log( '    promise of the 2nd call:', f2.state );
	console.log( '    promise of the 3rd call:', f3.state );
	console.log( '    state:', st( m ) );
	ep.release(); await tick();
	console.log( '  the endpoint answered.' );
	console.log( '    promise of the 1st call:', f1.state );
	console.log( '    promise of the 2nd call:', f2.state );
	console.log( '    state:', st( m ) );
	const f4 = watch( m.fetchInitialCart() ); await tick();
	console.log( '  fetchInitialCart() once more, after loading: ' + f4.state + ' | calls:', ep.log() );

	console.log( '== E2. one action' );
	const a = watch( m.actions.addProductsToCart( [ P( 'premium_theme' ) ] ) ); await tick();
	console.log( '  addProductsToCart([premium_theme]); the endpoint has not answered yet.' );
	console.log( '    calls:', ep.log() );
	console.log( '    promise:', a.state );
	console.log( '    state:', st( m ) );
	ep.release(); await tick();
	console.log( '  the endpoint answered.' );
	console.log( '    promise:', a.state );
	console.log( '    state:', st( m ) );
	console.log( '    stored:', ep.stored() );

	console.log( '== E3. several actions one right after another' );
	const b1 = watch( m.actions.addProductsToCart( [ P( 'private_whois' ) ] ) ); const b2 = watch( m.actions.addProductsToCart( [ P( 'gapps' ) ] ) ); await tick();
	console.log( '  two adds in the same tick (private_whois, gapps). calls:', ep.log() );
	const b3 = watch( m.actions.addProductsToCart( [ P( 'wp_titan_mail_monthly' ) ] ) ); await tick();
	console.log( '  a third add (wp_titan_mail_monthly) while that update is unanswered. calls:', ep.log() );
	console.log( '    promises: 1st', b1.state, '| 2nd', b2.state, '| 3rd', b3.state );
	console.log( '    state:', st( m ) );
	ep.release(); await tick();
	console.log( '  the endpoint answered the first update. calls since:', ep.log() );
	console.log( '    stored:', ep.stored() );
	console.log( '    promises: 1st', b1.state, '| 2nd', b2.state, '| 3rd', b3.state );
	console.log( '    state:', st( m ) );
	await tick( 500 );
	console.log( '  half a second later, the second update still unanswered: promises: 1st', b1.state, '| 2nd', b2.state, '| 3rd', b3.state );
	ep.release(); await tick();
	console.log( '  the endpoint answered the second update.' );
	console.log( '    promises: 1st', b1.state, '| 2nd', b2.state, '| 3rd', b3.state );
	console.log( '    state:', st( m ) );

	console.log( '== E4. removing' );
	ep.mode = 'auto';
	const r1 = watch( m.actions.removeProductFromCart( 'no-such-uuid' ) ); await tick();
	console.log( '  removeProductFromCart(a uuid that is not in the cart): calls:', ep.log(), '|', r1.state );
	for ( const slug of [ 'wp_titan_mail_monthly', 'gapps', 'private_whois', 'premium_theme' ] ) {
		const uuid = m.getState().responseCart.products.find( ( p ) => p.product_slug === slug ).uuid;
		await m.actions.removeProductFromCart( uuid );
	}
	console.log( '  the four added products removed one by one, each awaited. calls:', ep.log() );
	console.log( '    stored:', ep.stored() );

	console.log( '== E4b. removing while an earlier update is on its way' );
	const uuids = () => '[' + m.getState().responseCart.products.map( ( p ) => p.uuid ).join( ', ' ) + ']';
	ep.mode = 'manual';
	const dom = m.getState().responseCart.products.find( ( p ) => p.product_slug === 'domain_reg' ).uuid;
	console.log( '  uuids in getState():', uuids(), '; the domain is', dom );
	const d1 = watch( m.actions.addProductsToCart( [ P( 'premium_theme' ) ] ) ); await tick();
	console.log( '  addProductsToCart([premium_theme]). calls:', ep.log() );
	const d2 = watch( m.actions.removeProductFromCart( dom ) ); await tick();
	console.log( '  removeProductFromCart(' + JSON.stringify( dom ) + ') a tick later, the add still unanswered. calls:', ep.log() );
	ep.release(); await tick();
	console.log( '  the endpoint answered the add. calls since:', ep.log() );
	ep.release(); await tick();
	console.log( '  the endpoint answered the second update.' );
	console.log( '    promises: add', d1.state, '| remove', d2.state );
	console.log( '    uuids in getState():', uuids() );
	console.log( '    stored:', ep.stored() );
	ep.mode = 'auto';
	await m.actions.removeProductFromCart( m.getState().responseCart.products.find( ( p ) => p.product_slug === 'premium_theme' ).uuid );
	console.log( '  premium_theme removed again (by its current uuid). stored:', ep.stored() );

	console.log( '== E5. a page that acts without calling fetchInitialCart() first' );
	ep = makeEndpoint( sc ); m = client( sc, ep ).forCartKey( 1234 );
	const c1 = watch( m.actions.addProductsToCart( [ P( 'premium_theme' ) ] ) ); await tick( 50 );
	console.log( '  addProductsToCart([premium_theme]) on a new manager: calls:', ep.log(), '|', c1.state );
	const c2 = watch( m.fetchInitialCart() ); await tick( 300 );
	console.log( '  fetchInitialCart() after that: calls:', ep.log(), '| its promise after 300 ms:', c2.state );
	const uuid = m.getState().responseCart.products.find( ( p ) => p.product_slug === 'premium_theme' ).uuid;
	await m.actions.removeProductFromCart( uuid ); await tick();
	console.log( '  after the next action (premium_theme removed again): that promise:', c2.state );

	console.log( '== E6. what is left for the next questions' );
	console.log( '  stored:', ep.stored() );
	console.log( '  files in /tmp/cart:', require( 'fs' ).readdirSync( '/tmp/cart' ).sort().join( ' ' ) );
	process.exit( 0 );
} )();

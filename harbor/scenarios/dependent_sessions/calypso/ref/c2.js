// C2: what the format-currency module remembers between calls, and what that does to the strings of the table C1
// left in /tmp/prices/table.json.
const fs = require( 'fs' );
const fc = require( '/app/packages/format-currency' );
const f = fc.formatCurrency;
const table = JSON.parse( fs.readFileSync( '/tmp/prices/table.json', 'utf8' ) );
const quiet = ( fn ) => { const w = console.warn; const got = []; console.warn = ( ...a ) => got.push( a.map( String ).join( ' ' ) ); const v = fn(); console.warn = w; return [ v, got ]; };
const now = ( row ) => quiet( () => f( row.amount, row.currency, { locale: row.locale } ) )[ 0 ];
// The rows of C1's table whose string is different when formatted now.
const changed = () => { const rows = table.filter( ( row ) => now( row ) !== row.string ); return rows.length + ' of ' + table.length + ( rows.length ? ': ' + rows.map( ( row ) => row.locale + ' ' + row.currency + ' ' + row.amount + ' ' + JSON.stringify( row.string ) + ' -> ' + JSON.stringify( now( row ) ) ).join( ' ; ' ) : '' ); };
( async () => {
	console.log( '== E1. which locale a call without a locale gets' );
	console.log( '  exports:', Object.keys( fc ).join( ' ' ) );
	console.log( "  in this process (Node, no window; navigator.language is " + JSON.stringify( typeof navigator !== 'undefined' ? navigator.language : undefined ) + ", LANG is " + JSON.stringify( process.env.LANG ) + "): formatCurrency(1234.5, 'EUR') -> " + JSON.stringify( f( 1234.5, 'EUR' ) ) );
	globalThis.window = { navigator: { languages: [ 'de-DE', 'en' ], language: 'fr-FR' } };
	console.log( "  with a stand-in window whose navigator.languages is ['de-DE', 'en'] and navigator.language 'fr-FR', set after the package was loaded: -> " + JSON.stringify( f( 1234.5, 'EUR' ) ) );
	globalThis.window = { navigator: { language: 'fr-FR' } };
	console.log( "  with a stand-in window that has only navigator.language 'fr-FR': -> " + JSON.stringify( quiet( () => { try { return f( 1234.5, 'EUR' ); } catch ( e ) { return e.constructor.name + ': ' + e.message; } } )[ 0 ] ) );
	delete globalThis.window;

	console.log( '== E2. setDefaultLocale' );
	fc.setDefaultLocale( 'fr-FR' );
	console.log( "  after setDefaultLocale('fr-FR'): formatCurrency(1234.5, 'EUR') -> " + JSON.stringify( f( 1234.5, 'EUR' ) ) + " ; with {locale: 'en-US'} -> " + JSON.stringify( f( 1234.5, 'EUR', { locale: 'en-US' } ) ) );
	console.log( "  a later call for somebody else, without a locale: formatCurrency(48, 'USD') -> " + JSON.stringify( f( 48, 'USD' ) ) );
	console.log( '  rows of the table that come out different now: ' + changed() );
	fc.setDefaultLocale( 'pt_BR' );
	const [ v, got ] = quiet( () => f( 1234.5, 'BRL' ) );
	console.log( "  after setDefaultLocale('pt_BR'): formatCurrency(1234.5, 'BRL') -> " + JSON.stringify( v ) + '   printed ' + got.length + 'x: ' + JSON.stringify( got[ 0 ] ) );
	fc.setDefaultLocale( undefined );
	console.log( "  after setDefaultLocale(undefined): formatCurrency(1234.5, 'EUR') -> " + JSON.stringify( f( 1234.5, 'EUR' ) ) );

	console.log( '== E3. geolocateCurrencySymbol() in this container' );
	console.log( "  before: formatCurrency(1234.5, 'USD', {locale: 'en-US'}) -> " + JSON.stringify( f( 1234.5, 'USD', { locale: 'en-US' } ) ) );
	const w = console.warn; let printed = []; console.warn = ( ...a ) => printed.push( a.map( String ).join( ' ' ) );
	let outcome; try { outcome = 'returned ' + JSON.stringify( await fc.geolocateCurrencySymbol() ); } catch ( e ) { outcome = 'threw ' + e.message; }
	console.warn = w;
	console.log( '  await geolocateCurrencySymbol(): ' + outcome + ' | printed with console.warn: ' + JSON.stringify( printed.map( ( p ) => p.split( '\n' )[ 0 ] ) ) );
	console.log( "  after: formatCurrency(1234.5, 'USD', {locale: 'en-US'}) -> " + JSON.stringify( f( 1234.5, 'USD', { locale: 'en-US' } ) ) );
	console.log( '  rows of the table that come out different now: ' + changed() );

	console.log( '== E4. geolocateCurrencySymbol() with a stand-in answer' );
	const realFetch = globalThis.fetch; const asked = [];
	const answer = ( body ) => { globalThis.fetch = async ( url ) => { asked.push( String( url ) ); if ( body instanceof Error ) { throw body; } return { json: async () => body }; }; };
	answer( { country_short: 'CA' } ); await fc.geolocateCurrencySymbol();
	console.log( '  the stand-in fetch was asked for: ' + asked[ 0 ] + ' ; it answered {"country_short":"CA"}' );
	for ( const locale of [ 'en-US', 'en-CA', 'de-DE', 'fr-FR', 'ja-JP' ] ) { console.log( "    formatCurrency(1234.5, 'USD', {locale: '" + locale + "'}) -> " + JSON.stringify( f( 1234.5, 'USD', { locale } ) ) ); }
	console.log( "    formatCurrency(1234.5, 'CAD', {locale: 'en-CA'}) -> " + JSON.stringify( f( 1234.5, 'CAD', { locale: 'en-CA' } ) ) + " ; formatCurrency(1234.5, 'EUR', {locale: 'de-DE'}) -> " + JSON.stringify( f( 1234.5, 'EUR', { locale: 'de-DE' } ) ) );
	console.log( '    getCurrencyObject(1234.5, \'USD\', {locale: \'en-US\'}).symbol -> ' + JSON.stringify( fc.getCurrencyObject( 1234.5, 'USD', { locale: 'en-US' } ).symbol ) );
	console.log( '  rows of the table that come out different now: ' + changed() );
	printed = []; console.warn = ( ...a ) => printed.push( a.map( String ).join( ' ' ) );
	answer( new Error( 'network down' ) ); await fc.geolocateCurrencySymbol();
	console.warn = w;
	console.log( "  a later lookup that fails (printed: " + JSON.stringify( printed ) + "): formatCurrency(1234.5, 'USD', {locale: 'en-US'}) -> " + JSON.stringify( f( 1234.5, 'USD', { locale: 'en-US' } ) ) );
	answer( { country: 'Canada' } ); await fc.geolocateCurrencySymbol();
	console.log( "  a later answer without country_short: -> " + JSON.stringify( f( 1234.5, 'USD', { locale: 'en-US' } ) ) );
	answer( { country_short: '' } ); await fc.geolocateCurrencySymbol();
	console.log( "  a later answer with an empty country_short: -> " + JSON.stringify( f( 1234.5, 'USD', { locale: 'en-US' } ) ) );
	answer( { country_short: 'US' } ); await fc.geolocateCurrencySymbol();
	console.log( "  a later answer {\"country_short\":\"US\"}: -> " + JSON.stringify( f( 1234.5, 'USD', { locale: 'en-US' } ) ) + " ; and for en-CA -> " + JSON.stringify( f( 1234.5, 'USD', { locale: 'en-CA' } ) ) );
	answer( { country_short: 'CA' } ); await fc.geolocateCurrencySymbol();

	console.log( '== E4b. the Israeli users (he-IL): USD amounts before and after the geolocation answers IL' );
	const vis = ( s ) => JSON.stringify( s ).replace( /[‎‏  ]/g, ( ch ) => '<U+' + ch.charCodeAt( 0 ).toString( 16 ).toUpperCase().padStart( 4, '0' ) + '>' );
	const fresh = fc.createFormatter();
	const il = ( label ) => console.log( '  ' + label + ": 1234.5 USD -> " + vis( fresh.formatCurrency( 1234.5, 'USD', { locale: 'he-IL' } ) ) + " ; -19.99 USD -> " + vis( fresh.formatCurrency( -19.99, 'USD', { locale: 'he-IL' } ) ) );
	console.log( '  (a formatter of its own from createFormatter(), so that the CA set above does not count; invisible characters shown as <U+....>)' );
	il( 'before any geolocation' );
	answer( { country_short: 'IL' } ); await fresh.geolocateCurrencySymbol();
	il( 'after the geolocation answered {"country_short":"IL"}' );
	console.log( "  the same through the package's own functions after they were told IL: " + vis( ( answer( { country_short: 'IL' } ), await fc.geolocateCurrencySymbol(), f( 1234.5, 'USD', { locale: 'he-IL' } ) ) ) );
	answer( { country_short: 'CA' } ); await fc.geolocateCurrencySymbol();
	globalThis.fetch = realFetch;

	console.log( '== E5. what shares the state (the module has just been told CA, and the default locale is set to de-DE)' );
	fc.setDefaultLocale( 'de-DE' );
	console.log( "  the module's own functions: formatCurrency(1234.5, 'USD') -> " + JSON.stringify( f( 1234.5, 'USD' ) ) + ' ; the default export -> ' + JSON.stringify( fc.default( 1234.5, 'USD' ) ) );
	const own = fc.createFormatter();
	console.log( "  a formatter from createFormatter(): formatCurrency(1234.5, 'USD') -> " + JSON.stringify( own.formatCurrency( 1234.5, 'USD' ) ) + " ; with {locale: 'en-US'} -> " + JSON.stringify( own.formatCurrency( 1234.5, 'USD', { locale: 'en-US' } ) ) );
	const again = require( '/app/packages/format-currency' );
	console.log( "  the package required a second time in this process: same object: " + ( again === fc ) + " ; formatCurrency(1234.5, 'USD') -> " + JSON.stringify( again.formatCurrency( 1234.5, 'USD' ) ) );
	const { execFileSync } = require( 'child_process' );
	console.log( "  a new process: formatCurrency(1234.5, 'USD') -> " + execFileSync( 'node', [ '-e', "console.log(JSON.stringify(require('/app/packages/format-currency').formatCurrency(1234.5, 'USD')))" ] ).toString().trim() );
	process.exit( 0 );
} )();

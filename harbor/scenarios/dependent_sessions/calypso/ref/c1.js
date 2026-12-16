// C1: the strings formatCurrency gives for the price list, per locale and currency. Keeps the table in
// /tmp/prices/table.json; the later scripts go on with it.
const fs = require( 'fs' );
const fc = require( '/app/packages/format-currency' );
const f = fc.formatCurrency;
// Everything the package prints with console.warn while fn runs.
const warned = ( fn ) => { const w = console.warn; const got = []; console.warn = ( ...a ) => got.push( a.map( String ).join( ' ' ) ); let v; try { v = fn(); } catch ( e ) { v = e.constructor.name + ': ' + e.message; } console.warn = w; return [ v, got ]; };
const cps = ( s ) => { const out = [ ...String( s ) ].filter( ( c ) => c.codePointAt( 0 ) > 126 ).map( ( c ) => 'U+' + c.codePointAt( 0 ).toString( 16 ).toUpperCase().padStart( 4, '0' ) ); return out.length ? out.join( ' ' ) : '(none)'; };
const show = ( label, fn ) => { const [ v, got ] = warned( fn ); console.log( '  ' + label + ' -> ' + JSON.stringify( v ) + ( got.length ? '   printed ' + got.length + 'x: ' + JSON.stringify( got[ 0 ] ) : '' ) ); };
const q = ( v ) => ( v === undefined ? 'undefined' : JSON.stringify( v ) );
// The users' locales as the user table has them, each with the currency its users pay in. The Brazilian users are
// stored as pt_BR (the correction to the question).
const USERS = [ [ 'en-US', 'USD' ], [ 'en-GB', 'GBP' ], [ 'en-CA', 'CAD' ], [ 'en-IN', 'INR' ], [ 'de-DE', 'EUR' ], [ 'fr-FR', 'EUR' ], [ 'de-CH', 'CHF' ], [ 'ja-JP', 'JPY' ], [ 'pt_BR', 'BRL' ] ];
console.log( "== E1. the table: the plan price 48, an invoice of 1234.5 in the users' currency, and the invoice in USD" );
console.log( '  node ' + process.version + ', ICU ' + process.versions.icu + ', CLDR ' + process.versions.cldr );
const table = [];
for ( const [ locale, currency ] of USERS ) {
	const rows = currency === 'USD' ? [ [ 48, currency ], [ 1234.5, currency ] ] : [ [ 48, currency ], [ 1234.5, currency ], [ 1234.5, 'USD' ] ];
	for ( const [ amount, cur ] of rows ) {
		const [ string ] = warned( () => f( amount, cur, { locale } ) );
		table.push( { locale, currency: cur, amount, string } );
		console.log( '  ' + locale.padEnd( 6 ) + cur + ' ' + String( amount ).padEnd( 7 ) + JSON.stringify( string ).padEnd( 18 ) + ' characters above ASCII: ' + cps( string ) );
	}
}
fs.mkdirSync( '/tmp/prices', { recursive: true } );
fs.writeFileSync( '/tmp/prices/table.json', JSON.stringify( table, null, 1 ) );
console.log( '  written to /tmp/prices/table.json: ' + table.length + ' rows' );

console.log( '== E1b. the new Israeli users: he-IL, ILS (not in the table)' );
for ( const [ amount, cur ] of [ [ 48, 'ILS' ], [ 1234.5, 'ILS' ], [ 1234.5, 'USD' ] ] ) {
	const [ string ] = warned( () => f( amount, cur, { locale: 'he-IL' } ) );
	console.log( '  he-IL  ' + cur + ' ' + String( amount ).padEnd( 7 ) + JSON.stringify( string ).padEnd( 18 ) + ' characters above ASCII: ' + cps( string ) );
}
console.log( '== E2. the strings against the same text typed with an ordinary space' );
for ( const [ locale, cur, typed ] of [ [ 'fr-FR', 'EUR', '1 234,50 €' ], [ 'de-DE', 'EUR', '1.234,50 €' ], [ 'de-CH', 'CHF', 'CHF 1’234.50' ], [ 'en-US', 'USD', '$1,234.50' ] ] ) {
	const s = f( 1234.5, cur, { locale } );
	console.log( '  ' + locale + ' ' + cur + ': string === ' + JSON.stringify( typed ) + ' is ' + ( s === typed ) + '; string.includes(" ") is ' + s.includes( ' ' ) + '; string.replace(/\\s/g, " ") === typed is ' + ( s.replace( /\s/g, ' ' ) === typed ) );
}

console.log( '== E3. a locale written the way the user table stores it' );
show( "formatCurrency(1234.5, 'BRL', {locale: 'pt-BR'})", () => f( 1234.5, 'BRL', { locale: 'pt-BR' } ) );
show( "formatCurrency(1234.5, 'BRL', {locale: 'pt_BR'})", () => f( 1234.5, 'BRL', { locale: 'pt_BR' } ) );
show( "formatCurrency(1234.5, 'EUR', {locale: 'de_DE'})", () => f( 1234.5, 'EUR', { locale: 'de_DE' } ) );
show( "formatCurrency(1234.5, 'BRL', {locale: 'en'})", () => f( 1234.5, 'BRL', { locale: 'en' } ) );
const [ , many ] = warned( () => { for ( let i = 0; i < 5; i++ ) { f( 48 + i, 'BRL', { locale: 'pt_BR' } ); } } );
console.log( '  five prices formatted for pt_BR: the message is printed ' + many.length + ' times' );

console.log( '== E4. a locale this Node has no data for, and no locale' );
for ( const locale of [ 'xx-YY', 'tlh', 'english', '', undefined ] ) {
	show( "formatCurrency(1234.5, 'EUR', {locale: " + q( locale ) + '})', () => f( 1234.5, 'EUR', { locale } ) );
}
show( "formatCurrency(1234.5, 'EUR') with no options", () => f( 1234.5, 'EUR' ) );
console.log( "  new Intl.NumberFormat('xx-YY').resolvedOptions().locale -> " + new Intl.NumberFormat( 'xx-YY' ).resolvedOptions().locale + " ; Intl.NumberFormat.supportedLocalesOf(['xx-YY', 'fr-FR']) -> " + JSON.stringify( Intl.NumberFormat.supportedLocalesOf( [ 'xx-YY', 'fr-FR' ] ) ) );

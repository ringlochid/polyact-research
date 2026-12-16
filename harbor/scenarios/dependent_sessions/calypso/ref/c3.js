// C3: the parts getCurrencyObject gives, put together again and compared with the strings of the table C1 left in
// /tmp/prices/table.json; and how amounts are rounded and scaled.
const fs = require( 'fs' );
const fc = require( '/app/packages/format-currency' );
const f = fc.formatCurrency; const g = fc.getCurrencyObject;
const table = JSON.parse( fs.readFileSync( '/tmp/prices/table.json', 'utf8' ) );
const quiet = ( fn ) => { const w = console.warn; const got = []; console.warn = ( ...a ) => got.push( a.map( String ).join( ' ' ) ); let v; try { v = fn(); } catch ( e ) { v = e.constructor.name + ': ' + e.message; } console.warn = w; return [ v, got ]; };
const show = ( label, fn ) => { const [ v, got ] = quiet( fn ); console.log( '  ' + label + ' -> ' + JSON.stringify( v ) + ( got.length ? '   printed ' + got.length + 'x: ' + JSON.stringify( got[ 0 ] ) : '' ) ); };
const cps = ( s ) => [ ...s ].map( ( c ) => ( c.codePointAt( 0 ) > 126 || c === ' ' ? 'U+' + c.codePointAt( 0 ).toString( 16 ).toUpperCase().padStart( 4, '0' ) : c ) ).join( ' ' );
// The page's way of putting a price together: sign, then symbol and number in the order symbolPosition says.
const join = ( o ) => o.sign + ( o.symbolPosition === 'before' ? o.symbol + o.integer + o.fraction : o.integer + o.fraction + o.symbol );

console.log( '== E1. the parts for one price' );
console.log( "  getCurrencyObject(1234.5, 'USD', {locale: 'en-US'}) -> " + JSON.stringify( g( 1234.5, 'USD', { locale: 'en-US' } ) ) );
console.log( "  getCurrencyObject(1234.5, 'EUR', {locale: 'de-DE'}) -> " + JSON.stringify( g( 1234.5, 'EUR', { locale: 'de-DE' } ) ) );
console.log( "  getCurrencyObject(1234.5, 'EUR', {locale: 'fr-FR'}) -> " + JSON.stringify( g( 1234.5, 'EUR', { locale: 'fr-FR' } ) ) + '   integer: ' + cps( g( 1234.5, 'EUR', { locale: 'fr-FR' } ).integer ) );
console.log( "  getCurrencyObject(1234.5, 'JPY', {locale: 'ja-JP'}) -> " + JSON.stringify( g( 1234.5, 'JPY', { locale: 'ja-JP' } ) ) );

console.log( '== E2. the parts put together again, against the table of the first question (/tmp/prices/table.json)' );
let same = 0; const differ = [];
for ( const row of table ) {
	const [ o ] = quiet( () => g( row.amount, row.currency, { locale: row.locale } ) );
	const joined = join( o );
	if ( joined === row.string ) { same++; } else { differ.push( [ row, o, joined ] ); }
}
console.log( '  ' + same + ' of ' + table.length + ' rows give the table\'s string; ' + differ.length + ' do not:' );
for ( const [ row, o, joined ] of differ ) {
	console.log( '  ' + row.locale.padEnd( 6 ) + row.currency + ' ' + String( row.amount ).padEnd( 7 ) + 'table ' + JSON.stringify( row.string ).padEnd( 16 ) + ' joined ' + JSON.stringify( joined ).padEnd( 15 ) + ' symbolPosition=' + o.symbolPosition );
	console.log( '         table string, character by character:  ' + cps( row.string ) );
	console.log( '         joined parts, character by character:  ' + cps( joined ) );
}
console.log( '  the rows that do agree: ' + table.filter( ( row ) => ! differ.some( ( d ) => d[ 0 ] === row ) ).map( ( row ) => row.locale + ' ' + row.currency + ' ' + row.amount ).join( ', ' ) );

console.log( '== E3. sign and zeros' );
for ( const [ n, cur, opt ] of [ [ -1234.5, 'USD', { locale: 'en-US' } ], [ -1234.5, 'EUR', { locale: 'de-DE' } ], [ -1234.5, 'CHF', { locale: 'de-CH' } ], [ 5, 'USD', { locale: 'en-US', signForPositive: true } ], [ 0, 'USD', { locale: 'en-US', signForPositive: true } ], [ 48, 'USD', { locale: 'en-US', stripZeros: true } ], [ 48.5, 'USD', { locale: 'en-US', stripZeros: true } ], [ 48, 'USD', { locale: 'en-US' } ] ] ) {
	const o = g( n, cur, opt ); const s = f( n, cur, opt );
	console.log( '  (' + n + ", '" + cur + "', " + JSON.stringify( opt ) + '): formatCurrency ' + JSON.stringify( s ) + ' | parts sign=' + JSON.stringify( o.sign ) + ' symbol=' + JSON.stringify( o.symbol ) + ' integer=' + JSON.stringify( o.integer ) + ' fraction=' + JSON.stringify( o.fraction ) + ' hasNonZeroFraction=' + o.hasNonZeroFraction + ' | joined ' + JSON.stringify( join( o ) ) + ( join( o ) === s ? '' : '  (not the same)' ) );
}

console.log( '== E4. amounts with half a cent' );
const intl = ( n, cur ) => new Intl.NumberFormat( 'en', { style: 'currency', currency: cur } ).format( n );
for ( const n of [ 0.125, 0.375, 1.005, 1.015, 1.115, 2.675, 8.345, 10.075, 1234.565 ] ) {
	console.log( '  formatCurrency(' + n + ", 'USD') -> " + f( n, 'USD' ) + '   (n * 100 = ' + n * 100 + '; Intl.NumberFormat alone: ' + intl( n, 'USD' ) + ')' );
}
for ( const n of [ 0.5, 1.5, 2.5 ] ) {
	console.log( '  formatCurrency(' + n + ", 'JPY') -> " + f( n, 'JPY' ) + '   (Intl.NumberFormat alone: ' + intl( n, 'JPY' ) + ')' );
}

console.log( '== E4b. refunds the job computes: 15% of an invoice and half of one, USD for en-US' );
for ( const inv of [ 1005.5, 1234.5, 64.35, 10.05 ] ) {
	const r15 = inv * 0.15, half = inv / 2;
	console.log( '  invoice ' + inv + ': 15% = ' + r15 + ' -> ' + f( r15, 'USD', { locale: 'en-US' } ) + ' ; half = ' + half + ' -> ' + f( half, 'USD', { locale: 'en-US' } ) );
}
console.log( '== E5. amounts given in the smallest unit' );
show( "formatCurrency(123450, 'USD', {isSmallestUnit: true})", () => f( 123450, 'USD', { isSmallestUnit: true } ) );
show( "formatCurrency(123450, 'JPY', {isSmallestUnit: true})", () => f( 123450, 'JPY', { isSmallestUnit: true } ) );
show( "formatCurrency(123450, 'BHD', {isSmallestUnit: true, locale: 'en-US'})", () => f( 123450, 'BHD', { isSmallestUnit: true, locale: 'en-US' } ) );
show( "formatCurrency(123450, 'EUR', {isSmallestUnit: true, locale: 'fr-FR'})", () => f( 123450, 'EUR', { isSmallestUnit: true, locale: 'fr-FR' } ) );
show( "formatCurrency(1234.5, 'USD', {isSmallestUnit: true})", () => f( 1234.5, 'USD', { isSmallestUnit: true } ) );
show( "formatCurrency(100.5, 'USD', {isSmallestUnit: true})", () => f( 100.5, 'USD', { isSmallestUnit: true } ) );
show( "formatCurrency(101.5, 'USD', {isSmallestUnit: true})", () => f( 101.5, 'USD', { isSmallestUnit: true } ) );
show( "formatCurrency(-100.5, 'USD', {isSmallestUnit: true})", () => f( -100.5, 'USD', { isSmallestUnit: true } ) );

console.log( '== E6. amounts and currency codes that are not what the package expects' );
for ( const [ label, n ] of [ [ 'NaN', NaN ], [ 'Infinity', Infinity ], [ '"12.5"', '12.5' ], [ 'null', null ], [ 'undefined', undefined ], [ '1e21', 1e21 ] ] ) {
	show( 'formatCurrency(' + label + ", 'USD')", () => f( n, 'USD' ) );
}
for ( const code of [ 'XYZ', 'usd', 'EURO' ] ) {
	show( 'formatCurrency(48, ' + JSON.stringify( code ) + ')', () => f( 48, code ) );
}
show( "formatCurrency(48, 'XYZ', {locale: 'de-DE'})", () => f( 48, 'XYZ', { locale: 'de-DE' } ) );
show( "getCurrencyObject(48, 'XYZ').symbol", () => g( 48, 'XYZ' ).symbol );

// I1: the image addresses @automattic/photon (packages/photon) gives for the images of the users' sites. The package
// has no build that plain Node can require; it is bundled with the repository's esbuild to /tmp/photon-i1.
const { execSync } = require( 'child_process' );
const fs = require( 'fs' );
fs.mkdirSync( '/tmp/photon-i1', { recursive: true } );
console.log( "  require('/app/packages/photon'): " + ( () => { try { require( '/app/packages/photon' ); return 'works'; } catch ( e ) { return 'fails: ' + e.message.split( '\n' )[ 0 ]; } } )() );
execSync( 'node_modules/.bin/esbuild packages/photon/src/index.ts --bundle --platform=node --format=cjs --outfile=/tmp/photon-i1/photon.js --log-level=warning', { cwd: '/app' } );
const m = require( '/tmp/photon-i1/photon.js' );
const photon = m.default || m;
console.log( '  bundled with esbuild to /tmp/photon-i1/photon.js' );
const show = ( url, opts ) => console.log( '  photon(' + JSON.stringify( url ) + ( opts ? ', ' + JSON.stringify( opts ) : '' ) + ') -> ' + JSON.stringify( photon( url, opts ) ) );

console.log( '== E1. an image of a site, over http and https, with the options our templates use' );
for ( const u of [ 'http://lobby.example.com/wp-content/uploads/2026/12/team.jpg', 'https://lobby.example.com/wp-content/uploads/2026/12/team.jpg' ] ) {
	show( u ); show( u, { secure: false } ); show( u, { width: 300 } );
}
console.log( '== E2. which of the three hosts: other images, with { secure: false }' );
for ( const u of [ 'http://lobby.example.com/wp-content/uploads/2026/12/team-2.jpg', 'http://lobby.example.com/wp-content/uploads/2026/12/banner.png', 'http://shop.example.org/img/a.gif', 'http://shop.example.org/img/b.gif', 'http://shop.example.org/img/c.gif' ] ) {
	show( u, { secure: false } );
}
console.log( '== E3. a site with an internationalized domain name, and a file name with spaces and umlauts' );
show( 'http://bücher-café.example/bilder/titel.jpg' );
show( 'http://lobby.example.com/wp-content/uploads/2026/12/Grüße aus Köln.jpg' );
console.log( '== E4. a cache buster in the query string' );
show( 'http://lobby.example.com/wp-content/uploads/2026/12/team.jpg?ver=2' );
show( 'http://lobby.example.com/wp-content/uploads/2026/12/team.jpg?ver=2', { width: 300 } );
console.log( '== E5. images that are already Photon addresses' );
show( 'http://i1.wp.com/lobby.example.com/a.jpg' );
show( 'https://i2.wp.com/lobby.example.com/a.jpg' );
show( 'https://i2.wp.com/lobby.example.com/a.jpg', { width: 300 } );
console.log( '== E6. an image given relative to the site' );
show( '/wp-content/uploads/relative.jpg' );
show( 'wp-content/uploads/relative.jpg' );
show( '/wp-content/uploads/relative.jpg', { secure: false } );

// Im Suchdialog liegt "Abbrechen" auf keiner Breite ueber dem Eingabefeld (und damit ueber "Loeschen").
//
// Aufruf:
//   NODE_PATH=<ordner mit playwright>/node_modules node scripts/tests/suche-abbrechen.test.cjs [dist]
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.json': 'application/json', '.wasm': 'application/wasm' };

(async () => {
	const server = http.createServer((req, res) => {
		let file = path.join(dist, decodeURIComponent(new URL(req.url, 'http://x').pathname));
		if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
		if (!fs.existsSync(file)) return void res.writeHead(404).end();
		res.writeHead(200, { 'content-type': TYPES[path.extname(file)] ?? 'application/octet-stream' }).end(fs.readFileSync(file));
	});
	await new Promise((resolve) => server.listen(0, resolve));
	const browser = await chromium.launch();
	let fehler = 0;
	for (const width of [320, 390, 768]) {
		const page = await browser.newPage({ viewport: { width, height: 700 } });
		await page.goto(`http://127.0.0.1:${server.address().port}/`);
		await page.click('site-search button');
		await page.locator('site-search pagefind-input input').fill('Passwort');
		const feld = await page.locator('site-search .pf-input').boundingBox();
		const knopf = await page.locator('site-search button[data-close-modal]').boundingBox();
		// Beide muessen da sein, sonst bewiese der Vergleich nichts.
		const getrennt = feld && knopf && (knopf.y + knopf.height <= feld.y || knopf.y >= feld.y + feld.height || knopf.x >= feld.x + feld.width || knopf.x + knopf.width <= feld.x);
		if (!getrennt) fehler++;
		if (width < 800 && (await page.locator('site-search pagefind-keyboard-hints').isVisible())) {
			fehler++;
			console.log(`FEHLER ${width}px Tastenhinweise sichtbar`);
		}
		console.log(`${getrennt ? 'ok    ' : 'FEHLER'} ${width}px`);
		await page.close();
	}
	await browser.close();
	server.close();
	process.exit(fehler ? 1 : 0);
})();

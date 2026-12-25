// Die Content-Security-Policy (scripts/csp.mjs) blockiert im Browser nichts, was die Seite braucht.
//
// Ruft Seiten jeder Art auf und benutzt, was Skripte braucht: Suche (Pagefind mit WebAssembly), Vorschlaege
// der Baustein-Leiste, Druckknopf, Farbschema. Gezaehlt wird jedes Ereignis "securitypolicyviolation".
// Fremde Adressen (Plausible, Formulardienst) werden nach der CSP-Pruefung abgebrochen: ob der Browser sie
// laden duerfte, entscheidet er vorher, ein Verstoss wuerde trotzdem gemeldet.
//
// Gegenprobe im selben Lauf: dieselbe Startseite mit einem entfernten Hash muss einen Verstoss melden,
// sonst misst der Test nichts.
//
// Aufruf:
//   NODE_PATH=<ordner mit playwright>/node_modules node scripts/tests/csp.test.cjs [dist]
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = {
	'.html': 'text/html; charset=utf-8',
	'.css': 'text/css',
	'.js': 'application/javascript',
	'.mjs': 'application/javascript',
	'.json': 'application/json',
	'.wasm': 'application/wasm',
	'.svg': 'image/svg+xml',
	'.woff2': 'font/woff2',
};
const SEITEN = [
	'/',
	'/en/',
	'/grundschutzpp/ber/',
	'/vergleich/',
	'/vergleich/ops-1-1-5/',
	'/export/',
	'/befunde/',
	'/zielobjekte/',
	'/gefaehrdungen/',
	'/aenderungen/',
	'/neu/',
	'/was-fehlt-dir/',
	'/suche/',
	'/methodik/spickzettel/',
	'/en/was-fehlt-dir/',
	'/gibt-es-nicht/',
];

(async () => {
	const server = http.createServer((req, res) => {
		const url = new URL(req.url, 'http://x');
		let file = path.join(dist, decodeURIComponent(url.pathname));
		if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
		let status = 200;
		if (!fs.existsSync(file)) [file, status] = [path.join(dist, '404.html'), 404];
		let body = fs.readFileSync(file);
		if (url.searchParams.has('gegenprobe')) {
			body = body.toString('utf8').replace(/'sha256-[^']+'/, '');
		}
		res.writeHead(status, { 'content-type': TYPES[path.extname(file)] ?? 'application/octet-stream' }).end(body);
	});
	await new Promise((resolve) => server.listen(0, resolve));
	const basis = `http://127.0.0.1:${server.address().port}`;
	const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
	const context = await browser.newContext();
	// Nichts verlaesst den Rechner: Analytics und Formulardienst werden abgebrochen, nachdem die CSP entschieden hat.
	await context.route((u) => !u.href.startsWith(basis), (r) => r.abort());
	await context.addInitScript(() => {
		window.__csp = [];
		document.addEventListener('securitypolicyviolation', (e) =>
			window.__csp.push(`${e.effectiveDirective} ${e.blockedURI || '(inline)'} ${(e.sample || '').slice(0, 40)}`),
		);
	});
	const page = await context.newPage();
	let fehler = 0;
	const pruefe = async (name, erwartet = 0) => {
		const v = await page.evaluate(() => window.__csp);
		const ok = erwartet === 0 ? v.length === 0 : v.length > 0;
		if (!ok) fehler++;
		console.log(`${ok ? 'ok    ' : 'FEHLER'} ${name}${v.length ? ` (${v.length} Verstoesse: ${v.slice(0, 3).join(' | ')})` : ''}`);
	};

	for (const s of SEITEN) {
		await page.goto(basis + s, { waitUntil: 'load' });
		await page.waitForTimeout(300);
		await pruefe(s);
	}

	// Suche: Pagefind laedt WebAssembly und muss Treffer liefern.
	await page.goto(basis + '/', { waitUntil: 'load' });
	await page.click('site-search button');
	await page.locator('site-search pagefind-input input').fill('Passwort');
	const treffer = await page
		.locator('site-search dialog .gs-result-link:visible')
		.first()
		.waitFor({ timeout: 10000 })
		.then(() => true, () => false);
	if (!treffer) fehler++;
	console.log(`${treffer ? 'ok    ' : 'FEHLER'} Suche liefert Treffer`);
	await pruefe('Suche');
	await page.keyboard.press('Escape');

	// Baustein-Leiste, Druckknopf, Farbschema.
	await page.fill('#baustein-sprung-input', 'ops 1.1');
	const vorschlaege = await page.locator('.baustein-sprung-liste a').count();
	if (!vorschlaege) fehler++;
	console.log(`${vorschlaege ? 'ok    ' : 'FEHLER'} Baustein-Leiste schlaegt vor (${vorschlaege})`);
	await page.evaluate(() => {
		window.__druck = 0;
		window.print = () => window.__druck++;
	});
	await page.locator('.print-trigger').first().click();
	const druck = await page.evaluate(() => window.__druck);
	if (druck !== 1) fehler++;
	console.log(`${druck === 1 ? 'ok    ' : 'FEHLER'} Druckknopf ruft den Druckdialog`);
	// Der Schalter kennt drei Stufen (System, Hell, Dunkel); gemessen wird die Stufe, die er selbst anzeigt.
	const stufe = () => page.evaluate(() => document.querySelector('theme-toggle')?.dataset.active);
	const vorher = await stufe();
	await page.locator('theme-toggle button:visible').first().click();
	const nachher = await stufe();
	const gewechselt = Boolean(vorher && nachher && vorher !== nachher);
	if (!gewechselt) fehler++;
	console.log(`${gewechselt ? 'ok    ' : 'FEHLER'} Farbschema-Schalter (${vorher} -> ${nachher})`);
	await pruefe('Interaktion');

	// Gegenprobe: ohne einen Hash muss der Browser etwas blockieren.
	await page.goto(basis + '/?gegenprobe', { waitUntil: 'load' });
	await page.waitForTimeout(300);
	await pruefe('Gegenprobe (ein Hash entfernt, Verstoss erwartet)', 1);

	await browser.close();
	server.close();
	process.exit(fehler ? 1 : 0);
})();

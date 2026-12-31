// Handy-Breite: Seiten ohne Seitenleiste (Startseite, Suche, 404) hatten keinen Menüknopf und damit weder Navigation
// noch Farbschema und Sprache. Und auf Seiten mit Seitenleiste verdeckte die schwebende Kopfleiste den oberen Rand des
// Knopfs "Auf dieser Seite". Gefunden am 2026-12-31 auf Screenshots, kein Test hatte es gemeldet.
//
// Gegenprobe: gegen einen Build von main vor der Änderung (364e705) schlägt der Test auf jeder Seite fehl.
//
// Aufruf: NODE_PATH=<ordner mit playwright> node scripts/tests/handy-menue.test.cjs [dist]
//   CHROMIUM_PATH=<Programm>   lokal, wenn die Chromium-Version nicht zu Playwright passt
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };
const OHNE_LEISTE = ['/', '/suche/', '/en/', '/404.html'];
const MIT_LEISTE = ['/methodik/', '/grundschutzpp/gc/'];
const BREITEN = [320, 390];

function serve() {
	const server = http.createServer((req, res) => {
		let file = path.join(dist, decodeURIComponent(new URL(req.url, 'http://x').pathname));
		if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
		if (!fs.existsSync(file)) return void res.writeHead(404).end();
		res.writeHead(200, { 'content-type': TYPES[path.extname(file)] ?? 'application/octet-stream' }).end(fs.readFileSync(file));
	});
	return new Promise((resolve) => server.listen(0, () => resolve(server)));
}

(async () => {
	const server = await serve();
	const basis = `http://127.0.0.1:${server.address().port}`;
	const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
	const fehler = [];
	let geprueft = 0;
	try {
		for (const breite of BREITEN) {
			const context = await browser.newContext({ viewport: { width: breite, height: 700 }, hasTouch: true, isMobile: true });
			await context.route((url) => !url.href.startsWith(basis), (r) => r.abort());
			const page = await context.newPage();
			for (const url of OHNE_LEISTE) {
				geprueft++;
				const wo = `${url} ${breite}px`;
				await page.goto(basis + url, { waitUntil: 'load' });
				const knopf = page.locator('.handy-menue summary');
				if (!(await knopf.isVisible().catch(() => false))) { fehler.push(`${wo}: kein Menüknopf`); continue; }
				await knopf.tap();
				const links = await page.locator('.handy-menue nav a:visible').count();
				if (links < 5) fehler.push(`${wo}: nur ${links} Links sichtbar`);
				if (!(await page.locator('.handy-menue theme-toggle button').isVisible())) fehler.push(`${wo}: Farbschema fehlt`);
				if ((await page.locator('.handy-menue .lang-option:visible').count()) !== 2) fehler.push(`${wo}: Sprachwahl fehlt`);
				const mass = await page.evaluate(() => {
					const r = document.querySelector('.handy-menue-inhalt').getBoundingClientRect();
					const k = document.querySelector('.handy-menue summary').getBoundingClientRect();
					const s = document.querySelector('site-search button').getBoundingClientRect();
					return { links: r.left, rechts: r.right, quer: document.documentElement.scrollWidth - innerWidth, breite: innerWidth, abstand: k.left - s.right };
				});
				if (mass.links < 0 || mass.rechts > mass.breite || mass.quer > 0) fehler.push(`${wo}: Menü ragt hinaus ${JSON.stringify(mass)}`);
				if (mass.abstand < 0) fehler.push(`${wo}: Menüknopf überlappt die Suche um ${-mass.abstand}px`);
				await page.keyboard.press('Escape');
				if (await page.locator('.handy-menue-inhalt').isVisible()) fehler.push(`${wo}: Escape schließt nicht`);
			}
			for (const url of MIT_LEISTE) {
				geprueft++;
				await page.goto(basis + url, { waitUntil: 'load' });
				await page.waitForTimeout(200);
				const frei = await page.evaluate(() => {
					const kopf = document.querySelector('header.header').getBoundingClientRect();
					const knopf = document.querySelector('mobile-starlight-toc .toggle').getBoundingClientRect();
					return knopf.top - kopf.bottom;
				});
				if (frei < 0) fehler.push(`${url} ${breite}px: Kopfleiste verdeckt "Auf dieser Seite" um ${(-frei).toFixed(1)}px`);
			}
			await context.close();
		}
	} finally {
		await browser.close();
		server.close();
	}
	for (const f of fehler) console.error('FEHLER', f);
	console.log(`${geprueft} Prüfungen, ${fehler.length} Fehler`);
	process.exit(fehler.length || geprueft !== (OHNE_LEISTE.length + MIT_LEISTE.length) * BREITEN.length ? 1 : 0);
})();

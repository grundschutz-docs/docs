// In der Kopfzeile darf sich nichts überlappen. Zwischen 800 und 960 px lagen die Schnellzugriffe (Übersicht,
// Vergleich, Befunde, Über) über den Symbolen rechts (PDF, GitHub, Farbschema, Sprache): bei 800 px fehlten 161 px.
// Wer überdeckte Links anklickt, trifft das Falsche (WCAG 2.5.8 setzt Ziele ohne Überdeckung voraus).
//
// Geprüft wird jede sichtbare Schaltfläche, jeder Link und das Suchfeld der Kopfzeile auf zwei Seiten (Startseite
// ohne Seitenleiste, eine Katalogseite mit) in Schritten von 20 px zwischen 760 und 1440 px. Ein Element, das ein
// anderes ganz enthält (ein Link mit Symbol darin), zählt nicht als Überlappung.
//
// Gegenprobe: Ohne die Regel für 50rem bis 64rem in Header.astro schlägt der Test fehl (beim Schreiben: 800 bis 960 px
// auf der Startseite, bis 1000 px mit Seitenleiste); mit der Grenze bei 62rem noch bei 1000 px auf /grundschutzpp/gc/.
//
// Aufruf: NODE_PATH=<ordner mit playwright> node scripts/tests/kopfzeile-ueberlappung.test.cjs [dist]
//   CHROMIUM_PATH=<Programm>   lokal, wenn die Chromium-Version nicht zu Playwright passt
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };
const SEITEN = ['/', '/grundschutzpp/gc/'];
const BREITEN = [];
for (let w = 760; w <= 1440; w += 20) BREITEN.push(w);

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
	const t0 = Date.now();
	if (!fs.existsSync(path.join(dist, 'index.html'))) {
		console.error(`FEHLER ${dist}/index.html fehlt: erst bauen`);
		process.exit(1);
	}
	const server = await serve();
	const base = `http://127.0.0.1:${server.address().port}`;
	const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
	let failed = false;
	try {
		const page = await browser.newPage({ viewport: { width: 1200, height: 600 } });
		for (const pfad of SEITEN) {
			await page.goto(base + pfad, { waitUntil: 'load' });
			await page.evaluate(() => document.fonts.ready);
			const fehler = [];
			for (const breite of BREITEN) {
				await page.setViewportSize({ width: breite, height: 600 });
				const paare = await page.evaluate(() => {
					const kopf = document.querySelector('header');
					const els = [...kopf.querySelectorAll('a, button, site-search')]
						.filter((e) => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden')
						.map((e) => ({ name: (e.getAttribute('aria-label') || e.textContent).trim().slice(0, 24), r: e.getBoundingClientRect() }))
						.filter((e) => e.r.width > 0 && e.r.height > 0);
					const enthaelt = (a, b) => a.left <= b.left && a.right >= b.right && a.top <= b.top && a.bottom >= b.bottom;
					const out = [];
					for (let i = 0; i < els.length; i++) {
						for (let j = i + 1; j < els.length; j++) {
							const a = els[i].r, b = els[j].r;
							const schneiden = a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;
							if (schneiden && !enthaelt(a, b) && !enthaelt(b, a)) out.push(`${els[i].name} × ${els[j].name}`);
						}
					}
					return out;
				});
				if (paare.length) fehler.push(`${breite}px: ${paare.slice(0, 2).join(', ')}`);
			}
			if (fehler.length) failed = true;
			console.log(`${fehler.length ? 'FEHLER ' : 'ok     '}${pfad}${fehler.length ? `\n  ${fehler.join('\n  ')}` : ` (${BREITEN.length} Breiten)`}`);
		}
	} finally {
		await browser.close();
		server.close();
	}
	console.log(`kopfzeile-ueberlappung: ${SEITEN.length} Seiten × ${BREITEN.length} Breiten, ${((Date.now() - t0) / 1000).toFixed(1)} s`);
	process.exit(failed ? 1 : 0);
})();

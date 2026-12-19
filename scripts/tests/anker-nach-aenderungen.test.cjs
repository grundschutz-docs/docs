// Ein Sprung zu einer Anforderung (#KONF.7.10) landet auch dann bei ihr, wenn "Zuletzt geändert" später erscheint.
//
// Fehler (gemeldet 2026-12-19): ZuletztGeaendert.astro fügt die Zeile "Zuletzt geändert" im Browser ein, nachdem die
// Änderungsdaten geladen sind, also nachdem der Browser schon zum Ziel gesprungen ist. Jede Zeile oberhalb schob das Ziel
// nach unten: /grundschutzpp/det/#DET.5.3 stand danach 1423 px tiefer, ganz außerhalb des Fensters, KONF.7.10 in der Mitte,
// und oben stand die Anforderung davor. Betroffen war jeder Link von außen, jeder Kurzlink und jeder Treffer der Suche.
//
// Der Test prüft je Seite:
//   1. Voraussetzung: Oberhalb des Ziels stehen nach dem Laden Zeilen "Zuletzt geändert" (sonst prüft er nichts).
//   2. Das Ziel steht danach dort, wo der Browser es vor den Zeilen hingesetzt hat (höchstens 4 px Abweichung), und
//      zwar nicht am Fensterrand (Plausibilität des Sprungs selbst).
//   3. Wer schon selbst gescrollt hat, behält die Überschrift im Blick, die er gerade sieht.
//
// Gegenprobe: gegen einen Build vor der Korrektur schlagen 2 und 3 fehl (beim Schreiben so geprüft: DET.5.3 bei 1631 statt
// 207 px, gescrollt 1682 statt 300 px).
//
// Aufruf: NODE_PATH=<ordner mit playwright> node scripts/tests/anker-nach-aenderungen.test.cjs [dist]
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };
// Anforderungen weit unten auf Seiten mit vielen Änderungen. Die Zahl der Zeilen darüber wird gemessen, nicht festgeschrieben.
const ZIELE = ['/grundschutzpp/det/#DET.5.3', '/grundschutzpp/konf/#KONF.7.10', '/en/grundschutzpp/det/#DET.5.3'];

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
	const base = `http://localhost:${server.address().port}`;
	const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
	let fehler = 0;
	const melde = (ok, text) => {
		console.log(`${ok ? 'ok    ' : 'FEHLER'} ${text}`);
		if (!ok) fehler++;
	};
	try {
		for (const ziel of ZIELE) {
			const id = decodeURIComponent(ziel.split('#')[1]);
			const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
			// Die Änderungsdaten kommen absichtlich spät, damit der Sprung sicher vorher passiert.
			await page.route('**/aenderungen/ids.json', async (r) => {
				await new Promise((x) => setTimeout(x, 600));
				await r.continue();
			});
			const antwort = page.waitForResponse('**/aenderungen/ids.json');
			await page.goto(base + ziel, { waitUntil: 'load' });
			// Wo der Browser das Ziel hinsetzt, bevor die Zeilen kommen: dort muss es bleiben.
			const soll = await page.evaluate((id) => document.getElementById(id).getBoundingClientRect().top, id);
			await antwort;
			await page.waitForTimeout(300);
			const r = await page.evaluate((id) => {
				const h = document.getElementById(id);
				const darueber = [...document.querySelectorAll('.zuletzt-geaendert')].filter((z) => z.compareDocumentPosition(h) & Node.DOCUMENT_POSITION_FOLLOWING).length;
				return { top: h.getBoundingClientRect().top, darueber };
			}, id);
			melde(r.darueber > 0, `${ziel}: ${r.darueber} Zeilen "Zuletzt geändert" oberhalb (Voraussetzung)`);
			melde(soll > 0 && soll < 400, `${ziel}: Sprung vor den Zeilen bei ${Math.round(soll)} px`);
			melde(Math.abs(r.top - soll) <= 4, `${ziel}: Ziel nach den Zeilen bei ${Math.round(r.top)} px, vorher ${Math.round(soll)} px`);

			// 3. Selbst gescrollt: eine andere Überschrift im Blick behalten.
			await page.goto(base + ziel.split('#')[0], { waitUntil: 'domcontentloaded' });
			const blick = await page.evaluate(() => {
				const hs = [...document.querySelectorAll('.sl-markdown-content h3[id]')];
				const h = hs[Math.floor(hs.length * 0.7)];
				window.scrollTo({ top: h.getBoundingClientRect().top + window.scrollY - 300, behavior: 'instant' });
				return { id: h.id, top: h.getBoundingClientRect().top };
			});
			await page.waitForResponse('**/aenderungen/ids.json').catch(() => {});
			await page.waitForTimeout(300);
			const nachher = await page.evaluate((id) => document.getElementById(id).getBoundingClientRect().top, blick.id);
			melde(Math.abs(nachher - blick.top) <= 4, `${ziel.split('#')[0]} gescrollt: ${blick.id} bei ${Math.round(nachher)} px, vorher ${Math.round(blick.top)} px`);
			await page.close();
		}
	} finally {
		await browser.close();
		server.close();
	}
	console.log(fehler ? `${fehler} Fehler` : 'alles in Ordnung');
	process.exit(fehler ? 1 : 0);
})();

// Das rechte Inhaltsverzeichnis ("Auf dieser Seite") soll beim Scrollen mitlaufen: Starlight markiert
// zwar die aktuelle Überschrift, scrollt die Liste aber nicht, und auf langen Seiten (ARCH hat rund 50
// Einträge) stand der markierte Eintrag dann außerhalb der sichtbaren Spalte (src/components/TocFolgt.astro).
// Geprüft wird am fertigen Build: nach einem Sprung ans Seitenende muss der markierte, sichtbare Link
// vollständig in der Spalte liegen, mit und ohne Reduced-Motion, und die Seite selbst darf sich durch
// das Skript nicht bewegen.
//
// Hinweis zur Falle (2026-12-11): Auf der Seite gibt es mehr als einen Link mit aria-current="true",
// einer davon ist ausgeblendet (Rechteck 0x0). Der Test nimmt nur den sichtbaren, sonst misst er Nichts.
//
// Aufruf: NODE_PATH=<ordner mit playwright> node scripts/tests/toc-folgt.test.cjs [dist]
//   CHROMIUM_PATH=<Programm>   lokal, wenn die Chromium-Version nicht zu Playwright passt
//   TOC_GEGENPROBE=1           blockiert das Skript: der Test MUSS dann fehlschlagen (Gegenprobe)
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };
const MARKE = 'tocFolgt'; // kommt nur in TocFolgt.astro vor (data-Attribut am <html>); steht im HTML, nicht in einer .js-Datei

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
	const base = `http://127.0.0.1:${server.address().port}`;
	const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
	let failed = false;
	const check = (ok, msg) => {
		console.log(`${ok ? 'ok     ' : 'FEHLER '}${msg}`);
		if (!ok) failed = true;
	};
	try {
		for (const reducedMotion of ['no-preference', 'reduce']) {
			const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion });
			if (process.env.TOC_GEGENPROBE) {
				// Gegenprobe: Astro bindet kleine Skripte direkt in die HTML-Seite ein, nicht als .js-Datei
				// (ein Filter auf *.js blockierte beim ersten Versuch nichts). Darum wird hier aus dem HTML
				// jedes <script> entfernt, das die Marke enthält.
				await page.route('**/*', async (route) => {
					if (route.request().resourceType() !== 'document') return route.continue();
					const antwort = await route.fetch();
					const html = (await antwort.text()).replace(/<script\b[^>]*>[\s\S]*?<\/script>/g, (tag) => (tag.includes(MARKE) ? '' : tag));
					return route.fulfill({ response: antwort, body: html });
				});
			}
			await page.goto(`${base}/grundschutzpp/arch/`, { waitUntil: 'load' });
			await page.waitForTimeout(800);
			const laeuft = await page.evaluate((m) => m in document.documentElement.dataset, MARKE);
			check(!process.env.TOC_GEGENPROBE ? laeuft : !laeuft, `${reducedMotion}: Skript ${process.env.TOC_GEGENPROBE ? 'blockiert' : 'läuft'}`);

			// Ziel: die letzte Überschrift der Liste. Sie steht sicher weit unter dem sichtbaren Teil der Spalte;
			// ein mittlerer Eintrag (ARCH.6) lag zufällig noch im Bild und machte die Gegenprobe wirkungslos.
			const letzte = await page.evaluate(() => {
				const links = [...document.querySelectorAll('.right-sidebar a[href^="#"]')];
				return decodeURIComponent(links[links.length - 1].getAttribute('href').slice(1));
			});
			await page.evaluate((id) => document.getElementById(id).scrollIntoView(), letzte);
			await page.waitForTimeout(2000); // weiches Scrollen braucht Zeit
			const seiteY1 = await page.evaluate(() => scrollY);
			await page.waitForTimeout(800);
			const messung = await page.evaluate(() => {
				const spalte = document.querySelector('.right-sidebar').getBoundingClientRect();
				const sichtbar = [...document.querySelectorAll('.right-sidebar a[aria-current="true"]')].find((a) => a.getBoundingClientRect().height > 0);
				if (!sichtbar) return { gefunden: false };
				const r = sichtbar.getBoundingClientRect();
				return { gefunden: true, text: sichtbar.textContent.trim().slice(0, 30), vollstaendig: r.top >= spalte.top && r.bottom <= spalte.bottom, seiteY: scrollY };
			});
			check(messung.gefunden, `${reducedMotion}: ein sichtbarer Eintrag ist markiert`);
			check(messung.vollstaendig, `${reducedMotion}: markierter Eintrag "${messung.text}" liegt vollständig in der Spalte`);
			check(messung.seiteY === seiteY1, `${reducedMotion}: die Seite bewegt sich durch das Skript nicht (${seiteY1} -> ${messung.seiteY})`);
			await page.close();
		}
	} finally {
		await browser.close();
		server.close();
	}
	if (failed) {
		console.log('\nFEHLGESCHLAGEN');
		process.exit(1);
	}
	console.log('\nalles in Ordnung');
})();

// Reflow bei 320 CSS-Pixel (WCAG 2.2, Erfolgskriterium 1.4.10): Die Seite darf bei einem Fenster von 320 px
// (und 360 px, einer häufigen Handybreite) nicht seitlich scrollen. Tabellen und Codeblöcke dürfen in
// ihrem eigenen Kasten scrollen; die ganze Seite nicht (Issue #77).
//
// Gefunden wurde das, weil die Seiten /grundschutzpp/geb/, arch/, not/ (die Gefährdungs-Pille ist ein
// inline-flex ohne Umbruch) und /vergleich/ (ein absolut positionierter sr-only-Text entkam dem scrollenden
// Tabellenkasten) bei 320 px bis zu 70 px zu breit waren, obwohl /barrierefreiheit/ das Gegenteil sagte.
//
// FALLE: Gemessen wird in einem NORMALEN Fenster. Mit Mobil-Emulation (isMobile) weitet Chromium den
// Layout-Viewport auf den Inhalt aus, dann ist scrollWidth nie größer als innerWidth und ein Überstand
// bleibt unsichtbar. Der Test prüft deshalb, dass das Fenster wirklich 320 px breit ist.
//
// Geprüft werden alle Seiten unter /grundschutzpp/ (dort liegen die Pillen), die Vergleichs-Übersicht und je
// eine Seite jeder anderen Gruppe aus der Sitemap.
//
// Gegenprobe: Lauf gegen einen Build VOR der Korrektur muss fehlschlagen (beim Schreiben: 4 Seiten bei 320 px,
// 2 bei 360 px).
//
// Aufruf: NODE_PATH=<ordner mit playwright> node scripts/tests/reflow-320.test.cjs [dist]
//   CHROMIUM_PATH=<Programm>   lokal, wenn die Chromium-Version nicht zu Playwright passt
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };
const BREITEN = [320, 360];

function seiten() {
	const xml = fs.readFileSync(path.join(dist, 'sitemap-0.xml'), 'utf8');
	const alle = [...xml.matchAll(/<loc>(.*?)<\/loc>/g)].map((m) => m[1].replace(/^https?:\/\/[^/]+/, ''));
	const gruppe = (p) => p.split('/').filter(Boolean)[0] ?? '(start)';
	const erste = new Map();
	for (const p of alle) if (!erste.has(gruppe(p))) erste.set(gruppe(p), p);
	const auswahl = new Set([...alle.filter((p) => p.startsWith('/grundschutzpp/')), '/vergleich/', ...erste.values()]);
	return [...auswahl].filter((p) => alle.includes(p)).sort();
}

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
	const liste = seiten();
	const server = await serve();
	const base = `http://127.0.0.1:${server.address().port}`;
	const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
	let failed = false;
	const check = (ok, msg) => {
		console.log(`${ok ? 'ok     ' : 'FEHLER '}${msg}`);
		if (!ok) failed = true;
	};
	try {
		check(liste.length >= 20, `${liste.length} Seiten in der Auswahl (mindestens 20 erwartet, sonst ist die Sitemap nicht gelesen)`);
		for (const breite of BREITEN) {
			const ctx = await browser.newContext({ viewport: { width: breite, height: 800 } }); // bewusst OHNE isMobile
			const page = await ctx.newPage();
			let zuBreit = 0;
			let fensterOk = true;
			for (const seite of liste) {
				await page.goto(base + seite, { waitUntil: 'load' });
				await page.waitForTimeout(100);
				const r = await page.evaluate(() => {
					const sw = document.documentElement.scrollWidth;
					const w = innerWidth;
					let wer = '';
					if (sw > w) {
						// Das breiteste Element, das nicht in einem scrollenden Kasten liegt (sonst wäre es nicht die Ursache)
						const k = [...document.body.querySelectorAll('*')]
							.map((e) => ({ e, r: e.getBoundingClientRect() }))
							.filter((x) => x.r.width > 0 && x.r.right > w + 0.5)
							.filter((x) => { for (let a = x.e.parentElement; a; a = a.parentElement) { if (['auto', 'scroll', 'hidden', 'clip'].includes(getComputedStyle(a).overflowX)) return false; } return true; })
							.sort((a, b) => b.r.right - a.r.right)[0];
						wer = k ? `${k.e.tagName.toLowerCase()}.${String(k.e.className).split(' ')[0]}` : 'ein positioniertes Element (z. B. sr-only) außerhalb eines Kastens';
					}
					return { sw, w, wer };
				});
				if (r.w !== breite) fensterOk = false;
				if (r.sw > r.w) {
					zuBreit++;
					check(false, `${breite} px ${seite}: Seite ${r.sw - r.w} px zu breit (${r.wer})`);
				}
			}
			check(fensterOk, `${breite} px: das Fenster ist wirklich ${breite} px breit (kein Mobil-Layout-Viewport, der den Test blind machen würde)`);
			if (zuBreit === 0) check(true, `${breite} px: keine der ${liste.length} Seiten scrollt seitlich`);
			await ctx.close();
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

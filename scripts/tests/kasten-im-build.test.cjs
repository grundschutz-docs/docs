// Die Tabellen der Vorgänger (ControlMeta.astro) stehen schon im Build in ihrem Scroll-Kasten.
//
// Vorher packte ScrollBereiche.astro jede dieser Tabellen im Browser um. Auf /grundschutzpp/konf/ waren das
// 53 Umbauten nach dem Laden; jede machte die Stile der Seite ungültig, und das nächste Lesen musste sie neu
// berechnen. Gemessen (Chromium, CPU x4, Median von 7 Läufen): ohne den Umbau im Browser sank die Blockierzeit auf
// konf von 157 auf 89 ms, auf arch von 149 auf 61 ms. Das Lesen der Maße und das mehrfache Messen kosteten dagegen nichts.
//
// Dieser Test prüft die Ursache, nicht die Zeit (Zeiten schwanken je nach Maschine):
//   1. Ohne JavaScript steht um jede Vorgängertabelle schon ein Kasten (table-scroll-auto) im HTML.
//   2. Mit JavaScript baut das Skript keinen solchen Kasten mehr (erkennbar am Inline-Abstand, den nur das Skript setzt).
//   3. Die Bedienung bleibt: Ein Kasten, der überläuft, ist per Tastatur erreichbar, hat Rolle und Namen; einer, der nicht
//      überläuft, hat keinen Tab-Stopp.
//
// Gegenprobe: Lauf gegen einen Build vor der Änderung MUSS bei 1 und 2 fehlschlagen (beim Schreiben so geprüft: 0 von 53
// Kästen im HTML, 53 vom Skript eingefügt).
//
// Aufruf: NODE_PATH=<ordner mit playwright> node scripts/tests/kasten-im-build.test.cjs [dist]
//   CHROMIUM_PATH=<Programm>   lokal, wenn die Chromium-Version nicht zu Playwright passt
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };
// Seiten mit vielen Vorgängertabellen (je Anforderung eine); die Zahl der Tabellen wird gelesen, nicht festgeschrieben.
const SEITEN = ['/grundschutzpp/konf/', '/grundschutzpp/arch/', '/grundschutzpp/det/'];
const MIN_TABELLEN = 20; // schützt vor einem leeren Test, falls die Seiten die Tabellen nicht mehr tragen
// Bedienung bei 320 px. Auf den Vorgängertabellen läuft dort nichts über (sie brechen in Zeilen um), der Zweig
// "überlaufend, also fokussierbar" bräuchte sonst keinen Beleg. Darum dazu Seiten mit breiten Tabellen und Codeblöcken;
// "mindestens" verhindert, dass der Test leer durchläuft, wenn sich dort etwas ändert.
const BEDIENUNG = [
	{ seite: '/grundschutzpp/konf/', mindestens: 0 },
	{ seite: '/vergleich/', mindestens: 5 },
	{ seite: '/export/', mindestens: 1 },
	{ seite: '/en/operating-in-germany/', mindestens: 1 },
];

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
		for (const seite of SEITEN) {
			// 1. Ohne JavaScript
			{
				const ctx = await browser.newContext({ javaScriptEnabled: false });
				const page = await ctx.newPage();
				await page.goto(base + seite, { waitUntil: 'load' });
				const z = await page.evaluate(() => ({
					tabellen: document.querySelectorAll('table.predecessors-table').length,
					imKasten: document.querySelectorAll('.table-scroll.table-scroll-auto > table.predecessors-table').length,
				}));
				check(z.tabellen >= MIN_TABELLEN, `${seite}: ${z.tabellen} Vorgängertabellen (mindestens ${MIN_TABELLEN})`);
				check(z.imKasten === z.tabellen, `${seite}: ohne JavaScript stehen ${z.imKasten} von ${z.tabellen} Tabellen schon im Kasten`);
				await ctx.close();
			}
			// 2. Mit JavaScript: das Skript baut keinen Kasten mehr. Einen vom Skript gebauten erkennt man am Inline-Abstand
			// (style="margin: ..."), den nur ScrollBereiche.astro setzt; im Build steht der Abstand in der Stilregel.
			{
				const ctx = await browser.newContext({ viewport: { width: 412, height: 823 } });
				const page = await ctx.newPage();
				await page.goto(base + seite, { waitUntil: 'load' });
				await page.waitForTimeout(1500); // das Skript läuft bei "load" und beim ersten ResizeObserver-Aufruf
				const vomSkript = await page.evaluate(() => document.querySelectorAll('.table-scroll-auto[style*="margin"]').length);
				check(vomSkript === 0, `${seite}: ${vomSkript} vom Skript gebaute Kästen (erwartet 0)`);
				await ctx.close();
			}
		}
		// 3. Bedienung bei 320 px
		for (const { seite, mindestens } of BEDIENUNG) {
			const ctx = await browser.newContext({ viewport: { width: 320, height: 800 } });
			const page = await ctx.newPage();
			await page.goto(base + seite, { waitUntil: 'load' });
			await page.waitForTimeout(1200);
			const pruefe = () => page.evaluate(() => {
				const fehler = [];
				let laeuft = 0, ruhig = 0;
				for (const k of document.querySelectorAll('.table-scroll, .sl-markdown-content pre')) {
					const scrollt = k.scrollWidth > k.clientWidth + 1;
					const fest = k.hasAttribute('data-scroll-fest');
					if (scrollt) {
						laeuft++;
						if (k.tabIndex !== 0 || k.getAttribute('role') !== 'region' || !k.getAttribute('aria-label')) fehler.push('überlaufend ohne tabindex/Rolle/Name');
					} else if (!fest && !k.matches('pre')) {
						ruhig++;
						if (k.hasAttribute('tabindex') || k.hasAttribute('role') || k.hasAttribute('aria-label')) fehler.push('nicht überlaufend, aber mit tabindex/Rolle/Name');
					}
				}
				return { fehler: [...new Set(fehler)], laeuft, ruhig };
			});
			const f = await pruefe();
			check(f.laeuft >= mindestens, `${seite} bei 320 px: ${f.laeuft} überlaufende Kästen (mindestens ${mindestens})`);
			check(f.fehler.length === 0, `${seite} bei 320 px: überlaufende fokussierbar mit Rolle und Namen, ${f.ruhig} ruhige ohne Tab-Stopp${f.fehler.length ? ': ' + f.fehler.join('; ') : ''}`);
			// Fenster aufziehen: was nicht mehr überläuft, gibt Tab-Stopp, Rolle und Namen wieder ab (der ResizeObserver
			// ruft aktualisieren() auf). Ohne diesen Schritt läuft der Zweig "nicht mehr überlaufend" nie.
			await page.setViewportSize({ width: 1280, height: 800 });
			await page.waitForTimeout(800);
			const g = await pruefe();
			check(g.fehler.length === 0, `${seite} nach dem Aufziehen auf 1280 px: ${g.laeuft} überlaufende, ${g.ruhig} ruhige${g.fehler.length ? ': ' + g.fehler.join('; ') : ''}`);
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

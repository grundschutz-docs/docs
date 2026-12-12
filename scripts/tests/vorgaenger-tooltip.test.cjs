// Die Vorgängertabelle (ControlMeta.astro) steckt in keinem Scroll-Kasten, und der Tooltip ihrer Pillen wird nicht abgeschnitten.
//
// Fehler (gemeldet 2026-12-13, seit dem 4.11.2026 im Code): ScrollBereiche.astro packte jede Tabelle im Inhalt in einen Kasten
// mit overflow: auto, auch diese. Der Tooltip hängt unter der Pille und ragt unter die letzte Zeile; der Kasten schnitt ihn ab und
// bekam davon einen senkrechten Scrollbalken. Auf schmalen Breiten merkte man es nicht, dort steht der Tooltip fest am Bildschirmrand.
//
// Die Tabelle läuft nie über (max-width 40rem, auf schmalen Breiten umbrechende Zeilen; gemessen über 300 bis 1500 px auf vier Seiten),
// ein Kasten schützt sie also vor nichts. Das Skript lässt Tabellen mit not-content aus. Dass die Tabelle nicht überläuft, prüft Teil 3.
//
// Der Test prüft:
//   1. Keine Vorgängertabelle hat einen .table-scroll als Vorfahren: nicht im HTML (ohne JavaScript) und nicht nach dem Skript.
//      Das ist zugleich die Leistungs-Invariante: der Umbau von 53 Tabellen im Browser kostete auf /grundschutzpp/konf/ rund ein Drittel
//      der Blockierzeit (lokal gemessen; Lighthouse in der CI bestätigte den Gewinn nicht).
//   2. Zwischen dem Tooltip und dem Inhalt liegt kein Vorfahre mit overflow ungleich visible, und der Tooltip steht bei 1280 px
//      vollständig im Fenster.
//   3. Die Tabelle ist bei keiner Breite von 320 bis 1500 px breiter als ihr Platz (ein Scroll-Kasten schützte sie vorher
//      nur scheinbar; sie braucht ihn nicht).
//   4. Echte Scroll-Kästen (breite Tabellen, Codeblöcke) bleiben bedienbar: überlaufend = fokussierbar mit Rolle und Namen,
//      nicht mehr überlaufend = kein Tab-Stopp (auch nach dem Aufziehen des Fensters).
//
// Nicht Teil dieses Tests: Die Tooltips der Pillen in der Kopfzeile jeder Anforderung ("Aufwand", "Gilt für") ragen bei 820 bis 1060 px
// über den rechten Fensterrand und geben der Seite einen seitlichen Scrollbalken. Das ist ein eigener Fehler (gemessen 2026-12-13,
// auf dem Stand vom 12.12. identisch), er hat mit dieser Tabelle nichts zu tun.
//
// Gegenprobe: Lauf gegen einen Build vor der Korrektur MUSS bei 1 und 2 fehlschlagen (beim Schreiben so geprüft).
//
// Aufruf: NODE_PATH=<ordner mit playwright> node scripts/tests/vorgaenger-tooltip.test.cjs [dist]
//   CHROMIUM_PATH=<Programm>   lokal, wenn die Chromium-Version nicht zu Playwright passt
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };
// Seiten mit vielen Vorgängertabellen (je Anforderung eine); die Zahl der Tabellen wird gelesen, nicht festgeschrieben.
const SEITEN = ['/grundschutzpp/konf/', '/grundschutzpp/arch/', '/grundschutzpp/det/', '/grundschutzpp/sens/', '/en/grundschutzpp/sens/'];
const MIN_TABELLEN = 10; // schützt vor einem leeren Test, falls die Seiten die Tabellen nicht mehr tragen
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
			// 1a. Ohne JavaScript: kein Kasten um die Tabelle
			{
				const ctx = await browser.newContext({ javaScriptEnabled: false });
				const page = await ctx.newPage();
				await page.goto(base + seite, { waitUntil: 'load' });
				const z = await page.evaluate(() => ({
					tabellen: document.querySelectorAll('table.predecessors-table').length,
					imKasten: [...document.querySelectorAll('table.predecessors-table')].filter((t) => t.closest('.table-scroll')).length,
				}));
				check(z.tabellen >= MIN_TABELLEN, `${seite}: ${z.tabellen} Vorgängertabellen (mindestens ${MIN_TABELLEN})`);
				check(z.imKasten === 0, `${seite}: ohne JavaScript steckt keine der Tabellen in einem Scroll-Kasten (${z.imKasten} tun es)`);
				await ctx.close();
			}
			// 1b+2. Mit JavaScript: das Skript baut keinen Kasten, und der Tooltip wird nicht abgeschnitten
			{
				const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
				const page = await ctx.newPage();
				await page.goto(base + seite, { waitUntil: 'load' });
				await page.waitForTimeout(1500); // das Skript läuft bei "load" und beim ersten ResizeObserver-Aufruf
				const imKasten = await page.evaluate(() => [...document.querySelectorAll('table.predecessors-table')].filter((t) => t.closest('.table-scroll')).length);
				check(imKasten === 0, `${seite}: nach dem Skript steckt keine der Tabellen in einem Scroll-Kasten (${imKasten} tun es)`);
				const pille = page.locator('table.predecessors-table .pill').first();
				await pille.scrollIntoViewIfNeeded();
				await pille.hover();
				await page.waitForTimeout(400);
				const t = await page.evaluate(() => {
					const pill = document.querySelector('table.predecessors-table .pill');
					const tip = pill.querySelector('.pill-tip');
					const r = tip.getBoundingClientRect();
					const schneidend = [];
					for (let e = tip.parentElement; e && !e.matches('.sl-markdown-content'); e = e.parentElement) {
						const cs = getComputedStyle(e);
						if (cs.overflowX !== 'visible' || cs.overflowY !== 'visible') schneidend.push(`${e.tagName.toLowerCase()}.${[...e.classList].join('.')} (${cs.overflowX}/${cs.overflowY})`);
					}
					return { schneidend, position: getComputedStyle(tip).position, oben: Math.round(r.top), unten: Math.round(r.bottom), links: Math.round(r.left), rechts: Math.round(r.right), fenster: [innerWidth, innerHeight] };
				});
				check(t.position === 'absolute', `${seite} bei 1280 px: der Tooltip hängt an der Pille (position ${t.position})`);
				check(t.schneidend.length === 0, `${seite}: kein Vorfahre schneidet den Tooltip ab${t.schneidend.length ? ': ' + t.schneidend.join(', ') : ''}`);
				check(t.oben >= 0 && t.unten <= t.fenster[1] && t.links >= 0 && t.rechts <= t.fenster[0], `${seite}: der Tooltip steht ganz im Fenster (${t.links},${t.oben} bis ${t.rechts},${t.unten} in ${t.fenster.join('x')})`);
				// Über 50rem (800 px) hängt er an der Pille: in jeder Breite ganz im Fenster, sonst gibt er der Seite einen seitlichen Scrollbalken
				const zuweit = [];
				for (const w of [820, 900, 1000, 1060, 1100, 1280, 1500]) {
					await page.setViewportSize({ width: w, height: 900 });
					await page.waitForTimeout(80);
					const p2 = page.locator('table.predecessors-table .pill').first();
					await p2.scrollIntoViewIfNeeded();
					await p2.hover();
					await page.waitForTimeout(250);
					const r = await page.evaluate(() => { const b = document.querySelector('table.predecessors-table .pill .pill-tip').getBoundingClientRect(); return { links: Math.round(b.left), rechts: Math.round(b.right), breite: innerWidth }; });
					if (r.links < 0 || r.rechts > r.breite) zuweit.push(`${w}px: ${r.links} bis ${r.rechts}`);
				}
				check(zuweit.length === 0, `${seite}: der Tooltip steht bei 820 bis 1500 px ganz im Fenster${zuweit.length ? ' (nicht bei ' + zuweit.join(', ') + ')' : ''}`);
				await ctx.close();
			}
		}
		// 3. Die Tabelle läuft bei keiner Breite über
		for (const seite of ['/grundschutzpp/sens/', '/grundschutzpp/konf/']) {
			const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
			const page = await ctx.newPage();
			await page.goto(base + seite, { waitUntil: 'load' });
			await page.waitForTimeout(500);
			let zu_breit = 0, n = 0, ersteBreite = null;
			for (let w = 320; w <= 1500; w += 20) {
				await page.setViewportSize({ width: w, height: 900 });
				await page.waitForTimeout(30);
				const r = await page.evaluate(() => ({
					ueber: Math.max(...[...document.querySelectorAll('table.predecessors-table')].map((t) => t.scrollWidth - t.parentElement.clientWidth)),
				}));
				n++;
				if (r.ueber > 1) { zu_breit++; ersteBreite ??= w; }
			}
			check(zu_breit === 0, `${seite}: die Tabelle ist bei ${n} Breiten von 320 bis 1500 px nie breiter als ihr Platz${zu_breit ? ` (zu breit ab ${ersteBreite} px, ${zu_breit} Mal)` : ''}`);
			await ctx.close();
		}
		// 4. Bedienung bei 320 px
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

// WCAG 2.5.3 "Label in Name" (Stufe A): Der zugängliche Name einer Bedienelements muss den sichtbar dargestellten
// Text enthalten, damit Sprachsteuerung ("Klick auf Suchen") und Screenreader dasselbe meinen.
//
// Warum ein eigener Test: Die Regel label-content-name-mismatch ist in axe-core als "experimental" markiert und
// läuft bei a11y.test.cjs nicht mit (der wählt Regeln über Tags). Lighthouse führt sie aus, gibt ihr aber das
// Gewicht 0: sie meldete seit Wochen auf jeder Seite den Suchknopf, ohne dass es auffiel.
//
// Befund beim Suchknopf: Die sichtbare Beschriftung "Suchen" ist aria-hidden (der Name kommt aus aria-label), also
// blieb als sichtbarer Text nur das Tastenkürzel "⌘ K" übrig, und das steht nicht im Namen.
//
// Die Sprach-Links (sichtbar "DE", Name "Deutsch, DE"): axe-core 4.14 liest "(DE)" in "Deutsch (DE)" als Wort mit
// Klammern und meldet es; jeder Name, in dem "DE" als eigenes Wort steht, besteht (gemessen: "Deutsch, DE", "Deutsch – DE",
// "DE (Deutsch)", "Deutsch DE"). 4.10.3 und 4.12.0 meldeten die Klammer-Fassung nicht.
//
// Zwei Stufen der Behebung, weil sich die Regel zwischen axe-Versionen ändert:
//   1. aria-hidden am Kürzel genügte axe-core 4.10.3 (die Version in ci.yml bis zum 12.12.2026).
//   2. axe-core 4.12.0 zählt sichtbaren Text auch dann, wenn er aria-hidden ist ("Suchen⌘K"), und verlangt ihn im Namen.
//      Ein Name mit angehängtem Kürzel wäre für Screenreader Unsinn; deshalb steht das Kürzel nicht mehr als Text im DOM,
//      sondern als data-k und wird per CSS gezeichnet (Search.astro). Optisch pixelgleich, für Hilfstechnik unverändert.
//
// Seit dem 12.12.2026 pinnt ci.yml axe-core 4.14.1: das ist die Version, die npm beim Installieren von Lighthouse 12.6.1
// heute nachlädt (axe-core ^4.10.3; lokal geprüft). Mit 4.10.3 blieb die CI grün, während Lighthouse dieselben Stellen meldete.
//
// Gegenprobe: Lauf gegen einen Build vor Stufe 1 schlägt unter beiden Versionen fehl, einer vor Stufe 2 nur unter 4.12.0
// (beim Schreiben so geprüft: 8 Verstöße am Suchknopf unter 4.12.0 und 8 an den Sprachlinks unter 4.14.1, je einer pro Seite im Desktop-Fenster).
//
// Aufruf: NODE_PATH=<ordner mit playwright>:<ordner mit axe-core> node scripts/tests/label-in-name.test.cjs [dist]
//   CHROMIUM_PATH=<Programm>   lokal, wenn die Chromium-Version nicht zu Playwright passt
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const axeSource = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };
// Je ein Vertreter der Seitentypen; der Kopfbereich (Suche, Sprachumschalter) ist überall derselbe.
const SEITEN = ['/', '/en/', '/export/', '/methodik/', '/vergleich/', '/grundschutzpp/arch/', '/befunde/', '/id-check/'];
const FENSTER = [[1350, 940], [390, 844]]; // Lighthouse Desktop, Handy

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
		let geprueft = 0;
		for (const [width, height] of FENSTER) {
			const ctx = await browser.newContext({ viewport: { width, height } });
			const page = await ctx.newPage();
			for (const seite of SEITEN) {
				await page.goto(base + seite, { waitUntil: 'load' });
				await page.evaluate(axeSource);
				// Experimentelle Regel: wird nur ausgeführt, wenn man sie ausdrücklich einschaltet.
				const r = await page.evaluate(() =>
					axe.run(document, { runOnly: { type: 'rule', values: ['label-content-name-mismatch'] }, rules: { 'label-content-name-mismatch': { enabled: true } } }),
				);
				const verstoesse = r.violations.flatMap((v) => v.nodes.map((n) => n.target.join(' ')));
				geprueft += r.passes.reduce((s, v) => s + v.nodes.length, 0) + verstoesse.length;
				check(verstoesse.length === 0, `${width}x${height} ${seite}: ${verstoesse.length ? verstoesse.join(' | ') : 'Name enthält den sichtbaren Text'}`);
			}
			await ctx.close();
		}
		// Gegen einen Test, der nirgends ein Element findet: mindestens der Suchknopf und der Sprachumschalter müssen geprüft worden sein.
		check(geprueft >= SEITEN.length, `${geprueft} Elemente insgesamt geprüft (die Regel hat tatsächlich etwas getestet)`);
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

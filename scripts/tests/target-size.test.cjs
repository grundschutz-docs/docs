// Mindestgröße von Bedienelementen (WCAG 2.2, 2.5.8 "Target Size (Minimum)"), geprüft in dem Fenster, in dem
// Lighthouse misst (Desktop 1350x940), auf den Seiten aus der Lighthouse-Konfiguration (.github/lighthouse).
//
// Warum ein eigener Test: a11y.test.cjs prüft bei 1280x900 und 390x844. Der Design-PR (#76) ließ im Lighthouse-
// Fenster auf /export/ vier Kästchen durchfallen (Abstand zum Nachbarn 23,8 px statt 24 px), Lighthouse
// bewertete die Barrierefreiheit der Seite mit 96 statt 100. Bei 1280 und 1440 px war nichts zu sehen.
//
// Axe meldet den Abstand lageabhängig: Auf main fiel dieselbe Regel bei 2 von 41 Verschiebungen des
// Formulars durch, nach dem Design-PR bei 3 anderen. Eine einzelne Messung sagt darum wenig. Deshalb wird das
// Export-Formular zusätzlich in Schritten verschoben (0 bis 80 px); der Abstand muss in JEDER Lage reichen.
//
// Gegenprobe: Lauf gegen einen Build mit Zeilenabstand 0,4 rem in .export-options MUSS fehlschlagen.
//
// Aufruf: NODE_PATH=<ordner mit playwright>:<ordner mit axe-core> node scripts/tests/target-size.test.cjs [dist]
//   CHROMIUM_PATH=<Programm>   lokal, wenn die Chromium-Version nicht zu Playwright passt
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const axeSource = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };
const LIGHTHOUSE_FENSTER = { width: 1350, height: 940 }; // Desktop-Voreinstellung von Lighthouse 12
const VERSCHIEBUNGEN = Array.from({ length: 21 }, (_, i) => i * 4); // 0 bis 80 px

// Seitenliste aus der Lighthouse-Konfiguration (eine Quelle, kein zweites Verzeichnis zu pflegen).
function lighthouseSeiten() {
	const konfig = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', '.github', 'lighthouse', 'desktop.json'), 'utf8'));
	return konfig.ci.collect.url.map((u) => new URL(u).pathname.replace(/index\.html$/, ''));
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

const verstoesse = (page) =>
	page.evaluate(() => axe.run(document, { runOnly: { type: 'rule', values: ['target-size'] } }).then((r) => r.violations.flatMap((v) => v.nodes.map((n) => n.target.join(' ')))));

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
		const seiten = lighthouseSeiten();
		check(seiten.length >= 5 && seiten.includes('/export/'), `${seiten.length} Seiten aus der Lighthouse-Konfiguration gelesen, darunter /export/`);
		for (const scheme of ['light', 'dark']) {
			const ctx = await browser.newContext({ viewport: LIGHTHOUSE_FENSTER, colorScheme: scheme });
			const page = await ctx.newPage();
			for (const seite of seiten) {
				await page.goto(base + seite, { waitUntil: 'load' });
				await page.evaluate(axeSource);
				const v = await verstoesse(page);
				check(v.length === 0, `${scheme} ${seite}: ${v.length ? v.length + ' Verstöße, z. B. ' + v.slice(0, 2).join(' | ') : 'target-size in Ordnung'}`);
			}
			// Lageabhängigkeit: das Export-Formular schrittweise verschieben.
			await page.goto(base + '/export/', { waitUntil: 'load' });
			await page.evaluate(axeSource);
			const schlecht = [];
			for (const dy of VERSCHIEBUNGEN) {
				await page.evaluate((d) => {
					let s = document.getElementById('__verschiebung');
					if (!s) { s = document.createElement('style'); s.id = '__verschiebung'; document.head.appendChild(s); }
					s.textContent = `.export-form{position:relative;top:${d}px}`;
				}, dy);
				if ((await verstoesse(page)).length) schlecht.push(dy);
			}
			check(schlecht.length === 0, `${scheme} /export/: target-size besteht in allen ${VERSCHIEBUNGEN.length} Lagen${schlecht.length ? ' (fällt durch bei Verschiebung ' + schlecht.join(', ') + ' px)' : ''}`);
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

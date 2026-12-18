// Lange Seiten dürfen den Hauptthread nicht blockieren. Auf /grundschutzpp/konf/ (rund 7.900 Elemente,
// 53 Tabellen) lief ScrollBereiche.astro rund 2,8 Sekunden am Stück (gemessen mit vierfach gedrosselter
// CPU, wie Lighthouse mobil): Das Skript las in einer Schleife Maße und baute das DOM gleich um, und der
// Browser berechnete das Layout der ganzen Seite jedes Mal neu ("Layout-Thrashing"). Lighthouse bewertete
// die Seite damit mit 67 (mobil) und 73 (Desktop), alle anderen Seiten mit 97 bis 100.
//
// Geprüft wird am fertigen Build: Die längste "long task" (PerformanceObserver) darf unter der Grenze
// bleiben. Vorher 2.800 ms, nachher rund 100 bis 140 ms (lokal, M-Chip); die Grenze liegt dazwischen und
// lässt einer langsameren CI-Maschine Luft (Lighthouse misst dort etwa das 1,5-Fache).
//
// Gewertet wird der Median der längsten Aufgabe aus drei Läufen, nicht das Maximum (bis 2026-12-18: Maximum aus zwei).
// Grund: Auf den CI-Rechnern schwankt die Messung stark. In 13 Läufen lag konf zwischen 334 und 811 ms; einmal, mit
// unverändertem Inhalt, bei 1152 ms, und im selben Lauf auch arch auf seinem Höchstwert (langsamer Rechner, keine
// Verschlechterung der Seite). Der echte Fehler, gegen den der Test schützt, lag in jedem Lauf bei rund 2.800 ms und
// fällt im Median genauso durch. Die Grenze bleibt 1000 ms.
//
// Gegenprobe: Lauf gegen einen Build mit der alten Schleife MUSS fehlschlagen, zum Beispiel
//   git stash; git checkout <commit vor der Korrektur> -- src/components/ScrollBereiche.astro; pnpm run build
// oder gegen eine Kopie dieses Builds. Beim Schreiben so geprüft: alter Build 2.783 bis 2.815 ms.
//
// Aufruf: NODE_PATH=<ordner mit playwright> node scripts/tests/layout-thrash.test.cjs [dist]
//   CHROMIUM_PATH=<Programm>   lokal, wenn die Chromium-Version nicht zu Playwright passt
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };
// Seiten mit vielen Tabellen/Codeblöcken: konf war der Ausreißer, arch ist die nächstgrößte.
const SEITEN = ['/grundschutzpp/konf/', '/grundschutzpp/arch/'];
const GRENZE_MS = 1000; // längste Aufgabe, gedrosselt (CPU x4)
const LAEUFE = 3;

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
			const jeLauf = [];
			for (let lauf = 0; lauf < LAEUFE; lauf++) {
				const ctx = await browser.newContext({ viewport: { width: 412, height: 823 }, isMobile: true });
				const page = await ctx.newPage();
				const cdp = await ctx.newCDPSession(page);
				await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
				await page.addInitScript(() => {
					window.__langeAufgaben = [];
					new PerformanceObserver((liste) => liste.getEntries().forEach((e) => window.__langeAufgaben.push(e.duration))).observe({ type: 'longtask', buffered: true });
				});
				await page.goto(base + seite, { waitUntil: 'load' });
				await page.waitForTimeout(2500); // das Skript läuft bei "load" und beim ersten ResizeObserver-Aufruf
				const aufgaben = await page.evaluate(() => window.__langeAufgaben);
				jeLauf.push(Math.max(...aufgaben, 0));
				await ctx.close();
			}
			const median = [...jeLauf].sort((a, b) => a - b)[Math.floor(LAEUFE / 2)];
			check(
				median < GRENZE_MS,
				`${seite}: längste Aufgabe im Median ${Math.round(median)} ms (Läufe: ${jeLauf.map(Math.round).join(', ')} ms; Grenze ${GRENZE_MS} ms, CPU x4)`,
			);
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

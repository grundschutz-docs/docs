// Die vier Bilder der README (.github/images/home-*.png, comparison-*.png) aus einem fertigen Build.
//
//   pnpm run build
//   NODE_PATH=<ordner mit playwright>/node_modules node scripts/readme-bilder.cjs [dist] [ausgabeordner]
//   CHROMIUM_PATH=<Programm>   lokal, wenn die Chromium-Version nicht zu Playwright passt
//
// home-hell/-dunkel:  die echte Startseite (1281 x 721 CSS-Pixel, doppelte Auflösung) in einem Fensterrahmen.
//   Der RAHMEN IST GEZEICHNET (Titelleiste, Ampel, Adressleiste, Schatten), die Seite darin ist echt. Frühere
//   Fassungen waren Handaufnahmen eines Safari-Fensters; Maße, Farben und Schatten sind von ihnen abgenommen
//   (Fenster 1281 x 765, Titelleiste 44, Leinwand 1332 x 826, transparenter Rand).
// comparison-hell/-dunkel: ein Ausschnitt der Vergleichstabelle von /vergleich/ops-1-1-6/ (680 CSS-Pixel breit,
//   1360 x 940 Pixel, ohne Rahmen), von der Kopfzeile der Tabelle an.
//
// Beide Bilder blenden die Status-Leiste ("Grundschutz++ ist in der Phase ...") aus: Sie ist ein zeitlich
// begrenzter Hinweis und ließe die README schnell veralten.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const aus = path.resolve(process.argv[3] ?? path.join(__dirname, '..', '.github', 'images'));
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2', '.png': 'image/png' };

// Rahmen: Farben und Maße der macOS-Aufnahmen.
const RAHMEN = {
	hell: { leiste: '#ececec', pille: '#ffffff', pilleRand: 'rgba(0,0,0,.10)', text: '#1d1d1f', schloss: '#8e8e93', kante: 'rgba(0,0,0,.28)', trenner: 'rgba(0,0,0,.12)' },
	dunkel: { leiste: '#2b2b2d', pille: '#1f1f21', pilleRand: 'rgba(255,255,255,.10)', text: '#f2f2f7', schloss: '#98989d', kante: 'rgba(255,255,255,.16)', trenner: 'rgba(0,0,0,.45)' },
};
// Die Seite im Fenster ist so hoch wie die Startseite (Karte und Zahlen sollen nicht abgeschnitten sein); der Rand
// um das Fenster bleibt wie in den Handaufnahmen: 26 px links/rechts, 22 oben, 39 unten (Platz für den Schatten).
const FENSTER = { breite: 1281, titel: 44, rand: { links: 26, oben: 22, unten: 39 }, reserve: 40 };

function serve() {
	const server = http.createServer((req, res) => {
		let file = path.join(dist, decodeURIComponent(new URL(req.url, 'http://x').pathname));
		if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
		if (!fs.existsSync(file)) return void res.writeHead(404).end();
		res.writeHead(200, { 'content-type': TYPES[path.extname(file)] ?? 'application/octet-stream' }).end(fs.readFileSync(file));
	});
	return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server)));
}

const OHNE_BANNER = ':root{--banner-height:0px !important}.sl-banner{display:none !important}';

function rahmenHtml(farben, seitePng, seiteHoehe) {
	const f = { ...FENSTER, links: FENSTER.rand.links, oben: FENSTER.rand.oben, hoehe: FENSTER.titel + seiteHoehe };
	return `<!doctype html><meta charset="utf-8"><style>
html,body{margin:0;background:transparent}
.fenster{position:absolute;left:${f.links}px;top:${f.oben}px;width:${f.breite}px;height:${f.hoehe}px;border-radius:11px;overflow:hidden;
  box-shadow:0 0 0 1px ${farben.kante},0 13px 34px rgba(0,0,0,.22),0 1px 5px rgba(0,0,0,.10)}
.leiste{position:relative;height:${f.titel}px;background:${farben.leiste};border-bottom:1px solid ${farben.trenner};box-sizing:border-box}
.ampel{position:absolute;left:16px;top:16px;display:flex;gap:8px}
.ampel i{display:block;width:12px;height:12px;border-radius:50%}
.pille{position:absolute;left:50%;top:7px;transform:translateX(-50%);width:530px;height:30px;box-sizing:border-box;border-radius:8px;background:${farben.pille};
  border:1px solid ${farben.pilleRand};display:flex;align-items:center;justify-content:center;gap:7px;
  font:15px/1 -apple-system,BlinkMacSystemFont,'SF Pro Text','Helvetica Neue',Arial,sans-serif;color:${farben.text}}
.pille svg{width:11px;height:13px}
img{display:block;width:${f.breite}px;height:${f.hoehe - f.titel}px}
</style><div class="fenster">
<div class="leiste"><div class="ampel"><i style="background:#ff5f57"></i><i style="background:#febc2e"></i><i style="background:#28c840"></i></div>
<div class="pille"><svg viewBox="0 0 11 13" fill="${farben.schloss}"><path d="M5.5 0A3.3 3.3 0 0 0 2.2 3.3V5H1.4C.6 5 0 5.6 0 6.4v5.2C0 12.4.6 13 1.4 13h8.2c.8 0 1.4-.6 1.4-1.4V6.4C11 5.6 10.4 5 9.6 5h-.8V3.3A3.3 3.3 0 0 0 5.5 0Zm0 1.6c.9 0 1.7.8 1.7 1.7V5H3.8V3.3c0-.9.8-1.7 1.7-1.7Z"/></svg>grundschutz-docs.de</div></div>
<img src="data:image/png;base64,${seitePng.toString('base64')}"></div>`;
}

(async () => {
	fs.mkdirSync(aus, { recursive: true });
	const server = await serve();
	const base = `http://127.0.0.1:${server.address().port}`;
	const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
	try {
		for (const [name, scheme] of [['hell', 'light'], ['dunkel', 'dark']]) {
			// 1. Startseite im Fensterrahmen. Erst messen, wie hoch der Inhalt der Startseite ist (rechte Karte und
			//    Zahlen links), dann das Fenster so hoch machen.
			const startCtx = await browser.newContext({ viewport: { width: FENSTER.breite, height: 1100 }, deviceScaleFactor: 2, colorScheme: scheme });
			const start = await startCtx.newPage();
			await start.goto(`${base}/`, { waitUntil: 'load' });
			await start.addStyleTag({ content: OHNE_BANNER });
			await start.waitForTimeout(800);
			const seiteHoehe = await start.evaluate((reserve) => {
				const unten = [...document.querySelectorAll('.catalog-preview, .hero .stack')].map((e) => e.getBoundingClientRect().bottom + scrollY);
				return Math.ceil(Math.max(...unten) + reserve);
			}, FENSTER.reserve);
			const seite = await start.screenshot({ clip: { x: 0, y: 0, width: FENSTER.breite, height: seiteHoehe } });
			await startCtx.close();
			const leinwandH = FENSTER.rand.oben + FENSTER.titel + seiteHoehe + FENSTER.rand.unten;
			const rahmenCtx = await browser.newContext({ viewport: { width: 1332, height: leinwandH }, deviceScaleFactor: 2 });
			const rahmen = await rahmenCtx.newPage();
			await rahmen.setContent(rahmenHtml(RAHMEN[name], seite, seiteHoehe));
			await rahmen.waitForTimeout(200);
			await rahmen.screenshot({ path: path.join(aus, `home-${name === 'hell' ? 'light' : 'dark'}.png`), omitBackground: true });
			await rahmenCtx.close();

			// 2. Ausschnitt der Vergleichstabelle (ohne Rahmen)
			const vCtx = await browser.newContext({ viewport: { width: 680, height: 900 }, deviceScaleFactor: 2, colorScheme: scheme });
			const v = await vCtx.newPage();
			await v.goto(`${base}/vergleich/ops-1-1-6/`, { waitUntil: 'load' });
			// Alles Schwebende ausblenden, BEVOR gemessen und gescrollt wird: sonst verschiebt sich der Inhalt danach.
			await v.addStyleTag({ content: OHNE_BANNER + 'header.header,mobile-starlight-toc,.sidebar-pane,button.sl-menu-button,.print-trigger{display:none !important}.main-frame{padding-top:0 !important}' });
			await v.waitForTimeout(800);
			const oben = await v.evaluate(() => document.querySelector('table.vergleich-table').getBoundingClientRect().top + scrollY);
			await v.evaluate((y) => window.scrollTo(0, y - 8), oben);
			await v.waitForTimeout(300);
			await v.screenshot({ path: path.join(aus, `comparison-${scheme}.png`), clip: { x: 0, y: 0, width: 680, height: 470 } });
			await vCtx.close();
		}
	} finally {
		await browser.close();
		server.close();
	}
	console.log(`Bilder in ${aus} geschrieben.`);
})();

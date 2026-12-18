// Die Tooltips der Pillen geben der Seite keinen seitlichen Scrollbalken, und der Tooltip der weitesten Pille steht ganz im Fenster.
//
// Fehler (gemessen 2026-12-13): Zwischen 800 und 1120 px scrollten 20 von 22 Praktik-Seiten seitlich, bis zu 155 px. Der Tooltip einer Pille
// ist bis 16rem breit und hängt an ihrer linken Kante; bei einer Pille weit rechts in der Kopfzeile einer Anforderung ragt er über den
// Fensterrand, und unsichtbar (opacity: 0) zählt er trotzdem zur scrollbaren Breite. Bis 50rem war das für Telefone längst gelöst (der Tooltip
// steht dort als fester Kasten am unteren Rand, position: fixed zählt nicht zur Dokumentbreite). Zwischen 50rem und 72rem ist die Spalte
// aber schmal (links die Seitenleiste, rechts noch kein Inhaltsverzeichnis). Die Grenze für den festen Kasten liegt jetzt bei 72rem (1152 px),
// der Breite, ab der Starlight die rechte Spalte einblendet.
//
// Der Test prüft über alle Breiten von 800 bis 1500 px (Schritt 20, dazu 1140 bis 1160 rund um die Grenze) auf sieben Praktik-Seiten, dass die Seite nicht seitlich
// scrollt, und dass der Tooltip der am weitesten rechts stehenden Pille in der Kopfzeile bei offenem Zustand ganz im Fenster steht und die
// Seite auch dann nicht seitlich scrollt (an der Grenze und darüber hängt er an der Pille, darunter ist er ein fester Kasten).
//
// Gegenprobe: Lauf gegen einen Build vor der Änderung (Grenze 50rem) MUSS fehlschlagen (beim Schreiben so geprüft: 20 von 22 Praktik-Seiten
// scrollten seitlich, auf den sieben hier geprüften waren es zwischen 9 und 16 Breiten je Seite).
//
// Aufruf: NODE_PATH=<ordner mit playwright> node scripts/tests/pillen-tooltip-breite.test.cjs [dist]
//   CHROMIUM_PATH=<Programm>   lokal, wenn die Chromium-Version nicht zu Playwright passt
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };
// konf und arch hatten die größte Überbreite (155 px), risk die kleinste Zahl betroffener Breiten; die anderen decken Pillen unterschiedlicher Länge ab.
// Seit dem BSI-Stand vom 18.12.2026 gibt es risk nicht mehr: rrm trägt drei der vier Anforderungen von damals (RISK.1.1, 1.3, 1.5).
const SEITEN = ['/grundschutzpp/konf/', '/grundschutzpp/arch/', '/grundschutzpp/sens/', '/grundschutzpp/rrm/', '/grundschutzpp/asst/', '/grundschutzpp/bes/', '/grundschutzpp/geb/'];
const BREITEN = [...Array.from({ length: 36 }, (_, i) => 800 + i * 20), 1140, 1150, 1152, 1160];
const BREITEN_OFFEN = [820, 1000, 1140, 1160, 1300, 1500];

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
		const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
		const page = await ctx.newPage();
		for (const seite of SEITEN) {
			await page.goto(base + seite, { waitUntil: 'load' });
			await page.waitForTimeout(400);
			// 1. Geschlossen: die Seite scrollt bei keiner Breite seitlich
			const zuBreit = [];
			for (const w of BREITEN) {
				await page.setViewportSize({ width: w, height: 900 });
				await page.waitForTimeout(25);
				const ueber = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
				if (ueber > 0) zuBreit.push(`${w} px (+${ueber})`);
			}
			check(zuBreit.length === 0, `${seite}: die Seite scrollt bei keiner der ${BREITEN.length} Breiten von 800 bis 1500 px seitlich${zuBreit.length ? ` (doch bei ${zuBreit.length}: ${zuBreit.slice(0, 4).join(', ')} ...)` : ''}`);
			// 2. Offen: der Tooltip der am weitesten rechts stehenden Pille steht im Fenster, die Seite scrollt auch dann nicht
			const probleme = [];
			for (const w of BREITEN_OFFEN) {
				await page.setViewportSize({ width: w, height: 900 });
				await page.waitForTimeout(60);
				const idx = await page.evaluate(() => {
					const pillen = [...document.querySelectorAll('.control-meta')[0].querySelectorAll('.pill')].filter((p) => p.querySelector(':scope > .pill-tip'));
					let besteIndex = 0, besteRechts = -1;
					pillen.forEach((p, i) => { const r = p.getBoundingClientRect(); if (r.right > besteRechts) { besteRechts = r.right; besteIndex = i; } });
					pillen[besteIndex].scrollIntoView({ block: 'center' });
					return besteIndex;
				});
				const pille = page.locator('.control-meta').first().locator('.pill:has(> .pill-tip)').nth(idx);
				await pille.hover();
				await page.waitForTimeout(250);
				const r = await page.evaluate((i) => {
					const pillen = [...document.querySelectorAll('.control-meta')[0].querySelectorAll('.pill')].filter((p) => p.querySelector(':scope > .pill-tip'));
					const b = pillen[i].querySelector(':scope > .pill-tip').getBoundingClientRect();
					return { links: Math.round(b.left), rechts: Math.round(b.right), breite: innerWidth, ueber: document.documentElement.scrollWidth - innerWidth };
				}, idx);
				if (r.links < 0 || r.rechts > r.breite) probleme.push(`${w} px: Tooltip ${r.links} bis ${r.rechts}`);
				if (r.ueber > 0) probleme.push(`${w} px: Seite +${r.ueber} px`);
			}
			check(probleme.length === 0, `${seite}: bei offenem Tooltip der weitesten Pille steht er im Fenster und die Seite scrollt nicht${probleme.length ? ': ' + probleme.join('; ') : ''}`);
		}
		await ctx.close();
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

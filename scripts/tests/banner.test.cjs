// Die Status-Leiste zeigt den Text, der am Tag des Besuchs gilt, nicht den vom Tag des Builds.
//
// Der Browser bekommt eine verstellte Uhr. Erwartet wird, was src/data/status.json fuer diesen Tag nennt.
//
// Aufruf:
//   NODE_PATH=<ordner mit playwright>/node_modules node scripts/tests/banner.test.cjs [dist]
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const status = JSON.parse(fs.readFileSync(path.join(__dirname, '../../src/data/status.json'), 'utf8'));
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript' };

function erwartet(tag, en) {
	const w = status.wechsel.filter((e) => e.ab <= tag).at(-1);
	const bis = w.bis ? ` (${en ? 'until' : 'bis'} ${w.bis})` : '';
	return en
		? `Grundschutz++ is in its ${w.phase_en}${bis}. ${w.detail_en}`
		: `Grundschutz++ ist in der ${w.phase}${bis}. ${w.detail}`;
}

(async () => {
	const server = http.createServer((req, res) => {
		let file = path.join(dist, decodeURIComponent(new URL(req.url, 'http://x').pathname));
		if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
		if (!fs.existsSync(file)) return void res.writeHead(404).end();
		res.writeHead(200, { 'content-type': TYPES[path.extname(file)] ?? 'application/octet-stream' }).end(fs.readFileSync(file));
	});
	await new Promise((resolve) => server.listen(0, resolve));
	const browser = await chromium.launch();
	let fehler = 0;
	// Je ein Tag aus jeder Phase ab jetzt, dazu die Grenze Silvester/Neujahr in deutscher Zeit.
	const faelle = [
		...status.wechsel.map((w) => [`${w.ab}T12:00:00+01:00`, w.ab]),
		['2026-12-31T23:30:00+01:00', '2026-12-31'],
		['2027-01-01T00:30:00+01:00', '2027-01-01'],
	];
	for (const [zeit, tag] of faelle) {
		for (const [url, en] of [['/', false], ['/en/', true]]) {
			const page = await browser.newPage({ timezoneId: 'America/New_York' });
			await page.clock.setFixedTime(new Date(zeit));
			await page.goto(`http://127.0.0.1:${server.address().port}${url}`);
			const ist = (await page.locator('.sl-banner > span').textContent()).replace(/\s+/g, ' ').trim();
			const ok = ist === erwartet(tag, en);
			if (!ok) fehler++;
			console.log(`${ok ? 'ok    ' : 'FEHLER'} ${zeit} ${url} ${ok ? '' : ist}`);
			await page.close();
		}
	}
	await browser.close();
	server.close();
	process.exit(fehler ? 1 : 0);
})();

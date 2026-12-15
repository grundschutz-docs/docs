// Das Feld "Alter Baustein" auf der Startseite (BausteinSprung.astro): Vorschlaege beim Tippen, Bedienung
// per Tastatur, und nichts auf der Seite verschiebt sich, wenn die Vorschlaege aufgehen.
//
// Entstanden 2026-12-15: das Feld reagierte nur auf eine exakte ID (Teileingabe blieb stumm), die Liste
// wuchs dann in der Leiste und schob alles darunter nach unten, und die Vorschlaege waren erst ungestaltet.
// Tab zu Links geht in Chromium und Firefox; Safari braucht dafuer Option+Tab, darum gibt es auch Pfeiltasten.
//
// Aufruf:
//   NODE_PATH=<ordner mit playwright>/node_modules node scripts/tests/baustein-sprung.test.cjs [dist]
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.json': 'application/json', '.wasm': 'application/wasm', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };

(async () => {
	const server = http.createServer((req, res) => {
		let file = path.join(dist, decodeURIComponent(new URL(req.url, 'http://x').pathname));
		if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
		if (!fs.existsSync(file)) return void res.writeHead(404).end();
		res.writeHead(200, { 'content-type': TYPES[path.extname(file)] ?? 'application/octet-stream' }).end(fs.readFileSync(file));
	});
	await new Promise((resolve) => server.listen(0, resolve));
	const base = `http://127.0.0.1:${server.address().port}`;
	const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
	let fehler = 0;
	const check = (ok, text) => {
		console.log(`${ok ? 'ok    ' : 'FEHLER'} ${text}`);
		if (!ok) fehler++;
	};

	for (const width of [390, 1440]) {
		const page = await browser.newPage({ viewport: { width, height: 900 } });
		const jsFehler = [];
		page.on('pageerror', (e) => jsFehler.push(e.message));
		await page.goto(`${base}/`);
		const feld = page.locator('#baustein-sprung-input');
		const offen = () => page.evaluate(() => !document.querySelector('.baustein-sprung-panel').hidden);
		const fokus = () => page.evaluate(() => (document.activeElement.id === 'baustein-sprung-input' ? 'Feld' : document.activeElement.textContent.trim()));
		const vorschlaege = () => page.evaluate(() => [...document.querySelectorAll('.baustein-sprung-liste a')].map((a) => a.textContent.trim()));
		const lage = () =>
			page.evaluate(() => {
				const h = [...document.querySelectorAll('main h2')].find((e) => e.textContent.includes('Nachschlagen'));
				return { leiste: document.querySelector('.baustein-leiste').getBoundingClientRect().height, danach: h.getBoundingClientRect().top + scrollY };
			});

		await feld.scrollIntoViewIfNeeded();
		const vorher = await lage();

		// Teileingabe: die ganze Familie, nicht Stille.
		await feld.click();
		await page.keyboard.type('ops 1.1');
		const familie = await vorschlaege();
		check(familie.length === 7 && familie[0].startsWith('OPS.1.1.1') && familie[6].startsWith('OPS.1.1.7'), `${width}px: "ops 1.1" schlaegt OPS.1.1.1 bis OPS.1.1.7 vor (${familie.length})`);

		const nachher = await lage();
		check(vorher.leiste === nachher.leiste && vorher.danach === nachher.danach, `${width}px: nichts verschiebt sich (Leiste ${vorher.leiste} -> ${nachher.leiste}, darunter ${vorher.danach} -> ${nachher.danach})`);

		// Die Vorschlaege sind gestaltet (sonst sieht man den Tastaturfokus nicht): Abstand innen und ID in Monospace.
		const stil = await page.evaluate(() => {
			const a = document.querySelector('.baustein-sprung-liste a');
			const id = a.querySelector('.baustein-sprung-id');
			return { padding: parseFloat(getComputedStyle(a).paddingLeft), mono: /mono/i.test(getComputedStyle(id).fontFamily) };
		});
		check(stil.padding > 0 && stil.mono, `${width}px: Vorschlaege tragen die Komponenten-Styles (padding ${stil.padding}px, Monospace ${stil.mono})`);

		// Tastatur: Tab und Pfeiltasten in die Liste, Pfeil hoch zurueck ins Feld, Esc schliesst und bleibt zu.
		await page.keyboard.press('Tab');
		check((await fokus()).startsWith('OPS.1.1.1'), `${width}px: Tab springt in den ersten Vorschlag`);
		await page.keyboard.press('ArrowDown');
		check((await fokus()).startsWith('OPS.1.1.2'), `${width}px: Pfeil runter auf den naechsten`);
		await page.keyboard.press('ArrowUp');
		await page.keyboard.press('ArrowUp');
		check((await fokus()) === 'Feld', `${width}px: Pfeil hoch vom ersten zurueck ins Feld`);
		await page.keyboard.press('ArrowDown');
		await page.keyboard.press('Escape');
		check((await fokus()) === 'Feld' && !(await offen()), `${width}px: Esc schliesst, Fokus im Feld, Liste bleibt zu`);

		// Titel, Schicht, kein Treffer.
		await feld.fill('Protokoll');
		check((await vorschlaege()).some((v) => v.startsWith('OPS.1.1.5')), `${width}px: Titelsuche "Protokoll" findet OPS.1.1.5`);
		await feld.fill('ISMS');
		check((await vorschlaege())[0]?.startsWith('ISMS.1'), `${width}px: "ISMS" findet ISMS.1`);
		await feld.fill('xyz');
		const hinweis = await page.evaluate(() => document.querySelector('.baustein-sprung-fuss').textContent);
		check((await vorschlaege()).length === 0 && hinweis.includes('Kein Baustein'), `${width}px: kein Treffer wird gesagt, nicht verschwiegen`);

		// Enter: exakte ID springt hin.
		await feld.fill('ops115');
		await Promise.all([page.waitForURL(/\/vergleich\/ops-1-1-5\/$/), feld.press('Enter')]);
		check(true, `${width}px: Enter mit "ops115" oeffnet /vergleich/ops-1-1-5/`);

		check(jsFehler.length === 0, `${width}px: keine JS-Fehler ${jsFehler.join(' | ')}`);
		await page.close();
	}

	await browser.close();
	server.close();
	process.exit(fehler ? 1 : 0);
})();

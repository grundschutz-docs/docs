// Typische Eingaben in der Suche und der Treffer, der als erster sichtbar sein muss.
//
// Aufruf:
//   NODE_PATH=<ordner mit playwright>/node_modules node scripts/tests/suche.test.cjs [dist]
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.json': 'application/json', '.wasm': 'application/wasm' };

// [Eingabe, Anfang der Adresse des ersten Treffers]
const FAELLE = [
	// neue IDs
	['BES.7.4.12', '/grundschutzpp/bes/#BES.7.4.12'],
	['GC.5.1.1', '/grundschutzpp/gc/#GC.5.1.1'],
	['gc.5.1.1', '/grundschutzpp/gc/#GC.5.1.1'],
	['gc 5.1.1', '/grundschutzpp/gc/#GC.5.1.1'],
	['stm.2.1.4.1', '/grundschutzpp/stm/#STM.2.1.4.1'],
	// alte Anforderungen und Teilanforderungen
	['APP.1.1.A6', '/vergleich/app-1-1/'],
	['app 1.1 a3', '/vergleich/app-1-1/'],
	['APP.1.1.A3-UA.1', '/vergleich/app-1-1/'],
	['SYS.1.1.A1', '/vergleich/sys-1-1/'],
	// alte Bausteine, Schreibweisen aus der Search Console
	['OPS.1.1.5', '/vergleich/ops-1-1-5/'],
	['ops 1.1.5', '/vergleich/ops-1-1-5/'],
	['app7', '/vergleich/app-7/'],
	['der 4', '/vergleich/der-4/'],
	['isms.1', '/vergleich/isms-1/'],
	// Sachbegriffe: Pagefind darf dadurch nicht schlechter werden
	['Passwort', '/grundschutzpp/ber/'],
	['Firewall', '/dokumente/firewallregeln/'],
	['Inventar', '/dokumente/inventar-informationen/'],
];

// [Eingabe, Wort, das als Vorschlag angeboten werden muss ('' = gar keine Zeile)]
const VORSCHLAEGE = [
	['Kennwort', 'Passwort'],
	['Homeoffice', 'Häuslicher Arbeitsplatz'],
	['Konzept', 'Datensicherungskonzept'],
	['Passwrt', 'Passwort'],
	['Verschlüsslung', 'Verschlüsselung'],
	['qwertzuiop', ''],
	['BES.7.4.12', ''],
];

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
	for (const [eingabe, erwartet] of FAELLE) {
		const page = await browser.newPage();
		await page.goto(`http://127.0.0.1:${server.address().port}/`);
		await page.click('site-search button');
		await page.waitForSelector('site-search dialog[open]');
		await page.locator('site-search pagefind-input input').fill(eingabe);
		const erster = page.locator('site-search dialog .gs-result-link:visible').first();
		let ist = '';
		for (let i = 0; i < 40; i++) {
			ist = (await erster.getAttribute('href', { timeout: 500 }).catch(() => '')) ?? '';
			if (ist.startsWith(erwartet)) break;
			await page.waitForTimeout(250);
		}
		// Steht eine Direktantwort da, duerfen Zaehler und Filter nicht darueber oder darunter stehen.
		const karte = await page.locator('site-search .gs-direct > li:visible').count();
		const rest = (await page.locator('site-search pagefind-summary').isVisible()) || (await page.locator('site-search pagefind-filter-pane').isVisible());
		const ok = ist.startsWith(erwartet) && !(karte && rest);
		if (!ok) fehler++;
		console.log(`${ok ? 'ok    ' : 'FEHLER'} ${eingabe.padEnd(18)} ${ok ? '' : `erwartet ${erwartet}, ist ${ist}${karte && rest ? ', Zaehler oder Filter sichtbar' : ''}`}`);
		await page.close();
	}
	const oeffne = async (eingabe) => {
		const page = await browser.newPage();
		await page.goto(`http://127.0.0.1:${server.address().port}/`);
		await page.click('site-search button');
		await page.locator('site-search pagefind-input input').fill(eingabe);
		return page;
	};
	for (const [eingabe, wort] of VORSCHLAEGE) {
		const page = await oeffne(eingabe);
		await page.waitForTimeout(1500);
		const woerter = await page.locator('#gs-woerter button').allTextContents();
		const ok = wort ? woerter.includes(wort) : woerter.length === 0;
		if (!ok) fehler++;
		console.log(`${ok ? 'ok    ' : 'FEHLER'} Vorschlag ${eingabe.padEnd(18)} ${ok ? '' : `erwartet ${wort || 'nichts'}, ist ${woerter}`}`);
		await page.close();
	}
	// Ein Klick auf den Vorschlag sucht danach, und der Dialog bleibt offen.
	const page = await oeffne('Passwrt');
	await page.locator('#gs-woerter button', { hasText: 'Passwort' }).first().click();
	await page.waitForTimeout(1500);
	const feld = await page.locator('site-search pagefind-input input').inputValue();
	const offen = await page.locator('site-search dialog[open]').count();
	if (feld !== 'Passwort' || !offen) fehler++;
	console.log(`${feld === 'Passwort' && offen ? 'ok    ' : 'FEHLER'} Klick auf Vorschlag ${feld} ${offen}`);
	await page.close();
	// Tastatur: Enter oeffnet die Direktantwort, Pfeil nach unten setzt den Fokus darauf.
	for (const [eingabe, ziel] of [['BES.7.4.12', '/grundschutzpp/bes/#BES.7.4.12'], ['OPS.1.1.5', '/vergleich/ops-1-1-5/']]) {
		for (const taste of ['Enter', 'ArrowDown']) {
			const seite = await oeffne(eingabe);
			await seite.locator('site-search .gs-direct > li:visible').waitFor();
			await seite.keyboard.press(taste);
			await seite.waitForTimeout(1000);
			const ist = taste === 'Enter' ? seite.url().replace(/^https?:\/\/[^/]+/, '') : await seite.evaluate(() => document.activeElement.getAttribute('href'));
			if (ist !== ziel) fehler++;
			console.log(`${ist === ziel ? 'ok    ' : 'FEHLER'} ${taste} bei ${eingabe} ${ist === ziel ? '' : ist}`);
			await seite.close();
		}
	}
	// Nach "esc" oder "Loeschen" bleibt keine alte Antwort stehen, und Enter fuehrt nirgends hin.
	for (const weg of ['Escape', 'Löschen']) {
		for (const eingabe of ['BES.7.4.12', 'OPS.1.1.5', 'Passwrt']) {
			const seite = await oeffne(eingabe);
			await seite.waitForTimeout(1500);
			if (weg === 'Escape') await seite.keyboard.press('Escape');
			else await seite.locator('site-search .pf-input-clear').click();
			await seite.waitForTimeout(800);
			// "esc" kann den Dialog schliessen: wieder oeffnen, sonst ist zwangslaeufig nichts sichtbar.
			if (!(await seite.locator('site-search dialog[open]').count())) await seite.click('site-search button');
			const rest = await seite.locator('site-search .gs-direct > li:visible, #gs-woerter button:visible').count();
			if (rest) fehler++;
			console.log(`${rest ? 'FEHLER' : 'ok    '} ${weg} nach ${eingabe}`);
			await seite.close();
		}
	}
	// Jedes Ziel eines Synonyms steht auf den Seiten, sonst fuehrt der Vorschlag ins Leere.
	const liste = fs.readFileSync(path.join(dist, 'suche/woerter.json'), 'utf8').toLowerCase();
	const quelle = fs.readFileSync(path.join(__dirname, '../../src/lib/vorschlaege.ts'), 'utf8');
	const ziele = [...quelle.split('SYNONYME')[1].split('};')[0].matchAll(/: '([^']+)'/g)].map((m) => m[1]);
	const fehlend = ziele.flatMap((z) => z.split(' ')).filter((w) => !liste.includes(`"${w.toLowerCase()}`));
	if (!ziele.length || fehlend.length) fehler++;
	console.log(`${ziele.length && !fehlend.length ? 'ok    ' : 'FEHLER'} Synonymziele auf den Seiten ${fehlend}`);
	await browser.close();
	server.close();
	console.log(`${fehler} Fehler`);
	process.exit(fehler ? 1 : 0);
})();

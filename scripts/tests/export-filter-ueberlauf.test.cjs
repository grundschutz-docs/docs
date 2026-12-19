// Die Filter der Exportseite laufen bei keiner Fensterbreite über: kein Text ragt aus seinem Eintrag, kein Eintrag
// überlappt einen anderen. Dazu: die feste Leiste unten belegt höchstens 12 % (Desktop) und 20 % (Handy) des Fensters.
//
// Fehler (gemeldet 2026-12-19): "Sicherheitsvorfallsbehandlung" ist ein Wort, das länger ist als eine Spalte. Bei drei
// Spalten lief es in die Nachbarspalte, ebenso "Beschaffungsmanagement" bei 1480 px. Davor rutschten die Zahlen an den
// rechten Rand, sobald ein Name umbrach.
//
// Prüft je Breite von 320 bis 2560 px (Schritt 40), mit aufgeklappten Listen: Text jedes Eintrags innerhalb des
// Eintrags, keine zwei Einträge überlappen, in den Spaltenlisten ein Eintrag je Zeile, die Zahl direkt hinter dem Namen.
// Gegenproben: mit der Zahl am rechten Rand muss die Prüfung der Zahl anschlagen, und mit zurückgenommener Korrektur
// (feste Mindestbreite der Namensspalte, kein Umbruch langer Wörter) muss ein Überlauf gefunden werden.
//
// Aufruf: NODE_PATH=<ordner mit playwright> node scripts/tests/export-filter-ueberlauf.test.cjs [dist]
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };
// Zweite Gegenprobe: die Zahl absichtlich an den rechten Rand geschoben, wie vor der Korrektur.
const ZAHL_AM_RAND = '.export-options label>span:last-child{display:flex!important;justify-content:space-between!important;flex:1!important}';
const OHNE_KORREKTUR = '.export-options label.export-praktik{grid-template-columns:auto 2.6rem 1fr!important}.export-praktik>span:last-child{overflow-wrap:normal!important;hyphens:manual!important}';

function serve() {
	const server = http.createServer((req, res) => {
		let file = path.join(dist, decodeURIComponent(new URL(req.url, 'http://x').pathname));
		if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
		if (!fs.existsSync(file)) return void res.writeHead(404).end();
		res.writeHead(200, { 'content-type': TYPES[path.extname(file)] ?? 'application/octet-stream' }).end(fs.readFileSync(file));
	});
	return new Promise((resolve) => server.listen(0, () => resolve(server)));
}

async function messen(page) {
	const funde = [];
	for (let w = 320; w <= 2560; w += 40) {
		await page.setViewportSize({ width: w, height: 900 });
		const r = await page.evaluate(() => {
			// Zugeklappte Listen haben keine Größe und würden nichts prüfen: aufklappen.
			for (const d of document.querySelectorAll('.export-form details')) d.open = true;
			const ls = [...document.querySelectorAll('.export-options label')];
			const raus = [];
			// In den Spaltenlisten: ein Eintrag je Zeile, also nie zwei nebeneinander in derselben Spalte.
			for (const liste of document.querySelectorAll('.export-options-wide')) {
				const kinder = [...liste.children].map((e) => e.getBoundingClientRect());
				const breite = parseFloat(getComputedStyle(liste).columnWidth) || 0;
				for (let i = 1; i < kinder.length; i++)
					if (Math.abs(kinder[i].top - kinder[i - 1].top) < 2 && kinder[i].left - kinder[i - 1].left < breite * 0.9)
						raus.push(`zwei Einträge in einer Zeile: ${liste.children[i - 1].textContent.trim().slice(0, 20)} / ${liste.children[i].textContent.trim().slice(0, 20)}`);
			}
			// Die Zahl steht direkt hinter dem Namen: in derselben Zeile höchstens ein Leerzeichen dahinter, sonst am
			// Anfang der nächsten Zeile.
			for (const z of document.querySelectorAll('.export-options .export-count')) {
				const vor = z.previousSibling;
				if (!vor) continue;
				const rg = document.createRange();
				rg.selectNodeContents(vor);
				const teile = [...rg.getClientRects()];
				const ende = teile[teile.length - 1];
				const zr = z.getBoundingClientRect();
				if (ende && Math.abs(ende.top - zr.top) < 4 && zr.left - ende.right > 12)
					raus.push(`Zahl weit vom Namen: ${z.parentElement.textContent.trim().slice(0, 32)} (${Math.round(zr.left - ende.right)} px)`);
			}
			for (const l of ls) {
				const lr = l.getBoundingClientRect();
				const rg = document.createRange();
				rg.selectNodeContents(l);
				if (rg.getBoundingClientRect().right > lr.right + 0.5) raus.push(`Text ragt hinaus: ${l.textContent.trim().slice(0, 32)}`);
				const zahl = l.querySelector('.export-count');
				if (zahl && zahl.getBoundingClientRect().right > lr.right + 0.5) raus.push(`Zahl außerhalb: ${l.textContent.trim().slice(0, 32)}`);
			}
			for (let i = 0; i < ls.length; i++)
				for (let j = i + 1; j < ls.length; j++) {
					const a = ls[i].getBoundingClientRect();
					const c = ls[j].getBoundingClientRect();
					if (Math.min(a.right, c.right) - Math.max(a.left, c.left) > 0.5 && Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top) > 0.5)
						raus.push(`Überlappung: ${ls[i].textContent.trim().slice(0, 20)} / ${ls[j].textContent.trim().slice(0, 20)}`);
				}
			return { anzahl: ls.length, raus };
		});
		if (r.anzahl < 20) funde.push(`${w} px: nur ${r.anzahl} Einträge gefunden (Test leer?)`);
		for (const x of r.raus) funde.push(`${w} px: ${x}`);
	}
	return funde;
}

(async () => {
	const server = await serve();
	const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
	let fehler = 0;
	try {
		const page = await browser.newPage();
		await page.goto(`http://localhost:${server.address().port}/export/`, { waitUntil: 'networkidle' });
		const funde = await messen(page);
		for (const f of funde.slice(0, 15)) console.log(`FEHLER ${f}`);
		if (funde.length) fehler++;
		else console.log('ok     kein Überlauf und keine Überlappung von 320 bis 2560 px');

		// Die Leiste unten klebt am Fensterrand und darf nur einen kleinen Teil davon belegen (vorher 294 px von 900,
		// auf dem Handy 468 von 844). Gemessen mit einer Auswahl, also dem längsten Zählertext.
		const leiste = await browser.newPage();
		await leiste.goto(`http://localhost:${server.address().port}/export/?praktik=KONF`, { waitUntil: 'networkidle' });
		for (const [w, h, grenze] of [[1400, 900, 0.12], [390, 844, 0.2]]) {
			await leiste.setViewportSize({ width: w, height: h });
			await leiste.evaluate(() => window.scrollTo(0, 400));
			const hoch = await leiste.evaluate(() => document.querySelector('.export-result').getBoundingClientRect().height);
			if (hoch > h * grenze) {
				console.log(`FEHLER Leiste bei ${w}x${h}: ${Math.round(hoch)} px, mehr als ${grenze * 100} % des Fensters`);
				fehler++;
			} else console.log(`ok     Leiste bei ${w}x${h}: ${Math.round(hoch)} px (Grenze ${grenze * 100} %)`);
		}
		await leiste.close();

		const rand = await page.addStyleTag({ content: ZAHL_AM_RAND });
		const amRand = (await messen(page)).filter((f) => f.includes('Zahl weit vom Namen'));
		if (amRand.length) console.log(`ok     Gegenprobe Zahl am Rand: ${amRand.length} Funde, z. B. ${amRand[0]}`);
		else {
			console.log('FEHLER Gegenprobe Zahl am Rand findet nichts: die Prüfung der Zahl misst nicht');
			fehler++;
		}
		await rand.evaluate((e) => e.remove());

		await page.addStyleTag({ content: OHNE_KORREKTUR });
		const gegen = await messen(page);
		if (gegen.length) console.log(`ok     Gegenprobe ohne Korrektur findet ${gegen.length} Überläufe, z. B. ${gegen[0]}`);
		else {
			console.log('FEHLER Gegenprobe ohne Korrektur findet nichts: der Test misst nicht, was er soll');
			fehler++;
		}
	} finally {
		await browser.close();
		server.close();
	}
	console.log(fehler ? `${fehler} Fehler` : 'alles in Ordnung');
	process.exit(fehler ? 1 : 0);
})();

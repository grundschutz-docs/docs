// Zugaenglichkeit: axe-core gegen einen fertigen Build, helles und dunkles Theme, Desktop- und Handy-Breite.
//
// Geprueft werden die WCAG-Regeln 2.0/2.1/2.2 A und AA (dazu gehoert der Farbkontrast, den
// CONTRIBUTING.md verlangt) und die "best-practice"-Regeln (Landmarks, Skip-Link). Ausser den
// Startzustaenden prueft der Test zwei Zustaende nach Interaktion: das Ergebnis des ID-Checks und
// den geoeffneten Suchdialog; dort sitzt neu eingeblendeter Inhalt, den ein Startzustand nie zeigt.
//
// Aufruf:
//   NODE_PATH=<ordner mit playwright und axe-core>/node_modules node scripts/tests/a11y.test.cjs [dist]
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const dist = path.resolve(process.argv[2] ?? 'dist');
const axeSource = fs.readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');

// Alle einzeln angelegten Seiten und je Ordner gleich gebauter Seiten (Befunde, Bausteine, ...) die Uebersicht
// und mindestens eine Einzelseite. test_a11y_seiten.py meldet, wenn hier eine fehlt oder doppelt steht.
const PAGES = [
	'/', '/en/', '/export/', '/methodik/', '/methodik/erhebung-und-planung/', '/methodik/anforderungsanalyse/', '/methodik/realisierung/', '/methodik/risikobetrachtung/', '/methodik/geschaeftsprozesse/', '/methodik/beispiel/', '/methodik/glossar/', '/methodik/spickzettel/', '/methodik/zeichnungen/', '/methodik/nichterfuellung/', '/methodik/ueberwachung-und-verbesserung/', '/en/methodik/', '/daten/rag/', '/en/daten/rag/', '/daten/', '/en/daten/', '/en/daten/catalog/', '/ueber/', '/aenderungen/', '/neu/', '/en/neu/',
	'/rollen/geschaeftsfuehrung/', '/rollen/isb/', '/rollen/devs/',
	'/grundschutzpp/zeitplan/', '/grundschutzpp/stm/', '/grundschutzpp/gc/', '/grundschutzpp/konf/', '/grundschutzpp/themen/',
	'/zielobjekte/', '/zielobjekte/webserver/', '/dokumente/', '/dokumente/detektionskonzept/',
	'/vergleich/', '/vergleich/sys-1-1/', '/vergleich/isms-1/', '/befunde/', '/befunde/mapping-datei-ist-entwurf/',
	'/en/operating-in-germany/', '/impressum/', '/404.html', '/en/404/', '/en/befunde/',
	'/id-check/', '/gefaehrdungen/', '/grundschutzpp/', '/gefaehrdungen/g-0-18/', '/grenzen/', '/datenschutz/', '/barrierefreiheit/',
	'/schulung-und-pruefung/', '/en/schulung-und-pruefung/', '/en/ueber/', '/en/grenzen/', '/en/datenschutz/', '/en/impressum/', '/en/grundschutzpp/zeitplan/',
	'/was-fehlt-dir/', '/en/was-fehlt-dir/', '/suche/', '/daten/catalog/',
];
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'];
const VARIANTS = [
	['light', { width: 1280, height: 900 }],
	['dark', { width: 1280, height: 900 }],
	['light', { width: 390, height: 844 }],
	['dark', { width: 390, height: 844 }],
];
// Zustaende nach Interaktion: Name, Seite, Schritte bis der Inhalt sichtbar ist.
const STATES = [
	['ID-Check-Ergebnis', '/id-check/', async (page) => {
		await page.fill('#idc-ids', 'GC.1.1\nBES.7.4.12\nGIBT.ES.NICHT');
		await page.fill('#idc-seit', '2026-01-01');
		await page.click('.idc-form button[type="submit"]');
		await page.waitForFunction(() => document.querySelector('#idc-ergebnis')?.textContent.trim().length > 0);
	}],
	['Suchseite mit Treffern, Gruppe und Erläuterung', '/suche/', async (page) => {
		await page.fill('#su-q', 'Datensicherung');
		await page.waitForSelector('.su-treffer');
		await page.click('.su-erl summary').catch(() => {});
		await page.click('.su-ganz summary');
	}],
	['Suchseite mit Filter ohne Treffer', '/suche/?q=Krypto&pflicht=MUSS', async (page) => {
		await page.waitForSelector('.su-summe:not(:empty)');
	}],
	['Exportseite mit geöffnetem Menü "Weitere"', '/export/?praktik=KONF', async (page) => {
		await page.waitForSelector('#export-xlsx:not([disabled])');
		await page.click('.export-mehr summary');
		await page.waitForSelector('.export-mehr[open] .export-mehr-liste');
	}],
	// Den Knopf gibt es nur unter 50rem; am Desktop ist der Zustand die Startseite selbst.
	['Handy-Menü', '/', async (page) => {
		const knopf = page.locator('.handy-menue summary');
		if (await knopf.isVisible()) {
			await knopf.click();
			await page.waitForSelector('.handy-menue[open] .handy-menue-inhalt');
		}
	}],
	['Suchdialog', '/', async (page) => {
		await page.click('site-search button');
		await page.waitForSelector('site-search dialog[open]');
	}],
	['Suche mit Wortvorschlag', '/', async (page) => {
		await page.click('site-search button');
		await page.fill('site-search pagefind-input input', 'Passwrt');
		await page.waitForSelector('#gs-woerter button');
	}],
	['Suche mit Anforderungs-ID', '/', async (page) => {
		await page.click('site-search button');
		await page.fill('site-search pagefind-input input', 'GC.5.1.1');
		await page.waitForSelector('#gs-id li:not([hidden])');
	}],
];
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'application/javascript', '.svg': 'image/svg+xml', '.json': 'application/json', '.woff2': 'font/woff2' };

function serve() {
	const server = http.createServer((req, res) => {
		let file = path.join(dist, decodeURIComponent(new URL(req.url, 'http://x').pathname));
		if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
		if (!fs.existsSync(file)) return void res.writeHead(404).end();
		res.writeHead(200, { 'content-type': TYPES[path.extname(file)] ?? 'application/octet-stream' }).end(fs.readFileSync(file));
	});
	return new Promise((resolve) => server.listen(0, () => resolve(server)));
}

const problems = [];
let checked = 0;

async function pruefe(page, wo) {
	await page.evaluate(axeSource);
	const result = await page.evaluate((tags) => axe.run(document, { runOnly: { type: 'tag', values: tags } }), TAGS);
	checked += 1;
	for (const v of result.violations) {
		problems.push(`${wo}: ${v.id} [${v.impact}] x${v.nodes.length}, z. B. ${v.nodes[0].target.join(' ')}`);
	}
}

// Desktop und Handy-Breite: auf dem Handy laufen Tabellen ueber und werden scrollbar.
async function pruefeVariante(browser, port, [theme, viewport]) {
	const name = `${theme}/${viewport.width}`;
	const context = await browser.newContext({ viewport, colorScheme: theme });
	const page = await context.newPage();
	for (const url of PAGES) {
		const res = await page.goto(`http://localhost:${port}${url}`);
		if (!res || (res.status() !== 200 && url !== '/404.html')) {
			problems.push(`${name} ${url}: Seite nicht erreichbar (${res?.status()})`);
			continue;
		}
		await page.waitForLoadState('networkidle');
		await pruefe(page, `${name} ${url}`);
	}
	for (const [zustand, url, schritte] of STATES) {
		await page.goto(`http://localhost:${port}${url}`);
		await page.waitForLoadState('networkidle');
		await schritte(page);
		await pruefe(page, `${name} Zustand ${zustand}`);
	}
	await context.close();
}

(async () => {
	const server = await serve();
	const browser = await chromium.launch();
	try {
		// Die vier Varianten laufen gleichzeitig, jede in einem eigenen Browserkontext: nacheinander brauchte der
		// Lauf fast sechs Minuten. Kein zweiter CI-Job, weil der Name "browser (accessibility)" eine Pflichtpruefung ist.
		await Promise.all(VARIANTS.map((variante) => pruefeVariante(browser, server.address().port, variante)));
	} finally {
		await browser.close();
		server.close();
	}
	console.log(`${checked} Pruefungen (${PAGES.length} Seiten + ${STATES.length} Zustaende, je ${VARIANTS.length} Varianten)`);
	for (const p of problems) console.log(`FEHLER ${p}`);
	if (!problems.length) console.log('ok     keine WCAG-Verstoesse');
	process.exit(problems.length || checked !== (PAGES.length + STATES.length) * VARIANTS.length ? 1 : 0);
})();

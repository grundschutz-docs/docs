// Die Suche der Suchseite (src/lib/suche.ts, ADR 0020) gegen die Fälle in suchseite-faelle.json, dazu Regeln, die
// für jeden Stand des echten Katalogs gelten müssen, und Gegenproben.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { test } from 'node:test';
import { isDeepStrictEqual } from 'node:util';
import { indexieren, erlaeuterungenSetzen, suchen, stellen, istNachfolger } from '../../src/lib/suche.ts';

const { katalog, faelle } = JSON.parse(fs.readFileSync(new URL('./suchseite-faelle.json', import.meta.url), 'utf8'));

/** Die Antwort in der Form der Fälle, damit Fall und Ergebnis direkt vergleichbar sind. */
function form(index, q) {
	const r = suchen(index, q);
	const out = { art: r.art };
	if (r.art === 'zu-kurz') out.wort = r.wort;
	if (r.art === 'zu-viele') out.anzahl = r.anzahl;
	if ('treffer' in r) out.treffer = r.treffer.map((t) => t.a.id);
	if (r.art === 'woerter') {
		out.ganz = r.treffer.filter((t) => t.ganz).map((t) => t.a.id);
		out.gruppen = r.gruppen.map((g) => g.g.id);
		out.nur_erlaeuterung = r.nurErlaeuterung.map((t) => t.a.id);
	}
	return out;
}
const erwartet = (f) => Object.fromEntries(Object.entries(f).filter(([k]) => k !== 'was' && k !== 'q'));

test('alle Fälle der Datei', () => {
	const index = indexieren(katalog);
	for (const f of faelle) assert.deepEqual(form(index, f.q), erwartet(f), `${f.was} (${JSON.stringify(f.q)})`);
});

test('Gegenprobe: ohne Gruppentitel fallen die Treffer über die Gruppe weg', () => {
	const ohne = { ...katalog, gruppen: katalog.gruppen.map((g) => ({ ...g, titel: 'x' })) };
	const f = faelle.find((x) => x.q === 'datensicherung');
	assert.notDeepEqual(form(indexieren(ohne), f.q), erwartet(f));
	assert.deepEqual(form(indexieren(ohne), f.q).treffer, ['BES.5.13']);
});

// Gegenproben: Jeder dieser absichtlichen Fehler in suche.ts muss mindestens einen Fall der Datei brechen. Sonst
// legen die Fälle die Regel nicht fest. Die Fehler werden in eine Kopie geschrieben, suche.ts bleibt unberührt.
const QUELLE = fs.readFileSync(new URL('../../src/lib/suche.ts', import.meta.url), 'utf8');
const MUTATIONEN = [
	['ganze Wörter nicht zuerst', 'Number(y.ganz) - Number(x.ganz) || ', ''],
	['Titel zählt wie Text', 'punkte += (t ? 10 : 0)', 'punkte += (t ? 1 : 0)'],
	['Schlagworte zählen', 'punkte += (t ? 10 : 0) + (x ? 1 : 0);', 'punkte += (t ? 10 : 0) + (x ? 1 : 0) + (s ? 5 : 0);'],
	['Gruppe zählt', 'punkte += (t ? 10 : 0) + (x ? 1 : 0);', 'punkte += (t ? 10 : 0) + (x ? 1 : 0) + (g ? 1 : 0);'],
	['Gruppe nicht durchsucht', 'const g = enthaelt(e.gruppe, w);', 'const g = false;'],
	['Schlagworte nicht durchsucht', 'const s = enthaelt(e.tags, w);', 'const s = false;'],
	['nur eine Richtung ß/ss', 'f[0].includes(w[0]) || f[1].includes(w[0]) || f[1].includes(w[1])', 'f[0].includes(w[0]) || f[1].includes(w[0])'],
	['keine umgeschriebene Form', 'f[0].includes(w[0]) || f[1].includes(w[0]) || f[1].includes(w[1])', 'f[0].includes(w[0])'],
	['ganzes Wort nur gefaltet', 'return folge(eigene[0], t0) || folge(eigene[1], t0) || folge(eigene[1], t1);', 'return folge(eigene[0], t0);'],
	['ph immer zu f', 'const PH = /ph(?=[aeiouyrl])/g;', 'const PH = /ph/g;'],
	['ph nie zu f', 'const PH = /ph(?=[aeiouyrl])/g;', 'const PH = /(?!)/g;'],
	['ID ohne Grenze', "e.a.id.startsWith(gross + '.')", 'e.a.id.startsWith(gross)'],
	['alte ID ohne Grenze', 'return v.startsWith(a) && /^($|[.\\- (])/.test(v.slice(a.length));', 'return v.startsWith(a);'],
	['Kürzel nie als Praktik', 'if (index.praktiken.has(kuerzel) && (q === kuerzel || [...q].length < MIN_LAENGE)) {', 'if (false) {'],
	['Kürzel immer als Praktik', '&& (q === kuerzel || [...q].length < MIN_LAENGE)) {', ') {'],
	// Ohne Gegenprobe: "Kürzel ohne Grenze" (startsWith(kuerzel) statt kuerzel + '.'). Kein Kürzel im Testkatalog und
	// keins im echten Katalog (Stand 2026-12-20) ist der Anfang eines anderen; die Grenze ist Vorsorge wie bei "ID ohne Grenze".
	['ID ohne Praktik-Prüfung', "&& index.praktiken.has(id.split('.')[0].toUpperCase())", ''],
	['keine Trenner in IDs', ".replace(/^([a-z]{2,5})[\\s_-]+(?=\\d)/i, '$1.')", ''],
	['UUID mit Groß und klein', 'const u = q.toLowerCase();', 'const u = q;'],
	['keine Mindestlänge', 'if ([...w].length < MIN_LAENGE) return { zuKurz: w };', ''],
	['Länge in UTF-16', 'if ([...w].length < MIN_LAENGE)', 'if (w.length < MIN_LAENGE)'],
	['höchstens neun Wörter', 'export const MAX_WOERTER = 10;', 'export const MAX_WOERTER = 9;'],
	['doppelte Wörter zählen', 'if (woerter.includes(w) || !falten(w)) continue;', 'if (!falten(w)) continue;'],
	['leere Wörter zählen', 'if (woerter.includes(w) || !falten(w)) continue;', 'if (woerter.includes(w)) continue;'],
	['Erläuterung ungeprüft', 'else alleMitErl = false;', ''],
	['gemischte Treffer fallen weg', '} else if (alleMitErl) {', '} else if (alleMitErl && felder.size === 1) {'],
	['Gruppen ohne Anforderungen', '.filter((x) => x.anzahl > 0);', ';'],
];

test('Gegenproben: jeder absichtliche Fehler bricht mindestens einen Fall', async () => {
	const os = await import('node:os');
	const path = await import('node:path');
	const ordner = fs.mkdtempSync(path.join(os.tmpdir(), 'suche-mut-'));
	try {
		for (const [name, alt, neu] of MUTATIONEN) {
			assert.ok(QUELLE.includes(alt), `Gegenprobe "${name}": Stelle nicht gefunden, die Gegenprobe prüft nichts mehr`);
			const datei = path.join(ordner, `m${MUTATIONEN.findIndex((m) => m[0] === name)}.ts`);
			fs.writeFileSync(datei, QUELLE.replace(alt, neu));
			const m = await import(datei);
			const index = m.indexieren(katalog);
			const formM = (q) => {
				const r = m.suchen(index, q);
				const out = { art: r.art };
				if (r.art === 'zu-kurz') out.wort = r.wort;
				if (r.art === 'zu-viele') out.anzahl = r.anzahl;
				if ('treffer' in r) out.treffer = r.treffer.map((t) => t.a.id);
				if (r.art === 'woerter') {
					out.ganz = r.treffer.filter((t) => t.ganz).map((t) => t.a.id);
					out.gruppen = r.gruppen.map((g) => g.g.id);
					out.nur_erlaeuterung = r.nurErlaeuterung.map((t) => t.a.id);
				}
				return out;
			};
			const gebrochen = faelle.filter((f) => !isDeepStrictEqual(formM(f.q), erwartet(f)));
			assert.ok(gebrochen.length > 0, `Gegenprobe "${name}" bricht keinen Fall: die Regel ist nicht festgelegt`);
		}
	} finally {
		fs.rmSync(ordner, { recursive: true, force: true });
	}
});

test('Gegenprobe: zählten Schlagworte, stünde KONF.2.1 nicht mehr in Katalogreihenfolge', () => {
	// KONF.2.1 hat "Kryptographie" als Schlagwort, KONF.2.2 nicht. Wird KONF.2.2 im Katalog vorgezogen, muss es
	// auch vorn stehen: die Reihenfolge kommt aus dem Katalog, nicht aus dem Schlagwort.
	const getauscht = { ...katalog, anforderungen: [katalog.anforderungen[4], ...katalog.anforderungen.filter((_, i) => i !== 4)] };
	assert.deepEqual(form(indexieren(getauscht), 'kryptographie').treffer, ['KONF.2.2', 'KONF.2.1']);
});

test('Erläuterungen nachgeladen: vorher nichts "nur in der Erläuterung", danach wie im Fall', () => {
	const ohne = { ...katalog, anforderungen: katalog.anforderungen.map((a) => ({ ...a, erlaeuterung: '' })) };
	const index = indexieren(ohne);
	assert.deepEqual(form(index, 'backup').nur_erlaeuterung, []);
	erlaeuterungenSetzen(index, Object.fromEntries(katalog.anforderungen.map((a) => [a.uuid, a.erlaeuterung])));
	assert.deepEqual(form(index, 'backup').nur_erlaeuterung, ['NOT.4.2']);
	assert.equal(suchen(index, 'backup').nurErlaeuterung[0].a.erlaeuterung, katalog.anforderungen[1].erlaeuterung);
});

test('Markierung: im Original, auch bei ausgeschriebenem Umlaut und ß', () => {
	const t = 'Die Verschlüsselung der Maßnahmen';
	const s = (q) => stellen(t, [q]).map(([a, b]) => t.slice(a, b));
	assert.deepEqual(s('verschluesselung'), ['Verschlüsselung']);
	assert.deepEqual(s('schlüssel'), ['schlüssel']);
	assert.deepEqual(s('massnahmen'), ['Maßnahmen']);
	assert.deepEqual(s('gibtsnicht'), []);
	const k = 'Kryptographische Verfahren, kein PHP';
	assert.deepEqual(stellen(k, ['kryptografisch']).map(([a, b]) => k.slice(a, b)), ['Kryptographisch']);
	assert.deepEqual(stellen(k, ['fp']).map(([a, b]) => k.slice(a, b)), []);
	// Fundstelle endet auf "ph": das h gehört zur Markierung.
	assert.deepEqual(stellen(k, ['kryptograf']).map(([a, b]) => k.slice(a, b)), ['Kryptograph']);
});

test('alte ID: Grenze nach der ID', () => {
	assert.ok(istNachfolger('CON.1.A2-UA.1 (Teilbereich von)', 'con.1'));
	assert.ok(istNachfolger('CON.1', 'CON.1'));
	assert.ok(!istNachfolger('CON.10.A7-UA.1 (überschneidet sich mit)', 'CON.1'));
});

// Regeln für den echten Katalog: ohne feste Zahlen, damit sie jeden BSI-Stand überstehen.
const echt = new URL('../../public/downloads/grundschutzpp-katalog.json', import.meta.url);
test('echter Katalog: Regeln der Reihenfolge gelten für typische Suchen', { skip: !fs.existsSync(echt) }, (t) => {
	const k = JSON.parse(fs.readFileSync(echt, 'utf8'));
	const daten = {
		stand: k.stand,
		praktiken: k.praktiken,
		gruppen: k.gruppen,
		anforderungen: k.anforderungen.map((a) => ({ gruppe_id: '', tags: [], erlaeuterung: '', vorgaenger: [], zielobjekte: [], dokument: '', ...a })),
	};
	const index = indexieren(daten);
	const nr = new Map(daten.anforderungen.map((a, i) => [a.id, i]));
	for (const q of ['verschlüsselung', 'datensicherung', 'schwachstellen', 'passwort', 'penetrationstest', 'protokollierung', 'cloud']) {
		const r = suchen(index, q);
		assert.equal(r.art, 'woerter', q);
		assert.ok(r.treffer.length > 0, `${q}: keine Treffer`);
		// ganze Wörter zuerst
		const ersterTeil = r.treffer.findIndex((t) => !t.ganz);
		if (ersterTeil >= 0) assert.ok(r.treffer.slice(ersterTeil).every((t) => !t.ganz), `${q}: ganzes Wort nach Wortstück`);
		// Treffer ohne Wort im eigenen Titel oder Text stehen hinten und in Katalogreihenfolge
		const nurGruppe = r.treffer.filter((t) => t.punkte === 0 && !t.ganz).map((t) => nr.get(t.a.id));
		assert.deepEqual(nurGruppe, [...nurGruppe].sort((a, b) => a - b), `${q}: Gruppentreffer nicht in Katalogreihenfolge`);
		// kein Treffer zweimal, keiner zugleich in der Erläuterungsliste
		const ids = r.treffer.map((t) => t.a.id);
		assert.equal(new Set(ids).size, ids.length, q);
		assert.ok(r.nurErlaeuterung.every((t) => !ids.includes(t.a.id)), q);
	}
	// Das Beispiel aus der Begründung: die eigene Anforderung vor der Gruppe gleichen Namens.
	const ds = suchen(index, 'datensicherung').treffer.map((t) => t.a.id);
	const bes = ds.indexOf('BES.5.13');
	const not4 = ds.findIndex((id) => id.startsWith('NOT.4.') && !suchen(index, 'datensicherung').treffer.find((t) => t.a.id === id).punkte);
	if (bes >= 0 && not4 >= 0) assert.ok(bes < not4, 'BES.5.13 vor den reinen Gruppentreffern von NOT.4');
	else t.diagnostic('BES.5.13 oder ein reiner Gruppentreffer von NOT.4 fehlt in diesem Stand: Beispiel nicht prüfbar');
});

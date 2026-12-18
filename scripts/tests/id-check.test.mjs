// Prüft die Regeln des ID-Checks (src/lib/id-check.ts): IDs finden, Daten lesen, je Zeile ab dem eigenen Datum prüfen.
// Aufruf: node --experimental-strip-types --test scripts/tests/id-check.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { parseIds, parseDatum, parseEingabe, pruefe, letzteAenderung, aenderungenDerAnforderung, beschreibeEingabe } from '../../src/lib/id-check.ts';

const daten = {
	stand: { commit: 'x', veroeffentlicht: '2026-10-30T09:59:42Z' },
	beginn: '2026-07-27',
	ids: ['GC.1.1', 'BES.7.4.12', 'DLS.1.1.1'],
	aenderungen: {
		'BES.7.4.12': [
			{ datum: '2026-08-20', commit: 'aaaaaaa', titel: 'T', praktik: 'BES', felder: ['Titel'] },
			{ datum: '2026-10-30', commit: 'bbbbbbb', titel: 'T', praktik: 'BES', felder: ['Erläuterung'] },
		],
	},
	neu: {},
	entfernt: { 'OLD.1.1': [{ datum: '2026-09-03', commit: 'ccccccc' }] },
};

test('IDs werden im Text gefunden, ohne Doppelte, in Großschreibung', () => {
	assert.deepEqual(parseIds('bes.7.4.12, GC.1.1;\nBES.7.4.12 Text 1.2'), ['BES.7.4.12', 'GC.1.1']);
});

test('Datum: ISO und deutsch, ungültige Angaben werden abgelehnt', () => {
	assert.equal(parseDatum('2026-08-01'), '2026-08-01');
	assert.equal(parseDatum('01.08.2026'), '2026-08-01');
	assert.equal(parseDatum('1.8.26'), '2026-08-01');
	assert.equal(parseDatum('8/1/2026'), undefined);
	assert.equal(parseDatum('31.02.2026'), undefined);
	assert.equal(parseDatum(''), undefined);
});

test('Tabelle mit ID und "Bewertet am": Datum je Zeile, frühestes bei Duplikaten', () => {
	const csv = '﻿ID;Titel;Umsetzungsstatus;Bewertet am;Bemerkung\r\nBES.7.4.12;x;Erfüllt;01.09.2026;\r\nGC.1.1;y;;;\r\nBES.7.4.12;x;;15.08.2026;\r\nDLS.1.1.1;z;;kaputt;';
	const e = parseEingabe(csv);
	assert.equal(e.mitDatum, true);
	assert.equal(e.ungueltigeDaten, 1);
	assert.deepEqual(e.eintraege, [
		{ id: 'BES.7.4.12', seit: '2026-08-15' },
		{ id: 'GC.1.1', seit: undefined },
		{ id: 'DLS.1.1.1', seit: undefined },
	]);
});

test('Ohne Spalte "Bewertet am" werden die IDs gesucht und gemeinsam geprüft', () => {
	const e = parseEingabe('ID;Status\nGC.1.1;ok\nBES.7.4.12;offen');
	assert.equal(e.mitDatum, false);
	assert.deepEqual(e.eintraege.map((x) => x.id), ['GC.1.1', 'BES.7.4.12']);
});

test('Prüfung: eigenes Datum je Zeile, sonst das allgemeine; Datum zählt einschließlich', () => {
	const r = pruefe(daten, [{ id: 'BES.7.4.12', seit: '2026-09-01' }, { id: 'BES.7.4.12', seit: '2026-10-30' }, { id: 'BES.7.4.12', seit: '2026-10-31' }, 'GC.1.1', 'NOPE.1.1', 'OLD.1.1'], '2026-07-27');
	assert.deepEqual(r.map((x) => x.art), ['geaendert', 'geaendert', 'unveraendert', 'unveraendert', 'unbekannt', 'entfernt']);
	assert.equal(r[0].aenderungen.length, 1);
	assert.equal(r[0].eigenesDatum, true);
	assert.equal(r[3].eigenesDatum, false);
});

test('Jüngste Änderung einer Anforderung', () => {
	assert.equal(letzteAenderung(daten, 'BES.7.4.12').datum, '2026-10-30');
	assert.equal(letzteAenderung(daten, 'GC.1.1'), undefined);
});

test('Beschreibung der erkannten Eingabe', () => {
	assert.equal(beschreibeEingabe(parseEingabe('')), 'Noch keine Anforderungs-IDs erkannt.');
	assert.equal(beschreibeEingabe(parseEingabe('GC.1.1')), '1 ID erkannt, alle werden ab dem Datum oben geprüft.');
	const csv = 'ID;Bewertet am\nGC.1.1;01.08.2026\nBES.7.4.12;\nDLS.1.1.1;kaputt';
	assert.equal(
		beschreibeEingabe(parseEingabe(csv)),
		'3 IDs erkannt, 1 mit eigenem Datum aus „Bewertet am“, 2 ohne (sie werden ab dem Datum oben geprüft). 1 Datum ist nicht lesbar.',
	);
});

test('CSV wie Excel sie schreibt: Felder mit Trennzeichen in Anführungszeichen verschieben keine Spalten', () => {
	const csv = '\uFEFFID;Titel;Zielobjekte;Bewertet am;Bemerkung\r\n' +
		'GC.1.1;"Ein Titel; mit Semikolon";"A; B; C";01.08.2026;ok\r\n' +
		'BES.7.4.12;"Mit ""Anführungszeichen"" und\nZeilenumbruch";"X; Y";2026-09-15;\r\n';
	const e = parseEingabe(csv);
	assert.deepEqual(e.eintraege, [{ id: 'GC.1.1', seit: '2026-08-01' }, { id: 'BES.7.4.12', seit: '2026-09-15' }]);
	assert.equal(e.ungueltigeDaten, 0);
});

test('Trennzeichen Komma und Tabulator werden aus der Kopfzeile erkannt', () => {
	assert.deepEqual(parseEingabe('ID,Bewertet am,Notiz\nGC.1.1,01.08.2026,"a, b"').eintraege, [{ id: 'GC.1.1', seit: '2026-08-01' }]);
	assert.deepEqual(parseEingabe('ID\tBewertet am\nGC.1.1\t01.08.2026').eintraege, [{ id: 'GC.1.1', seit: '2026-08-01' }]);
});

test('Der echte Export dieser Seite wird Zeile für Zeile richtig gelesen', async () => {
	const { readFileSync } = await import('node:fs');
	const csv = readFileSync(new URL('../../public/downloads/grundschutzpp-anforderungen-bes.csv', import.meta.url), 'utf8');
	const e = parseEingabe(csv);
	assert.equal(e.eintraege.length, csv.split('\r\n').filter(Boolean).length - 1);
	assert.equal(e.ungueltigeDaten, 0);
	assert.equal(e.mitDatum, false); // die Spalte "Bewertet am" ist im Export leer
});

// Umnummerierung und Neuvergabe nach dem Muster des Stands vom 23.11.2026: Die Anforderung A trug DET.3.4 und heißt
// danach DET.3.6; DET.3.4 bezeichnet ab demselben Stand die Anforderung B (vorher DET.3.2). Änderungen eines Stands
// stehen im Protokoll unter der neuen ID. ASST.2.3.2.1 wird nur umbenannt, die alte ID ist danach frei.
const mitNeuvergabe = {
	stand: { commit: 'z', veroeffentlicht: '2026-12-08T00:00:00Z' },
	beginn: '2026-07-27',
	ids: ['DET.3.2', 'DET.3.4', 'DET.3.6', 'ASST.2.4.1'],
	aenderungen: {
		'DET.3.4': [
			{ datum: '2026-10-30', commit: 'p1', pos: 1, titel: 'A', praktik: 'DET', felder: ['Erläuterung'] },
			{ datum: '2026-11-23', commit: 'p2', pos: 2, titel: 'B', praktik: 'DET', felder: ['Titel'] },
			{ datum: '2026-12-08', commit: 'p3', pos: 3, titel: 'B', praktik: 'DET', felder: ['Aufwand'] },
		],
		'DET.3.6': [{ datum: '2026-11-23', commit: 'p2', pos: 2, titel: 'A', praktik: 'DET', felder: ['Anforderung'] }],
	},
	neu: { 'DET.3.2': [{ datum: '2026-11-23', commit: 'p2', pos: 2 }] },
	entfernt: {},
	umnummeriert: {
		'DET.3.4': [{ datum: '2026-11-23', commit: 'p2', pos: 2, alt: 'DET.3.4', neu: 'DET.3.6' }],
		'DET.3.2': [{ datum: '2026-11-23', commit: 'p2', pos: 2, alt: 'DET.3.2', neu: 'DET.3.4' }],
		'ASST.2.3.2.1': [{ datum: '2026-11-23', commit: 'p2', pos: 2, alt: 'ASST.2.3.2.1', neu: 'ASST.2.4.1' }],
	},
	umnummeriertZu: {
		'DET.3.6': [{ datum: '2026-11-23', commit: 'p2', pos: 2, alt: 'DET.3.4', neu: 'DET.3.6' }],
		'DET.3.4': [{ datum: '2026-11-23', commit: 'p2', pos: 2, alt: 'DET.3.2', neu: 'DET.3.4' }],
		'ASST.2.4.1': [{ datum: '2026-11-23', commit: 'p2', pos: 2, alt: 'ASST.2.3.2.1', neu: 'ASST.2.4.1' }],
	},
};

test('Bewertet vor der Neuvergabe: der Check folgt der Anforderung, nicht der ID', () => {
	const [r] = pruefe(mitNeuvergabe, [{ id: 'DET.3.4', seit: '2026-10-01' }], '2026-07-27');
	assert.equal(r.art, 'umnummeriert');
	assert.equal(r.jetzt, 'DET.3.6');
	assert.equal(r.idAnders, true);
	// Erläuterung (vor dem Umbenennen, unter DET.3.4) und Anforderung (beim Umbenennen, unter DET.3.6). Titel und
	// Aufwand unter DET.3.4 ab dem 23.11. gehören zu B und dürfen nicht erscheinen.
	assert.deepEqual(r.aenderungen.map((a) => a.felder[0]), ['Erläuterung', 'Anforderung']);
});

test('Bewertet nach der Neuvergabe: die ID bezeichnet B, und nur deren spätere Änderungen zählen', () => {
	const [r] = pruefe(mitNeuvergabe, [{ id: 'DET.3.4', seit: '2026-12-01' }], '2026-07-27');
	assert.equal(r.art, 'geaendert');
	assert.deepEqual(r.aenderungen.map((a) => a.felder[0]), ['Aufwand']);
});

test('Am Tag der Neuvergabe selbst zählt dieser Stand mit (einschließlich), also gilt die alte Bedeutung', () => {
	const [r] = pruefe(mitNeuvergabe, [{ id: 'DET.3.4', seit: '2026-11-23' }], '2026-07-27');
	assert.equal(r.art, 'umnummeriert');
	assert.deepEqual(r.aenderungen.map((a) => a.felder[0]), ['Anforderung']);
});

test('Nur umbenannt: alte ID ist frei, keine Warnung vor einer anderen Anforderung', () => {
	const [r] = pruefe(mitNeuvergabe, ['ASST.2.3.2.1'], '2026-08-01');
	assert.equal(r.art, 'umnummeriert');
	assert.equal(r.jetzt, 'ASST.2.4.1');
	assert.equal(r.idAnders, false);
	assert.equal(r.aenderungen.length, 0);
});

test('Eine ID, die erst durch Umnummerierung entstand, war am früheren Datum keine Anforderung', () => {
	const r = pruefe(mitNeuvergabe, ['DET.3.6', 'ASST.2.4.1', 'DET.3.2'], '2026-08-01');
	assert.deepEqual(r.map((x) => x.art), ['neu', 'neu', 'umnummeriert']);
	assert.equal(r[2].jetzt, 'DET.3.4');
});

test('Echte Daten (gebaut): die Fälle vom 23.11.2026', async (t) => {
	const { readFileSync, existsSync } = await import('node:fs');
	const pfad = new URL('../../dist/aenderungen/ids.json', import.meta.url);
	if (!existsSync(pfad)) return t.skip('dist/ fehlt, erst bauen');
	const echt = JSON.parse(readFileSync(pfad, 'utf8'));
	const [asst, det, det2] = pruefe(echt, ['ASST.2.3.2.1', 'DET.3.4', 'DET.3.2'], '2026-11-01');
	assert.equal(asst.art, 'umnummeriert');
	assert.equal(asst.jetzt, 'ASST.2.4.1');
	assert.equal(det.art, 'umnummeriert');
	// Am 23.11. wurde DET.3.4 zu DET.3.6, am 18.12. noch einmal zu DET.3.9 (über die UUID nachgesehen).
	assert.equal(det.jetzt, 'DET.3.9');
	assert.equal(det.idAnders, true);
	assert.equal(det2.art, 'umnummeriert');
	assert.equal(det2.jetzt, 'DET.3.4');
	// Nach dem 23.11. bezeichnet DET.3.2 die neue Anforderung, und es gibt sie erst seitdem.
	const [neu] = pruefe(echt, ['DET.3.2'], '2026-12-01');
	assert.notEqual(neu.art, 'umnummeriert');
});

test('"Zuletzt geändert" gehört zur Anforderung, die heute die ID trägt', () => {
	const d = structuredClone(mitNeuvergabe);
	// Eine Änderung unter DET.3.2, bevor B umbenannt wurde. Seit dem 23.11. trägt DET.3.2 eine neue Anforderung C.
	d.aenderungen['DET.3.2'] = [{ datum: '2026-10-30', commit: 'p1', pos: 1, titel: 'B', praktik: 'DET', felder: ['Aufwand'] }];
	assert.equal(letzteAenderung(d, 'DET.3.2'), undefined); // C ist neu, die Änderung gehörte B
	assert.deepEqual(aenderungenDerAnforderung(d, 'DET.3.4').map((a) => a.felder[0]), ['Titel', 'Aufwand', 'Aufwand']); // B, auch als DET.3.2
	assert.deepEqual(aenderungenDerAnforderung(d, 'DET.3.6').map((a) => a.felder[0]), ['Anforderung', 'Erläuterung']); // A, auch als DET.3.4
	assert.equal(letzteAenderung(d, 'DET.3.6').felder[0], 'Anforderung');
});

// Die Suche liest eine Anforderungs-ID in den ueblichen Schreibweisen und sagt nichts, was nicht in den
// Daten steht.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { antworte, leseId } from '../../src/lib/id-suche.ts';

const daten = {
	neu: { 'BES.7.4.12': ['bes', 'Titel', 'MUSS'], 'DEV.2.2': ['dev', 'T', ''], 'DEV.10.1': ['dev', 'T', ''] },
	alt: { 'APP.1.1.A3': { 1: ['DEV.2.2'], 2: [], 10: ['DEV.10.1', 'DEV.2.2'] }, 'APP.1.1.A6': { 1: [] } },
	bausteine: { 'APP.1.1': 'app-1-1', 'APP.9': '' },
};
const frage = (s) => {
	const e = leseId(s);
	return e && antworte(daten, e);
};

test('neue ID in jeder Schreibweise', () => {
	for (const s of ['BES.7.4.12', 'bes.7.4.12', ' BES 7.4.12 ', 'bes7.4.12', 'BES-7-4-12']) {
		assert.equal(frage(s)?.href, '/grundschutzpp/bes/#BES.7.4.12', s);
		assert.equal(frage(s)?.pflicht, 'MUSS');
	}
});

test('keine ID, keine Antwort', () => {
	for (const s of ['', 'Passwort', 'BES', 'BES.7.4.13', 'BES.7412', 'OPS.1.1.5', 'BES.7.4.12 Lieferanten', 'ISO 27001', 'XYZ.1.A1']) {
		assert.equal(frage(s), undefined, s);
	}
});

test('alte Anforderung: Zahl der Teile mit Ziel, Ziele nach Nummern sortiert und ohne Dopplung', () => {
	for (const s of ['APP.1.1.A3', 'app 1.1 a3', 'app.1.1.a3']) {
		assert.equal(frage(s)?.text, 'Ziel für 2 von 3 Teilanforderungen: DEV.2.2, DEV.10.1', s);
		assert.equal(frage(s)?.href, '/vergleich/app-1-1/');
	}
});

test('alte Teilanforderung mit und ohne Ziel', () => {
	assert.equal(frage('APP.1.1.A3-UA.1')?.text, 'Ziel laut BSI-Mapping: DEV.2.2');
	assert.equal(frage('app 1.1 a3 ua 2')?.text, 'Das BSI-Mapping nennt kein Ziel.');
	assert.match(frage('APP.1.1.A6').text, /nennt kein Ziel \(1 Teilanforderung\)/);
});

test('nicht gefuehrt, und Baustein ohne Seite', () => {
	assert.match(frage('APP.1.1.A1').text, /nicht geführt/);
	assert.match(frage('APP.1.1.A3-UA.9').text, /nicht geführt/);
	assert.equal(frage('APP.9.A1')?.href, '/vergleich/#ohne-zuordnung');
});

test('fuehrende Nullen aendern nichts an der Antwort', () => {
	assert.deepEqual(frage('APP.1.1.A03'), frage('APP.1.1.A3'));
	assert.deepEqual(frage('app 01.01 a03 ua 01'), frage('APP.1.1.A3-UA.1'));
	assert.deepEqual(frage('BES.07.04.012'), frage('BES.7.4.12'));
});

test('ein Ziel, das der Katalog nicht hat, ist als solches benannt', () => {
	const d = { ...daten, neu: { 'DEV.2.2': ['dev', 'T', 'MUSS'] }, alt: { 'APP.1.1.A3': { 1: ['DEV.2.2', 'VRB.1.2'] } } };
	assert.equal(antworte(d, leseId('APP.1.1.A3-UA.1')).text, 'Ziel laut BSI-Mapping: DEV.2.2, VRB.1.2 (nicht im Katalog)');
});

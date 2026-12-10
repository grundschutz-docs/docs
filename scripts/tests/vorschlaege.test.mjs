// Vorschlaege zur Sucheingabe: Synonym, Zusammensetzung, Tippfehler, und sonst nichts.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { abstand, schlageVor } from '../../src/lib/vorschlaege.ts';

const woerter = [
	['Passwort', 100], ['Passwörter', 40], ['Konzept', 30], ['Datensicherungskonzept', 20], ['Datensicherungskonzepte', 5],
	['Kryptokonzept', 10], ['Verschlüsselung', 50], ['Inventar', 9],
];

test('Synonym', () => assert.deepEqual(schlageVor(woerter, 'Kennwort'), { art: 'synonym', woerter: ['Passwort'] }));

test('Zusammensetzung, Mehrzahl nicht doppelt', () => {
	assert.deepEqual(schlageVor(woerter, 'konzept'), { art: 'zusammensetzung', woerter: ['Datensicherungskonzept', 'Kryptokonzept'] });
});

test('Tippfehler, auch mit ue statt ü und vertauschten Buchstaben', () => {
	for (const s of ['Passwrt', 'Passowrt']) assert.equal(schlageVor(woerter, s)?.woerter[0], 'Passwort', s);
	for (const s of ['Verschlüsslung', 'verschluesslung']) assert.equal(schlageVor(woerter, s)?.woerter[0], 'Verschlüsselung', s);
});

test('nichts vorschlagen, wenn die Eingabe schon trifft oder keine ein Wort ist', () => {
	for (const s of ['Passwort', 'Inven', 'verschluesselung', 'ab', 'BES.7.4.12', 'zwei Wörter', 'xyzxyzxyz']) assert.equal(schlageVor(woerter, s), undefined, s);
});

test('Abstand', () => {
	assert.equal(abstand('passwort', 'passwort', 2), 0);
	assert.equal(abstand('passowrt', 'passwort', 2), 1);
	assert.ok(abstand('passwort', 'inventar', 2) > 2);
});

// Prüft die Regeln für FEEDBACK_URL (src/lib/feedback.ts): leer heißt kein Formular, ein ungültiger Wert bricht ab.
// Aufruf: node --experimental-strip-types --test scripts/tests/feedback.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { parseFeedbackUrl } from '../../src/lib/feedback.ts';

test('ohne Wert gibt es kein Formular', () => {
	assert.equal(parseFeedbackUrl(undefined), null);
	assert.equal(parseFeedbackUrl(''), null);
	assert.equal(parseFeedbackUrl('   '), null);
});

test('eine https-Adresse wird übernommen', () => {
	assert.equal(parseFeedbackUrl('https://feedback.example.org/f/was-fehlt-dir'), 'https://feedback.example.org/f/was-fehlt-dir');
	assert.equal(parseFeedbackUrl('  https://feedback.example.org/f/x  '), 'https://feedback.example.org/f/x');
});

test('http ist nur für den eigenen Rechner erlaubt', () => {
	assert.equal(parseFeedbackUrl('http://localhost:8080/f/x'), 'http://localhost:8080/f/x');
	assert.equal(parseFeedbackUrl('http://127.0.0.1:8080/f/x'), 'http://127.0.0.1:8080/f/x');
	assert.throws(() => parseFeedbackUrl('http://feedback.example.org/f/x'), /https/);
});

test('Zugangsdaten in der Adresse brechen ab', () => {
	assert.throws(() => parseFeedbackUrl('https://nutzer:geheim@feedback.example.org/f/x'), /Zugangsdaten/);
	assert.throws(() => parseFeedbackUrl('https://nutzer@feedback.example.org/f/x'), /Zugangsdaten/);
});

test('Schemata, die Skripte ausführen, und Unsinn brechen ab', () => {
	assert.throws(() => parseFeedbackUrl('javascript:alert(1)'), /https/);
	assert.throws(() => parseFeedbackUrl('data:text/html,<script>1</script>'), /https/);
	assert.throws(() => parseFeedbackUrl('feedback.example.org/f/x'), /gültige Adresse/);
	assert.throws(() => parseFeedbackUrl('nicht einmal eine Adresse'), /gültige Adresse/);
});

test('ein Host, der nur wie localhost beginnt, zählt nicht als lokal', () => {
	assert.throws(() => parseFeedbackUrl('http://localhost.example.org/f/x'), /https/);
	assert.throws(() => parseFeedbackUrl('http://localhost@evil.example.org/f/x'), /Zugangsdaten|https/);
});

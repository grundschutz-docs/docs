// Prüft die Regeln für FEEDBACK_URL (src/lib/feedback.ts): leer heißt kein Formular, ein ungültiger Wert bricht ab.
// Aufruf: node --experimental-strip-types --test scripts/tests/feedback.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { parseFeedbackUrl, parseFeedbackForm, feedbackWidget } from '../../src/lib/feedback.ts';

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
	// Wie der Dienst (leaveword, serverAddress): http nur für den Host localhost, nicht für 127.0.0.1.
	assert.throws(() => parseFeedbackUrl('http://127.0.0.1:8080/f/x'), /https/);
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

test('die Form-ID: leer heißt kein Widget, Sonderzeichen brechen ab', () => {
	assert.equal(parseFeedbackForm(undefined), null);
	assert.equal(parseFeedbackForm('  '), null);
	assert.equal(parseFeedbackForm(' abc_DEF-123 '), 'abc_DEF-123');
	assert.throws(() => parseFeedbackForm('a b'), /Form-ID/);
	assert.throws(() => parseFeedbackForm('x"><script>'), /Form-ID/);
	assert.throws(() => parseFeedbackForm('../x'), /Form-ID/);
});

test('das Widget braucht Adresse und Form-ID, und der Server ist nur die Herkunft', () => {
	const alt = { ...process.env };
	try {
		delete process.env.FEEDBACK_URL;
		delete process.env.FEEDBACK_FORM;
		assert.equal(feedbackWidget(), null);
		process.env.FEEDBACK_FORM = 'abc123';
		assert.equal(feedbackWidget(), null, 'Form-ID allein reicht nicht');
		process.env.FEEDBACK_URL = 'https://feedback.example.org/f/was-fehlt-dir';
		assert.deepEqual(feedbackWidget(), { server: 'https://feedback.example.org', form: 'abc123' });
		delete process.env.FEEDBACK_FORM;
		assert.equal(feedbackWidget(), null, 'Adresse allein reicht nicht');
	} finally {
		for (const k of ['FEEDBACK_URL', 'FEEDBACK_FORM']) {
			if (alt[k] === undefined) delete process.env[k];
			else process.env[k] = alt[k];
		}
	}
});

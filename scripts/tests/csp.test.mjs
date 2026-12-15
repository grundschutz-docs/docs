// Die Bausteine der Content-Security-Policy (scripts/csp.mjs), ohne Build.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { test } from 'node:test';
import { analysiere, einsetzen, hash, herkunft, richtlinie } from '../csp.mjs';

const sha = (t) => `'sha256-${createHash('sha256').update(t).digest('base64')}'`;

test('hasht jedes ausfuehrbare Inline-Skript, auch type=module, genau einmal', () => {
	const html = '<script>a()</script><script type="module">b()</script><script>a()</script>';
	assert.deepEqual(analysiere(html, []).hashes, [sha('a()'), sha('b()')].sort());
});

test('das Ende eines Skripts auch mit Leerzeichen oder in Grossbuchstaben', () => {
	const html = '<script>a()</script ><SCRIPT>b()</SCRIPT><script>c()</script\n>';
	assert.deepEqual(analysiere(html, []).hashes, [sha('a()'), sha('b()'), sha('c()')].sort());
});

test('Daten und Vorlagen bekommen keinen Hash', () => {
	const html =
		'<script type="application/ld+json">{}</script><script type="application/json">[]</script>' +
		'<script type="text/pagefind-template"><li>{{x}}</li></script>';
	assert.deepEqual(analysiere(html, []).hashes, []);
});

test('der Hash entspricht dem, den der Browser bildet (Inhalt ohne Trimmen)', () => {
	assert.equal(hash('\n\tx()\n'), sha('\n\tx()\n'));
	assert.notEqual(hash('\n\tx()\n'), sha('x()'));
});

test('eigene und erlaubte Skripte gehen durch, fremde brechen ab', () => {
	const ok = '<script src="/_astro/a.js"></script><script src="https://stats.example/s.js"></script>';
	assert.deepEqual(analysiere(ok, ['https://stats.example']).probleme, []);
	const fremd = '<script src="https://evil.example/x.js"></script>';
	assert.equal(analysiere(fremd, ['https://stats.example']).probleme.length, 1);
});

test('ein Inline-Handler bricht ab, Text mit "onclick=" nicht', () => {
	assert.equal(analysiere('<button onclick="window.print()">x</button>', []).probleme.length, 1);
	assert.equal(analysiere('<img src="a.png" onerror="x()">', []).probleme.length, 1);
	assert.deepEqual(analysiere('<p>Attribut onclick="..." ist verboten</p>', []).probleme, []);
	assert.deepEqual(analysiere('<script>el.setAttribute("onclick","")</script>', []).probleme, []);
	assert.deepEqual(analysiere('<a data-onclick="x" href="/">x</a>', []).probleme, []);
	assert.equal(analysiere('<script onload="x()">a()</script>', []).probleme.length, 1);
	assert.deepEqual(analysiere('<style>a[onclick="x"]{color:red}</style>', []).probleme, []);
});

test('Richtlinie: Hashes und Herkuenfte stehen in script-src, nichts erlaubt unsafe-inline fuer Skripte', () => {
	const p = richtlinie(["'sha256-AAA='"], { skriptHerkuenfte: ['https://stats.example'], verbindungen: ['https://f.example'] });
	const script = p.split('; ').find((d) => d.startsWith('script-src'));
	assert.match(script, /'sha256-AAA='/);
	assert.match(script, /https:\/\/stats\.example/);
	assert.doesNotMatch(script, /'unsafe-inline'|'unsafe-eval'/);
	assert.match(p, /connect-src 'self' https:\/\/f\.example/);
	assert.match(p, /object-src 'none'/);
});

test('ohne Plausible und Formular: nur die eigene Herkunft', () => {
	const p = richtlinie([]);
	assert.doesNotMatch(p, /https?:/);
});

test('das meta steht direkt nach charset, also vor jedem Skript', () => {
	const html = '<html><head><meta charset="utf-8"><script>a()</script></head></html>';
	const neu = einsetzen(html, "default-src 'self'");
	assert.ok(neu.indexOf('Content-Security-Policy') < neu.indexOf('<script>'));
	assert.ok(neu.indexOf('charset') < neu.indexOf('Content-Security-Policy'));
});

test('herkunft: nur http(s), sonst nichts', () => {
	assert.equal(herkunft('https://a.example/js/s.js?x=1'), 'https://a.example');
	assert.equal(herkunft('/relativ.js'), undefined);
	assert.equal(herkunft('javascript:alert(1)'), undefined);
});

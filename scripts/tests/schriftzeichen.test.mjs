// Die Zeichen, auf die wir uns im Text verlassen, kommen aus unseren Webschriften und nicht aus einer
// Systemschrift. Ein Update kann das still aendern (Fontsource 6, 2026-12-31): Der Build bleibt dabei gruen.
// Geprueft wird eine feste Liste, nicht jedes Zeichen der Seite: Ein neues Symbol in einem BSI-Text soll den
// Sync nicht blockieren.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, realpathSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { brotliDecompressSync } from 'node:zlib';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const TEXT = 'aAzZ09äöüÄÖÜß-–—„“”‚‘’…·•§×‑\u00a0\u202f';
const PFEILE = '←→↔';
// Nicht in der Datei, der Browser bildet sie aus Bindestrich bzw. Leerzeichen derselben Schrift nach,
// aber nur, wenn die unicode-range das Zeichen nennt.
const NACHGEBILDET = new Set([0x2011, 0x202f]);

/** Zeichen, die eine WOFF2-Datei enthaelt (cmap, Formate 4 und 12). */
function cmap(datei) {
	const b = readFileSync(datei);
	let o = 48;
	const zahl = () => {
		let v = 0;
		let c;
		do {
			c = b[o++];
			v = v * 128 + (c & 127);
		} while (c & 128);
		return v;
	};
	let davor = 0;
	let laenge;
	let start;
	for (let i = 0; i < b.readUInt16BE(12); i++) {
		const flags = b[o++];
		const tag = flags & 63; // 0 = cmap, 10 = glyf, 11 = loca
		if (tag === 63) o += 4;
		let l = zahl();
		const version = flags >> 6;
		if (tag === 10 || tag === 11 ? version === 0 : version !== 0) l = zahl();
		if (tag === 0) [start, laenge] = [davor, l];
		davor += l;
	}
	const daten = brotliDecompressSync(b.subarray(o, o + b.readUInt32BE(20))).subarray(start, start + laenge);
	const zeichen = new Set();
	for (let i = 0; i < daten.readUInt16BE(2); i++) {
		const x = daten.readUInt32BE(8 + i * 8);
		const format = daten.readUInt16BE(x);
		if (format === 4) {
			const n = daten.readUInt16BE(x + 6) / 2;
			for (let j = 0; j < n; j++) {
				const ende = daten.readUInt16BE(x + 14 + j * 2);
				const anfang = daten.readUInt16BE(x + 16 + n * 2 + j * 2);
				for (let u = anfang; u <= ende && u < 0xffff; u++) zeichen.add(u);
			}
		} else if (format === 12) {
			for (let j = 0; j < daten.readUInt32BE(x + 12); j++) {
				const ende = daten.readUInt32BE(x + 20 + j * 12);
				for (let u = daten.readUInt32BE(x + 16 + j * 12); u <= ende; u++) zeichen.add(u);
			}
		}
	}
	return zeichen;
}

/** @font-face-Regeln einer CSS-Datei mit Familie, Datei und unicode-range. */
function schnitte(css) {
	const text = readFileSync(css, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
	return [...text.matchAll(/@font-face\s*{([^}]*)}/g)]
		.filter(([, r]) => !/font-style:\s*italic/.test(r))
		.map(([, r]) => ({
			familie: r.match(/font-family:\s*['"]([^'"]+)/)[1],
			datei: resolve(dirname(css), r.match(/url\(['"]?([^'")?]+)/)[1]),
			bereiche: (r.match(/unicode-range:\s*([^;]+)/)?.[1] ?? 'U+0-10FFFF').split(',').map((s) => {
				const [a, e = a] = s.trim().slice(2).split('-');
				return [parseInt(a, 16), parseInt(e, 16)];
			}),
		}));
}

function fehlende(familie, zeichen, regeln) {
	const eigene = regeln.filter((s) => s.familie === familie);
	return [...zeichen].filter((z) => {
		const u = z.codePointAt(0);
		return !eigene.some(
			(s) => s.bereiche.some(([a, e]) => u >= a && u <= e) && (NACHGEBILDET.has(u) || cmap(s.datei).has(u)),
		);
	});
}

const require = createRequire(join(ROOT, 'package.json'));
const paket = (name) => realpathSync(require.resolve(name));
const REGELN = [
	...schnitte(paket('@fontsource-variable/fraunces/standard.css')),
	...schnitte(paket('@fontsource-variable/karla')),
	...schnitte(paket('@fontsource-variable/jetbrains-mono')),
	...schnitte(join(ROOT, 'src/styles/custom.css')),
];

for (const [familie, zeichen] of [
	['Karla Variable', TEXT + PFEILE],
	['Fraunces Variable', TEXT + PFEILE],
	['JetBrains Mono Variable', TEXT], // Pfeile kommen in Code nicht vor
]) {
	test(`${familie}: alle Zeichen aus der Webschrift`, () => {
		assert.deepEqual(fehlende(familie, zeichen, REGELN), []);
	});
}

test('Gegenprobe: enge unicode-range oder fehlende Datei faellt auf', () => {
	const eng = REGELN.filter((s) => s.familie === 'Karla Variable' && !s.datei.endsWith('pfeile.woff2')).map((s) => ({
		...s,
		bereiche: [[0x20, 0x7e]],
	}));
	assert.deepEqual(fehlende('Karla Variable', 'a‑→', eng), ['‑', '→']);
	// Der Bereich allein genuegt nicht: ein Emoji ist in keiner der Dateien
	const weit = REGELN.filter((s) => s.familie === 'Karla Variable').map((s) => ({ ...s, bereiche: [[0, 0x10ffff]] }));
	assert.deepEqual(fehlende('Karla Variable', 'a🔒', weit), ['🔒']);
});

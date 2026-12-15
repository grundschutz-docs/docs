/**
 * Content-Security-Policy mit script-src fuer jede gebaute Seite.
 *
 * Laeuft nach dem Build (Integration in astro.config.mjs). Fuer jede HTML-Datei in dist/:
 *  1. jedes ausfuehrbare Inline-Skript hashen (SHA-256),
 *  2. pruefen, dass externe Skripte nur von erlaubten Herkuenften kommen und kein Inline-Handler (onclick=...)
 *     im HTML steht: der Browser wuerde beides blockieren, der Build bricht deshalb vorher ab,
 *  3. die Richtlinie als <meta http-equiv="Content-Security-Policy"> an den Anfang von <head> schreiben.
 *
 * Warum nicht Astros eigenes security.csp: es liess am 2026-12-15 drei Inline-Skripte ohne Hash (den
 * Pagefind-Lader aus Search.astro mit define:vars und das Sidebar-Skript von Starlight). Diese Datei hasht,
 * was tatsaechlich in der Seite steht, egal woher es kommt.
 *
 * Was die Richtlinie leistet: Ein Skript, das nicht beim Bauen in der Seite stand und nicht von einer der
 * erlaubten Herkuenfte kommt, laeuft nicht, auch wenn es spaeter irgendwie in die Seite gelangt. Was sie
 * nicht leistet: Ein Skript, das schon im Build steckt (etwa ueber Inhalt), bekommt ebenfalls seinen Hash.
 * Dagegen schuetzt, dass der Generator Katalogtexte escapt, nicht die CSP.
 *
 * Als <meta> statt als HTTP-Header, weil die Hashes je Seite verschieden sind und die nginx-Konfiguration
 * statisch bleiben soll. frame-ancestors gilt in <meta> nicht; das und der Rest stehen weiter im Header
 * (docker/security-headers.conf). Beide Richtlinien gelten zugleich, der Browser nimmt die strengere.
 */
import { createHash } from 'node:crypto';
import { readdir, readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

// Typen, die der Browser nicht ausfuehrt (Daten, Vorlagen): kein Hash noetig.
const DATEN_TYPEN = /^(application\/(ld\+)?json|text\/pagefind-template|importmap)$/i;
// Das Ende auch als </script > oder </SCRIPT>: so beendet es der Browser (CodeQL js/bad-tag-filter, 2026-12-15).
const SKRIPT = /<script\b([^>]*)>([\s\S]*?)<\/script\b[^>]*>/gi;
const STIL = /<style\b[^>]*>[\s\S]*?<\/style\b[^>]*>/gi;
// Ein Attribut on...= in einem Tag.
const HANDLER = /<[a-z][^>]*?\son[a-z]+\s*=/gi;

function attr(attrs, name) {
	const m = attrs.match(new RegExp(`\\s${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)'|([^\\s>]+))`, 'i'));
	return m ? (m[1] ?? m[2] ?? m[3]) : undefined;
}

export function hash(text) {
	return `'sha256-${createHash('sha256').update(text, 'utf8').digest('base64')}'`;
}

/** Herkunft (https://host) einer Adresse, oder undefined. */
export function herkunft(url) {
	try {
		const u = new URL(url);
		return /^https?:$/.test(u.protocol) ? u.origin : undefined;
	} catch {
		return undefined;
	}
}

/**
 * Liest eine Seite. Gibt die Hashes der Inline-Skripte zurueck und die Probleme, an denen der Build abbrechen
 * soll. skriptHerkuenfte: erlaubte Herkuenfte fremder Skripte (Plausible).
 */
export function analysiere(html, skriptHerkuenfte) {
	const hashes = new Set();
	const probleme = [];
	for (const [, attrs, body] of html.matchAll(SKRIPT)) {
		const typ = attr(attrs, 'type');
		if (typ && DATEN_TYPEN.test(typ.trim())) continue;
		const src = attr(attrs, 'src');
		if (src !== undefined) {
			const h = herkunft(src);
			if (h && !skriptHerkuenfte.includes(h)) probleme.push(`Skript von nicht erlaubter Herkunft: ${src}`);
			continue;
		}
		if (body.length) hashes.add(hash(body));
	}
	// Ein on...= im Inhalt eines Skripts oder Stylesheets ist Text, kein Attribut. Diese Bereiche werden uebersprungen,
	// nicht aus dem HTML entfernt: der Text wird nirgends ausgegeben, nur durchsucht.
	// Nur der Inhalt, nicht das oeffnende Tag: <script onload="..."> ist ein Handler.
	const bereiche = [...html.matchAll(SKRIPT), ...html.matchAll(STIL)].map((m) => [
		m.index + m[0].indexOf('>') + 1,
		m.index + m[0].length,
	]);
	const handler = [...html.matchAll(HANDLER)].find((m) => !bereiche.some(([a, e]) => m.index >= a && m.index < e));
	if (handler) probleme.push(`Inline-Handler im HTML, den die CSP blockiert: ${handler[0].slice(0, 80)}`);
	return { hashes: [...hashes].sort(), probleme };
}

/** Die Richtlinie einer Seite. */
export function richtlinie(hashes, { skriptHerkuenfte = [], verbindungen = [], bilder = [] } = {}) {
	return [
		"default-src 'self'",
		// wasm-unsafe-eval: Pagefind sucht mit WebAssembly. Erlaubt nur das Uebersetzen von Wasm, kein eval().
		["script-src 'self' 'wasm-unsafe-eval'", ...skriptHerkuenfte, ...hashes].join(' '),
		// Starlight und Expressive Code setzen style-Attribute; Stil-Einschleusung ist hier das kleinere Risiko.
		"style-src 'self' 'unsafe-inline'",
		["img-src 'self' data:", ...bilder].join(' '),
		// data: Vite bettet kleine Schriftdateien (unter 4 KB, hier eine Teilmenge von JetBrains Mono) als data:-URL
		// ins CSS ein. Am 2026-12-15 im Browser gefunden.
		"font-src 'self' data:",
		["connect-src 'self'", ...verbindungen].join(' '),
		"object-src 'none'",
		"base-uri 'self'",
		"form-action 'self'",
	].join('; ');
}

/** Setzt das <meta> direkt nach <meta charset>, also vor jedes Skript. */
export function einsetzen(html, policy) {
	const meta = `<meta http-equiv="Content-Security-Policy" content="${policy}">`;
	const charset = html.match(/<meta\s+charset=[^>]*>/i);
	if (charset) return html.replace(charset[0], charset[0] + meta);
	if (/<head[^>]*>/i.test(html)) return html.replace(/<head[^>]*>/i, (m) => m + meta);
	throw new Error('kein <head> gefunden');
}

async function* htmlDateien(dir) {
	for (const e of await readdir(dir, { withFileTypes: true })) {
		const p = join(dir, e.name);
		if (e.isDirectory()) yield* htmlDateien(p);
		else if (e.name.endsWith('.html')) yield p;
	}
}

/**
 * Schreibt die Richtlinie in jede Seite unter dir. Bricht mit allen Problemen auf einmal ab.
 * herkuenfte: { skript: [...], verbindungen: [...], bilder: [...] } als volle Adressen oder Herkuenfte.
 */
export async function cspSchreiben(dir, herkuenfte = {}) {
	const norm = (liste = []) => [...new Set(liste.map(herkunft).filter(Boolean))];
	const skriptHerkuenfte = norm(herkuenfte.skript);
	const optionen = { skriptHerkuenfte, verbindungen: norm(herkuenfte.verbindungen), bilder: norm(herkuenfte.bilder) };
	const fehler = [];
	let seiten = 0;
	for await (const datei of htmlDateien(dir)) {
		const html = await readFile(datei, 'utf8');
		if (/http-equiv="Content-Security-Policy"/i.test(html)) throw new Error(`${datei}: hat schon eine CSP`);
		const { hashes, probleme } = analysiere(html, skriptHerkuenfte);
		for (const p of probleme) fehler.push(`${datei}: ${p}`);
		await writeFile(datei, einsetzen(html, richtlinie(hashes, optionen)));
		seiten++;
	}
	if (fehler.length) throw new Error(`CSP: ${fehler.length} Probleme\n${fehler.slice(0, 20).join('\n')}`);
	return seiten;
}

import type { APIRoute } from 'astro';
import { getCollection } from 'astro:content';

// Die Woerter der deutschen Seiten fuer die Vorschlaege der Suche (src/lib/vorschlaege.ts). Wird erst
// geladen, wenn jemand ein Wort tippt.
export const GET: APIRoute = async () => {
	const seiten = await getCollection('docs', (e) => !e.id.startsWith('en/') && e.id !== 'en');
	const formen = new Map<string, Map<string, number>>();
	for (const e of seiten) {
		const text = `${e.data.title}\n${e.body ?? ''}`
			.replace(/^import .*$/gm, ' ')
			.replace(/<[^>]*>/g, ' ')
			.replace(/\]\([^)]*\)/g, '] ')
			// "Verschlüsselungs- und Signaturverfahren": das Bruchstueck ist kein Wort.
			.replace(/\p{L}+-(?!\p{L})/gu, ' ');
		for (const wort of text.match(/\p{L}{4,}(?:-\p{L}+)*/gu) ?? []) {
			const k = wort.toLowerCase();
			const f = formen.get(k) ?? formen.set(k, new Map()).get(k)!;
			f.set(wort, (f.get(wort) ?? 0) + 1);
		}
	}
	// Je Wort die haeufigste Schreibweise, mit der Summe aller Vorkommen.
	const liste = [...formen.values()]
		.map((f) => {
			const [wort] = [...f].sort((a, b) => b[1] - a[1])[0];
			return [wort, [...f.values()].reduce((a, b) => a + b, 0)] as [string, number];
		})
		.sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
	return new Response(JSON.stringify(liste), { headers: { 'Content-Type': 'application/json; charset=utf-8' } });
};

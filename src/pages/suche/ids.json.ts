import type { APIRoute } from 'astro';
import alt from '../../data/alte-anforderungen.json';
import bausteine from '../../data/bausteine.json';
import katalog from '../../../public/downloads/grundschutzpp-anforderungen.json';
import type { IdDaten } from '../../lib/id-suche';

// Daten fuer die Direktantwort der Suche (src/lib/id-suche.ts). Wird erst geladen, wenn jemand eine ID
// tippt. Alles stammt aus dem Katalog-Export und dem Generator, hier wird nur umgeformt.
export const GET: APIRoute = () => {
	const daten: IdDaten = {
		neu: Object.fromEntries(
			(katalog.anforderungen as { id: string; titel: string; pflichtgrad: string; praktik_id: string }[]).map((a) => [
				a.id,
				[a.praktik_id.toLowerCase(), a.titel, a.pflichtgrad],
			]),
		),
		alt: alt as IdDaten['alt'],
		bausteine: Object.fromEntries(bausteine.map((b) => [b.id, b.slug])),
	};
	return new Response(JSON.stringify(daten), { headers: { 'Content-Type': 'application/json; charset=utf-8' } });
};

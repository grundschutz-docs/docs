import type { APIRoute } from 'astro';
import katalog from '../../../public/downloads/grundschutzpp-katalog.json';

// Die Erläuterungen für die Suchseite (ADR 0020), je UUID der Anforderung. Getrennt von katalog.json, weil sie zwei
// Drittel der Daten sind: Die Seite sucht sofort und lädt diese Datei danach. "stand" muss zu katalog.json passen.
export const GET: APIRoute = () => {
	const erlaeuterungen: Record<string, string> = {};
	for (const a of katalog.anforderungen as { uuid: string; erlaeuterung?: string }[]) {
		if (a.erlaeuterung) erlaeuterungen[a.uuid] = a.erlaeuterung;
	}
	return new Response(JSON.stringify({ stand: katalog.stand, erlaeuterungen }), {
		headers: { 'Content-Type': 'application/json; charset=utf-8' },
	});
};

import type { APIRoute } from 'astro';
import katalog from '../../../public/downloads/grundschutzpp-katalog.json';
import type { Daten } from '../../lib/suche';

// Daten der Suchseite (src/lib/suche.ts, ADR 0020). Entsteht beim Bauen aus der Katalogdatei und enthält nur, was
// die Suche braucht. Ohne Erläuterungen: die sind zwei Drittel der Daten, die Suche braucht sie nicht, und die Seite
// lädt sie getrennt nach (erlaeuterungen.json.ts). Die Suchseite lädt diese Datei, nie die Katalogdatei selbst: die ist für fremde Programme da
// (ADR 0019), und die Website soll nicht von ihr abhängen, wenn sie wächst.
type Zeile = Partial<Daten['anforderungen'][number]> & { id: string; titel: string };

export const GET: APIRoute = () => {
	const daten: Daten = {
		stand: katalog.stand,
		praktiken: katalog.praktiken.map(({ id, titel }) => ({ id, titel })),
		gruppen: katalog.gruppen.map(({ id, titel, praktik_id }) => ({ id, titel, praktik_id })),
		anforderungen: (katalog.anforderungen as Zeile[]).map((a) => ({
			id: a.id,
			uuid: a.uuid ?? '',
			titel: a.titel,
			praktik_id: a.praktik_id ?? '',
			gruppe_id: a.gruppe_id ?? '',
			tags: a.tags ?? [],
			anforderung: a.anforderung ?? '',
			erlaeuterung: '',
			pflichtgrad: a.pflichtgrad ?? '',
			stufe: a.stufe ?? '',
			zielobjekte: a.zielobjekte ?? [],
			dokument: a.dokument ?? '',
			vorgaenger: a.vorgaenger ?? [],
			// Nur Pfad und Anker: die Seite verlinkt auf sich selbst, auch in einem Fork unter anderer Adresse.
			seite: a.seite ? new URL(a.seite).pathname + new URL(a.seite).hash : '',
		})),
	};
	return new Response(JSON.stringify(daten), { headers: { 'Content-Type': 'application/json; charset=utf-8' } });
};

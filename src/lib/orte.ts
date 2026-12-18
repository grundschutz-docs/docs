// Wo eine Anforderung heute steht: Praktik-Seite und Anker, aus der Katalogdatei für Werkzeuge (die der Generator
// schreibt), nicht aus dem Präfix der ID. Seit dem BSI-Stand vom 18.12.2026 stehen RISK.1.x in den Praktiken RRM und
// RBT; "RISK" als Seite gibt es nicht mehr. Und eine ID kann nach einer Umnummerierung eine andere Anforderung
// bezeichnen: Wer einer früheren Änderung folgt, folgt deshalb der UUID.
import katalog from '../../public/downloads/grundschutzpp-katalog.json';

type Zeile = { id: string; uuid: string; praktik_id: string };
const zeilen = katalog.anforderungen as unknown as Zeile[];

const praktikJeId = new Map(zeilen.map((z) => [z.id, z.praktik_id.toLowerCase()]));
const jetztJeUuid = new Map(zeilen.map((z) => [z.uuid, z.id]));

/** Link auf die Anforderung mit dieser ID im heutigen Katalog, oder undefined, wenn es die ID nicht gibt. */
export function anforderungHref(id: string): string | undefined {
	const praktik = praktikJeId.get(id);
	return praktik ? `/grundschutzpp/${praktik}/#${id}` : undefined;
}

/** Die heutige ID der Anforderung mit dieser UUID, oder undefined, wenn sie entfallen ist. */
export function heutigeId(uuid: string | undefined): string | undefined {
	return uuid ? jetztJeUuid.get(uuid) : undefined;
}

/** Praktik je heutiger ID, für Daten, die im Browser gebraucht werden (ID-Check). */
export function praktikenJeId(): Record<string, string> {
	return Object.fromEntries(praktikJeId);
}

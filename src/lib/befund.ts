/**
 * Bereich eines Befunds (ADR 0021): wo der Befund liegt. "bsi" sind die Daten des BSI (Katalog,
 * Mapping-Datei, Tabellen, Standards); alles andere ist ein eigener Fehler in einem Angebot der
 * Organisation. Eine Stelle für die Werte und ihre Anzeige, die Seite, Liste und Feed teilen.
 */
export const BEREICHE = ['bsi', 'website', 'daten-rag', 'catalog'] as const;
export type Bereich = (typeof BEREICHE)[number];

export const BEREICH: Record<Bereich, { label: string; hint: string }> = {
	bsi: { label: 'Daten des BSI', hint: 'Betrifft Katalog, Mapping-Datei, Tabellen oder Standards des BSI.' },
	website: { label: 'Diese Website', hint: 'Ein eigener Fehler auf grundschutz-docs.de.' },
	'daten-rag': { label: 'Daten für Sprachmodelle', hint: 'Ein eigener Fehler in den Daten für Sprachmodelle (grundschutz-docs/rag).' },
	catalog: { label: 'Geprüfte Daten (catalog)', hint: 'Ein eigener Fehler in den geprüften Daten (grundschutz-docs/catalog).' },
};

/**
 * Adresse des Rückmeldeformulars (Umgebungsvariable FEEDBACK_URL).
 *
 * Wie bei der Statistik (PLAUSIBLE_SCRIPT_URL) gilt: Ohne gesetzte Variable gibt es kein Formular, und die
 * Seite verweist auf keines. Ein Fork zeigt dadurch nie auf den Dienst des Original-Betreibers.
 *
 * Ein ungültiger Wert bricht den Build ab, statt still einen toten oder gefährlichen Link zu erzeugen.
 */

/** Hosts, für die ohne Verschlüsselung gearbeitet werden darf (lokale Vorschau). */
const LOKAL = new Set(['localhost', '127.0.0.1', '[::1]']);

/**
 * Prüft den Wert und gibt die Adresse zurück, oder null, wenn kein Formular eingerichtet ist.
 * Erlaubt ist https, http nur für den eigenen Rechner. Zugangsdaten in der Adresse sind ausgeschlossen.
 */
export function parseFeedbackUrl(value: string | undefined): string | null {
	const text = value?.trim();
	if (!text) return null;

	let url: URL;
	try {
		url = new URL(text);
	} catch {
		throw new Error(`FEEDBACK_URL ist keine gültige Adresse: ${text}`);
	}
	if (url.protocol !== 'https:' && !(url.protocol === 'http:' && LOKAL.has(url.hostname))) {
		throw new Error(`FEEDBACK_URL muss mit https:// beginnen (http:// nur für localhost): ${text}`);
	}
	if (url.username || url.password) {
		throw new Error('FEEDBACK_URL darf keine Zugangsdaten enthalten.');
	}
	return url.href;
}

/** Die Adresse aus der Umgebung, oder null. */
export function feedbackUrl(): string | null {
	return parseFeedbackUrl(process.env.FEEDBACK_URL);
}

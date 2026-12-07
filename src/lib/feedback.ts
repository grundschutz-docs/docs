/**
 * Adresse des Rückmeldeformulars (Umgebungsvariable FEEDBACK_URL).
 *
 * Wie bei der Statistik (PLAUSIBLE_SCRIPT_URL) gilt: Ohne gesetzte Variable gibt es kein Formular, und die
 * Seite verweist auf keines. Ein Fork zeigt dadurch nie auf den Dienst des Original-Betreibers.
 *
 * Ein ungültiger Wert bricht den Build ab, statt still einen toten oder gefährlichen Link zu erzeugen.
 */

/** Hosts, für die ohne Verschlüsselung gearbeitet werden darf (lokale Vorschau). */
const LOKAL = new Set(['localhost']);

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

/**
 * Die Form-ID des Formulars (Umgebungsvariable FEEDBACK_FORM). Die Schnittstelle des Dienstes kennt nur die ID,
 * nicht den Namen der Formularseite. Eine ID besteht aus Buchstaben, Ziffern, Bindestrich und Unterstrich.
 * Null heißt: kein Widget auf den Seiten.
 */
export function parseFeedbackForm(value: string | undefined): string | null {
	const text = value?.trim();
	if (!text) return null;
	if (!/^[A-Za-z0-9_-]{1,100}$/.test(text)) {
		throw new Error(`FEEDBACK_FORM ist keine gültige Form-ID: ${text}`);
	}
	return text;
}

/**
 * Was das eingebettete Widget braucht: die Herkunft des Dienstes (ohne Pfad) und die Form-ID.
 * Beides muss gesetzt sein, sonst null. Ohne FEEDBACK_URL gibt es auch mit Form-ID kein Widget.
 */
export function feedbackWidget(): { server: string; form: string } | null {
	const url = feedbackUrl();
	const form = parseFeedbackForm(process.env.FEEDBACK_FORM);
	if (!url || !form) return null;
	return { server: new URL(url).origin, form };
}

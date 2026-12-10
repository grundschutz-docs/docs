// Direktantwort der Suche fuer eine eingetippte Anforderungs-ID, alt oder neu.
//
// Pagefind zerlegt "BES.7.4.12" in Woerter und zeigt dann die lange Praktik-Seite oder einen Befund
// statt der Anforderung. Hier wird die Eingabe als ID gelesen und exakt nachgeschlagen.

export type IdDaten = {
	/** Neue ID -> [Seite der Praktik, Titel, Pflichtgrad] */
	neu: Record<string, [string, string, string]>;
	/** Alte Anforderung -> Nummer der Teilanforderung -> Ziele laut BSI-Mapping (leer: keines genannt) */
	alt: Record<string, Record<string, string[]>>;
	/** Alter Baustein -> Vergleichsseite; "" ohne Zuordnung, also ohne Seite */
	bausteine: Record<string, string>;
};

export type Eingabe =
	| { art: 'neu'; id: string }
	| { art: 'alt'; baustein: string; anforderung: string; teil?: string };

export type Antwort = { bereich: 'Anforderung' | 'Vergleich'; titel: string; text: string; href: string; pflicht?: string };

const SCHICHTEN = ['ISMS', 'ORP', 'CON', 'OPS', 'DER', 'APP', 'SYS', 'IND', 'NET', 'INF'];
const TRENNER = '[\\s._\\-]';
// "app 1.1 a3", "APP.1.1.A3-UA.2"
const ALT = new RegExp(`^(${SCHICHTEN.join('|')})((?:${TRENNER}*\\d+)+)${TRENNER}*A${TRENNER}*(\\d+)(?:${TRENNER}*UA${TRENNER}*(\\d+))?$`);
// "BES.7.4.12", "gc 5.1.1", "bes7.4.12". Zwischen zwei Zahlen muss ein Trenner stehen.
const NEU = new RegExp(`^([A-Z]{2,4})${TRENNER}*(\\d+(?:${TRENNER}+\\d+)*)$`);

export function leseId(eingabe: string): Eingabe | undefined {
	const s = eingabe.trim().toUpperCase();
	const alt = ALT.exec(s);
	if (alt) {
		const baustein = [alt[1], ...alt[2].match(/\d+/g)!.map(Number)].join('.');
		// Number(): "A02" ist A2. Sonst hiesse es faelschlich, die Anforderung werde nicht gefuehrt.
		return { art: 'alt', baustein, anforderung: `${baustein}.A${Number(alt[3])}`, teil: alt[4] && String(Number(alt[4])) };
	}
	const neu = NEU.exec(s);
	if (neu && !SCHICHTEN.includes(neu[1])) return { art: 'neu', id: `${neu[1]}.${neu[2].match(/\d+/g)!.map(Number).join('.')}` };
	return undefined;
}

const liste = (ids: string[]) => (ids.length > 6 ? `${ids.slice(0, 6).join(', ')} und ${ids.length - 6} weitere` : ids.join(', '));

export function antworte(daten: IdDaten, e: Eingabe): Antwort | undefined {
	if (e.art === 'neu') {
		const treffer = daten.neu[e.id];
		if (!treffer) return undefined;
		const [seite, titel, pflicht] = treffer;
		return { bereich: 'Anforderung', titel: `${e.id} ${titel}`, text: 'Anforderung im Katalog', href: `/grundschutzpp/${seite}/#${e.id}`, pflicht };
	}
	const seite = daten.bausteine[e.baustein];
	if (seite === undefined) return undefined;
	const href = seite ? `/vergleich/${seite}/` : '/vergleich/#ohne-zuordnung';
	const name = e.teil ? `${e.anforderung}-UA.${e.teil}` : e.anforderung;
	const art = e.teil ? 'alte Teilanforderung' : 'alte Anforderung';
	const antwort = (text: string): Antwort => ({ bereich: 'Vergleich', titel: `${name} (${art})`, text, href });
	// Das Mapping nennt auch Ziele, die der Katalog nicht hat; die Vergleichsseiten kennzeichnen sie.
	const benenne = (ziele: string[]) => liste(ziele.map((z) => (daten.neu[z] ? z : `${z} (nicht im Katalog)`)));
	const teile = daten.alt[e.anforderung];
	if (!teile || (e.teil && !teile[e.teil])) {
		return antwort('Im BSI-Mapping nicht geführt, zum Beispiel weil sie im Kompendium entfallen ist.');
	}
	if (e.teil) {
		const ziele = teile[e.teil];
		return antwort(ziele.length ? `Ziel laut BSI-Mapping: ${benenne(ziele)}` : 'Das BSI-Mapping nennt kein Ziel.');
	}
	const alle = Object.values(teile);
	const mit = alle.filter((z) => z.length);
	if (!mit.length) return antwort(`Das BSI-Mapping nennt kein Ziel (${alle.length} ${alle.length === 1 ? 'Teilanforderung' : 'Teilanforderungen'}).`);
	const ziele = [...new Set(mit.flat())].sort((a, b) => a.localeCompare(b, 'de', { numeric: true }));
	return antwort(`Ziel für ${mit.length} von ${alle.length} Teilanforderungen: ${benenne(ziele)}`);
}

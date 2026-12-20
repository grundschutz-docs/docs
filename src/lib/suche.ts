// Die Suche der Suchseite (/suche/, ADR 0020): Treffer sind Anforderungen, nicht Seiten. Reine Funktionen ohne
// Seite, damit sie ohne Browser testbar sind (scripts/tests/suchseite.test.mjs, Fälle in suchseite-faelle.json).
//
// Was gefunden wird:
// - Eine UUID findet ihre Anforderung, eine ID wie "GC.1" sich selbst und alles darunter (GC.1.1, nicht GC.10.1).
// - Eine ID des alten Kompendiums ("OPS.1.1.3") findet die Anforderungen, die das BSI-Mapping als Nachfolger nennt.
// - Sonst Wörter: jedes Wort muss vorkommen (UND), als Stück eines Wortes, im Titel, im Anforderungstext, im Titel
//   der Gruppe oder in den Schlagworten. Groß und klein, Akzente sowie ä/ae, ö/oe, ü/ue und ß/ss gelten gleich,
//   ebenso ph und f vor einem Vokal, r oder l: Das BSI schreibt "kryptographisch" und "kryptografisch" gemischt.
//   Nicht vor anderen Buchstaben, sonst fände "PHP" als "fp" die "Prüfprotokolle".
//   Ein Wort braucht mindestens 3 Zeichen, höchstens 10 Wörter.
// - Gesondert: Anforderungen, die die Wörter nur zusammen mit ihrer Erläuterung enthalten.
//
// Die Reihenfolge:
// 1. Anforderungen, die jedes Wort als ganzes Wort im eigenen Titel oder Text haben.
// 2. Dann nach Punkten: ein Wort im Titel zählt zehnmal so viel wie im Text. Gruppe und Schlagworte machen eine
//    Anforderung auffindbar, zählen aber nicht: sonst stünde jede Anforderung der Gruppe "Datensicherung" vor
//    "Bereitstellung von Datensicherungen", die das Wort im eigenen Titel trägt.
// 3. Dann die Reihenfolge im Katalog.
// Die Suche urteilt nicht: Pflichtgrad und Stufe ändern die Reihenfolge nie.

export type Anforderung = {
	id: string;
	uuid: string;
	titel: string;
	praktik_id: string;
	gruppe_id: string;
	tags: string[];
	anforderung: string;
	erlaeuterung: string;
	pflichtgrad: string;
	stufe: string;
	zielobjekte: string[];
	dokument: string;
	vorgaenger: string[];
	seite: string;
};
export type Gruppe = { id: string; titel: string; praktik_id: string };
export type Daten = { stand: string; praktiken: { id: string; titel: string }[]; gruppen: Gruppe[]; anforderungen: Anforderung[] };

export const MIN_LAENGE = 3;
export const MAX_WOERTER = 10;

// --- Schreibweisen ---------------------------------------------------------------------------------------------

/** Klein und ohne Akzente (ü wird u, é wird e). ß bleibt ß: es ist kein Buchstabe mit Akzent. */
export function ohneAkzente(s: string): string {
	return s.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').normalize('NFC');
}
/** ph als f, wo es wie f gesprochen wird (vor Vokal, r, l), auf Text ohne Akzente. */
const PH = /ph(?=[aeiouyrl])/g;
/** Klein, ohne Akzente, ph als f: die Form, in der verglichen wird. */
export function falten(s: string): string {
	return ohneAkzente(s).replace(PH, 'f');
}
/** Umlaute ausgeschrieben, ß als ss. */
export function umschreiben(s: string): string {
	return s.replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss')
		.replace(/Ä/g, 'Ae').replace(/Ö/g, 'Oe').replace(/Ü/g, 'Ue');
}
/** Die zwei Formen eines Textes, in denen ein Wortstück gesucht wird: gefaltet und umgeschrieben gefaltet. */
export function formen(s: string): [string, string] {
	return [falten(s), falten(umschreiben(s))];
}
/**
 * Ein Suchwort in beiden Formen: gefaltet und umgeschrieben gefaltet. Erst so gilt die Gleichheit in beide
 * Richtungen: "Prozeß" findet "Prozess", "verschluesselung" findet "Verschlüsselung".
 */
export type Wort = [string, string];
export const wortFormen = (w: string): Wort => [falten(w), falten(umschreiben(w))];
const enthaelt = (f: [string, string], w: Wort) => f[0].includes(w[0]) || f[1].includes(w[0]) || f[1].includes(w[1]);

/** Die Wörter eines Textes, gefaltet: Folgen von Buchstaben und Ziffern. */
export function woerterVon(s: string): string[] {
	return falten(s).match(/[\p{L}\p{N}]+/gu) ?? [];
}
/** Steht die Wortfolge `teile` lückenlos in `text`? */
function folge(text: string[], teile: string[]): boolean {
	if (!teile.length) return false;
	for (let i = 0; i + teile.length <= text.length; i++) {
		if (teile.every((t, j) => text[i + j] === t)) return true;
	}
	return false;
}
/**
 * Steht das getippte Wort als ganzes Wort (oder als Folge ganzer Wörter, "it-grundschutz") im eigenen Titel oder
 * Text? Verglichen wird in beiden Formen, nicht durch Raten von Umlauten: so gilt "risikoeigentuemer" als ganzes
 * Wort für "Risikoeigentümer", obwohl "oe" in "Risiko-eigen" kein ö ist.
 */
function ganzesWort(eigene: [string[], string[]], roh: string): boolean {
	const t0 = woerterVon(roh);
	const t1 = woerterVon(umschreiben(roh));
	return folge(eigene[0], t0) || folge(eigene[1], t0) || folge(eigene[1], t1);
}

// --- Index -----------------------------------------------------------------------------------------------------

type Eintrag = {
	a: Anforderung;
	nr: number;
	titel: [string, string];
	text: [string, string];
	gruppe: [string, string];
	tags: [string, string];
	erlaeuterung: [string, string];
	eigeneWoerter: [string[], string[]];
};
export type Index = { eintraege: Eintrag[]; gruppen: Gruppe[]; anzahlJeGruppe: Map<string, number>; praktiken: Set<string> };

export function indexieren(d: Daten): Index {
	const gruppenTitel = new Map(d.gruppen.map((g) => [g.id, g.titel]));
	const anzahlJeGruppe = new Map<string, number>();
	const eintraege = d.anforderungen.map((a, nr) => {
		if (a.gruppe_id) anzahlJeGruppe.set(a.gruppe_id, (anzahlJeGruppe.get(a.gruppe_id) ?? 0) + 1);
		return {
			a,
			nr,
			titel: formen(a.titel),
			text: formen(a.anforderung),
			gruppe: formen(gruppenTitel.get(a.gruppe_id) ?? ''),
			// Getrennt durch " | ", damit ein Wortstück nicht über zwei Schlagworte reicht.
			tags: formen(a.tags.join(' | ')),
			erlaeuterung: formen(a.erlaeuterung ?? ''),
			// Titel und Text getrennt durch ein Zeichen, das kein Wort ist: eine Wortfolge reicht nicht vom Titel in den Text.
			eigeneWoerter: [
				[...woerterVon(a.titel), '\u0000', ...woerterVon(a.anforderung)],
				[...woerterVon(umschreiben(a.titel)), '\u0000', ...woerterVon(umschreiben(a.anforderung))],
			],
		};
	});
	return { eintraege, gruppen: d.gruppen, anzahlJeGruppe, praktiken: new Set(d.anforderungen.map((a) => a.praktik_id)) };
}

/**
 * Erläuterungen nachträglich setzen (die Seite lädt sie nach der Suche, siehe erlaeuterungen.json.ts). Schlüssel ist
 * die UUID. Bis dahin findet die Suche nichts "nur in der Erläuterung".
 */
export function erlaeuterungenSetzen(index: Index, je: Record<string, string>): void {
	for (const e of index.eintraege) {
		const t = je[e.a.uuid] ?? '';
		e.a = { ...e.a, erlaeuterung: t };
		e.erlaeuterung = formen(t);
	}
}

// --- Anfrage ---------------------------------------------------------------------------------------------------

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const NEUE_ID = /^[a-z]+(\.\d+)+$/i;
/** Eine getippte ID in Punktform: "OPS 1.1.3", "ops-1.1.3" und "OPS.1.1.3." werden zu "OPS.1.1.3". */
export function idForm(q: string): string {
	return q
		.trim()
		.replace(/^([a-z]{2,5})[\s_-]+(?=\d)/i, '$1.')
		.replace(/(\d)[\s_]+(?=\d)/g, '$1.')
		.replace(/\.$/, '');
}
// Bausteinschichten des alten IT-Grundschutz-Kompendiums.
const ALTE_ID = /^(isms|orp|con|ops|der|app|sys|ind|net|inf)\.\d+(\.\d+)*(\.a\d+(-ua\.\d+)?)?$/i;

export type Treffer = {
	a: Anforderung;
	/** Jedes Wort als ganzes Wort im eigenen Titel oder Text. */
	ganz: boolean;
	punkte: number;
	/** Wo die Wörter stehen, für die Zeile "Treffer in". */
	felder: ('titel' | 'text' | 'gruppe' | 'tags' | 'erlaeuterung')[];
};
export type Antwort =
	| { art: 'leer' }
	| { art: 'zu-kurz'; wort: string }
	| { art: 'zu-viele'; anzahl: number }
	| { art: 'uuid' | 'id'; treffer: Treffer[] }
	| { art: 'alt'; altId: string; treffer: Treffer[] }
	| { art: 'woerter'; woerter: string[]; treffer: Treffer[]; nurErlaeuterung: Treffer[]; gruppen: { g: Gruppe; anzahl: number }[] };

/**
 * Die Wörter einer Anfrage (in NFC): Steuerzeichen trennen, doppelte zählen einmal. Ein Wort, das gefaltet leer ist
 * (nur Akzentzeichen), zählt nicht: es fände sonst jede Anforderung. Die Länge zählt Zeichen (Codepunkte in NFC).
 */
export function zerlegen(q: string): { woerter: string[] } | { zuKurz: string } | { zuViele: number } {
	const woerter: string[] = [];
	for (const w of q.normalize('NFC').replace(/\p{Cc}/gu, ' ').toLowerCase().split(/\s+/u).filter(Boolean)) {
		if (woerter.includes(w) || !falten(w)) continue;
		if ([...w].length < MIN_LAENGE) return { zuKurz: w };
		woerter.push(w);
	}
	if (woerter.length > MAX_WOERTER) return { zuViele: woerter.length };
	return { woerter };
}

const nurEintrag = (e: Eintrag): Treffer => ({ a: e.a, ganz: true, punkte: 0, felder: [] });

/** "CON.1" trifft "CON.1.A2-UA.1 (Teilbereich von)", aber nicht "CON.10.A7". */
export function istNachfolger(vorgaenger: string, altId: string): boolean {
	const v = vorgaenger.toLowerCase();
	const a = altId.toLowerCase();
	return v.startsWith(a) && /^($|[.\- (])/.test(v.slice(a.length));
}

export function suchen(index: Index, eingabe: string): Antwort {
	const q = eingabe.normalize('NFC').trim();
	if (!q) return { art: 'leer' };
	if (UUID.test(q)) {
		const u = q.toLowerCase();
		return { art: 'uuid', treffer: index.eintraege.filter((e) => e.a.uuid === u).map(nurEintrag) };
	}
	// Das Kürzel einer Praktik allein ("GC", "TEST") zeigt alle Anforderungen der Praktik, wie "GC.1" alle unter GC.1.
	// Manche Kürzel sind auch Wörter ("test", "not", "dev", "arch"): klein geschrieben ab MIN_LAENGE Zeichen bleibt es
	// eine Wortsuche; groß geschrieben, oder zu kurz für ein Wort ("gc"), ist es das Kürzel.
	const kuerzel = q.toUpperCase();
	if (index.praktiken.has(kuerzel) && (q === kuerzel || [...q].length < MIN_LAENGE)) {
		return { art: 'id', treffer: index.eintraege.filter((e) => e.a.id.startsWith(kuerzel + '.')).map(nurEintrag) };
	}
	const id = idForm(q);
	// Eine neue ID nur mit dem Kürzel einer Praktik: "TLS.1.2" ist keine ID, sondern ein Wort.
	if (NEUE_ID.test(id) && index.praktiken.has(id.split('.')[0].toUpperCase())) {
		const gross = id.toUpperCase();
		return { art: 'id', treffer: index.eintraege.filter((e) => e.a.id === gross || e.a.id.startsWith(gross + '.')).map(nurEintrag) };
	}
	if (ALTE_ID.test(id)) {
		return { art: 'alt', altId: id.toUpperCase(), treffer: index.eintraege.filter((e) => e.a.vorgaenger.some((v) => istNachfolger(v, id))).map(nurEintrag) };
	}
	const z = zerlegen(q);
	if ('zuKurz' in z) return { art: 'zu-kurz', wort: z.zuKurz };
	if ('zuViele' in z) return { art: 'zu-viele', anzahl: z.zuViele };
	if (!z.woerter.length) return { art: 'leer' };
	const ws = z.woerter.map(wortFormen);

	const treffer: Treffer[] = [];
	const nurErlaeuterung: Treffer[] = [];
	for (const e of index.eintraege) {
		const felder = new Set<Treffer['felder'][number]>();
		let alleHaupt = true;
		let alleMitErl = true;
		let punkte = 0;
		for (const w of ws) {
			const t = enthaelt(e.titel, w);
			const x = enthaelt(e.text, w);
			const g = enthaelt(e.gruppe, w);
			const s = enthaelt(e.tags, w);
			if (t) felder.add('titel');
			if (x) felder.add('text');
			if (g) felder.add('gruppe');
			if (s) felder.add('tags');
			punkte += (t ? 10 : 0) + (x ? 1 : 0);
			if (!(t || x || g || s)) {
				alleHaupt = false;
				if (enthaelt(e.erlaeuterung, w)) felder.add('erlaeuterung');
				else alleMitErl = false;
			}
		}
		if (alleHaupt) {
			treffer.push({ a: e.a, ganz: z.woerter.every((w) => ganzesWort(e.eigeneWoerter, w)), punkte, felder: [...felder] });
		} else if (alleMitErl) {
			nurErlaeuterung.push({ a: e.a, ganz: false, punkte, felder: [...felder] });
		}
	}
	// Array.prototype.sort ist stabil: bei Gleichstand bleibt die Reihenfolge des Katalogs.
	treffer.sort((x, y) => Number(y.ganz) - Number(x.ganz) || y.punkte - x.punkte);
	nurErlaeuterung.sort((x, y) => y.punkte - x.punkte);

	// Gruppen, deren Titel jedes Wort enthält: oft die beste Antwort ("Schwachstellen" -> DET.5).
	const gruppen = index.gruppen
		.filter((g) => ws.every((w) => enthaelt(formen(g.titel), w)))
		.map((g) => ({ g, anzahl: index.anzahlJeGruppe.get(g.id) ?? 0 }))
		.filter((x) => x.anzahl > 0);
	return { art: 'woerter', woerter: z.woerter, treffer, nurErlaeuterung, gruppen };
}

// --- Markieren -------------------------------------------------------------------------------------------------

/**
 * Stellen im Original, an denen ein Suchwort steht, als [von, bis). Gesucht wird in beiden Formen (gefaltet,
 * umgeschrieben gefaltet). Je Zeichen der Form merkt sich die Funktion, aus welchem Stück des Originals es stammt,
 * auch wenn aus einem Zeichen zwei werden (ä zu ae) oder aus zwei eines (ph zu f).
 */
export function stellen(text: string, woerter: string[]): [number, number][] {
	const form = (umschr: boolean) => {
		let f = '';
		const von: number[] = [];
		const bis: number[] = [];
		let o = 0;
		for (const c of text) {
			const t = ohneAkzente(umschr ? umschreiben(c) : c);
			for (const ch of t) {
				f += ch;
				von.push(o);
				bis.push(o + c.length);
			}
			o += c.length;
		}
		// ph zu f wie in falten(), mit den Grenzen beider Zeichen.
		let g = '';
		const v2: number[] = [];
		const b2: number[] = [];
		for (let k = 0; k < f.length; k++) {
			if (f[k] === 'p' && f[k + 1] === 'h' && /[aeiouyrl]/.test(f[k + 2] ?? '')) {
				g += 'f';
				v2.push(von[k]);
				b2.push(bis[k + 1]);
				k++;
				continue;
			}
			g += f[k];
			v2.push(von[k]);
			b2.push(bis[k]);
		}
		return { g, v2, b2 };
	};
	const r: [number, number][] = [];
	for (const { g, v2, b2 } of [form(false), form(true)]) {
		for (const w of woerter.flatMap((x) => wortFormen(x))) {
			if (!w) continue;
			let i = g.indexOf(w);
			while (i >= 0) {
				r.push([v2[i], b2[i + w.length - 1]]);
				i = g.indexOf(w, i + w.length);
			}
		}
	}
	r.sort((x, y) => x[0] - y[0] || y[1] - x[1]);
	const out: [number, number][] = [];
	for (const x of r) {
		const l = out.at(-1);
		if (l && x[0] <= l[1]) l[1] = Math.max(l[1], x[1]);
		else out.push([...x]);
	}
	return out;
}

// --- Filter ----------------------------------------------------------------------------------------------------

export const FILTER = [
	{ key: 'pflicht', name: 'Pflichtgrad', wert: (a: Anforderung) => [a.pflichtgrad] },
	{ key: 'stufe', name: 'Sicherheitsstufe', wert: (a: Anforderung) => [a.stufe] },
	{ key: 'praktik', name: 'Praktik', wert: (a: Anforderung) => [a.praktik_id] },
	{ key: 'ziel', name: 'Zielobjekt', wert: (a: Anforderung) => a.zielobjekte },
	{ key: 'dok', name: 'Dokument', wert: (a: Anforderung) => (a.dokument ? [a.dokument] : []) },
] as const;
export type FilterKey = (typeof FILTER)[number]['key'];
export type Auswahl = Partial<Record<FilterKey, string[]>>;

const passt = (a: Anforderung, aw: Auswahl, ohne?: FilterKey) =>
	FILTER.every((f) => f.key === ohne || !aw[f.key]?.length || f.wert(a).some((v) => aw[f.key]!.includes(v)));

export function filtern(t: Treffer[], aw: Auswahl): Treffer[] {
	return t.filter((x) => passt(x.a, aw));
}

/** Zähler je Filterwert: wie viele Treffer es mit diesem Wert gäbe, bei allen anderen Filtern wie gewählt. */
export function zaehlen(t: Treffer[], aw: Auswahl): Record<FilterKey, Map<string, number>> {
	const r = {} as Record<FilterKey, Map<string, number>>;
	for (const f of FILTER) {
		const m = new Map<string, number>();
		for (const x of t) if (passt(x.a, aw, f.key)) for (const v of f.wert(x.a)) m.set(v, (m.get(v) ?? 0) + 1);
		r[f.key] = new Map([...m].sort((p, q) => q[1] - p[1]));
	}
	return r;
}

// Eine Zeile mit anklickbaren Woertern zur Sucheingabe. Pagefind findet nur Wortanfaenge: "Konzept" trifft
// "Datensicherungskonzept" nicht, ein Tippfehler trifft nichts. Die Eingabe wird nie ersetzt.

/** [Wort, wie oft es auf den Seiten steht], haeufigste zuerst */
export type Wortliste = [string, number][];
export type Vorschlag = { art: 'synonym' | 'zusammensetzung' | 'tippfehler'; woerter: string[] };

// Nur Woerter, die jemand tippt, die Seiten aber kaum benutzen. Jedes Ziel muss auf den Seiten
// vorkommen (suche.test.cjs prueft das).
export const SYNONYME: Record<string, string> = {
	kennwort: 'Passwort',
	mfa: 'Mehr-Faktor',
	homeoffice: 'Häuslicher Arbeitsplatz',
	'home-office': 'Häuslicher Arbeitsplatz',
	telearbeit: 'Häuslicher Arbeitsplatz',
	heimarbeit: 'Häuslicher Arbeitsplatz',
	handy: 'Smartphone',
	virus: 'Schadsoftware',
};

/** Gleiche Schreibung fuer "ü" und "ue", wie sie ohne deutsche Tastatur getippt wird. */
export const falte = (s: string) => s.toLowerCase().replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss');

/** Abstand mit vertauschten Nachbarn; bricht ab, sobald er groesser als max ist. */
export function abstand(a: string, b: string, max: number): number {
	if (Math.abs(a.length - b.length) > max) return max + 1;
	let vorvor: number[] = [];
	let vor = Array.from({ length: b.length + 1 }, (_, j) => j);
	for (let i = 1; i <= a.length; i++) {
		const zeile = [i];
		let kleinste = i;
		for (let j = 1; j <= b.length; j++) {
			let d = Math.min(vor[j] + 1, zeile[j - 1] + 1, vor[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
			if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d = Math.min(d, vorvor[j - 2] + 1);
			zeile.push(d);
			kleinste = Math.min(kleinste, d);
		}
		if (kleinste > max) return max + 1;
		[vorvor, vor] = [vor, zeile];
	}
	return vor[b.length];
}

/** Ein Wort aus Buchstaben (Bindestrich erlaubt). IDs und mehrere Woerter bleiben bei Pagefind. */
export const istWort = (s: string) => /^[a-zäöüß]+(-[a-zäöüß]+)*$/i.test(s.trim());

export function schlageVor(woerter: Wortliste, eingabe: string): Vorschlag | undefined {
	const roh = eingabe.trim();
	if (!istWort(roh)) return undefined;
	const synonym = SYNONYME[roh.toLowerCase()];
	if (synonym) return { art: 'synonym', woerter: [synonym] };
	const q = falte(roh);
	if (q.length < 4) return undefined;

	const innen: string[] = [];
	let anfang = false;
	for (const [wort] of woerter) {
		const w = falte(wort);
		if (w.startsWith(q)) anfang = true;
		// Mehrzahl und Beugung desselben Worts nicht doppelt zeigen.
		else if (q.length >= 5 && innen.length < 3 && w.includes(q) && !innen.some((x) => w.startsWith(falte(x)) || falte(x).startsWith(w))) innen.push(wort);
	}
	if (innen.length) return { art: 'zusammensetzung', woerter: innen };
	if (anfang) return undefined;

	const max = q.length >= 8 ? 2 : 1;
	const nah = woerter
		.map(([wort, n]) => ({ wort, n, d: abstand(q, falte(wort), max) }))
		.filter((t) => t.d <= max)
		.sort((a, b) => a.d - b.d || b.n - a.n);
	return nah.length ? { art: 'tippfehler', woerter: nah.slice(0, 3).map((t) => t.wort) } : undefined;
}

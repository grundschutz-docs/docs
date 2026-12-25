// Gemeinsame Hilfen der Zeichnungen im Methodik-Bereich (Komponenten Methodik*.astro mit MethodikAbb).
// Eine Stelle statt einer Kopie je Komponente: eine Korrektur wirkt in allen Zeichnungen.

/**
 * Bricht einen Text in Zeilen von höchstens `max` Zeichen um (an Leerzeichen). Ein einzelnes Wort, das länger als `max` ist,
 * steht allein in einer Zeile. Die erste Zeile ist nie leer (Fall "Kontinuierliche Verbesserung").
 */
export function umbrechen(text: string, max: number): string[] {
	const zeilen: string[] = [];
	let zeile = '';
	for (const wort of text.split(' ')) {
		if (zeile && (zeile + ' ' + wort).trim().length > max) {
			zeilen.push(zeile);
			zeile = wort;
		} else zeile = (zeile + ' ' + wort).trim();
	}
	return [...zeilen, zeile];
}

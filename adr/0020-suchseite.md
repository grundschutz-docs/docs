# 0020. Eine Suchseite mit Anforderungen als Treffern

## Status

Vorgeschlagen.

## Datum

2026-12-19

## Kontext

Die Suche im Kopf der Seite (Pagefind, ADR-frei, `Search.astro`) findet Seiten. Für den Katalog passt das schlecht:

- **Treffer sind Seiten, nicht Anforderungen.** Wer „Passwort“ sucht, bekommt als ersten Treffer die Praktikseite BER mit 32 Abschnitten.
- **Deutsche Zusammensetzungen.** „Kryptografie“ fand 3 Seiten. Wortstücke wie „krypto“ stehen in 64 Anforderungen (kryptografisch, Kryptokonzept, …).
- **Keine Felder.** Pflichtgrad, Stufe, Zielobjekt und Dokument lassen sich nicht filtern, und ein Wort im Titel zählt so viel wie eines irgendwo im Text.
- **Altes Kompendium vor neuem Katalog.** Bei „Penetrationstest“ standen die Vergleichsseiten des alten Kompendiums auf den Plätzen 1 bis 4.

Gemessen am 2026-12-19 mit der gebauten Seite (Pagefind-API im Browser) und gegengezählt in `grundschutzpp-katalog.json`. Die Teilwort-Zahlen zählen Titel, Anforderung und Erläuterung und sind eine Obergrenze.

## Entscheidung

- **Eigene Seite `/suche/`.** Leer zeigt sie nur das Suchfeld, eine Zeile mit Umfang und Stand (aus den Daten berechnet) und Einstiege mit Trefferzahl. Mit einer Anfrage zeigt sie Treffer und Filter. Die Suche im Kopf bleibt für Seiten (Befunde, Methodik, Vergleiche).
- **Treffer sind Anforderungen**, mit ID, Titel, Pflichtgrad, Praktik, Ausschnitt mit markierter Fundstelle und dem Feld, in dem das Wort steht.
- **Regeln** (`src/lib/suche.ts`):
  - Eine UUID findet ihre Anforderung (Groß und klein gleich), eine ID wie `GC.1` sich und alles darunter (nicht `GC.10.1`), aber nur mit dem Kürzel einer Praktik: `TLS.1.2` ist ein Wort. Eine ID des alten Kompendiums findet die Nachfolger laut BSI-Mapping (`OPS.1.1.3` nicht `OPS.1.1.30`). Hat sie keine, sagt die Seite das. Leerzeichen, Bindestrich oder Unterstrich statt des ersten Punkts und ein Punkt am Ende sind erlaubt (`OPS 1.1.3`, `ops-1.1.3.`), wie in der Suche im Kopf.
  - Sonst muss jedes Wort vorkommen, als Wortstück, im Titel, im Anforderungstext, im Titel der Gruppe oder in den Schlagworten. Akzente, ä/ae, ö/oe, ü/ue und ß/ss gelten in beide Richtungen gleich („Prozeß“ findet „Prozess“), ebenso ph und f vor einem Vokal, r oder l: Das BSI schreibt selbst gemischt (Stand 18.12.2026 in Titeln und Anforderungstexten 13-mal „kryptograph…“, 5-mal „kryptograf…“). Nur vor diesen Buchstaben, weil sonst „PHP“ als „fp“ die „Prüfprotokolle“ fände; das war unter 38 Wörtern mit ph im Katalog der einzige Fehltreffer. Mindestens 3 Zeichen je Wort (Zeichen in NFC, nicht UTF-16-Einheiten), höchstens 10 Wörter, doppelte zählen einmal. Ein Wort, das ohne Akzentzeichen leer ist, zählt nicht: Es fände sonst jede Anforderung (und ließ die erste Fassung hängen).
  - Reihenfolge: zuerst Anforderungen mit jedem Wort als ganzem Wort im eigenen Titel oder Text (in beiden Schreibweisen verglichen, nicht durch Raten: „risikoeigentuemer“ ist ein ganzes Wort für „Risikoeigentümer“), dann ein Wort im Titel zehnmal so viel wie im Text, dann der Katalog. **Gruppe und Schlagworte machen auffindbar, zählen aber nicht:** sonst stünde jede Anforderung der Gruppe „Datensicherung“ vor „Bereitstellung von Datensicherungen“, die das Wort im eigenen Titel trägt.
  - **Pflichtgrad und Stufe ändern die Reihenfolge nie.** Die Suche urteilt nicht.
  - Anforderungen, die die Wörter nur zusammen mit ihrer **Erläuterung** enthalten, stehen getrennt darunter. „Backup“ steht im Katalog fast nur in Erläuterungen.
  - Gruppen, deren Titel die Wörter enthält, erscheinen als eigene Karte über den Treffern („Schwachstellen“ → DET.5): nur bei einer Wortsuche ohne Filter, höchstens drei, und nur Gruppen mit Anforderungen. Ein Klick sucht nach der ID der Gruppe.
- **Alles im Browser.** Kein Server sieht eine Anfrage. Suchbegriff und Filter stehen nur in der Adresse (Lesezeichen, Links), **gespeichert wird nichts**, auch kein Verlauf. Zurück: Jeder Klick (Einstieg, Filter, Gruppe) ist ein Schritt; Tippen legt beim ersten Buchstaben einen Schritt an und ersetzt ihn danach, damit Zurück nicht durch jeden Buchstaben geht. Ein Verlauf im Browser bräuchte nach TDDDG § 25 eine Einwilligung und verriete auf einem geteilten Dienstrechner, woran jemand arbeitet.
- **Eigene Datendateien `/suche/katalog.json` und `/suche/erlaeuterungen.json`**, beim Bauen aus der Katalogdatei erzeugt, nur mit den Feldern der Suche. Die Seite lädt nie `grundschutzpp-katalog.json`: Die ist für fremde Programme da (ADR 0019).
- **Die Filter heißen wie auf der Exportseite** (`praktik`, `pflicht`, `stufe`, `ziel`), **bedeuten aber nicht dasselbe.** Die Suche filtert nur, was an der Anforderung steht. Die Exportseite stellt ein Anforderungspaket nach BSI-Standard 300-1 zusammen: `ziel` umfasst dort auch die Unterkategorien und nimmt Anforderungen ohne Zielobjektkategorie standardmäßig mit (`ohne`), unbekannte Werte meldet sie. Wer später eine Trefferliste in den Export übergibt, muss das umrechnen, nicht die Adresse durchreichen.

## Prüfung

- `scripts/tests/suchseite-faelle.json`: ein kleiner, erfundener Katalog mit 46 Fällen, je Regel mindestens einer. Erfunden, damit die Fälle nicht bei jedem BSI-Stand brechen. Festgelegt sind Treffermenge, Einteilung in ganze Wörter und Wortstücke und die Reihenfolge, soweit sie aus den Regeln folgt. Eine andere Umsetzung derselben Regeln kann sich an derselben Datei messen.
- `scripts/tests/suchseite.test.mjs`: die Fälle, die Markierung im Original und Regeln, die für jeden Stand des echten Katalogs gelten (ganze Wörter zuerst, Gruppentreffer in Katalogreihenfolge, keine Dopplungen), ohne feste Zahlen. Einige Fälle folgen nicht aus einer Regel, sondern legen Verhalten fest, das eine andere Umsetzung teilen soll: Klammern und Sternchen gehören zum Wort (keine Abfragesprache), ein zu kurzes Wort wird kleingeschrieben gemeldet, `GC.1.` mit Punkt am Ende ist eine ID.
- **Gegenproben im Test:** 24 absichtliche Fehler werden in eine Kopie von `suche.ts` geschrieben (Gewichte, Gruppe und Schlagworte, beide Richtungen der Schreibweisen, ph/f, Grenzen von IDs, Länge, Wortzahl, Erläuterung, leere Gruppen, …). Jeder muss mindestens einen Fall brechen, sonst schlägt der Test fehl. Beim Einrichten fielen so vier weitere Lücken in den Fällen auf (Titelgewicht, Gewicht der Schlagworte, Treffer nur über ein Schlagwort, eine UUID nur aus Ziffern, an der Groß und klein nichts änderte), jede bekam einen eigenen Fall.
- **Unabhängige Durchsicht** vor dem PR: fand eine Endlosschleife (Wort nur aus Akzentzeichen), die einseitige ß/ss-Gleichheit, das Raten von Umlauten beim ganzen Wort, verlorene Eingaben und Fokus beim Laden und Nachladen, den Verlauf beim Tippen und sieben Regeln, die kein Fall festlegte. Alles behoben und mit Fall oder Browserprüfung abgesichert.
- `a11y.test.cjs` prüft die leere Seite und zwei Zustände (Treffer mit Gruppe und Erläuterung; Filter ohne Treffer), `csp.test.cjs` die Seite.

## Folgen

- Die genaue Reihenfolge innerhalb gleicher Stufe ist **nicht** zugesagt. Sie folgt einer einfachen Punktzahl (Titel 10, Text 1), keiner Rangformel wie bm25. Zugesagt sind die Regeln oben.
- Die Seite lädt beim Öffnen die Suchdaten ohne Erläuterungen (gemessen 2026-12-19, BSI-Stand 18.12.2026: 557 KB, gzip Stufe 6 wie nginx 85 KB) und danach die Erläuterungen (883 KB, gzip 291 KB). Gesucht wird sofort, nur der Abschnitt „nur in der Erläuterung“ und der ganze Text kommen mit der zweiten Datei. Die Erläuterungen sind zwei Drittel der Daten. Die Suche im Kopf lädt nichts davon.
- Die Seite ist nur auf Deutsch. Unter `/en/suche/` erscheint sie mit deutscher Oberfläche wie die anderen nicht übersetzten Seiten.

## Später

- Ein Weg von der Suche im Kopf hierher.
- „Diese Treffer als Excel oder Checkliste“, mit dem Baustein der Exportseite.
- Alltagsbegriffe („docker“ → Container) über eine gekennzeichnete Themenzuordnung. Die Messung zeigt den Bedarf: „docker“ findet eine Anforderung, „Container“ zwanzig.

## Nicht geprüft

- Ob die Treffer für Menschen, die den Katalog kennen, besser sind als die der Seitensuche. Gemessen sind Menge und Regeln, nicht Zufriedenheit.
- Wie sich die Seite mit sehr langsamen Verbindungen anfühlt. Geprüft ist nur, dass Tippen während des Ladens erhalten bleibt und fehlende Dateien gemeldet werden.
- Mit einem Screenreader. Geprüft sind axe, Fokus nach Nachladen und „Weitere“, und dass die Statuszeile nur bei Änderung neu gesetzt wird.

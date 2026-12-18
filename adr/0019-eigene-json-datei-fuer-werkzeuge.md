# 0019. Eine eigene JSON-Datei für Werkzeuge, mit UUID und festem Schema

## Status

Vorgeschlagen.

## Datum

2026-12-17

## Kontext

Die Downloads (JSON, CSV und die Excel-Datei der Exportseite) kennen eine Anforderung nur unter ihrer lesbaren ID, zum Beispiel `GC.1.1`. Das BSI vergibt IDs neu. Der Vergleich des Katalogs vor und nach der Umstellung vom 2026-11-23 (BSI-Commits `10f3c22` und `93fbe83`) zeigt:

- Alle 1000 UUIDs des früheren Stands sind im neuen Stand noch da, eine ist neu, keine ist verschwunden.
- 11 IDs wurden entfernt, 12 kamen dazu. Die Anforderungen der entfernten IDs gibt es weiter, unter einer anderen ID (`ASST.2.3.2.1` heißt jetzt `ASST.2.4.1`).
- **13 IDs tragen jetzt eine andere Anforderung.** `ASST.2.4` war "Klassifizierung" und ist jetzt "Software Bill of Materials (SBOM)", `DET.3.1.1` war "Authentifizierungen" und ist jetzt "Was, Wann, Wo".

Wer einen Stand an eine Anforderung bindet (eine Tabelle mit Umsetzungsstatus, ein Werkzeug), bindet ihn heute an die ID und läse nach einer solchen Umstellung still die falsche Anforderung. Der Katalog hat für jede Anforderung eine UUID (Eigenschaft `alt-identifier`), die Downloads geben sie nicht weiter.

Ein Stolperstein: Auch die **Parameter** einer Anforderung tragen eine eigene `alt-identifier`, und im Katalog stehen sie vor den Eigenschaften der Anforderung. Gemeint ist immer die der Anforderung selbst. Wer im Rohtext "die erste `alt-identifier` nach der ID" nimmt, erwischt bei den 212 Anforderungen mit Parametern die des Parameters.

Die bestehende `grundschutzpp-anforderungen.json` ist die Datenquelle der Exportseite, **die sie beim Öffnen der Seite lädt**. Jedes zusätzliche Feld kostet dort jeden Besucher Übertragung.

## Entscheidung

- **Neue Datei `public/downloads/grundschutzpp-katalog.json`** für Werkzeuge. Sie enthält dieselben Zeilen wie die Datei der Seite, dazu je Anforderung das Feld `uuid` (Wert der `alt-identifier` der Anforderung selbst, nicht eines Parameters), direkt hinter `id`.
- **Die Datei der Seite bleibt unangetastet**, byte-gleich. Die Seite lädt die neue Datei nie. CSV, Excel, Seiten und Spaltenlisten ändern sich nicht.
- **Festes Schema:** oberste Felder `schema_version` (jetzt `1`), `stand`, `quelle`, `lizenz`, `praktiken`, `anforderungen`, `festlegungen`, `dokumente`. Eine Änderung, die bestehende Leser bricht, erhöht `schema_version`. Ein neues Feld ist keine solche Änderung.
- **Der Generator bricht ab**, wenn eine Anforderung keine oder keine wohlgeformte UUID hat. Er erzeugt beide Zeilenlisten mit derselben Funktion und stellt per `assert` sicher, dass sie sich nur in der UUID unterscheiden.
- **`check_export` rechnet auf einem eigenen Weg nach:** Aus dem Rohbaum des Katalogs (allgemeiner Gang durch den Baum, nicht `collect_controls()` und nicht der Helfer des Exports) wird je Anforderung die UUID gelesen. Jede muss genau eine tragen, die Katalogdatei muss zu jeder ID genau diese nennen, Form und Eindeutigkeit müssen stimmen, keine UUID darf die eines Parameters sein, die Seitendatei darf keine `uuid` enthalten, und die Katalogdatei muss ihr bis auf die UUID gleichen.
- **Ein Test** (`scripts/tests/test_katalog_json.py`, in `generated.yml` aufgerufen) prüft dasselbe gegen die geschriebenen Dateien, mit Gegenproben.

## Zusage

Wer die Datei benutzt, darf sich auf Folgendes verlassen, und auf nicht mehr:

- **Neue Felder** können jederzeit dazukommen (in `anforderungen` und auf der obersten Ebene). Das ist kein Bruch, `schema_version` bleibt. Leser müssen unbekannte Felder ignorieren.
- **Entfernen, Umbenennen oder Umdeuten** eines Feldes (auch eine geänderte Form eines Wertes) erhöht `schema_version`.
- **Dateiname und das Feld `uuid`** bleiben. Die Reihenfolge der Felder ist kein Vertrag.
- **Nach einer Erhöhung** gibt es keine Zusage für die alte Version, keine Übergangsfrist und keine zweite Datei. Wird die Datei später von Dritten spürbar benutzt, überdenken wir das in einem eigenen ADR (Übergangszeit mit der alten Version unter eigenem Namen).
- **Nicht zugesagt** ist, was das BSI in seiner Quelle ändert. Verliert eine Anforderung dort die `alt-identifier`, bricht der Generator ab, und es entsteht keine neue Datei, statt dass eine leere UUID geschrieben wird. Dass die BSI-UUIDs stabil bleiben, ist gemessen (ein Vergleich), nicht zugesagt.
- **Das Schema** `public/downloads/grundschutzpp-katalog.schema.json` (JSON Schema, Draft 2020-12) beschreibt die Form für Dritte: Pflichtfelder, Typen, Form von `id`, `uuid` und `aufwand`, `pflichtgrad` als MUSS/SOLLTE/KANN. Zusätzliche Felder sind erlaubt. `test_katalog_schema.py` prüft die Datei damit und lässt sich nicht von einem unbekannten Schlüsselwort täuschen. Es ist von Hand geschrieben (Quelle `scripts/grundschutzpp-katalog.schema.json`, der Generator kopiert es in die Downloads, weil er diesen Ordner bei jedem Lauf leert): Ändert sich die Form, ändert man es bewusst. Es zählt zur Zusage: Eine Änderung, die das Schema für eine bisher gültige Datei verschärft, erhöht `schema_version`.
- **Was das Schema nicht prüft:** den Inhalt des BSI-Katalogs, und dass ein Feld "dasselbe bedeutet" wie vorher. Ein umgedeutetes Feld mit gleicher Form fällt nicht auf, das bleibt Sorgfalt beim Review.

## Ergänzung 2026-12-17: Gruppen und Tags

Die Datei nannte bisher nur die 20 Praktiken. Der Katalog gliedert die Anforderungen aber in Gruppen der zweiten Ebene mit Titel (zum Beispiel `NOT.4` "Datensicherung") und versieht Anforderungen mit Tags (`tags.csv` des BSI). Wer nach Themen gliedern oder filtern wollte, musste den OSCAL-Katalog selbst lesen. Die Datei enthält jetzt zusätzlich:

- zwei oberste Felder: `gruppen` (`id`, `uuid`, `titel`, `praktik_id`) und `tags` (`tag`, `bedeutung`, die ganze Liste des BSI; heißt seit der Ergänzung unten `tag_verzeichnis`),
- je Anforderung `gruppe_id` (die Gruppe der zweiten Ebene, auch für Unteranforderungen) und `tags` (in der Reihenfolge des Katalogs, leer, wenn es keine gibt).

Das ist additiv, die `schema_version` bleibt 1, und die Datei der Seite bleibt byte-gleich. Im Schema stehen die Felder als **optional**, nicht als Pflicht: Ein Pflichtfeld würde frühere, gültige Dateien ablehnen, und das wäre nach der Zusage eine Erhöhung der Version. Der Generator schreibt sie ab jetzt immer. Wer sie braucht, prüft, ob sie vorhanden sind.

**Eine Eigenschaft der Daten, die man kennen muss:** Die `id` einer Gruppe ist eindeutig, ihre `uuid` **nicht**. Gruppen mit demselben Titel in verschiedenen Praktiken tragen dieselbe `uuid` (Stand 04.12.2026: 120 UUIDs für 140 Gruppen, "Grundlagen" in 15 Praktiken, "Compliance-Management" in 4, "Risiko" in 3, "Freigabe" in 2). Die `uuid` benennt das Thema, nicht die einzelne Gruppe. Gleiche `uuid` bedeutet in diesem Stand immer gleichen Titel und umgekehrt, und der Generator prüft das. Wer eine einzelne Gruppe meint, nimmt die `id`.

Geprüft am 2026-12-17: Der Generator liest Gruppen, Gruppenzugehörigkeit und Tags in `check_export` auf einem zweiten Weg aus dem Rohkatalog nach. Außerdem stimmen `jq` über den Rohkatalog und die Datei bei allen 140 Gruppen, allen 1001 Zugehörigkeiten und allen Tags überein (470 Anforderungen haben Tags). Fünf absichtliche Fehler im Generator (falsche Gruppe, leere Tags, immer dieselbe UUID, fehlende Gruppe, ein Feld nicht als nur für Werkzeuge geführt) brechen den Lauf ab. Die Datei wächst von 882 184 auf 953 143 Bytes (gzip 109 416 auf 122 971).

**Nicht geprüft:** ob `id` und `uuid` der Gruppen zwischen zwei Katalogständen stabil bleiben. Der Vergleich zweier Stände wurde nur für Anforderungen gemacht.

## Ergänzung 2026-12-17: Feldnamen vor der ersten Veröffentlichung

Vor dem ersten Deploy (die Datei war nie öffentlich, die URL lieferte 404) wurden zwei Dinge geändert, die danach eine Erhöhung von `schema_version` gekostet hätten:

- **`tags` oben heißt jetzt `tag_verzeichnis`.** Vorher hieß ein Feld zweimal `tags`, in zwei Formen: oben eine Liste von Objekten (`tag`, `bedeutung`), an jeder Anforderung eine Liste von Namen. Wer die Datei liest, konnte die beiden verwechseln. An der Anforderung bleibt `tags`, wie das BSI die Eigenschaft nennt. Die Namen dort stehen im `tag_verzeichnis`.
- **Neu ist `stand_iso`** (`2026-12-04`), dasselbe Datum wie `stand` (`04.12.2026`) nach ISO 8601. Werkzeuge rechnen und sortieren damit, ohne das deutsche Format umzuwandeln. `stand` bleibt, weil es gleich dem `stand` der Seitendatei ist und die Prüfung diese Gleichheit verlangt. Der Generator nimmt `stand_iso` direkt aus dem Katalog (`last-modified`), `check_export` rechnet es auf dem umgekehrten Weg aus `stand` nach. `stand_iso` ist im Schema Pflicht, weil es keine veröffentlichte Datei ohne das Feld gibt.

`schema_version` bleibt `1`: Die Zusage gilt ab der Veröffentlichung. Die Seitendatei ist byte-gleich geblieben.

## Ergänzung 2026-12-18: UUID der Parameter, und wenn das BSI die Form der ID ändert

Weiter vor dem ersten Deploy:

- **Neu ist `parameter_uuid` an jeder Zeile von `festlegungen`**, die eigene UUID des Parameters (`alt-identifier` am Parameter, nicht an der Anforderung). Alle 225 Parameter des Katalogs tragen eine. Wer gewählte Werte für Festlegungen speichert, braucht einen Schlüssel, der Umnummerierungen übersteht. Die Parameter-ID des BSI (`gc.1.1-prm1`) enthält die Kennung der Anforderung und wandert mit ihr: Zwischen den BSI-Commits `10f3c22` und `c770407` (Umnummerierung vom 2026-11-23) änderten sich 9 von 224 Parameter-IDs, ihre UUIDs blieben (zum Beispiel `det.3.1.6-prm1` zu `det.3.2.6-prm1`). Schwerer wiegt: Eine ID wurde für einen **anderen** Parameter wiederverwendet. `det.3.6-prm1` war in `10f3c22` der Platzhalter „bestimter Ereignisse“ (UUID `78da6ae2-…`), in `c770407` ist es „bei Erreichen eines bestimmten Schwellwertes oder regelmäßig“ (UUID `5ccd6109-…`). Ein an die ID gehängter Wert stünde nach dem Update ohne Meldung beim falschen Parameter. Unabhängig nachgezählt mit eigenem Code, ohne den Generator. Auch ein OSCAL-System-Sicherheitsplan setzt Werte je Parameter (`set-parameter`). Das Feld heißt nicht `uuid`, weil `id` in derselben Zeile die Kennung der Anforderung ist und ein `uuid` daneben als deren UUID gelesen würde. Es ist im Schema Pflicht, aus demselben Grund wie `stand_iso`. Die Seitendatei bekommt es nicht und ist byte-gleich geblieben. `check_export` prüft auf eigenem Weg: jede UUID genau einmal, jede die eines Parameters genau dieser Anforderung mit genau diesem Platzhalter, alle Parameter kommen vor.
- **Die Form der ID.** Das BSI nennt als Zielbild `_<uuid>` als `id` von Anforderungen, Gruppen und Parametern, die lesbare Kennung stünde dann im Prop `label` (Stand-der-Technik-Bibliothek, `documentation/datamodel/OSCAL-Felder-BSI.md`, Stand 2026-12-16). Heute trägt keine Anforderung diese Form. Seitenadressen, Anker und das Feld `id` dieser Datei bauen auf der lesbaren Kennung auf. Der Generator rechnet **nicht** um, weil das Zielbild noch nicht stimmig ist: Untergruppen tragen heute als `label` nur eine laufende Nummer (`GC.1` hat `1`), dasselbe Prop trägt bei Praktiken die Beschreibung, und das `label` einer Anforderung kann sich laut BSI je Profil ändern. Stattdessen bricht er ab (`check_kennungen`), sobald eine Kennung nicht mehr lesbar ist, statt still falsche Seiten zu bauen. Für diese Datei heißt das: Ändert sich die Herkunft von `id`, ist das nach der Zusage eine Umdeutung und erhöht `schema_version`. Die `uuid` bleibt davon unberührt, sie ist schon heute der Schlüssel.

## Ergänzung 2026-12-18 (2): Umsetzungshinweis und Ergebnis-Zusatz

Jetzt nach der Veröffentlichung, deshalb im Schema **optional**: Dateien ohne die Felder bleiben gültig, `schema_version` bleibt `1`.

- **Neu ist `erlaeuterung`** an jeder Anforderung, direkt hinter `anforderung`: der Umsetzungshinweis des BSI (OSCAL-Teil `guidance`), mit Platzhaltern als `[Label]` wie in `anforderung`, leer, wo es keinen gibt. Der Text ist Markdown, wie ihn das BSI veröffentlicht: Er kann Links der Form `[Text](URL)` enthalten. Ein Werkzeug darf eckige Klammern dort also nicht als Platzhalter lesen.
- **Neu ist `ergebnis_zusatz`** direkt hinter `ergebnis` (OSCAL-Eigenschaft `result_specification` am Teil `statement`), leer, wo es keinen gibt.

Warum: Das Änderungsprotokoll vergleicht diese beiden Felder schon. Wer zwei Stände der Datei verglich, sah bisher Änderungen nicht, die das Protokoll meldet. Über alle Stände seit Juli 2026 änderte sich der Umsetzungshinweis elfmal, der Ergebnis-Zusatz zweimal (gezählt über die UUID, mit eigenem Code, ohne den Generator). Mit beiden Feldern sehen Datei und Protokoll dieselben Felder, und ein Vergleich lässt sich Feld für Feld gegen das Protokoll prüfen.

Die Seitendatei bekommt beide Felder nicht und ist byte-gleich geblieben. Die Datei für Werkzeuge wird damit etwa doppelt so groß, weil die Umsetzungshinweise länger sind als die Anforderungen. `check_export` liest beide Felder auf einem eigenen Weg aus dem Rohkatalog und vergleicht sie, dazu kommt der Test `HinweisUndErgebnisZusatz`. Gegenprobe: Wenn der Generator den Text der Anforderung statt des Hinweises schreibt oder den Zusatz leer lässt, hält er an.

## Ergänzung 2026-12-18 (3): Der BSI-Stand vom 18.12. mit UUIDs als `id`

Das BSI hat das Zielbild umgesetzt (Commit `6d4a2b8`): `id` ist bei Praktiken, Gruppen, Anforderungen und Parametern `_<uuid>`, die lesbare Kennung steht im Prop `label`, auch bei Untergruppen vollständig (`GC.1`). Die Einwände oben (laufende Nummer als `label`, Beschreibung im `label`) sind damit erledigt: Die Beschreibung der Praktiken steht jetzt im Teil `overview`.

- **`id` dieser Datei bleibt, was sie war:** die lesbare Kennung, jetzt aus `label` statt aus `id` des BSI. Für Leser dieser Datei ändert sich kein Wert und keine Bedeutung von `id`. Das ist keine Umdeutung im Sinne des Satzes oben, `schema_version` bleibt 1. Geprüft: Mit dem alten Stand ergibt der Generator mit der Übersetzung dieselben Dateien Byte für Byte (dafür ist die Liste der bekannten Auffälligkeiten dieses Stands, `PARAMETER_UNBENUTZT_BEKANNT`, zu leeren: sie gilt nur für ihn), und auf dem neuen Stand stimmen `id`, `uuid`, Titel, Text, Pflichtgrad, Aufwand, Praktik und Gruppe aller 1014 Anforderungen mit einer eigenen Auswertung der Rohdaten überein (ohne Generator-Code).
- **`gruppe_id` fehlt jetzt auch bei Anforderungen ohne Gruppe.** Die vier Anforderungen der neuen Praktiken `RRM` und `RBT` hängen direkt an der Praktik. Eine Gruppe zu erfinden (etwa `RRM`) widerspräche dem Muster des Felds und den Daten. Das Feld war schon optional; neu ist der zweite Grund für sein Fehlen, beschrieben im Schema. Wer bisher annahm, eine Datei mit `gruppen` habe an jeder Anforderung eine `gruppe_id`, muss das anpassen. Das ist der Grenzfall dieser Ergänzung: keine geänderte Bedeutung eines vorhandenen Werts, aber eine Annahme, die nicht mehr trägt. Die Version bleibt; die Entscheidung trifft der Maintainer mit dem Merge.
- **`praktik_id` ist nicht mehr immer das Präfix von `id`.** RISK.1.1, 1.3 und 1.5 stehen in `RRM`, RISK.1.10 in `RBT`. Der Wert von `praktik_id` war immer die Praktik aus dem Baum und bleibt es; wer die Praktik aus der Kennung abgeleitet hat, bekommt sie jetzt falsch. Diese Website hatte dieselbe Annahme an neun Stellen (Generator, Komponenten, Kurzlinks), sie sind umgestellt.
- **Gruppen-UUIDs** sind seit diesem Stand eindeutig (vorher teilten 4 Gruppen gleichen Titels eine). Zugesagt ist das nicht, das Schema sagt es so.
- **Platzhalter stehen jetzt auch in `ergebnis` und `ergebnis_zusatz`** (sechs Anforderungen, vorher nie). Sie erscheinen dort wie im Anforderungstext als `[Label]`; eine Prüfung stellt sicher, dass kein Platzhalter roh in einer Exportdatei steht.
- **Zwei Parameter stehen nicht im Anforderungstext:** der von DET.5.8.1 („regelmäßig“) steht nirgends, der von REA.2.7 („vordefinierter Kriterien“) nur im Ergebnis. Eine Festlegung ist ein Platzhalter im Anforderungstext, diese zwei also nicht; sie stehen nicht in `festlegungen`. Der Generator kennt genau diese zwei (`PARAMETER_UNBENUTZT_BEKANNT`) und bricht ab, sobald sich daran etwas ändert. Ein Parameter von RISK.1.1 trägt noch die alte Form der id (`risk.1.1-prm1`); das ist in sich stimmig und ändert nichts.

## Alternativen

- **A: Das Feld `uuid` in die bestehende Datei.** Zuerst umgesetzt, dann verworfen. Die Datei wüchse um 46 046 Bytes (roh, +5,5 Prozent) und um 28 149 Bytes gzip (+35 Prozent: UUIDs lassen sich kaum komprimieren), und die Exportseite lädt sie bei jedem Aufruf. Ich hatte das anfangs nur als 5,6 Prozent roh genannt, das war zu klein gerechnet.
- **B: Die Seite lädt weiter eine schlanke Datei, die UUID nur in einer Zuordnungsdatei `id → uuid`.** Wenig Bytes, aber Werkzeuge müssten zwei Dateien zusammensetzen.
- **Eine Spalte `UUID` in CSV und Excel.** Sinnvoll für alle, die ihren Stand in Excel führen, aber ein eigener Schritt: Der Excel-Schreiber hat eine feste Spaltenliste, eine neue Spalte braucht einen Test in echtem Excel.
- **Die UUID im Anker der Seite.** Verworfen: Der Anker bleibt die ID, sonst brechen bestehende Links.
- **Eine eigene, hier vergebene Kennung.** Verworfen: Das BSI hat schon eine.
- **Nichts tun.** Das Risiko bliebe bei allen, die die Downloads nutzen.

## Was gemessen wurde und was offen ist

Gemessen am 2026-12-17, in einer frischen Kopie mit dem festgelegten BSI-Commit (`src/data/upstream.json`):

- Der **unveränderte** Generator reproduziert alle eingecheckten Dateien ohne Abweichung.
- Mit der Änderung ist `grundschutzpp-anforderungen.json` **byte-gleich** zu vorher (`cmp` gegen `main`). Neu ist nur `grundschutzpp-katalog.json`: 882 184 Bytes roh, 109 416 Bytes gzip (Stufe 6). Wer die Datei nicht lädt, merkt nichts.
- Die 1001 UUIDs der Katalogdatei stimmen mit `jq` über den Rohkatalog überein (anderes Werkzeug, anderer Gang), eine UUID je Anforderung.
- Gegenproben: Vertauschte UUIDs bleiben eindeutig und gültig und fallen nur im Vergleich mit dem Rohkatalog auf. Eine `uuid` in der Seitendatei und eine Abweichung der Katalogdatei von der Seitendatei schlagen an.
- **Ein dritter, bewusst grober Weg widersprach der Datei, und der Fehler lag bei dem Weg** (die erste `alt-identifier` nach der ID ist bei Parametern die des Parameters). Daraus kam der Stolperstein und die Prüfung.

Offen:

- Der Vergleich zeigt **eine** Umstellung zwischen **einem** Paar von Commits. Er belegt, dass die UUIDs eine Umnummerierung überstehen, nicht, dass sie es immer tun. Eine Zusage des BSI dazu wurde nicht gelesen.
- Der Dateiname und das Schema sind ein öffentlicher Vertrag. Wer sie ändert, ändert sie für Dritte.
- **Versionierte Pfade und Stände als Momentaufnahmen sind zurückgestellt.** Ein Pfad wie `/downloads/v1/grundschutzpp-katalog.json` verspricht, dass v1 abrufbar bleibt, also die Übergangszeit, die die Zusage bewusst nicht gibt. Er lässt sich nachrüsten: Die unversionierte URL bleibt "immer die neueste", bei `schema_version` 2 entstehen `/v1/` (eingefrorene Form) und `/v2/`. Beachten: `/v1/` hieße "Schema 1 mit aktuellen Daten", nicht "eingefrorene Daten". Davon getrennt ist die Archivierung von Ständen (zum Beispiel ein Tag je BSI-Stand, damit sich "geprüft gegen Stand 04.12.2026" später nachvollziehen lässt). Sie kostet Speicher und Pflege und braucht ein eigenes ADR. Ob jemand sie braucht, ist nicht belegt.
- **Auslöser ist ein Ereignis, nicht eine Zählung.** Wir können nicht verlässlich feststellen, ob jemand die Datei benutzt: Der Server-Log (`docker/nginx.conf`, ohne Adresse) zählt Abrufe je Datei, kennt aber keinen User-Agent und trennt Browser nicht von Werkzeugen. Zwischengespeicherte Abrufe, Firmen-Proxys und Werkzeuge hinter einer Firewall tauchen gar nicht auf. Kein Signal heißt nicht, dass niemand sie nutzt. Deshalb gilt: **Vor der ersten Erhöhung von `schema_version` prüfen wir die Abrufe, kündigen die Änderung vorab öffentlich an (Änderungsprotokoll) und entscheiden dann über `/v1/` und die Übergangszeit.** Ein freiwilliger Ort zum Melden (eine Issue-Vorlage "Ich nutze die Datei") wäre ein möglicher Schritt, ist aber noch nicht eingerichtet.
- Bau, Exportseite und Browser-Tests liefen nicht bei mir, sondern in der CI. Die Seitendatei ist unverändert, das Risiko dort ist klein.

## Konsequenzen

### Positiv

- Es gibt einen Schlüssel, der Umnummerierungen übersteht, in einer öffentlichen Datei mit fester Schemaversion.
- Die Exportseite und alle bestehenden Leser bleiben unberührt, ohne Mehrverkehr.
- Die neue Angabe wird auf einem unabhängigen Weg geprüft.

### Negativ / Trade-offs

- Zwei JSON-Dateien mit fast gleichem Inhalt: 882 KB zusätzlich im Repository und im Auslieferungspaket, seit den Umsetzungshinweisen (Ergänzung 2026-12-18 (2)) rund 1,8 MB. Beide entstehen aus derselben Funktion, ein Auseinanderlaufen fängt `check_export`.
- Ein neuer öffentlicher Vertrag, der gepflegt werden muss.
- CSV und Excel haben die UUID weiter nicht.

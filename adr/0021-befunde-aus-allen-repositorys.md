# 0021. Das Befund-Register umfasst alle Angebote der Organisation

## Status

Angenommen.

## Datum

2026-12-20

## Kontext

Das Register unter `/befunde/` (ADR 0009) sammelt Ungereimtheiten in den Daten des BSI und eigene Fehler dieser
Website. Seit Dezember 2026 veröffentlicht die Organisation neben der Website zwei weitere Angebote: die Daten für
Sprachmodelle (`grundschutz-docs/rag`, Seite `/daten/rag/`) und die geprüften Daten (`grundschutz-docs/catalog`,
Seite `/daten/catalog/`). Beide verlinkt die Website, und wer sie nutzt, kommt meist über sie.

Am 20. Dezember 2026 wurde ein Fehler in den Daten für Sprachmodelle gefunden: zwei Tage lang UUIDs statt Kennungen
und Links ins Leere. Er steht als Befund im Register. Dabei zeigte sich:

- Ob ein Befund ein Fehler des BSI oder ein eigener ist, und wo er lag, steht bisher nur als freier Text in
  `meldung.kanal` („Eigener Fehler, behoben im selben Repository“). „Im selben Repository“ ist nicht mehr eindeutig.
- Offene Befunde über die Daten des BSI haben gar keinen Kanal; sie sind nur daran erkennbar, dass sie keinen eigenen
  Fehler nennen.
- Die Einleitung des Registers spricht von Fehlern „auf dieser Seite“.

## Entscheidung

- **Das Register umfasst alle öffentlichen Angebote der Organisation**: die Website, die Daten für Sprachmodelle und
  catalog, dazu wie bisher die Daten des BSI. Ein eigener Fehler steht hier, egal in welchem Repository er lag, weil
  Lesende den Angeboten über diese Website vertrauen.
- **Jeder Befund nennt seinen Bereich**, Pflichtfeld `bereich`:

  | Wert | Anzeige | Bedeutung |
  |---|---|---|
  | `bsi` | Daten des BSI | Katalog, Mapping-Datei, Tabellen oder Standards des BSI |
  | `website` | Diese Website | ein eigener Fehler auf grundschutz-docs.de |
  | `daten-rag` | Daten für Sprachmodelle | ein eigener Fehler in `grundschutz-docs/rag` |
  | `catalog` | Geprüfte Daten (catalog) | ein eigener Fehler in `grundschutz-docs/catalog` |

- **Bereich und Kanal widersprechen sich nicht**: Ein Befund mit einem anderen Bereich als `bsi` hat einen
  Meldekanal, der mit „Eigener Fehler“ beginnt, und umgekehrt. Ein Test prüft das.
- Die Seite eines Befunds, die Liste und der Feed nennen den Bereich.

## Alternativen

- **Ein Register je Repository.** Abgelehnt: drei Orte, die niemand zusammen liest, und ein Fehler in den Daten wäre
  dort, wo die Nutzer der Website nicht hinschauen.
- **Das Feld „Repository“.** Abgelehnt: Lesende denken in Angeboten, nicht in Repository-Namen, und für die Daten des
  BSI gibt es kein Repository der Organisation.
- **Den Bereich aus dem Kanal ableiten.** Abgelehnt: Der Kanal ist freier Text, und offene Befunde haben keinen.

## Folgen

- Alle 19 bestehenden Befunde bekommen ihren Bereich: 11 `website`, 1 `daten-rag`, 7 `bsi` (zugeordnet nach dem
  Meldekanal; der Test aus der Entscheidung bestätigt die Zuordnung).
- Ein neuer Befund ohne Bereich bricht den Build (Schema).
- Ein Fehler in catalog, der veröffentlichte Daten betrifft, wird künftig hier als Befund mit Bereich `catalog`
  festgehalten.

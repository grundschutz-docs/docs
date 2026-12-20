# 0022. Die Seite liest die Daten des BSI nur aus der Freigabe von catalog

## Status

Angenommen (umgesetzt mit #176, 2026-12-20).

## Datum

2026-12-20

## Kontext

Bis hierher las der Sync (`sync-catalog.yml`) die sieben Eingabedateien direkt aus dem Repository des BSI, mit dessen
ganzer Historie für das Änderungsprotokoll. `generated.yml` holte den BSI-Commit aus `src/data/upstream.json`. Jede
Prüfung des Stands lag im Generator dieser Seite.

catalog ist seit seiner ADR 0005 die einzige Stelle der Organisation, die beim BSI liest. Es prüft jeden neuen Stand
(Form, zwei Leser, Historie des BSI), ein Mensch gibt ihn durch einen Merge frei, und seit ADR 0006 haben freigegebene
Stände eine Kennung (`fg1:…`) und einen Leser, den andere Repositorys kopieren. rag liest seit dem 2026-12-20 so.
Solange diese Seite weiter direkt beim BSI las, stimmte „catalog ist die einzige Stelle“ nicht, und die Seite konnte
einen Stand zeigen, den niemand freigegeben hatte, zum Beispiel einen Commit auf einem Arbeitszweig des BSI.

Dazu lag der Schlüssel der Sync-App im selben Job wie der Generator, der die Daten des BSI verarbeitet.

## Entscheidung

1. **Die Seite liest die Daten des BSI nur aus dem freigegebenen Stand von catalog**, nur die Dateien in
   `freigabe-bedarf.json`, jede durch `reader/read_freigabe.py` (Kopie aus catalog, Apache-2.0) auf Größe und SHA-256
   geprüft. `scripts/freigabe.py` schreibt die geprüften Dateien in einen eigenen Ordner, aus dem der Generator wie
   bisher über die `GRUNDSCHUTZPP_*`-Variablen liest. Einen Standardpfad in einen Klon des BSI gibt es nicht mehr.
2. **Das Änderungsprotokoll kommt aus der Geschichte der Freigaben**, nicht aus der des BSI. Jeder frühere Stand wird
   aus catalog geholt (`git archive`) und vom selben Leser geprüft. Commit und Datum eines Eintrags sind `bsi_commit`
   und `bsi_datum` der Freigabe, also dieselben Werte wie vorher. Gegenprobe vor der Umstellung: `changelog.json` aus
   den 20 Freigaben neu berechnet ist Byte für Byte gleich dem bisherigen; ein weggelassener Stand und eine geänderte
   Anforderung werden erkannt.
3. **`src/data/upstream.json` nennt die Freigabe**: Kennung, BSI-Commit und -Datum, `fb1` und den Commit von catalog,
   der den Stand freigegeben hat. Gelesen wird nur ein freigegebener Stand: Der Ordner im Checkout von catalog ist
   unverändert, gleicht dem Ordner an dem Commit, der ihn freigegeben hat, und dieser Commit liegt auf `main` von
   catalog (sonst hält `scripts/freigabe.py` an; ein Zweig oder ein noch nicht gemergter Kandidat erreicht die Seite
   so nicht). Der Generator prüft vor dem Schreiben, dass jede gelesene Eingabe Byte für Byte die Datei dieses Stands
   ist. Ein Stand, der in der Geschichte von catalog nach späteren Ständen noch einmal vorkommt, hält das
   Änderungsprotokoll an, statt es still zurückzusetzen. `generated.yml` baut aus catalog an diesem Commit nach.
4. **Schlüssel und Generator sind getrennt**: Der Job `sync` liest und erzeugt ohne Schlüssel; der Job `pr` hält den
   Schlüssel (Umgebung `sync`, nur `main`), führt keinen Generator aus und übernimmt nur reguläre Dateien unter den
   `add-paths` (`scripts/sync_paket.py`, eine Liste für beide Jobs).
5. **Stündlich** zur Minute 37, zwischen der Schleuse von catalog (17) und dem Export von rag (47).

## Folgen

- Ein neuer Stand des BSI erscheint als Sync-PR erst, nachdem er in catalog freigegeben ist, dafür innerhalb etwa
  einer Stunde danach.
- Lokal braucht der Generator einen Klon von catalog mit ganzer Historie statt eines Klons des BSI.
- Der Generator prüft weiter selbst (Form, Zahlen, Änderungsprotokoll); die Schleuse ersetzt diese Prüfungen nicht.
- Ob der Sync-PR automatisch gemergt wird, sobald alle Prüfungen grün sind, ist eine eigene Entscheidung (offen).

## Alternativen

- **Weiter direkt beim BSI lesen und catalog nur zum Vergleich nutzen**: zwei Quellen, die auseinanderlaufen können;
  die Seite könnte einen nicht freigegebenen Stand zeigen.
- **Den Generator auf Bytes im Speicher umbauen** (wie der Export von rag): rund 6500 Zeilen öffnen die Dateien an
  vielen Stellen über Pfade. Der eigene Ordner pro Lauf ist eine Stufe weniger streng, aber nur dieser Lauf schreibt
  hinein.

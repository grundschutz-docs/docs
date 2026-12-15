# 0018. Content-Security-Policy mit Hashes je Seite

## Status

Angenommen.

## Datum

2026-12-15

## Kontext

Bis zum 2026-12-15 hatte die Seite eine Content-Security-Policy ohne `script-src`. Sie verbot Einbetten in fremde
Seiten, `<object>` und fremde Formularziele, ließ aber jedes Skript zu. Eine Regel für Skripte fehlte, weil die
Seiten Inline-Skripte brauchen (Farbschema, Suche, Status-Leiste, Download-Zählung).

Bestand am 2026-12-15: 599 Seiten, 26 verschiedene Inline-Skripte, ein Inline-Handler
(`onclick="window.print()"` am Druckknopf, auf jeder Seite), ein fremdes Skript (Plausible) und ein fremder Dienst,
den das Formular-Widget anfragt. Pagefind sucht mit WebAssembly.

## Entscheidung

- **Jede Seite bekommt eine Richtlinie mit `script-src`**, die genau ihre Inline-Skripte per SHA-256-Hash erlaubt,
  dazu Skripte der eigenen Herkunft und Plausible. `'unsafe-inline'` und `'unsafe-eval'` gibt es für Skripte nicht.
  Erlaubt ist `'wasm-unsafe-eval'`. Es lässt nur das Übersetzen von WebAssembly zu (für Pagefind), kein `eval()`.
- **Ein eigenes Skript nach dem Build** (`scripts/csp.mjs`, eingebunden als letzte Integration in
  `astro.config.mjs`) liest jede gebaute Seite, hasht die Inline-Skripte und schreibt die Richtlinie als
  `<meta http-equiv="Content-Security-Policy">` direkt hinter `<meta charset>`.
- **Der Build bricht ab** bei einem Inline-Handler (`onclick=…`) oder bei einem Skript von einer Herkunft, die nicht
  erlaubt ist. Beides würde der Browser blockieren. So fällt es beim Bauen auf, nicht beim Besucher.
- **Erlaubte Herkünfte kommen aus denselben Variablen wie die Einbindung** (`PLAUSIBLE_SCRIPT_URL`, `FEEDBACK_URL`).
  Ein Fork ohne diese Variablen bekommt die strengste Richtlinie.
- **Der bisherige Header bleibt** (`docker/security-headers.conf`) für `frame-ancestors` und die übrigen Direktiven.
  `frame-ancestors` wirkt in einem `<meta>` nicht. Der Browser wendet beide Richtlinien an.
- **Stile** bleiben bei `'self' 'unsafe-inline'`: Starlight und Expressive Code setzen `style`-Attribute
  (rund 37.600 im Build). Eingeschleuste Stile sind hier das kleinere Risiko.

## Alternativen

- **Astros eingebaute CSP (`security.csp`).** Am 2026-12-15 ausprobiert. Drei Inline-Skripte bekamen keinen Hash (der
  Pagefind-Lader aus `Search.astro` mit `define:vars` und das Sidebar-Skript von Starlight), der Browser blockierte
  sie auf jeder Seite. Ein eigenes Skript hasht, was tatsächlich in der Seite steht, egal welche Komponente es
  erzeugt hat.
- **Richtlinie als HTTP-Header aus nginx.** Die Hashes sind je Seite verschieden. Als Header bräuchte nginx eine beim
  Build erzeugte Datei je Seite oder eine Sammelliste aller Hashes für alle Seiten. Die Konfiguration wäre nicht mehr
  statisch, und der nginx-Test müsste den Build kennen.
- **Nonces statt Hashes.** Brauchen einen Server, der jede Antwort neu schreibt. Die Seite ist statisch.
- **`'unsafe-inline'` für Skripte.** Hebt den Schutz gegen eingeschleuste Inline-Skripte auf, also den Hauptzweck.

## Konsequenzen

### Positiv

- Ein Skript, das beim Bauen nicht in der Seite stand und nicht von einer erlaubten Herkunft kommt, läuft nicht.
- Neue Inline-Handler oder fremde Skripte fallen beim Bauen auf.
- Drei Tests: `csp.test.mjs` (Bausteine), `test_csp.py` (jede gebaute Seite, Hashes in Python nachgerechnet) und
  `csp.test.cjs` (Browser: 0 Verstöße auf 14 Seiten, Suche, Baustein-Leiste, Druckknopf, Farbschema). Jeder hat
  eine Gegenprobe.

### Negativ / Trade-offs

- Die Richtlinie schützt nicht vor einem Skript, das schon beim Bauen in der Seite steht. Auch das bekommt seinen
  Hash. Dagegen schützt der Generator: Er maskiert `<` und `{` in Katalogtexten (`mdx_safe()`) und bricht ab, wenn
  ein Titel Markup-Zeichen enthält (`check_titel()`).
- Jede Seite ist um die Richtlinie größer (1,4 bis 1,7 KB vor der Kompression, gemessen am 2026-12-15).
- `<meta>` kennt kein `report-to`. Verstöße bei Besuchern sieht nur deren Browserkonsole.
- Ein Skript, das zur Laufzeit ein weiteres Inline-Skript oder einen Handler erzeugt, wird blockiert. Am 2026-12-15
  gab es keines. Der Browser-Test findet es, sofern die betroffene Seite in seiner Liste steht.

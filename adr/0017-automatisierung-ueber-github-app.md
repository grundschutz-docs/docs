# 0017. Automatisierung über eine GitHub App statt über persönliche Tokens

## Status

Angenommen. Im Repository `docs` umgesetzt (#122). Im Repository `rag` folgt der tägliche Export.

## Datum

2026-12-15

## Kontext

Der tägliche Abgleich mit dem BSI-Katalog (`sync-catalog.yml`) öffnet einen Pull Request, sobald sich der Katalog
ändert. Ein PR, den der Workflow mit dem eingebauten `GITHUB_TOKEN` öffnet, startet keine weiteren Workflows. GitHub
verhindert so Endlosschleifen. Ohne CI kommt ein Sync-PR aber nicht an den zwölf Pflicht-Checks des Branch-Schutzes
vorbei.

Bis zum 2026-12-15 lag dafür ein persönlicher Token des Maintainers im Secret `SYNC_PR_TOKEN`. Das hatte drei Nachteile:

- Der Token handelte **als die Person**. Commits und PRs des Bots erschienen unter dem persönlichen Konto, und der
  Token hatte so viele Rechte wie das Konto in diesem Repository.
- Er **lief nach 90 Tagen ab**, zuletzt am 2027-02-02. Danach wären Sync-PRs still ohne CI geblieben.
- Er hing an **einer Person**. Fällt das Konto weg, fällt der Sync weg.

Im Repository `rag` pusht der tägliche Export direkt auf `main`. Dort fehlt bisher ein Branch-Schutz, weil der
Export sonst nicht schreiben könnte.

## Entscheidung

Automatisierte Schreibzugriffe laufen über die GitHub App **`grundschutz-docs-sync`**. Sie gehört der Organisation,
nicht einer Person.

- **Rechte:** nur `contents: write`, `pull_requests: write` und `metadata: read`. Keine Webhooks, keine Ereignisse.
  Installiert nur auf `docs` und `rag`, nicht auf allen Repositories der Organisation.
- **Token:** Der Workflow erzeugt bei jedem Lauf mit `actions/create-github-app-token` einen Token, der eine Stunde
  gilt. Eingaben sind die Client-ID (Organisationsvariable `SYNC_APP_CLIENT_ID`) und der private Schlüssel
  (Organisationssecret `SYNC_APP_PRIVATE_KEY`).
- **Identität:** Autor und Committer sind `grundschutz-docs-sync[bot]`. Ein Bot-Commit ist auf den ersten Blick von
  einem menschlichen Commit zu unterscheiden.
- **Kein Rückfall** auf `GITHUB_TOKEN` oder einen persönlichen Token. Fehlt die App, bricht der Lauf sichtbar ab,
  statt einen PR ohne Prüfungen zu öffnen.
- **Schlüssel:** Der private Schlüssel liegt nur im Secret und in einem Passwortmanager, nie als Datei im Repository
  oder auf einem Rechner. Er wird einmal im Jahr erneuert: neuen Schlüssel erzeugen, Secret ersetzen, Sync von Hand
  starten, den alten Schlüssel in den App-Einstellungen löschen.
- **`rag`:** Der Export pusht mit demselben Token. Die App ist dann die einzige Ausnahme vom Branch-Schutz auf `main`.

## Alternativen

- **Persönlichen Token alle 90 Tage erneuern.** Verworfen: Der Token handelt weiter als die Person, und ein
  vergessener Termin fällt erst auf, wenn ein Sync-PR ohne CI dasteht.
- **Persönlichen Token ohne Ablaufdatum.** Verworfen: Ein Schlüssel mit den Rechten des Maintainers, der nie abläuft,
  ist das größere Risiko als der Aufwand der Erneuerung.
- **Eigenes Maschinenkonto mit Token.** Verworfen: ein weiteres Konto mit Passwort und Zwei-Faktor-Anmeldung, das
  gepflegt werden muss, und dessen Token wieder abläuft. Nach den Nutzungsbedingungen von GitHub darf eine Person neben
  ihrem eigenen Konto höchstens ein kostenloses Maschinenkonto führen und ist für dessen Handlungen verantwortlich
  ([Terms of Service](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service), B.3, abgerufen
  2026-12-15). Das Konto hinge also wieder an einer Person. Die Rechte wären nicht feiner als bei einer App.
- **Sync-PRs mit `GITHUB_TOKEN` öffnen und die CI von Hand anstoßen** (PR schließen und wieder öffnen). Verworfen: ein
  Handgriff bei jedem Sync, und die Pflicht-Checks hängen davon ab, dass er nicht vergessen wird.
- **Den Sync direkt auf `main` schreiben lassen.** Verworfen: Ein Katalog-Update soll gelesen werden, bevor es live
  geht (CONTRIBUTING.md, „Green isn't the same as right“).

## Konsequenzen

### Positiv

- Sync-PRs starten die CI, ohne dass ein Token abläuft.
- Die App hat weniger Rechte als jeder persönliche Token und erreicht nur zwei Repositories.
- Bot-Commits sind als solche erkennbar, die Historie bleibt nach Personen und Automatik getrennt.
- In `rag` wird ein Branch-Schutz möglich, obwohl der Export direkt pusht.

### Negativ / Trade-offs

- Ein privater Schlüssel, der nicht abläuft. Wer ihn hat, kann in `docs` und `rag` schreiben, bis er gelöscht wird.
  Deshalb die jährliche Erneuerung und die Ablage nur im Secret und im Passwortmanager.
- Eine Action mehr in der Lieferkette (`actions/create-github-app-token`), auf einen Commit festgelegt wie alle
  anderen.
- Die Einrichtung hat drei Schritte an verschiedenen Stellen: App anlegen, in der Organisation installieren, Variable
  und Secret setzen. Fehlt die Installation, meldet der Token-Schritt nur „Not Found“ (so am 2026-12-15 passiert).

Am 2026-12-15 geprüft: Der Token-Schritt läuft durch, der Sync danach auch. Einen PR gab es nicht, weil sich am Katalog
nichts geändert hatte. Ob die App pushen und PRs öffnen darf, zeigt erst der nächste echte Sync oder der erste Export
in `rag`.

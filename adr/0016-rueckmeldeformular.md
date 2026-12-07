# 0016. Rückmeldeformular als eigener Dienst

## Status

Angenommen. Die Seite, ihre Verweise und das eingebettete Widget sind gebaut und geprüft, der Dienst ist noch nicht live.

## Datum

2026-12-07

## Kontext

Rückmeldungen laufen bisher über GitHub-Issues (Vorlagen für Seitenfehler, Katalogbefunde, Barrierefreiheit und
Ideen). Das setzt ein GitHub-Konto voraus und ist öffentlich. Wer kein Konto hat oder nicht öffentlich schreiben will,
hat keinen Weg. Die Seite selbst ist statisch und hält keine Nachrichten von Besuchern vor.

Die Reichweite ist klein: Der Plausible-Export vom 3.12.2026 zeigt 114 Besucher in sieben Tagen, die Zahlen je Seite
liegen zwischen 5 und 25 Aufrufen. Ob überhaupt jemand schreibt, ist offen, deshalb soll der Aufwand klein bleiben.

## Entscheidung

- **Eigener Dienst, getrenntes Repository.** Das Formular ist der Dienst *leaveword*. Er läuft in einem eigenen
  Container unter der Subdomain `feedback.grundschutz-docs.de`. Im Repository `docs` stehen nur Verweise, Texte und
  später eine feste Kopie des Widgets.
- **Eine Seite als Adresse: `/was-fehlt-dir/`** (englisch `/en/was-fehlt-dir/`). Wer weitergibt oder verlinkt, nutzt
  diese Seite. Sie erklärt kurz, was passiert, und führt zum Formular. Die Adresse bleibt gleich, auch wenn sich die
  Einbindung ändert. Sie hängt an der Umgebungsvariable `FEEDBACK_URL`: Ohne sie gibt es weder Seitenleisten-Eintrag
  noch Footer-Link, und die Seite bleibt aus der Sitemap. Ein Fork zeigt so nie auf diesen Dienst.
- **Dashboard und Admin-API liegen hinter einer Schutzschicht von Traefik.** Zwei Router für denselben Container:
  öffentlich nur die Pfade des Formulars (`/api/v1/`, `/v1/`, `/f/`, `/health`), der Rest (`/`, `/assets/`,
  `/api/admin/`) mit Rate-Limit und Basic-Auth, bevor der eigene Login des Dienstes (Passwort und Passkey) kommt.
  Alles andere wird nicht geroutet. Ein SSO (zum Beispiel Authentik) davor ist später möglich, ohne den Dienst zu
  ändern. Ein VPN ist nicht vorgesehen, ein SSH-Tunnel scheidet aus, weil die Passkeys an den Host gebunden sind.
- **Einbindung in Stufen.**

  | Stufe | Wo | Wie |
  |---|---|---|
  | 0 | Footer jeder Seite, Ende von `/neu/` und `/grenzen/` | Link auf `/was-fehlt-dir/` |
  | 1 | `/was-fehlt-dir/`, `/export/`, `/ueber/` (deutsch und englisch), `/aenderungen/`, `/neu/` (deutsch und englisch) | Widget am Ende des Inhalts unter einer Überschrift „Fehlt dir etwas?“, als **feste, versionierte Kopie** im Repository, nicht als Skript, das vom Dienst nachgeladen wird |
  | 2 | wenige Katalogseiten mit langer Verweildauer | erst nach Auswertung der Stufe 1 |

  Nicht vorgesehen: Startseite (viel Verkehr, aber wenig Absicht), Rollen- und Vergleichsseiten und Seiten, die fast
  nur Suchtreffer mit sofortigem Absprung sind. Kein schwebendes Fenster. Eine Platzierung, von der in drei Monaten
  nichts kommt, wird entfernt. Wo Nachrichten herkommen, zeigt das Dashboard anhand der mitgeschickten Seitenadresse,
  ohne Tracking.
- **Daten.** Text, Art der Nachricht, Seitenadresse ohne Parameter und Zeitpunkt. Freiwillig Rolle und E-Mail-Adresse.
  Keine IP-Adressen in der Datenbank, keine Cookies, kein Browser-Speicher, kein Tracking.
- **Löschfrist** drei Monate, automatisch. Das ist im Dienst einzustellen (Standard ist keine automatische Löschung).
- **Benachrichtigung** über ein selbst gehostetes ntfy, nur mit dem Hinweis, dass es etwas Neues gibt.
- **Design.** Akzent `#5e3a00`, die Farbe des Knopfes der Seite im Hellen. Titel und Einleitung bleiben im Dienst
  ungesetzt, damit die Standardtexte der Sprache folgen.
- **Prüfzeitpunkt März 2027.** Mindestens eine Nachricht von jemandem ohne GitHub-Konto bis dahin heißt behalten. Bei
  null Nachrichten wird bewusst entschieden, ob sich die Pflege lohnt.

## Alternativen

| Alternative | Warum nicht |
|---|---|
| Nur Issues und E-Mail | Kein Weg ohne Konto oder ohne Öffentlichkeit. |
| Skript vom Dienst auf jeder Seite laden | Der Dienst bestimmt den Code, der auf der Seite läuft. Ist er kompromittiert, läuft fremder Code auf jeder Seite mit Widget. SRI hilft nicht, weil sich das Skript mit Updates ändert. Fällt der Dienst aus, bleibt das Element außerdem unsichtbar. |
| Formular in einem `iframe` | Das Widget sieht die Überschriften der Seite nicht mehr, der Abschnitt-Auswähler und die Anpassung an das Theme fallen weg. |
| Die Formularseite des Dienstes als einzige Adresse | Sie liegt auf demselben Host wie das Dashboard und sähe nach dem Dienst aus, nicht nach der Seite. |
| Formular-Dienst eines Drittanbieters | Besucherdaten gehen an einen Dritten. |
| Authentik als erste Schutzschicht | Mehrere Container, eigene Updates und Sicherheitsmeldungen für ein Dashboard, das selten geöffnet wird. Sinnvoll, wenn es ohnehin läuft. |

## Folgen

- Ein weiterer Dienst muss betrieben werden: Updates, Sicherheitsmeldungen, Sicherung und Wiederherstellung.
- Die Datenschutzerklärung bekommt einen Abschnitt, und die Aussage in `ueber.mdx`, es gebe hier keine Daten, die
  nirgends sonst liegen, wird präzisiert. Beides erst zum Livegang, weil dafür Angaben vom Server nötig sind
  (Zugriffsprotokolle, Sicherungen, Hosting-Ort).
- Die Seite sagt dreierlei zu: Nachrichten werden nicht veröffentlicht, eine Antwort ist nicht garantiert, und eine
  Meldung zum Katalog wird auf Aufnahme in das Register der Befunde geprüft, ohne dass dort steht, wer sie geschickt
  hat.
- Die Formularseite des Dienstes wählt ihre Sprache nach dem Browser, nicht nach der Seite, von der man kommt. Das
  eingebettete Widget folgt der Sprache der Seite. Bis der Dienst einen Sprachparameter kennt, sagt der Seitentext,
  dass sich das Formular in der Sprache des Browsers öffnet.
- Die feste Kopie liegt in `src/vendor/leaveword/` (Version v0.1.0, Hash in `VERSION`, `LICENSE` und `NOTICE` daneben;
  Apache-2.0 verlangt, dass beides mit der Weitergabe geht). Der Dienst hat dafür das Attribut `server` bekommen, die
  Komponente `Rueckmeldung.astro` setzt es immer, aus `FEEDBACK_URL`. Die Form-ID kommt aus `FEEDBACK_FORM`, weil die
  Schnittstelle nur die ID kennt. Ein Update der Kopie ist ein bewusster Schritt: neues Tag, neuer Hash in `VERSION`,
  der Test `test_feedback_widget.py` prüft beides.

## Belege und Grenzen

Geprüft am 2026-12-07, lokal, mit Chromium:

- Das Widget folgt auf Seiten dieses Projekts Farbe, Schrift und Sprache, in Hell und Dunkel.
- axe (WCAG 2.0 bis 2.2 A und AA, Best Practice): keine Verstöße im Widget in zwölf Läufen (Hell/Dunkel, 1280 und
  390 px, Start, offenes Formular, nach dem Absenden). Ein Gegentest mit absichtlichen Fehlern wurde erkannt.
- Testweise am Ende der Inhalte der acht vorgesehenen Seiten eingesetzt (Desktop hell und dunkel, 390 px dunkel):
  Das Widget ist 560 px breit in einer Spalte von 632 px, mobil so breit wie die Spalte, es gibt kein seitliches
  Scrollen und keine Überlappung, axe findet auch mit dem Widget im Dokument nichts.
- Tastatur: logische Reihenfolge, sichtbarer Fokus.
- Absenden Ende zu Ende: Es entstehen weder Cookies noch Einträge im Browser-Speicher. Übertragen werden nur Art,
  Text, Rolle, E-Mail, Seitenadresse, ein Feld als Spam-Falle und ein signierter Zeitstempel. Die Tabelle der Datenbank
  hat keine Spalte für eine Adresse, das Server-Log keine Zugriffszeilen.
- Fällt der Dienst beim Absenden aus, erscheint eine Fehlermeldung, der Text bleibt im Feld.
- Die Seite hat einen Test für beide Modi (mit und ohne `FEEDBACK_URL`) und für beide Sprachen, jeweils mit
  absichtlich eingebauten Fehlern gegengeprüft.

Nicht geprüft: Safari, Bildschirmleser, das Rate-Limit des Dienstes, die Konfiguration von Traefik und die
Zugriffsprotokolle auf dem Server (hier fehlt Docker), Sicherung und Wiederherstellung. Auf 390 px ist ein
fokussiertes Element zum Teil vom festen Kopf der Seite verdeckt (Problem der Seite, nicht des Widgets). Die
Verweildauer je Seite beruht auf wenigen Besuchern und ist nur eine Tendenz.

Eine anwaltliche Prüfung der Texte hat nicht stattgefunden. Die Texte sind auf das nachgewiesene Verhalten des
Dienstes zugeschnitten. Die Rechtsgrundlage der freiwilligen E-Mail-Adresse und die Frage nach einem Verzeichnis von
Verarbeitungstätigkeiten sind offen.

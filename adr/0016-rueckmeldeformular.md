# 0016. Rückmeldeformular als eigener Dienst

## Status

Angenommen. Der Dienst läuft, Formular und Benachrichtigung sind geprüft (2026-12-10). Die Seite ist noch nicht veröffentlicht.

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
- **Dashboard und Admin-API sind durch die Anmeldung des Dienstes geschützt:** Passwort und Passkey, für den Besitzer
  verpflichtend. Eine zweite Schicht im Proxy gibt es nicht; sie hätte ein weiteres Passwort für ein selten geöffnetes
  Dashboard bedeutet. Anmeldung über OIDC kommt, sobald der Dienst sie kann. Der Login ist getestet, aber nicht
  unabhängig geprüft.
- **Einbindung in Stufen.**

  | Stufe | Wo | Wie |
  |---|---|---|
  | 0 | Seitenleiste und Footer, `/neu/` und `/grenzen/` | Link auf `/was-fehlt-dir/` |
  | 1 | `/was-fehlt-dir/`, `/export/`, `/neu/` (Seite und `/neu/` deutsch und englisch) | Widget als **feste, versionierte Kopie** im Repository, nicht als Skript, das vom Dienst nachgeladen wird. Es wird nicht mitgedruckt |
  | 2 | weitere Seiten | erst, wenn aus Stufe 1 Nachrichten kommen |

  Stufe 1 beschränkt sich auf drei Orte, damit wenig zu pflegen ist: die eigene Seite und die zwei, auf denen am ehesten
  jemand ist, der mit dem Katalog arbeitet.

  Nicht vorgesehen: Startseite (viel Verkehr, aber wenig Absicht), Rollen- und Vergleichsseiten und Seiten, die fast
  nur Suchtreffer mit sofortigem Absprung sind. Kein schwebendes Fenster. Eine Platzierung, von der in drei Monaten
  nichts kommt, wird entfernt. Wo Nachrichten herkommen, zeigt das Dashboard anhand der mitgeschickten Seitenadresse,
  ohne Tracking.
- **Daten.** Text, Art der Nachricht, Seitenadresse ohne Parameter und Zeitpunkt. Freiwillig Rolle und E-Mail-Adresse.
  Keine IP-Adressen in der Datenbank, keine Cookies, kein Browser-Speicher, kein Tracking. Zugriffe auf den Dienst
  stehen wie alle anderen in den Logs des Proxys, die nach sieben Tagen gelöscht werden. Der nginx-Container dieser
  Seite protokolliert selbst keine IP-Adressen.
- **Löschfrist** drei Monate, automatisch. Das ist im Dienst einzustellen (Standard ist keine automatische Löschung).
- **Benachrichtigung** über ein selbst gehostetes ntfy, nur mit dem Hinweis, dass es etwas Neues gibt.
- **Design.** Akzent `#5e3a00`, die Farbe des Knopfes der Seite im Hellen. Titel und Einleitung bleiben im Dienst
  ungesetzt, damit die Standardtexte der Sprache folgen.
- **Prüfzeitpunkt März 2027.** Mindestens eine brauchbare Nachricht von jemandem ohne GitHub-Konto bis dahin heißt
  behalten. Sonst wird der Dienst abgeschaltet und die beiden Variablen werden geleert; im Code ist dafür nichts
  zurückzubauen.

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
- Ohne `FEEDBACK_FORM` führt ein Knopf zur Formularseite des Dienstes, mit `?lang=de` oder `?lang=en`. Das
  eingebettete Widget folgt der Sprache der Seite.
- Von der Datenbank gibt es noch keine Sicherung. Kommt eine, nennt die Datenschutzerklärung sie und ihre Frist.
- Die feste Kopie liegt in `src/vendor/leaveword/` (Version v0.4.1, Hash in `VERSION`, `LICENSE` und `NOTICE` daneben;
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

Am 2026-12-10 dazu: Die Kopie in `src/vendor/leaveword/` ist bytegleich mit dem Widget, das der laufende Dienst aus
v0.2.1 ausliefert. Eine Testnachricht kam im Dashboard und als Benachrichtigung an.

Am 2026-12-13 auf v0.4.0 angehoben (Tag `v0.4.0`, Commit 4b10c3c). Gegenüber v0.2.1 haben sich am Widget nur drei
Sprachzeilen geändert (Hinweis zur IP-Adresse). Der Nachbau von v0.2.1 ergab vorher den gepinnten Hash, das Verfahren ist
also reproduzierbar. Die Kopie ist bytegleich mit dem, was die Instanz unter `/v1/widget.js` ausliefert (am selben Tag auf 0.4.0 angehoben,
Hash `3e376d1a…`).

Am selben Tag später auf v0.4.1 angehoben (Tag `v0.4.1`, Commit 5a044c3, Hash `a40d20b6…`), Instanz und Kopie wieder bytegleich.
Gegenüber v0.4.0 liest das Widget die Farben der Seite seltener (höchstens einmal je Frame) und der Server begrenzt die
Zähltabelle der Anfragen je Adresse. Geprüft im Browser: Das Widget folgt der Seite beim Start in Hell und Dunkel, beim
Wechsel der Browsereinstellung und beim Durchklicken des Farbschema-Schalters (System, Hell, Dunkel), zehn Fälle, mit
Gegenprobe. Nicht geprüft: Safari und Firefox.

Nicht geprüft: Safari, Bildschirmleser, das Rate-Limit des Dienstes im Betrieb, Sicherung und Wiederherstellung.
Auf 390 px ist ein fokussiertes Element zum Teil vom festen Kopf der Seite verdeckt (Problem der Seite, nicht des
Widgets). Die Verweildauer je Seite beruht auf wenigen Besuchern und ist nur eine Tendenz.

Eine anwaltliche Prüfung der Texte hat nicht stattgefunden. Die Texte sind auf das nachgewiesene Verhalten des
Dienstes zugeschnitten. Die Rechtsgrundlage der freiwilligen E-Mail-Adresse und die Frage nach einem Verzeichnis von
Verarbeitungstätigkeiten sind offen.

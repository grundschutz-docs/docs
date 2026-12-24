#!/usr/bin/env python3
"""Meldet, wenn das BSI seinen Meilensteinplan fuer Grundschutz++ oder die Seiten darum aendert.

Die Zeitleiste (TIMELINE in generate_docs.py) ist von Hand aus diesem Plan uebertragen. Das BSI aendert
Termine, ohne dass die Ueberschrift "Stand <Monat>" mitwandert. Das Skript vergleicht die Tabelle mit
dem zuletzt uebernommenen Stand in bsi-meilensteine.json. Es aendert keine Texte der Seite.

Die Tabelle allein reicht nicht (Fall 2026-12-14): Der Plan nannte weiter "Mitte Dezember 2026" fuer die
Schulungskonzepte, waehrend das BSI sie laengst als Download-Seiten veroeffentlicht hatte. Ein erfuellter
Termin steht nirgends in der Tabelle, nur als neuer Link. Darum folgt das Skript auch allen Links im
Grundschutz++-Bereich des BSI (Seiten und Downloads, bis MAX_TIEFE Ebenen) und merkt sich je Seite Titel,
Datum, Dateien (mit dem Revisionszaehler v= des PDFs) und weitere Links. Neue, entfernte oder geaenderte
Eintraege erscheinen im selben Vergleich.

Aufruf:
  check_bsi_milestones.py            vergleichen
  check_bsi_milestones.py --update   den heutigen Stand uebernehmen (nach dem Anpassen der TIMELINE)

Rueckgabe: 0 unveraendert, 1 geaendert, 2 nicht lesbar (Abruf oder Aufbau der Seite).
"""
import difflib
import html as htmllib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

URL = (
    "https://www.bsi.bund.de/DE/Themen/Unternehmen-und-Organisationen/"
    "Standards-und-Zertifizierung/Grundschutz-in-der-Informationssicherheit/"
    "Grundschutz-Plus-Plus/grundschutz-plus-plus_node.html"
)
STAND_DATEI = Path(__file__).resolve().parent / "bsi-meilensteine.json"
ANKER = "meilensteinplan"
# Der Plan hatte am 2026-12-10 dreizehn Zeilen. Deutlich weniger heisst: nicht richtig gelesen.
MINDEST_ZEILEN = 8
# Zum Bereich gehoert, was diesen Pfadteil traegt (Seiten unter .../Grundschutz-Plus-Plus/, Downloads unter
# .../Grundschutz_PlusPlus/). Gross-/Kleinschreibung zaehlt: der Kurzlink /dok/grundschutz-plus-plus und der
# englische Zweig (GrundschutzPlusPlus) gehoeren nicht dazu.
BEREICH = re.compile(r"Grundschutz-Plus-Plus/|Grundschutz_PlusPlus/")
MAX_TIEFE = 3
MAX_SEITEN = 30


class Meilensteine(HTMLParser):
    """Ueberschrift mit dem Anker und die Zeilen der ersten Tabelle danach, je Zelle die Absaetze."""

    def __init__(self):
        super().__init__()
        self.ueberschrift, self.zeilen = "", []
        self._teil = None  # None, "ueberschrift", "vor_tabelle", "tabelle", "fertig"
        self._text = []

    def handle_starttag(self, tag, attrs):
        if self._teil is None and dict(attrs).get("id") == ANKER:
            self._teil = "ueberschrift"
        elif self._teil == "vor_tabelle" and tag == "table":
            self._teil = "tabelle"
        elif self._teil == "tabelle" and tag == "tr":
            self.zeilen.append([])
        elif self._teil == "tabelle" and tag in ("p", "td", "br"):
            self._absatz()

    def handle_endtag(self, tag):
        if self._teil == "ueberschrift" and tag in ("h1", "h2", "h3", "h4"):
            self.ueberschrift, self._text = self._leeren(), []
            self._teil = "vor_tabelle"
        elif self._teil == "tabelle" and tag in ("p", "td", "tr"):
            self._absatz()
        elif self._teil == "tabelle" and tag == "table":
            self._teil = "fertig"

    def handle_data(self, data):
        if self._teil in ("ueberschrift", "tabelle"):
            self._text.append(data)

    def _leeren(self):
        text, self._text = " ".join("".join(self._text).split()), []
        return text

    def _absatz(self):
        text = self._leeren()
        if text and self.zeilen:
            self.zeilen[-1].append(text)


def normal(url, basis):
    """Absolute Adresse ohne Anker und ohne nn= (Navigationsknoten, wechselt je Einstieg)."""
    voll, _anker = urllib.parse.urldefrag(urllib.parse.urljoin(basis, htmllib.unescape(url)))
    teile = urllib.parse.urlsplit(voll)
    frage = [(k, v) for k, v in urllib.parse.parse_qsl(teile.query) if k != "nn"]
    return urllib.parse.urlunsplit(teile._replace(query=urllib.parse.urlencode(frage)))


def lies_seite(html, url):
    """Titel, Datum, Dateien und Links in den Bereich einer BSI-Seite.

    "dateien": PDFs mit v= (der Zaehler steigt, wenn das BSI die Datei ersetzt). "seiten": weitere Seiten des
    Bereichs. Die Angabe "Datum tt.mm.jjjj" steht auf den Download-Seiten, nicht auf allen Seiten.
    """
    ohne = re.sub(r"<(script|style)[\s\S]*?</\1>", "", html)
    # Die BSI-Seiten tragen vor dem Inhalt eine h1 "Navigation und Service" und danach "Fussbereich".
    ueberschriften = [
        " ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", h)).split())
        for h in re.findall(r"<h1[^>]*>([\s\S]*?)</h1>", ohne)
    ]
    ueberschriften = [h for h in ueberschriften if h not in ("Navigation und Service", "Fußbereich")]
    text = " ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", ohne)).split())
    datum = re.search(r"Datum (\d{2}\.\d{2}\.\d{4})", text)
    dateien, seiten = set(), {}
    for href, inhalt in re.findall(r'<a\s[^>]*?href="([^"]+)"[^>]*>([\s\S]*?)</a>', ohne):
        if "#" in href.split("?")[0] or not BEREICH.search(htmllib.unescape(href)):
            continue
        ziel = normal(href, url)
        if ".pdf" in ziel.split("?")[0]:
            dateien.add(ziel.replace("__blob=publicationFile&", "").replace("__blob=publicationFile", ""))
        elif ziel != url and ziel.split("?")[0].endswith(".html"):
            seiten[ziel] = " ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", inhalt)).split())
    return {"titel": ueberschriften[0] if ueberschriften else "", "datum": datum.group(1) if datum else "", "dateien": sorted(dateien), "seiten": seiten}


def lies_umfeld(html, url, laden=None):
    """Die Seite und alle ihre Seiten im Bereich bis MAX_TIEFE; je Adresse das Ergebnis von lies_seite()."""
    laden = laden or hole
    gelesen = {url: lies_seite(html, url)}
    stufe = [url]
    for _tiefe in range(MAX_TIEFE):
        naechste = []
        for adresse in stufe:
            for ziel in gelesen[adresse]["seiten"]:
                if ziel in gelesen:
                    continue
                if len(gelesen) >= MAX_SEITEN:
                    raise ValueError(f"mehr als {MAX_SEITEN} Seiten im Bereich: die Suche laeuft aus dem Ruder")
                gelesen[ziel] = lies_seite(laden(ziel), ziel)
                naechste.append(ziel)
        stufe = naechste
    return gelesen


def seitenzeilen(seiten):
    """Der Bereich als sortierte Textzeilen, damit unterschied() ihn wie die Tabelle vergleicht."""
    zeilen = []
    for adresse in sorted(seiten):
        s = seiten[adresse]
        zeilen.append(f"SEITE {adresse}")
        zeilen.append(f"  Titel: {s['titel']}")
        if s["datum"]:
            zeilen.append(f"  Datum: {s['datum']}")
        zeilen.extend(f"  Datei: {d}" for d in s["dateien"])
        zeilen.extend(f"  Link: {text} -> {ziel}" for ziel, text in sorted(s["seiten"].items()))
    return zeilen


def lies_plan(html):
    parser = Meilensteine()
    parser.feed(html)
    zeilen = [" | ".join(z) for z in parser.zeilen if z]
    if len(zeilen) < MINDEST_ZEILEN:
        raise ValueError(f"nur {len(zeilen)} Zeilen im Meilensteinplan gefunden, erwartet mindestens {MINDEST_ZEILEN}")
    return {"ueberschrift": parser.ueberschrift, "zeilen": zeilen}


def lies_alles(html, url=URL, laden=None):
    """Plan und Umfeld. Das Umfeld muss mehr als die Startseite enthalten, sonst ist der Aufbau nicht erkannt."""
    plan = lies_plan(html)
    seiten = lies_umfeld(html, url, laden)
    if len(seiten) < 2:
        raise ValueError("keine Seite im Bereich Grundschutz++ gefunden ausser der Startseite")
    plan["seiten"] = {a: {**s, "seiten": s["seiten"]} for a, s in seiten.items()}
    return plan


def hole(url=URL, versuche=3):
    anfrage = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; milestone-check)"})
    for versuch in range(1, versuche + 1):
        try:
            with urllib.request.urlopen(anfrage, timeout=60) as antwort:
                return antwort.read().decode("utf-8")
        except OSError:
            if versuch == versuche:
                raise
            time.sleep(20 * versuch)


def unterschied(alt, neu):
    a = [alt["ueberschrift"], *alt["zeilen"], *seitenzeilen(alt.get("seiten", {}))]
    n = [neu["ueberschrift"], *neu["zeilen"], *seitenzeilen(neu.get("seiten", {}))]
    return list(difflib.unified_diff(a, n, "uebernommen", "BSI heute", lineterm="", n=0))


def main(argv):
    """Jeder Fehler ist 2. Python beendet sich bei einer unbehandelten Ausnahme mit 1, und 1 heisst hier
    "geaendert"."""
    try:
        return vergleiche(argv)
    except Exception as fehler:  # auch http.client.IncompleteRead (kein OSError) oder ein kaputter Stand
        print(f"Meilensteinplan nicht pruefbar: {type(fehler).__name__}: {fehler}", file=sys.stderr)
        return 2


def vergleiche(argv):
    neu = lies_alles(hole())
    if "--update" in argv:
        STAND_DATEI.write_text(json.dumps(neu, indent="\t", ensure_ascii=False) + "\n")
        print(f"{len(neu['zeilen'])} Zeilen und {len(neu['seiten'])} Seiten uebernommen in {STAND_DATEI.name}")
        return 0
    zeilen = unterschied(json.loads(STAND_DATEI.read_text()), neu)
    if not zeilen:
        print(f"Meilensteinplan und Umfeld unveraendert ({len(neu['zeilen'])} Zeilen, {len(neu['seiten'])} Seiten)")
        return 0
    print("\n".join(zeilen))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

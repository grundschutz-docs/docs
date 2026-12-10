#!/usr/bin/env python3
"""Meldet, wenn das BSI seinen Meilensteinplan fuer Grundschutz++ aendert.

Die Zeitleiste (TIMELINE in generate_docs.py) ist von Hand aus diesem Plan uebertragen. Das BSI aendert
Termine, ohne dass die Ueberschrift "Stand <Monat>" mitwandert. Das Skript vergleicht die Tabelle mit
dem zuletzt uebernommenen Stand in bsi-meilensteine.json. Es aendert keine Texte der Seite.

Aufruf:
  check_bsi_milestones.py            vergleichen
  check_bsi_milestones.py --update   den heutigen Stand uebernehmen (nach dem Anpassen der TIMELINE)

Rueckgabe: 0 unveraendert, 1 geaendert, 2 nicht lesbar (Abruf oder Aufbau der Seite).
"""
import difflib
import json
import sys
import time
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


def lies_plan(html):
    parser = Meilensteine()
    parser.feed(html)
    zeilen = [" | ".join(z) for z in parser.zeilen if z]
    if len(zeilen) < MINDEST_ZEILEN:
        raise ValueError(f"nur {len(zeilen)} Zeilen im Meilensteinplan gefunden, erwartet mindestens {MINDEST_ZEILEN}")
    return {"ueberschrift": parser.ueberschrift, "zeilen": zeilen}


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
    a = [alt["ueberschrift"], *alt["zeilen"]]
    n = [neu["ueberschrift"], *neu["zeilen"]]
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
    neu = lies_plan(hole())
    if "--update" in argv:
        STAND_DATEI.write_text(json.dumps(neu, indent="\t", ensure_ascii=False) + "\n")
        print(f"{len(neu['zeilen'])} Zeilen uebernommen in {STAND_DATEI.name}")
        return 0
    zeilen = unterschied(json.loads(STAND_DATEI.read_text()), neu)
    if not zeilen:
        print(f"Meilensteinplan unveraendert ({len(neu['zeilen'])} Zeilen)")
        return 0
    print("\n".join(zeilen))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

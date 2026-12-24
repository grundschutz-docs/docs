#!/usr/bin/env python3
"""Verzeichnis der Zeichnungen des Methodik-Bereichs, aus dem Quelltext abgeleitet.

Die Datenquelle (src/lib/methodik-fakten.json, Feld "zeichnungen") nennt Nummer und Quelle jeder Zeichnung. Welche
Komponente sie zeichnet und auf welcher Seite sie steht, wird hier aus dem Quelltext gelesen:

- eine Komponente in src/components/ ist eine Zeichnung, wenn sie <MethodikAbb id="..."> enthält,
- eine Seite zeigt sie, wenn sie die Komponente importiert und als <Name /> verwendet (in der Reihenfolge der Seite).

Aufruf: `python3 scripts/zeichnungen_verzeichnis.py` (Tabelle), `--tsv` (name|seite|selektor, für die Galerie).
Der Test scripts/tests/test_methodik_bereich.py prüft, dass nichts fehlt, doppelt steht oder keine Nummer hat.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAKTEN = ROOT / "src" / "lib" / "methodik-fakten.json"
KOMPONENTEN = ROOT / "src" / "components"
DOCS = ROOT / "src" / "content" / "docs"


def komponenten_je_zeichnung() -> dict[str, list[str]]:
    """id -> Dateinamen (ohne .astro) der Komponenten, die <MethodikAbb id="id"> enthalten."""
    aus: dict[str, list[str]] = {}
    for datei in sorted(KOMPONENTEN.glob("Methodik*.astro")):
        for kennung in re.findall(r'<MethodikAbb\s+id="([^"]+)"', datei.read_text(encoding="utf-8")):
            aus.setdefault(kennung, []).append(datei.stem)
    return aus


def verwendungen() -> dict[str, list[tuple[str, int]]]:
    """Komponente -> [(Seite, Platz auf der Seite)]; Platz zählt nur Zeichnungen (1 = erste Zeichnung der Seite)."""
    fakten = json.loads(FAKTEN.read_text(encoding="utf-8"))
    ordner = DOCS / fakten["basis"].strip("/")
    zeichnungen = {k for ks in komponenten_je_zeichnung().values() for k in ks}
    aus: dict[str, list[tuple[str, int]]] = {}
    for seite in sorted(ordner.glob("*.mdx")):
        text = seite.read_text(encoding="utf-8")
        name_zu_datei = dict(re.findall(r"import\s+(\w+)\s+from\s+'[^']*/components/(Methodik\w+)\.astro'", text))
        platz = 0
        for lokal in re.findall(r"<(\w+)\s*/?>", text):
            datei = name_zu_datei.get(lokal)
            if datei in zeichnungen:
                platz += 1
                aus.setdefault(datei, []).append((seite.stem, platz))
    return aus


def verzeichnis() -> list[dict]:
    fakten = json.loads(FAKTEN.read_text(encoding="utf-8"))
    komp = komponenten_je_zeichnung()
    verw = verwendungen()
    zeilen = []
    for kennung, z in fakten["zeichnungen"].items():
        dateien = komp.get(kennung, [])
        orte = [o for d in dateien for o in verw.get(d, [])]
        zeilen.append({"nr": z["nr"], "id": kennung, "komponenten": dateien, "orte": orte})
    return sorted(zeilen, key=lambda z: z["nr"])


if __name__ == "__main__":
    liste = verzeichnis()
    if "--tsv" in sys.argv:
        basis = json.loads(FAKTEN.read_text(encoding="utf-8"))["basis"]
        for z in liste:
            for seite, platz in z["orte"]:
                ziel = "/" if seite == "index" else f"/{seite}/"
                print(f"{z['nr']:02d}-{z['id']}|{ziel}|figure.mk-abb:nth-of-type({platz})")
    else:
        for z in liste:
            print(z["nr"], z["id"], ",".join(z["komponenten"]) or "KEINE KOMPONENTE", z["orte"] or "NICHT EINGEBAUT")

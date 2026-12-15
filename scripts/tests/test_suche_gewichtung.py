"""Der Aenderungstext im Aenderungsprotokoll zaehlt in der Suche weniger als die Inhaltsseiten.

Er enthaelt alte und neue Fassungen und passte damit zu fast jedem Suchwort: bei "Protokollierung" und
"Patch" stand das Protokoll auf Platz 2, vor den Praktik-Seiten (gemessen 2026-12-15 mit 20 Suchwoertern).
Mit data-pagefind-weight="0.3" an jedem Feld rueckt es nach hinten; ID und Titel einer Aenderung bleiben
voll gewichtet, die Suche nach "Änderungsprotokoll" findet die Seite weiter auf Platz 1.

Geprueft wird die Struktur, nicht die Plaetze: die haengen vom Katalogstand ab und wuerden bei jedem Sync
wackeln. Liest dist/ (vorher pnpm run build).
"""
import re
import unittest
from pathlib import Path

SEITE = Path(__file__).resolve().parent.parent.parent / "dist" / "aenderungen" / "index.html"


def felder(html):
    """(Anzahl Felder, davon mit geringerem Gewicht)."""
    tags = re.findall(r'<div class="cl-field"[^>]*>', html)
    return len(tags), sum(1 for t in tags if re.search(r'data-pagefind-weight="0?\.\d+"', t))


class AenderungsprotokollGewichtet(unittest.TestCase):
    def test_jedes_feld_geringer_gewichtet(self):
        if not SEITE.exists():
            raise RuntimeError("dist/aenderungen/ fehlt: erst pnpm run build")
        gesamt, gewichtet = felder(SEITE.read_text(encoding="utf-8"))
        self.assertGreater(gesamt, 20, "Muster findet die Felder nicht mehr, der Test prueft ins Leere")
        self.assertEqual(gewichtet, gesamt)

    def test_gegenprobe(self):
        self.assertEqual(felder('<div class="cl-field" data-pagefind-weight="0.3"></div><div class="cl-field"></div>'), (2, 1))


if __name__ == "__main__":
    unittest.main()

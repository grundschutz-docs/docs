"""Die deutsche und die englische Fassung von "Neu & nützlich" bleiben im Gleichschritt.

Wer nur eine Fassung pflegt, lässt die andere still veralten. Der Test liest beide Quelltexte (kein Build nötig)
und vergleicht, was sich nicht übersetzen lässt:

- die Daten der Einträge, in derselben Reihenfolge und neueste zuerst,
- die Gliederung (Zahl der Überschriften je Ebene),
- die Ziele der internen Links (ohne Sprachpräfix und Anker, also /rag/ und /en/rag/ zählen als dasselbe).

Wortlaut und Übersetzung prüft er nicht.
"""
import re
import unittest
from datetime import date
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent.parent / "src" / "content" / "docs"
DE = DOCS / "neu.mdx"
EN = DOCS / "en" / "neu.mdx"

MONATE = {
    "Januar": 1, "Februar": 2, "März": 3, "April": 4, "Mai": 5, "Juni": 6, "Juli": 7, "August": 8,
    "September": 9, "Oktober": 10, "November": 11, "Dezember": 12,
    "January": 1, "February": 2, "March": 3, "May": 5, "June": 6, "July": 7, "October": 10, "December": 12,
}
# "**6. Dezember 2026**\" (deutsch) und "**6 December 2026**\" (englisch) stehen allein am Zeilenanfang.
EINTRAG = re.compile(r"^\*\*(\d{1,2})\.? ([A-Za-zä]+) (\d{4})\*\*\\$", re.MULTILINE)
UEBERSCHRIFT = re.compile(r"^(#{2,3}) ", re.MULTILINE)
LINK = re.compile(r"\]\((/[^)#\s]*)")


def lies(pfad: Path) -> str:
    return pfad.read_text(encoding="utf-8")


def daten(text: str) -> list[date]:
    out = []
    for tag, monat, jahr in EINTRAG.findall(text):
        out.append(date(int(jahr), MONATE[monat], int(tag)))
    return out


def gliederung(text: str) -> list[int]:
    ohne_kopf = text.split("---", 2)[2]
    return [len(m) for m in UEBERSCHRIFT.findall(ohne_kopf)]


def ziele(text: str) -> set[str]:
    return {re.sub(r"^/en(?=/)", "", z) for z in LINK.findall(text)}


class NeuImGleichschritt(unittest.TestCase):
    def test_beide_seiten_haben_eintraege(self):
        self.assertGreater(len(daten(lies(DE))), 0)
        self.assertGreater(len(daten(lies(EN))), 0)

    def test_gleiche_daten_in_gleicher_reihenfolge(self):
        self.assertEqual(daten(lies(DE)), daten(lies(EN)))

    def test_neueste_eintraege_stehen_oben(self):
        for pfad in (DE, EN):
            with self.subTest(seite=pfad.name, sprache=pfad.parent.name):
                d = daten(lies(pfad))
                self.assertEqual(d, sorted(d, reverse=True))

    def test_gleiche_gliederung(self):
        self.assertEqual(gliederung(lies(DE)), gliederung(lies(EN)))

    def test_gleiche_link_ziele(self):
        de, en = ziele(lies(DE)), ziele(lies(EN))
        self.assertEqual(de - en, set(), "nur auf Deutsch verlinkt")
        self.assertEqual(en - de, set(), "nur auf Englisch verlinkt")


if __name__ == "__main__":
    unittest.main()

"""Unter "Was wir nicht geprueft haben" steht nur, was nicht geprueft wurde.

Eine Pruef-Aussage ("stimmt mit der CSV ueberein", "alle ... kommen vor") unter einer Ueberschrift, die sagt,
dass etwas nicht geprueft wurde, widerspricht sich selbst. Der Test prueft den Abschnitt auf dem Methodik-Hub,
deutsch und englisch, auf solche Formulierungen. Bis 2026-12-25 stand dort die Aussage zu den 39 Zielobjekt-
kategorien (alle kommen vor, stimmen mit der CSV ueberein); sie hing an check_handwritten_numbers() und ist mit
der alten Seite entfallen. Die neuen Seiten fuehren Zahlen aus methodik-zahlen.json.
"""
import re
import unittest
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent.parent / "src" / "content" / "docs"
FAELLE = [
    ("methodik/index.mdx", "## Was wir nicht geprüft haben"),
    ("en/methodik.mdx", "## What we have not checked"),
]
# Formulierungen, die ein Pruefergebnis behaupten.
PRUEFAUSSAGE = re.compile(
    r"stimm(t|en) (mit|ueberein|überein)|überein|stimmen? .* (zu|überein)|kommen? .* vor\b|occur\b|match(es)?\b|agree[sd]?\b|"
    r"haben wir (nachgezählt|geprüft und)|we (checked|verified|counted)\b",
    re.I,
)


def abschnitt(text, ueberschrift):
    rest = text.split(ueberschrift, 1)[1]
    return re.split(r"^## ", rest, maxsplit=1, flags=re.M)[0]


class NichtGeprueft(unittest.TestCase):
    def test_keine_pruefaussage_unter_nicht_geprueft(self):
        for datei, ueberschrift in FAELLE:
            with self.subTest(datei=datei):
                text = (DOCS / datei).read_text(encoding="utf-8")
                self.assertIn(ueberschrift, text)
                treffer = PRUEFAUSSAGE.findall(abschnitt(text, ueberschrift))
                self.assertEqual(treffer, [], "unter \"nicht geprüft\" steht eine Prüfaussage")

    def test_gegenprobe_der_muster(self):
        # Ohne diesen Test kaeme ein kaputtes Muster nie auf. Beide Saetze muessen auffallen.
        self.assertTrue(PRUEFAUSSAGE.search("Alle 39 Kategorien kommen vor und stimmen mit der CSV überein."))
        self.assertTrue(PRUEFAUSSAGE.search("All 39 categories occur and match the CSV."))
        self.assertFalse(PRUEFAUSSAGE.search("Die Abbildungen 3 bis 5 kennen wir nur über ihre Bildunterschriften."))


if __name__ == "__main__":
    unittest.main()

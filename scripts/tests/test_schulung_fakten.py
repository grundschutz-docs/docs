"""Die Zahlen der Seite "Schulung und Prüfung" (src/lib/schulung-fakten.json) hängen zusammen.

Die drei BSI-Dokumente (Schulungskonzept, Curriculum, Prüfungsbedingungen, Version 1.0 vom 09.12.2026) liegen nicht im
Repository (das BSI-PDF wird verlinkt, nicht gespiegelt), also kann kein Test sie lesen. Gegengeprüft wird, was sich
aus den Zahlen selbst ergibt: Die Stunden der Themenfelder ergeben den Umfang der Schulung, die Fragen je Themenfeld
ergeben die 50 Fragen der Prüfung, 60 Prozent von 50 sind 30, aus dem Pool lassen sich nicht mehr Fragen ziehen, als er
mindestens enthält, und jede Seite, auf die der Lernpfad zeigt, gibt es. Gemeinsame Annahme: die Abschrift der
Tabellen aus den PDFs (Seitenangaben je Wert in der Datei). Eine falsch abgeschriebene Zahl, die zufällig wieder zur
Summe passt, fängt der Test nicht.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DOCS = ROOT / "src" / "content" / "docs"
FAKTEN = ROOT / "src" / "lib" / "schulung-fakten.json"


def seite_gibt_es(pfad):
    rel = pfad.strip("/")
    return (DOCS / f"{rel}.mdx").exists() or (DOCS / rel / "index.mdx").exists()


def probleme(f):
    """Gibt die Verstöße als Liste zurück; leer heißt: stimmig."""
    p = []
    felder = f["themenfelder"]
    stunden = sum(t["stunden"] for t in felder)
    if stunden != f["praktiker"]["stunden"]:
        p.append(f"Stunden der Themenfelder {stunden} statt {f['praktiker']['stunden']}")
    fragen = sum(t["fragen"] for t in felder)
    if fragen != f["pruefung"]["fragen"]:
        p.append(f"Fragen je Themenfeld {fragen} statt {f['pruefung']['fragen']}")
    if f["pruefung"]["fragen"] * f["pruefung"]["prozent"] != 100 * f["pruefung"]["richtig"]:
        p.append("richtig beantwortete Fragen passen nicht zu den Prozent")
    for k in ("praktiker", "berater"):
        if f[k]["theorie"] + f[k]["praxis"] != 100:
            p.append(f"{k}: Theorie und Praxis ergeben nicht 100")
    if f["pruefung"]["basis"] + f["pruefung"]["experten"] != 100:
        p.append("Basis- und Expertenfragen ergeben nicht 100")
    for t in felder:
        if t["pool"] is not None:
            untere = int(re.match(r"\d+", t["pool"]).group())
            if t["fragen"] > untere:
                p.append(f"{t['nr']}: mehr Fragen in der Prüfung ({t['fragen']}) als im Pool mindestens ({t['pool']})")
        elif t["fragen"]:
            p.append(f"{t['nr']}: Fragen in der Prüfung, aber kein Pool")
        for s in t["seiten"]:
            if not seite_gibt_es(s):
                p.append(f"{t['nr']}: Seite {s} gibt es nicht")
    nummern = [t["nr"] for t in felder]
    if len(set(nummern)) != len(nummern):
        p.append("doppelte Nummer")
    return p


class SchulungFakten(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = json.loads(FAKTEN.read_text(encoding="utf-8"))

    def test_zahlen_hängen_zusammen(self):
        self.assertEqual(probleme(self.f), [])

    def test_siebzehn_themenfelder_plus_praxisfall(self):
        # Das Curriculum nennt 17 Themenfelder (2.1 bis 2.17) und als 2.18 den Praxisfall.
        self.assertEqual([t["nr"] for t in self.f["themenfelder"]], [f"2.{i}" for i in range(1, 19)])

    def test_gegenprobe_verfaelschte_werte_fallen_auf(self):
        # Ohne diesen Test bliebe ein Prüfer, der nie anschlägt, unbemerkt.
        import copy
        faelle = {
            "Stunden": lambda f: f["themenfelder"][0].update(stunden=2),
            "Fragen": lambda f: f["themenfelder"][0].update(fragen=9),
            "Prozent": lambda f: f["pruefung"].update(richtig=31),
            "Theorie/Praxis": lambda f: f["berater"].update(praxis=50),
            "Seite": lambda f: f["themenfelder"][2].update(seiten=["/methodik/gibt-es-nicht/"]),
            "Pool": lambda f: f["themenfelder"][2].update(pool="3"),
        }
        for name, veraendere in faelle.items():
            with self.subTest(name):
                falsch = copy.deepcopy(self.f)
                veraendere(falsch)
                self.assertNotEqual(probleme(falsch), [])


if __name__ == "__main__":
    unittest.main()

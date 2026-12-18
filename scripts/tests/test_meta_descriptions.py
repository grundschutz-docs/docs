"""Titel und Beschreibungen, die in Suchergebnissen stehen.

1. /en/ versprach in title, description und og:title "in English" und "English-language rendering" des
   Katalogs, die Seite selbst sagt aber "Browse the requirements (German)". Das fuehrt zu Absprüngen.
2. Die 94 Vergleichsseiten hatten bis auf den Namen dieselbe Beschreibung. Wer nach einer alten
   Baustein-ID sucht, will im Snippet sehen, wohin der Baustein gegangen ist: das Themenfeld mit den
   meisten Nachfolgern (wie im ersten Absatz der Seite). Gegengerechnet aus der Mapping-Datei.
3. Die Dokumentseiten schrieben "mit der Beschreibung des BSI, soweit vorhanden", auch dort, wo es keine
   gibt, und verschenkten den ersten Satz der BSI-Beschreibung. Der Text stammt aus der Seite selbst.

Gelesen werden die vom Generator erzeugten Seiten (src/content/docs/...).
"""
import json
import os
import re
import unittest
from pathlib import Path

import bsi_roh  # Rohdaten des BSI lesbar machen, ohne den Generator (Format seit 2026-12-18)

DOCS = Path(__file__).resolve().parent.parent.parent / "src" / "content" / "docs"


def frontmatter(text, feld):
    m = re.search(rf'^{feld}: "?(.*?)"?$', text, re.M)
    return m.group(1) if m else None


class EnglischeStartseite(unittest.TestCase):
    def test_versprechen_passt_zur_seite(self):
        text = (DOCS / "en" / "index.mdx").read_text(encoding="utf-8")
        kopf = text.split("hero:", 1)[0]
        self.assertIn("Browse the requirements (German)", text, "Annahme: die Seite sagt selbst, dass der Katalog deutsch ist")
        titel, beschreibung = frontmatter(kopf, "title"), frontmatter(kopf, "description")
        og = re.search(r"property: og:title\s+content: (.*)", kopf).group(1)
        for name, wert in [("title", titel), ("description", beschreibung), ("og:title", og)]:
            with self.subTest(name):
                self.assertNotIn("in English", wert)
                self.assertNotIn("English-language rendering", wert)
        self.assertIn("German", beschreibung, "die Beschreibung muss sagen, dass die Katalogseiten deutsch sind")


class Vergleichsbeschreibungen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("GRUNDSCHUTZPP_MAPPING"):
            raise RuntimeError("GRUNDSCHUTZPP_MAPPING nicht gesetzt")
        mapping = json.loads(Path(os.environ["GRUNDSCHUTZPP_MAPPING"]).read_text())
        # Ziele zaehlen nach der UUID, nicht nach der ID im Mapping (siehe test_mapping_ziele.py)
        katalog = bsi_roh.lesbar(json.loads(Path(os.environ["GRUNDSCHUTZPP_CATALOG"]).read_text())["catalog"])
        nach_uuid, offen = {}, [katalog]
        while offen:
            k = offen.pop()
            offen += k.get("groups", []) + k.get("controls", [])
            nach_uuid.update({p["value"]: k["id"] for p in k.get("props", []) if p["name"] == "alt-identifier"})
        # Praktik je Anforderung aus dem Baum, nicht aus dem Praefix der ID (RISK.1.x stehen seit 2026-12-18 in RRM/RBT).
        praktik_von = {}
        for praktik in katalog["groups"]:
            offen2 = [praktik]
            while offen2:
                k = offen2.pop()
                offen2 += k.get("groups", []) + k.get("controls", [])
                if "class" in k:
                    praktik_von[k["id"]] = praktik["id"]
        felder = {}  # alter Baustein -> neue ID -> Themenfeld
        for gruppe in mapping["mapping-collection"]["mappings"]:
            for m in gruppe.get("maps", []):
                quelle, ziel = m.get("sources") or [{}], m.get("targets") or [{}]
                alt, neu = quelle[0].get("id-ref"), ziel[0].get("id-ref")
                uuid = next((p["value"] for p in ziel[0].get("props", []) if p["name"] == "alt-identifier"), None)
                neu = nach_uuid.get(uuid, neu)
                b = re.match(r"^([A-Z]+(?:\.[0-9]+)+)\.A", alt or "")
                if m.get("relationship") and b and neu:
                    felder.setdefault(b.group(1), set()).add(neu)
        cls.erwartet = {}
        cls.anzahl = {}  # Seitenname -> Zahl der eindeutigen neuen IDs
        for baustein, neue in felder.items():
            cls.anzahl[baustein.lower().replace(".", "-")] = len(neue)
            zaehler = {}
            for n in neue:
                feld = praktik_von.get(n, n.split(".")[0])  # Ziel nicht im Katalog: wie der Generator das Praefix
                zaehler[feld] = zaehler.get(feld, 0) + 1
            cls.erwartet[baustein.lower().replace(".", "-")] = sorted(zaehler.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]

    def test_beschreibung_nennt_das_haupt_themenfeld(self):
        falsch = []
        seiten = [p for p in sorted((DOCS / "vergleich").glob("*.mdx")) if p.name != "index.mdx"]
        self.assertEqual({p.stem for p in seiten}, set(self.erwartet))
        for seite in seiten:
            beschreibung = frontmatter(seite.read_text(encoding="utf-8"), "description")
            if not re.search(rf"\b{self.erwartet[seite.stem]}\b", beschreibung):
                falsch.append(f"{seite.name}: erwartet {self.erwartet[seite.stem]} in {beschreibung!r}")
        self.assertEqual(falsch[:3], [], f"{len(falsch)} von {len(seiten)} Seiten ohne Themenfeld")


    def seiten(self):
        return [p for p in sorted((DOCS / "vergleich").glob("*.mdx")) if p.name != "index.mdx"]

    def test_beschreibung_antwortet_mit_nachfolger_und_zaehlt_eindeutige_ids(self):
        """"Nachfolger von <ID>: <n> Grundschutz++-Anforderungen": n sind die eindeutigen neuen IDs (wie im
        ersten Absatz der Seite), nicht die Zuordnungspaare. Die ID ist die der Seite."""
        falsch = []
        for seite in self.seiten():
            beschreibung = frontmatter(seite.read_text(encoding="utf-8"), "description")
            baustein = seite.stem.upper().replace("-", ".")
            n = self.anzahl[seite.stem]
            nomen = "Grundschutz++-Anforderung" if n == 1 else "Grundschutz++-Anforderungen"
            # ID, dann (wenn er in 160 Zeichen passt) der Name, dann die Zahl
            if not re.match(rf"Nachfolger von {re.escape(baustein)}(?: .*?)?: {n} {re.escape(nomen)},", beschreibung):
                falsch.append(f"{seite.name}: erwartet {n} {nomen} in {beschreibung!r}")
        self.assertEqual(falsch[:3], [], f"{len(falsch)} von {len(self.seiten())} Seiten falsch")

    def test_beschreibung_ist_nicht_laenger_als_das_snippet(self):
        zu_lang = []
        for seite in self.seiten():
            beschreibung = frontmatter(seite.read_text(encoding="utf-8"), "description")
            if len(beschreibung) > 160:
                zu_lang.append(f"{seite.name}: {len(beschreibung)} Zeichen")
        self.assertEqual(zu_lang[:3], [], f"{len(zu_lang)} Beschreibungen ueber 160 Zeichen")


class Dokumentbeschreibungen(unittest.TestCase):
    def test_keine_leere_floskel_und_der_erste_satz_des_bsi(self):
        seiten = [p for p in sorted((DOCS / "dokumente").glob("*.mdx")) if p.name != "index.mdx"]
        self.assertGreater(len(seiten), 55)
        mit_floskel, mit_zitat, ohne_zitat = [], 0, 0
        for seite in seiten:
            text = seite.read_text(encoding="utf-8")
            beschreibung = frontmatter(text, "description")
            if "soweit vorhanden" in beschreibung:
                mit_floskel.append(seite.name)
            zitat = re.search(r"\*\*Beschreibung des BSI\*\*\n\n> (.+)", text)
            if zitat and "**Hinweis:**" not in text:
                mit_zitat += 1
                satz = re.split(r"(?<=[.!?])\s", zitat.group(1).replace("\\", ""), maxsplit=1)[0]
                # Der Satz des BSI nennt oft nicht, um welches Dokument es geht: der Name steht davor.
                titel = frontmatter(text, "title")
                if not beschreibung.startswith(f"{titel}: {satz[:40]}"):
                    mit_floskel.append(f"{seite.name}: {beschreibung[:60]!r} beginnt nicht mit Name und BSI-Satz")
            else:
                ohne_zitat += 1
        self.assertGreater(mit_zitat, 40, "zu wenige Seiten mit BSI-Beschreibung gefunden")
        self.assertGreater(ohne_zitat, 0)
        self.assertEqual(mit_floskel[:4], [], f"{len(mit_floskel)} Seiten")


if __name__ == "__main__":
    unittest.main()

"""Der Generator bricht ab, bevor eine Katalogaenderung still auf den Seiten fehlt.

Praktiken: die Rollenseiten ordnen jede Praktik ueber fest eingetragene Listen ein
(MANAGEMENT_CYCLE_IDS, PDCA_SEQUENCE, DEV_TECHNICAL_GROUPS, DEV_ORG_GROUPS). Eine neue Praktik des
BSI fehlte vorher still auf der Devs-Seite.

Die Gegentests veraendern eine Kopie der Daten und erwarten eine Meldung. Der Abgleich mit dem echten
Katalog braucht GRUNDSCHUTZPP_CATALOG (siehe .github/workflows/generated.yml).
"""
import importlib.util
import json
import os
import unittest
from pathlib import Path

PFAD = Path(__file__).resolve().parent.parent / "generate_docs.py"
spec = importlib.util.spec_from_file_location("generate_docs", PFAD)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

HEUTE = sorted(g.MANAGEMENT_CYCLE_IDS) + g.DEV_TECHNICAL_GROUPS + g.DEV_ORG_GROUPS


class Gruppenlisten(unittest.TestCase):
    def test_listen_passen_zusammen(self):
        self.assertEqual(g.gruppenlisten_probleme(HEUTE), [])

    def test_neue_praktik_wird_gemeldet(self):
        probleme = g.gruppenlisten_probleme(HEUTE + ["NEU"])
        self.assertEqual(len(probleme), 1)
        self.assertIn("'NEU'", probleme[0])
        self.assertIn("DEV_TECHNICAL_GROUPS", probleme[0], "die Meldung muss sagen, wo man sie eintraegt")

    def test_weggefallene_praktik_wird_gemeldet(self):
        probleme = g.gruppenlisten_probleme([i for i in HEUTE if i != "SENS"])
        self.assertEqual(len(probleme), 1)
        self.assertIn("'SENS'", probleme[0])

    def test_doppelte_einordnung_wird_gemeldet(self):
        alt = g.DEV_ORG_GROUPS
        try:
            g.DEV_ORG_GROUPS = alt + ["RISK"]
            self.assertTrue(any("mehrfach" in p and "RISK" in p for p in g.gruppenlisten_probleme(HEUTE)))
        finally:
            g.DEV_ORG_GROUPS = alt

    def test_pdca_und_management_gleich(self):
        alt = g.PDCA_SEQUENCE
        try:
            g.PDCA_SEQUENCE = [i for i in alt if i != "VRB"]
            self.assertTrue(any("PDCA_SEQUENCE" in p for p in g.gruppenlisten_probleme(HEUTE)))
        finally:
            g.PDCA_SEQUENCE = alt


@unittest.skipUnless(os.environ.get("GRUNDSCHUTZPP_CATALOG"), "GRUNDSCHUTZPP_CATALOG nicht gesetzt")
class EchterKatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.katalog = json.loads(Path(os.environ["GRUNDSCHUTZPP_CATALOG"]).read_text())["catalog"]

    def test_alle_praktiken_eingeordnet(self):
        self.assertEqual(g.gruppenlisten_probleme([x["id"] for x in self.katalog["groups"]]), [])


if __name__ == "__main__":
    unittest.main()

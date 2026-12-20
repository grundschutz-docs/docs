"""Die BSI-Dateien dieser Seiten kommen nur aus einem Stand, den grundschutz-docs/catalog freigegeben hat (dessen ADR
0005 und 0006). Die Liste der Dateien steht an vier Stellen: freigabe-bedarf.json (was gelesen wird),
src/data/upstream.json (schreibt der Generator) und je als GRUNDSCHUTZPP_*-Variablen in sync-catalog.yml und
generated.yml. Dieser Test meldet, wenn eine Kopie abweicht, wenn ein Workflow das BSI-Repository wieder direkt
auscheckt oder die Dateien nicht ueber scripts/freigabe.py bereitstellt.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
UPSTREAM = json.loads((ROOT / "src" / "data" / "upstream.json").read_text(encoding="utf-8"))
BEDARF = json.loads((ROOT / "freigabe-bedarf.json").read_text(encoding="utf-8"))
WORKFLOWS = {name: (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8") for name in ("sync-catalog.yml", "generated.yml")}
VAR = re.compile(r"^\s+GRUNDSCHUTZPP_(?!FREIGABE_REPO)\w+:\s*upstream/(\S+)\s*$", re.M)


class UpstreamPfade(unittest.TestCase):
    def test_bedarf_und_upstream_json_nennen_dieselben_dateien(self):
        self.assertEqual(len(BEDARF["dateien"]), 7, "sieben Eingabedateien (seit 2026-12-18 mit practices.csv)")
        self.assertEqual(sorted(UPSTREAM["dateien"]), sorted(BEDARF["dateien"]))

    def test_workflows_lesen_dieselben_dateien(self):
        for name, text in WORKFLOWS.items():
            with self.subTest(workflow=name):
                self.assertEqual(set(VAR.findall(text)), set(BEDARF["dateien"]))

    def test_workflows_lesen_nur_die_freigabe(self):
        for name, text in WORKFLOWS.items():
            with self.subTest(workflow=name):
                self.assertNotIn("BSI-Bund/Stand-der-Technik-Bibliothek", text, "kein Checkout des BSI-Repositorys")
                self.assertIn("repository: grundschutz-docs/catalog", text)
                self.assertIn("fetch-depth: 0", text, "das Aenderungsprotokoll braucht die ganze Historie von catalog")
                self.assertIn("scripts/freigabe.py catalog upstream", text)
                self.assertIn("GRUNDSCHUTZPP_FREIGABE_REPO: catalog", text)

    def test_upstream_json_nennt_die_freigabe(self):
        self.assertEqual(UPSTREAM["quelle"], "https://github.com/grundschutz-docs/catalog")
        self.assertRegex(UPSTREAM["catalog_commit"], r"^[0-9a-f]{40}$")
        self.assertRegex(UPSTREAM["freigabe"], r"^fg1:[0-9a-f]{64}$")
        self.assertRegex(UPSTREAM["bsi_commit"], r"^[0-9a-f]{40}$")
        self.assertRegex(UPSTREAM["fb1"], r"^fb1:[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()

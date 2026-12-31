"""Katalogzahlen in handgeschriebenen Seiten (methodik, rag, Befunde) gegen den Katalog.

Der Generator prueft nur, was er selbst schreibt. Diese Seiten nennen Zahlen wie "263" oder
"149 von 1000" von Hand: aendert der taegliche Sync den Katalog, stuenden sie still falsch da.
check_handwritten_numbers() rechnet jede Aussage aus dem Katalog nach und sucht sie im Text.

Gebraucht werden dieselben Umgebungsvariablen wie fuer test_p0_fachlich.py.
"""
import copy
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DOCS = ROOT / "src" / "content" / "docs"


class HandgeschriebeneZahlen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("GRUNDSCHUTZPP_CATALOG"):
            raise RuntimeError("GRUNDSCHUTZPP_CATALOG nicht gesetzt: ohne Katalog laesst sich nichts pruefen")
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("generate_docs", ROOT / "scripts" / "generate_docs.py")
        cls.g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.g)
        cls.g.TARGETS.update(cls.g.load_targets())
        # Wie main(): erst das Format vom 2026-12-18 uebersetzen.
        cls.catalog = cls.g.normalisiere_bsi_format(json.loads(cls.g.CATALOG_FILE.read_text())["catalog"])
        # Wie main(): die Einordnung der Praktiken kommt aus practices.csv des BSI (GRUNDSCHUTZPP_PRACTICES).
        cls.g.check_gruppenlisten(cls.catalog)
        cls.mapping = json.loads(cls.g.MAPPING_FILE.read_text())
        cls.stats = json.loads((ROOT / "src" / "data" / "landing.json").read_text())["stats"]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.docs = Path(self.tmp.name) / "docs"
        shutil.copytree(DOCS, self.docs)

    def tearDown(self):
        self.tmp.cleanup()

    def problems(self, catalog=None, docs=None):
        return self.g.handwritten_number_problems(
            catalog or self.catalog, self.mapping, self.stats, docs or self.docs
        )

    def edit(self, rel, old, new):
        path = self.docs / rel
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text, f"{rel}: Testannahme stimmt nicht mehr")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def test_heutige_seiten_stimmen(self):
        self.assertEqual(self.problems(), [])

    def test_falsche_zahl_im_text_wird_gefunden(self):
        self.edit("daten/rag.mdx", "mit allen 1.014 Anforderungen", "mit allen 1.004 Anforderungen")
        meldungen = self.problems()
        self.assertEqual(len(meldungen), 1, meldungen)
        self.assertIn("daten/rag.mdx", meldungen[0])
        self.assertIn("1.004", meldungen[0])
        self.assertIn("1.014", meldungen[0])

    def test_veraltete_zahl_im_befund_wird_gefunden(self):
        self.edit("befunde/satzmuster-anforderungen.mdx", "1.014 Anforderungen", "1.000 Anforderungen")
        self.edit("befunde/dokumenttypen-katalog-und-csv.mdx", "für 1 von 974", "für 2 von 962")
        meldungen = self.problems()
        self.assertEqual(len(meldungen), 2, meldungen)

    def test_zahlen_der_rollenseiten_kommen_aus_den_daten(self):
        # "sechs Praktiken" (ISB, seit 2026-12-18 sieben: Methodik und Risiko), "14 Themenfelder" (Devs) und "47 Stück" (ISB, Gefaehrdungen) standen bis
        # 2026-12-15 fest im Generatortext und brauchten deshalb einen Eintrag in handwritten_claims(). Jetzt
        # zaehlt der Generator selbst. Gegentest: eine siebte Praktik, ein fuenfzehntes Themenfeld und eine
        # 48. Gefaehrdung in basethreats.csv dazu.
        g = self.g
        gruppen = {x["id"]: x for x in self.catalog["groups"]}
        eintrag = lambda x: (x["id"], x["title"], x["id"].lower(), "Zusammenfassung.")
        # Wie main(): die ISB-Seite zeigt Methodik und Risikomanagement (seit 2026-12-18 eigener Schwerpunkt).
        management = [eintrag(x) for x in self.catalog["groups"] if x["id"] in g.MANAGEMENT_CYCLE_IDS]
        management += [eintrag(x) for x in self.catalog["groups"] if x["id"] in g.RISIKO_GROUPS]
        themen = [eintrag(x) for x in self.catalog["groups"] if x["id"] not in g.MANAGEMENT_CYCLE_IDS and x["id"] not in g.RISIKO_GROUPS]
        extra = ("XTRA", "Extra", "xtra", "Zusammenfassung.")
        gruppen["XTRA"] = {"id": "XTRA", "title": "Extra", "controls": []}
        alt = (g.ROLLEN_OUT_DIR, g.PDCA_SEQUENCE, g.DEV_ORG_GROUPS, g.load_basethreat_definitions)
        definitionen = g.load_basethreat_definitions()
        try:
            g.ROLLEN_OUT_DIR = Path(self.tmp.name) / "rollen"
            g.render_isb_page(management, gruppen)
            g.render_devs_page(themen, gruppen, self.catalog)
            self.assertIn(f"Die {g.zahlwort(len(management))} Praktiken im Detail", (g.ROLLEN_OUT_DIR / "isb.mdx").read_text())
            self.assertIn(f"(BSI, {len(definitionen)} Stück)", (g.ROLLEN_OUT_DIR / "isb.mdx").read_text())
            devs = (g.ROLLEN_OUT_DIR / "devs.mdx").read_text()
            # Jedes Themenfeld steht genau einmal auf der Seite, und die Einteilung nennt ihre Quelle (das BSI).
            self.assertEqual(devs.count('<span class="practice-id">'), len(themen))
            self.assertIn("Spalte „Schwerpunkt“", devs)
            self.assertNotIn("keine offizielle BSI-Kategorie", devs)
            # Die Zahlen der Kategorie-Tabellen kommen aus dem Katalog: je Zeile Anforderungen gesamt (direkt und geerbt, jede
            # einmal) und davon Standardstufe und erhoehte Stufe, wie auf den Seiten der Zielobjekte.
            model, ohne, controls = g.zielobjekt_model(self.catalog)
            for _, namen in g.DEV_ZIELGRUPPEN:
                for name in namen:
                    ids = set(model[name]["direkt"]) | {c for _, liste in model[name]["geerbt"] for c in liste}
                    erhoeht = sum(1 for c in ids if g.prop_value(controls[c], "sec_level") == "erhöht")
                    self.assertIn(f"| {len(ids)} | {len(ids) - erhoeht} | {erhoeht} |", devs, name)
            self.assertIn(f"Dazu kommen {len(ohne)} Anforderungen ohne Zielobjektkategorie", devs)
            # Gegenprobe: Eine Kategorie, die es nicht gibt, bricht den Lauf ab, statt eine falsche Zeile zu schreiben.
            alt_gruppen = g.DEV_ZIELGRUPPEN
            g.DEV_ZIELGRUPPEN = alt_gruppen + [("Test", ["Gibt es nicht"])]
            try:
                with self.assertRaises(SystemExit):
                    g.render_devs_page(themen, gruppen, self.catalog)
            finally:
                g.DEV_ZIELGRUPPEN = alt_gruppen
            g.PDCA_SEQUENCE = alt[1] + ["XTRA"]
            g.DEV_ORG_GROUPS = alt[2] + ["XTRA"]
            g.load_basethreat_definitions = lambda: {**definitionen, "G 0.99": ("Neu", "Neue Gefaehrdung.")}
            g.render_isb_page(management + [extra], gruppen)
            g.render_devs_page(themen + [extra], gruppen, self.catalog)
            isb = (g.ROLLEN_OUT_DIR / "isb.mdx").read_text()
            self.assertIn(f"Die {g.zahlwort(len(management) + 1)} Praktiken im Detail", isb)
            self.assertIn(f"Dieselben {g.zahlwort(len(management) + 1)} Praktiken als Liste", isb)
            self.assertIn(f"(BSI, {len(definitionen) + 1} Stück)", isb)
            self.assertEqual((g.ROLLEN_OUT_DIR / "devs.mdx").read_text().count('<span class="practice-id">'), len(themen) + 1)
        finally:
            g.ROLLEN_OUT_DIR, g.PDCA_SEQUENCE, g.DEV_ORG_GROUPS, g.load_basethreat_definitions = alt

    def test_zahlwort(self):
        self.assertEqual(self.g.zahlwort(6), "sechs")
        self.assertEqual(self.g.zahlwort(13), "13")

    def test_aelteres_datum_im_text_ist_kein_fehler(self):
        # Veroeffentlicht das BSI den Katalog neu, ohne dass sich die Zahlen aendern, nennen die
        # Seiten weiter das Datum, fuer das sie gezaehlt wurden. Das ist kein Fehler: sonst bricht
        # der Sync bei jeder Veroeffentlichung ab. Entscheidend sind die Zahlen.
        neuer = copy.deepcopy(self.catalog)
        neuer["metadata"]["last-modified"] = "2027-03-01T08:00:00Z"
        self.assertEqual(self.problems(neuer), [])

    def test_datum_nach_dem_katalog_wird_gemeldet(self):
        # Ein Datum, das nach dem Katalogstand liegt, kann nicht stimmen (Tippfehler, falscher Stand).
        self.edit("befunde/drei-sollte-mit-stufe-erhoeht.mdx", "(Version 2026-12-18,", "(Version 2026-12-31,")
        dateien = sorted(m.split(":")[0] for m in self.problems())
        self.assertEqual(dateien, ["befunde/drei-sollte-mit-stufe-erhoeht.mdx"])

    def test_umformulierte_aussage_faellt_auf(self):
        # Ohne das wuerde ein umgeschriebener Satz still aus der Pruefung fallen.
        self.edit("en/daten/rag.mdx", "appears in eleven requirements", "shows up in eleven requirements")
        meldungen = self.problems()
        self.assertTrue(any("en/daten/rag.mdx" in m and "nicht mehr gefunden" in m for m in meldungen), meldungen)

    def test_aenderung_im_katalog_wird_gefunden(self):
        # Ein MUSS wird SOLLTE: dann stimmen die Zahlen in rag und im Befund nicht mehr.
        geaendert = copy.deepcopy(self.catalog)
        for control in self.g.collect_controls(geaendert):
            if self.g.is_muss(control):
                for part in control["parts"]:
                    if part["name"] == "statement":
                        for p in part["props"]:
                            if p["name"] == "modal_verb":
                                p["value"] = "SOLLTE"
                break
        dateien = {m.split(":")[0] for m in self.problems(geaendert)}
        self.assertTrue({"daten/rag.mdx", "en/daten/rag.mdx", "befunde/drei-sollte-mit-stufe-erhoeht.mdx"} <= dateien, dateien)


if __name__ == "__main__":
    unittest.main()

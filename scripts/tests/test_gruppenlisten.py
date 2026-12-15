"""Der Generator bricht ab, bevor eine Katalogaenderung still auf den Seiten fehlt.

1. Praktiken: die Rollenseiten ordnen jede Praktik ueber fest eingetragene Listen ein
   (MANAGEMENT_CYCLE_IDS, PDCA_SEQUENCE, DEV_TECHNICAL_GROUPS, DEV_ORG_GROUPS). Eine neue Praktik des
   BSI fehlte vorher still auf der Devs-Seite.
2. Sidebar: astro.config.mjs ist von Hand gepflegt. Eine neue Praktik stuende nicht darin, ein
   geaenderter Titel bliebe dort alt stehen.
3. Titel: sie stehen unmaskiert in Ueberschriften und Tabellen. Ein "*" oder "_" erschiene still als
   Formatierung.

Die Gegentests veraendern eine Kopie der Daten und erwarten eine Meldung. Der Abgleich mit dem echten
Katalog braucht GRUNDSCHUTZPP_CATALOG (siehe .github/workflows/generated.yml).
"""
import copy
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


class Titel(unittest.TestCase):
    KATALOG = {"groups": [{"id": "ABC", "title": "Praktik", "controls": [
        {"id": "ABC.1", "title": "Anforderung", "controls": [{"id": "ABC.1.1", "title": "Unteranforderung"}]},
    ]}]}

    def test_unauffaellig(self):
        self.assertEqual(g.titel_probleme(self.KATALOG), [])

    def test_sonderzeichen_auf_jeder_ebene(self):
        for pfad in (["groups", 0], ["groups", 0, "controls", 0], ["groups", 0, "controls", 0, "controls", 0]):
            for zeichen in "<{}*_`[]":
                with self.subTest(pfad=pfad, zeichen=zeichen):
                    k = copy.deepcopy(self.KATALOG)
                    knoten = k
                    for schritt in pfad:
                        knoten = knoten[schritt]
                    knoten["title"] += f" a{zeichen}b"
                    self.assertEqual(len(g.titel_probleme(k)), 1)

    def test_check_bricht_ab(self):
        k = copy.deepcopy(self.KATALOG)
        k["groups"][0]["title"] = "Mit *Stern*"
        with self.assertRaises(SystemExit):
            g.check_titel(k)


class Sidebar(unittest.TestCase):
    """astro.config.mjs: jede Praktik im richtigen Abschnitt, Beschriftung "ID Titel" wie im Katalog."""

    CONFIG = (PFAD.parent.parent / "astro.config.mjs").read_text(encoding="utf-8")

    def gruppen(self):
        # Ohne Katalog: Praktiken und Titel aus der Sidebar selbst, der echte Abgleich steht unten.
        # Nur Praktik-Eintraege: die Beschriftung beginnt mit der ID aus dem Slug (nicht "Status & Zeitplan").
        return [
            tuple(label.split(" ", 1))
            for label, slug in g.SIDEBAR_EINTRAG.findall(self.CONFIG)
            if label.startswith(slug.upper() + " ")
        ]

    def test_heute_stimmig(self):
        self.assertEqual(len(self.gruppen()), len(HEUTE))
        self.assertEqual(g.sidebar_probleme(self.CONFIG, self.gruppen()), [])

    def test_neue_praktik_ohne_eintrag(self):
        probleme = g.sidebar_probleme(self.CONFIG, self.gruppen() + [("NEU", "Neue Praktik")])
        self.assertEqual(probleme, ["Sidebar 'Themenfelder': fehlt ['NEU']"])

    def test_geaenderter_titel(self):
        gruppen = [(i, "Konfigurationsmanagement" if i == "KONF" else t) for i, t in self.gruppen()]
        probleme = g.sidebar_probleme(self.CONFIG, gruppen)
        self.assertEqual(len(probleme), 1)
        self.assertIn("'KONF Konfiguration' statt 'KONF Konfigurationsmanagement'", probleme[0])

    def test_falscher_abschnitt(self):
        zeile = "{ label: 'RISK Risikomanagement', translations: { en: 'RISK Risk management' }, slug: 'grundschutzpp/risk' },"
        self.assertIn(zeile, self.CONFIG, "Testannahme stimmt nicht mehr")
        config = self.CONFIG.replace(zeile, "").replace("items: [\n\t\t\t\t\t\t\t\t{ label: 'ASST", "items: [\n" + zeile + "{ label: 'ASST", 1)
        self.assertNotEqual(config, self.CONFIG.replace(zeile, ""), "Testannahme: Themenfelder-Liste nicht gefunden")
        probleme = g.sidebar_probleme(config, self.gruppen())
        self.assertIn("Sidebar 'Managementsystem': fehlt ['RISK']", probleme)
        self.assertIn("Sidebar 'Themenfelder': gehoert nicht hierher ['RISK']", probleme)

    def test_umgebauter_abschnitt(self):
        probleme = g.sidebar_probleme(self.CONFIG.replace("label: 'Themenfelder'", "label: 'Themen'"), self.gruppen())
        self.assertEqual(len(probleme), 1)
        self.assertIn("nicht gefunden", probleme[0])


@unittest.skipUnless(os.environ.get("GRUNDSCHUTZPP_CATALOG"), "GRUNDSCHUTZPP_CATALOG nicht gesetzt")
class EchterKatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.katalog = json.loads(Path(os.environ["GRUNDSCHUTZPP_CATALOG"]).read_text())["catalog"]

    def test_alle_praktiken_eingeordnet(self):
        self.assertEqual(g.gruppenlisten_probleme([x["id"] for x in self.katalog["groups"]]), [])

    def test_sidebar_passt_zum_katalog(self):
        gruppen = [(x["id"], x["title"]) for x in self.katalog["groups"]]
        self.assertEqual(g.sidebar_probleme(Sidebar.CONFIG, gruppen), [])

    def test_keine_titel_mit_sonderzeichen(self):
        self.assertEqual(g.titel_probleme(self.katalog), [])


if __name__ == "__main__":
    unittest.main()

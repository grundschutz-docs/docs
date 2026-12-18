"""Der Generator bricht ab, bevor eine Katalogaenderung still auf den Seiten fehlt.

1. Praktiken: die Rollenseiten ordnen jede Praktik nach ihrem Schwerpunkt in practices.csv des BSI ein
   (praktiken_einordnung). Bis 2026-12-18 standen die Listen von Hand im Generator und wichen vom BSI ab.
   Eine Praktik ohne Zeile, ein neuer Schwerpunkt ohne Platz auf den Seiten oder eine kaputte Zeile brechen
   den Lauf ab.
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

# Die Tabelle des BSI im Stand c770407 (documentation/namespaces/practices.csv): Kuerzel, Schwerpunkt, Nummerierung.
TABELLE = [
    ("GC", "Methodik", "1"), ("STM", "Methodik", "2"), ("UMS", "Methodik", "3"), ("VRB", "Methodik", "4"),
    ("PERF", "Methodik", "5"), ("RISK", "Methodik", "6"), ("ASST", "Organisatorisch", "7"),
    ("PERS", "Organisatorisch", "8"), ("BES", "Organisatorisch", "9"), ("DLS", "Organisatorisch", "10"),
    ("TEST", "Organisatorisch", "11"), ("GEB", "Organisatorisch", "12"), ("SENS", "Organisatorisch", "13"),
    ("ARCH", "Technisch", "14"), ("BER", "Technisch", "15"), ("NOT", "Organisatorisch", "16"),
    ("DET", "Technisch", "17"), ("REA", "Technisch", "18"), ("KONF", "Technisch", "19"), ("DEV", "Technisch", "20"),
    ("EXMP", "Sonstige", "21"),
]
# Die Praktiken im Katalog: alle ausser EXMP, das die Tabelle nur ankuendigt.
HEUTE = [k for k, _, _ in TABELLE if k != "EXMP"]
# Die Tabelle im Stand 6d4a2b8 (2026-12-18): RISK entfaellt, das Risikomanagement hat einen eigenen Schwerpunkt.
# RBU, RUDK und EXMP kuendigt sie nur an. Die Sidebar in astro.config.mjs folgt diesem Stand.
TABELLE_NEU = [
    ("GC", "Methodik", "1"), ("STM", "Methodik", "2"), ("UMS", "Methodik", "3"), ("VRB", "Methodik", "4"),
    ("PERF", "Methodik", "5"), ("RRM", "Risiko", "6"), ("RBU", "Risiko", "7"), ("RBT", "Risiko", "8"),
    ("RUDK", "Risiko", "9"), ("ASST", "Organisatorisch", "10"), ("PERS", "Organisatorisch", "11"),
    ("BES", "Organisatorisch", "12"), ("DLS", "Organisatorisch", "13"), ("TEST", "Organisatorisch", "14"),
    ("GEB", "Organisatorisch", "15"), ("SENS", "Organisatorisch", "16"), ("ARCH", "Technisch", "17"),
    ("BER", "Technisch", "18"), ("NOT", "Organisatorisch", "19"), ("DET", "Technisch", "20"), ("REA", "Technisch", "21"),
    ("KONF", "Technisch", "22"), ("DEV", "Technisch", "23"), ("EXMP", "Sonstige", "24"),
]
HEUTE_NEU = [k for k, _, _ in TABELLE_NEU if k not in ("RBU", "RUDK", "EXMP")]
# Wie main(): die Listen fuellt erst check_gruppenlisten(). Die Tests der Sidebar brauchen sie (im neuen Stand),
# unabhaengig davon, in welcher Reihenfolge die Tests laufen.
_m, _r, _t, _o, _p = g.praktiken_einordnung(TABELLE_NEU, HEUTE_NEU)
assert not _p, _p
g.MANAGEMENT_CYCLE_IDS.update(_m)
g.RISIKO_GROUPS[:] = _r
g.DEV_TECHNICAL_GROUPS[:] = _t
g.DEV_ORG_GROUPS[:] = _o


class Gruppenlisten(unittest.TestCase):
    def test_einordnung_wie_das_bsi(self):
        methodik, risiko, technisch, organisatorisch, probleme = g.praktiken_einordnung(TABELLE, HEUTE)
        self.assertEqual(risiko, [])
        self.assertEqual(probleme, [])
        self.assertEqual(methodik, {"GC", "STM", "UMS", "VRB", "PERF", "RISK"})
        # Reihenfolge der Nummerierung; ASST, TEST und NOT sind organisatorisch (die Liste von Hand hatte sie technisch).
        self.assertEqual(technisch, ["ARCH", "BER", "DET", "REA", "KONF", "DEV"])
        self.assertEqual(organisatorisch, ["ASST", "PERS", "BES", "DLS", "TEST", "GEB", "SENS", "NOT"])

    def test_reihenfolge_aus_der_nummerierung_nicht_aus_der_datei(self):
        _, _, technisch, _, _ = g.praktiken_einordnung(list(reversed(TABELLE)), HEUTE)
        self.assertEqual(technisch, ["ARCH", "BER", "DET", "REA", "KONF", "DEV"])

    def test_angekuendigte_praktik_ohne_katalog_stoert_nicht(self):
        _, _, technisch, organisatorisch, probleme = g.praktiken_einordnung(TABELLE + [("NEU", "Technisch", "30")], HEUTE)
        self.assertEqual(probleme, [])
        self.assertNotIn("NEU", technisch + organisatorisch)

    def test_praktik_ohne_zeile_wird_gemeldet(self):
        probleme = g.praktiken_einordnung(TABELLE, HEUTE + ["NEU"])[4]
        self.assertEqual(len(probleme), 1)
        self.assertIn("'NEU'", probleme[0])

    def test_risiko_als_eigener_schwerpunkt(self):
        # Wie im BSI-Stand vom 2026-12-18: RISK entfaellt, RRM und RBT mit Schwerpunkt Risiko.
        tabelle = [z for z in TABELLE if z[0] != "RISK"] + [("RBT", "Risiko", "22"), ("RRM", "Risiko", "6")]
        heute = [k for k in HEUTE if k != "RISK"] + ["RRM", "RBT"]
        methodik, risiko, _, _, probleme = g.praktiken_einordnung(tabelle, heute)
        self.assertEqual(probleme, [])
        self.assertEqual(methodik, set(g.PDCA_SEQUENCE))
        self.assertEqual(risiko, ["RRM", "RBT"])

    def test_ohne_risikomanagement_wird_gemeldet(self):
        tabelle = [z for z in TABELLE if z[0] != "RISK"]
        probleme = g.praktiken_einordnung(tabelle, [k for k in HEUTE if k != "RISK"])[4]
        self.assertTrue(any("kein Risikomanagement" in p for p in probleme), probleme)

    def test_neuer_schwerpunkt_wird_gemeldet_nicht_einsortiert(self):
        tabelle = [(k, "Kultur" if k == "RISK" else s, n) for k, s, n in TABELLE]
        probleme = g.praktiken_einordnung(tabelle, HEUTE)[4]
        self.assertEqual(len(probleme), 1)
        self.assertIn("RISK (Kultur)", probleme[0])
        self.assertIn("SCHWERPUNKT_PLATZ", probleme[0], "die Meldung muss sagen, wo man ihn eintraegt")

    def test_doppelte_nummer_wird_gemeldet(self):
        tabelle = [(k, sp, "15" if k == "ARCH" else n) for k, sp, n in TABELLE]
        self.assertTrue(any("mehrfach vergeben" in p for p in g.praktiken_einordnung(tabelle, HEUTE)[4]))

    def test_fehlende_zeile_ohne_folgemeldung(self):
        probleme = g.praktiken_einordnung([z for z in TABELLE if z[0] != "GC"], HEUTE)[4]
        self.assertEqual(len(probleme), 1, probleme)

    def test_datei_ohne_spalte_oder_mit_kurzer_zeile(self):
        import tempfile
        alt = g.PRACTICES_FILE
        with tempfile.TemporaryDirectory() as d:
            for inhalt, erwartet in (("Kürzel,Begriff\nGC,x\n", "Spalten fehlen"),
                                     ("Kürzel,Schwerpunkt,Nummerierung\nGC,Methodik\n", "zu wenige Felder")):
                pfad = Path(d) / "p.csv"
                pfad.write_text(inhalt, encoding="utf-8")
                try:
                    g.PRACTICES_FILE = pfad
                    with self.assertRaises(SystemExit) as e:
                        g.load_practices()
                    self.assertIn(erwartet, str(e.exception))
                finally:
                    g.PRACTICES_FILE = alt

    def test_doppelte_zeile_und_kaputte_nummer(self):
        probleme = g.praktiken_einordnung(TABELLE + [("GC", "Methodik", "x")], HEUTE)[4]
        self.assertTrue(any("zweimal" in p for p in probleme))
        self.assertTrue(any("keine Zahl" in p for p in probleme))

    def test_pdca_und_methodik_gleich(self):
        alt = g.PDCA_SEQUENCE
        try:
            g.PDCA_SEQUENCE = [i for i in alt if i != "VRB"]
            self.assertTrue(any("PDCA_SEQUENCE" in p for p in g.praktiken_einordnung(TABELLE, HEUTE)[4]))
        finally:
            g.PDCA_SEQUENCE = alt

    def test_check_fuellt_die_listen_aus_der_datei(self):
        import csv, tempfile
        alt = g.PRACTICES_FILE
        # Die Listen sind Modulzustand: danach wieder so, wie sie waren, sonst sehen die Tests danach den alten Stand.
        vorher = (set(g.MANAGEMENT_CYCLE_IDS), list(g.RISIKO_GROUPS), list(g.DEV_TECHNICAL_GROUPS), list(g.DEV_ORG_GROUPS))
        self.addCleanup(lambda: (g.MANAGEMENT_CYCLE_IDS.clear(), g.MANAGEMENT_CYCLE_IDS.update(vorher[0]),
                                 g.RISIKO_GROUPS.__setitem__(slice(None), vorher[1]),
                                 g.DEV_TECHNICAL_GROUPS.__setitem__(slice(None), vorher[2]),
                                 g.DEV_ORG_GROUPS.__setitem__(slice(None), vorher[3])))
        with tempfile.TemporaryDirectory() as d:
            pfad = Path(d) / "practices.csv"
            with pfad.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f, quoting=csv.QUOTE_ALL)  # das BSI quotet seit 2026-12-18 jedes Feld
                w.writerow(["Kürzel", "Begriff", "Definition", "UUID", "Schwerpunkt", "Nummerierung", "auch bekannt als"])
                for k, sp, n in TABELLE:
                    w.writerow([k, "", "", "", sp, n, ""])
            try:
                g.PRACTICES_FILE = pfad
                # Vorher leeren: die Listen sind beim Import schon gefuellt, sonst bestuende der Test auch, wenn
                # check_gruppenlisten nichts fuellte (Gegenprobe der Durchsicht vom 2026-12-18).
                g.MANAGEMENT_CYCLE_IDS.clear()
                g.DEV_TECHNICAL_GROUPS[:] = []
                g.DEV_ORG_GROUPS[:] = []
                g.check_gruppenlisten({"groups": [{"id": k} for k in HEUTE]})
                self.assertEqual(g.DEV_ORG_GROUPS, ["ASST", "PERS", "BES", "DLS", "TEST", "GEB", "SENS", "NOT"])
                self.assertEqual(g.MANAGEMENT_CYCLE_IDS, {"GC", "STM", "UMS", "VRB", "PERF", "RISK"})
                self.assertEqual(g.DEV_TECHNICAL_GROUPS, ["ARCH", "BER", "DET", "REA", "KONF", "DEV"])
                self.assertIn("RISK", g.MANAGEMENT_CYCLE_IDS)
                with self.assertRaises(SystemExit):
                    g.check_gruppenlisten({"groups": [{"id": k} for k in HEUTE + ["NEU"]]})
            finally:
                g.PRACTICES_FILE = alt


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
        self.assertEqual(len(self.gruppen()), len(HEUTE_NEU))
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
        zeile = "{ label: 'RRM Rahmenwerk des Risikomanagements', translations: { en: 'RRM Risk management framework' }, slug: 'grundschutzpp/rrm' },"
        self.assertIn(zeile, self.CONFIG, "Testannahme stimmt nicht mehr")
        config = self.CONFIG.replace(zeile, "").replace("items: [\n\t\t\t\t\t\t\t\t{ label: 'ASST", "items: [\n" + zeile + "{ label: 'ASST", 1)
        self.assertNotEqual(config, self.CONFIG.replace(zeile, ""), "Testannahme: Themenfelder-Liste nicht gefunden")
        probleme = g.sidebar_probleme(config, self.gruppen())
        self.assertIn("Sidebar 'Risikomanagement': fehlt ['RRM']", probleme)
        self.assertIn("Sidebar 'Themenfelder': gehoert nicht hierher ['RRM']", probleme)

    def test_risikomanagement_fehlt_in_der_sidebar(self):
        start = self.CONFIG.index("label: 'Risikomanagement'")
        config = self.CONFIG[:start] + "label: 'Weg'" + self.CONFIG[start + len("label: 'Risikomanagement'"):]
        probleme = g.sidebar_probleme(config, self.gruppen())
        self.assertEqual(len(probleme), 1)
        self.assertIn("'Risikomanagement' nicht gefunden", probleme[0])

    def test_umgebauter_abschnitt(self):
        probleme = g.sidebar_probleme(self.CONFIG.replace("label: 'Themenfelder'", "label: 'Themen'"), self.gruppen())
        self.assertEqual(len(probleme), 1)
        self.assertIn("nicht gefunden", probleme[0])


@unittest.skipUnless(os.environ.get("GRUNDSCHUTZPP_CATALOG"), "GRUNDSCHUTZPP_CATALOG nicht gesetzt")
class EchterKatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Wie main(): erst das Format vom 2026-12-18 uebersetzen.
        cls.katalog = g.normalisiere_bsi_format(json.loads(Path(os.environ["GRUNDSCHUTZPP_CATALOG"]).read_text())["catalog"])
        if os.environ.get("GRUNDSCHUTZPP_PRACTICES"):
            g.check_gruppenlisten(cls.katalog)

    def test_alle_praktiken_eingeordnet(self):
        if not os.environ.get("GRUNDSCHUTZPP_PRACTICES"):
            self.skipTest("GRUNDSCHUTZPP_PRACTICES nicht gesetzt")
        self.assertEqual(g.praktiken_einordnung(g.load_practices(), [x["id"] for x in self.katalog["groups"]])[4], [])

    def test_sidebar_passt_zum_katalog(self):
        gruppen = [(x["id"], x["title"]) for x in self.katalog["groups"]]
        self.assertEqual(g.sidebar_probleme(Sidebar.CONFIG, gruppen), [])

    def test_keine_titel_mit_sonderzeichen(self):
        self.assertEqual(g.titel_probleme(self.katalog), [])


if __name__ == "__main__":
    unittest.main()

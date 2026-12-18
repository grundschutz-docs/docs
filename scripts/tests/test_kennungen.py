"""Der Generator bricht ab, wenn eine Kennung nicht mehr lesbar ist (check_kennungen).

Das BSI nennt als Zielbild "_<uuid>" als id von Anforderungen, Gruppen und Parametern, die lesbare Kennung
stuende dann im Prop "label". Seitenadressen, Anker und das Feld "id" der Exportdateien bauen auf der lesbaren
Kennung auf. Wie das label genau aussehen wird, ist noch nicht stimmig, deshalb rechnet der Generator nicht um,
sondern meldet. Der Abgleich mit dem echten Katalog braucht GRUNDSCHUTZPP_CATALOG.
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

UUID = "_80351189-6ffc-495e-a995-6219b9704724"


class Kennungen(unittest.TestCase):
    KATALOG = {"groups": [{"id": "GC", "groups": [{"id": "GC.1", "controls": [
        {"id": "GC.1.1", "params": [{"id": "gc.1.1-prm1"}], "controls": [{"id": "GC.1.1.1"}]},
    ]}]}]}

    def test_heutige_form_ist_in_ordnung(self):
        self.assertEqual(g.kennungen_probleme(self.KATALOG), [])
        g.check_kennungen(self.KATALOG)

    def test_uuid_als_id_wird_auf_jeder_ebene_gemeldet(self):
        pfade = {
            "Gruppe": ["groups", 0],
            "Untergruppe": ["groups", 0, "groups", 0],
            "Anforderung": ["groups", 0, "groups", 0, "controls", 0],
            "Unteranforderung": ["groups", 0, "groups", 0, "controls", 0, "controls", 0],
            "Parameter": ["groups", 0, "groups", 0, "controls", 0, "params", 0],
        }
        for name, pfad in pfade.items():
            with self.subTest(name):
                k = copy.deepcopy(self.KATALOG)
                knoten = k
                for schritt in pfad:
                    knoten = knoten[schritt]
                knoten["id"] = UUID
                probleme = g.kennungen_probleme(k)
                self.assertEqual(len(probleme), 1)
                self.assertIn(UUID, probleme[0])
                with self.assertRaises(SystemExit) as fehler:
                    g.check_kennungen(k)
                self.assertIn("_<uuid>", str(fehler.exception), "die Meldung muss die vermutete Ursache nennen")

    def test_fehlende_id_wird_gemeldet(self):
        k = copy.deepcopy(self.KATALOG)
        del k["groups"][0]["groups"][0]["controls"][0]["id"]
        self.assertEqual(len(g.kennungen_probleme(k)), 1)


@unittest.skipUnless(os.environ.get("GRUNDSCHUTZPP_CATALOG"), "GRUNDSCHUTZPP_CATALOG nicht gesetzt")
class KennungenImEchtenKatalog(unittest.TestCase):
    def test_echter_katalog_hat_nur_lesbare_kennungen(self):
        # Die Pruefung laeuft im Generator nach der Uebersetzung des Formats vom 2026-12-18 (normalisiere_bsi_format).
        katalog = g.normalisiere_bsi_format(json.loads(Path(os.environ["GRUNDSCHUTZPP_CATALOG"]).read_text(encoding="utf-8"))["catalog"])
        self.assertEqual(g.kennungen_probleme(katalog), [])
        # Die Pruefung sieht wirklich alle Ebenen: eine umgestellte Kennung tief im Baum faellt auf.
        tief = katalog["groups"][0]["groups"][0]["controls"][0]
        tief["id"] = UUID
        self.assertEqual(len(g.kennungen_probleme(katalog)), 1)


if __name__ == "__main__":
    unittest.main()

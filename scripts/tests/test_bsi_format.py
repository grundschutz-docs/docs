"""Das Format des BSI seit 2026-12-18 ("_<uuid>" als id, Kennung im Prop "label").

1. Zwei eigene Umsetzungen der Uebersetzung (normalisiere_bsi_format im Generator, bsi_roh.lesbar fuer die Tests)
   ergeben fuer den echten Katalog denselben Baum.
2. Ein Katalog im alten Format bleibt unveraendert (dasselbe Objekt).
3. Gegenproben: ein fehlendes label, eine id, die nicht zur alt-identifier passt, eine doppelte Kennung und ein Verweis
   ins Leere brechen ab, statt zu raten.
Der echte Katalog braucht GRUNDSCHUTZPP_CATALOG (siehe .github/workflows/generated.yml).
"""
import copy
import importlib.util
import json
import os
import unittest
from pathlib import Path

import bsi_roh

PFAD = Path(__file__).resolve().parent.parent / "generate_docs.py"
spec = importlib.util.spec_from_file_location("generate_docs", PFAD)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

U = "0000000{}-0000-4000-8000-00000000000{}"


def knoten(kind, label, n, **mehr):
    u = U.format(n, n)
    props = [{"name": "label", "value": label}, {"name": "alt-identifier", "value": u}]
    x = {"id": f"_{u}", "title": label, "props": props, **mehr}
    if kind == "c":
        x["class"] = "X"
    return x


def klein():
    a2 = knoten("c", "AA.1.2", 3)
    a1 = knoten("c", "AA.1.1", 2, links=[{"rel": "related", "href": f"#_{U.format(3, 3)}"}], controls=[])
    return {"groups": [knoten("g", "AA", 1, groups=[knoten("g", "AA.1", 4, controls=[a1, a2])])]}


class Format(unittest.TestCase):
    def test_uebersetzt(self):
        k = g.normalisiere_bsi_format(klein())
        a1 = k["groups"][0]["groups"][0]["controls"][0]
        self.assertEqual((k["groups"][0]["id"], k["groups"][0]["groups"][0]["id"], a1["id"]), ("AA", "AA.1", "AA.1.1"))
        self.assertEqual(a1["links"][0]["href"], "#AA.1.2")
        self.assertNotIn("label", [p["name"] for p in a1["props"]])
        self.assertEqual(k, bsi_roh.lesbar(klein()))

    def test_altes_format_bleibt(self):
        alt = {"groups": [{"id": "AA", "props": [], "controls": [{"id": "AA.1", "class": "X", "props": []}]}]}
        self.assertIs(g.normalisiere_bsi_format(alt), alt)
        self.assertEqual(bsi_roh.lesbar(alt), alt)

    def test_gegenproben(self):
        faelle = {
            "ohne label": lambda k: k["groups"][0]["groups"][0]["controls"][0]["props"].pop(0),
            "id passt nicht": lambda k: k["groups"][0]["groups"][0]["controls"][0].update(id=f"_{U.format(9, 9)}"),
            "doppelt": lambda k: k["groups"][0]["groups"][0]["controls"][1]["props"][0].update(value="AA.1.1"),
            "Verweis ins Leere": lambda k: k["groups"][0]["groups"][0]["controls"][0]["links"][0].update(href=f"#_{U.format(8, 8)}"),
        }
        for name, aendern in faelle.items():
            with self.subTest(name):
                k = klein()
                aendern(k)
                with self.assertRaises(SystemExit):
                    g.normalisiere_bsi_format(k)


@unittest.skipUnless(os.environ.get("GRUNDSCHUTZPP_CATALOG"), "GRUNDSCHUTZPP_CATALOG nicht gesetzt")
class EchterKatalog(unittest.TestCase):
    def test_zwei_umsetzungen_gleich(self):
        roh = json.loads(Path(os.environ["GRUNDSCHUTZPP_CATALOG"]).read_text(encoding="utf-8"))["catalog"]
        self.assertEqual(g.normalisiere_bsi_format(copy.deepcopy(roh)), bsi_roh.lesbar(roh))


if __name__ == "__main__":
    unittest.main()

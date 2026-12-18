"""Umnummerierung darf nichts ändern: die Annahme "die ID ist die Identität" wird hier selbst geprüft.

Zwei Befunde hatten dieselbe Ursache: Daten wurden über die lesbare ID verknüpft, obwohl das BSI IDs neu vergibt
(befunde/vergleich-falsche-ziele-nach-neuvergabe.mdx, befunde/aenderungsprotokoll-ueber-id-statt-uuid.mdx). Beide
Male teilten auch die Gegenrechnungen die Annahme. Dieser Test verlässt sich nicht auf sie, er bricht sie absichtlich:

Er nimmt den echten Katalog und nummeriert jede Anforderung neu, indem er die Reihenfolge unter jedem Elternteil
umdreht. Dann bezeichnen hunderte IDs eine andere Anforderung, viele bleiben frei, einige entstehen neu. Verweise
(#ID in Links) und Platzhalter (Parameter-IDs im Text) werden mitgezogen, wie das BSI es bei einer Umnummerierung tut.
Inhaltlich ändert sich nichts. Jede Stelle, die zwei Stände oder fremde Daten verknüpft, muss das erkennen:

1. Das Änderungsprotokoll meldet keine inhaltliche oder technische Änderung, nichts neu und nichts entfallen, aber
   jede Umnummerierung und jede neu vergebene ID.
2. Die Ziele der Mapping-Datei (Vergleichsseiten, Vorgänger) landen bei derselben Anforderung, jetzt unter neuer ID.
3. Die Prüfung der Kennungen lässt die neuen IDs durch (sie sind gültig, nur andere).

Ein neuer Verbraucher, der Stände oder fremde Daten über die ID verknüpft, gehört hier dazu. Braucht
GRUNDSCHUTZPP_CATALOG und GRUNDSCHUTZPP_MAPPING (siehe .github/workflows/generated.yml).
"""
import copy
import importlib.util
import json
import os
import re
import unittest
from pathlib import Path

PFAD = Path(__file__).resolve().parent.parent / "generate_docs.py"
spec = importlib.util.spec_from_file_location("generate_docs", PFAD)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

INSERT = re.compile(r"(\{\{\s*insert:\s*param,\s*)([A-Za-z0-9._-]+)(\s*\}\})")


def umnummeriert(katalog):
    """(Kopie mit umgedrehter Nummerierung, alte ID -> neue ID). Gruppen behalten ihre ID."""
    k = copy.deepcopy(katalog)
    neu_von, param_von = {}, {}

    def kinder(knoten, eltern_neu):
        liste = knoten.get("controls", []) or []
        for i, c in enumerate(liste):
            alt = c["id"]
            neu = f"{eltern_neu}.{len(liste) - i}"
            neu_von[alt] = neu
            c["id"] = neu
            for p in c.get("params", []) or []:
                m = re.fullmatch(r".+-(prm\d+)", p["id"])
                if not m:
                    # Seit 2026-12-18 ist die id eines Parameters "_<uuid>": sie folgt der Anforderung nicht mehr.
                    continue
                altp = p["id"]
                p["id"] = f"{neu.lower()}-{m.group(1)}"
                param_von[altp] = p["id"]
            kinder(c, neu)

    def gruppen(knoten):
        for gr in knoten.get("groups", []) or []:
            kinder(gr, gr["id"])
            gruppen(gr)

    gruppen(k)

    def zieh_nach(knoten, eigene=None):
        if isinstance(knoten, dict):
            if "class" in knoten and knoten.get("id") in neu_von.values():
                eigene = knoten["id"]
            for key, v in list(knoten.items()):
                if key == "href" and isinstance(v, str) and v.startswith("#") and v[1:] in neu_von:
                    knoten[key] = "#" + neu_von[v[1:]]
                elif isinstance(v, str):
                    knoten[key] = INSERT.sub(lambda m: m.group(1) + param_von.get(m.group(2), m.group(2)) + m.group(3), v)
                else:
                    zieh_nach(v, eigene)
        elif isinstance(knoten, list):
            for v in knoten:
                zieh_nach(v, eigene)

    zieh_nach(k)
    # Teile tragen die ID der Anforderung im Namen ("GC.1.1_stm"): mitziehen, ueber die alte ID.
    def teile(knoten, alt_der_anforderung=None, neu_der_anforderung=None):
        if isinstance(knoten, dict):
            if "class" in knoten and "parts" in knoten:
                neu_der_anforderung = knoten["id"]
                alt_der_anforderung = next(a for a, n in neu_von.items() if n == neu_der_anforderung)
            if "name" in knoten and isinstance(knoten.get("id"), str) and alt_der_anforderung and knoten["id"].startswith(alt_der_anforderung + "_"):
                knoten["id"] = neu_der_anforderung + knoten["id"][len(alt_der_anforderung):]
            for v in knoten.values():
                teile(v, alt_der_anforderung, neu_der_anforderung)
        elif isinstance(knoten, list):
            for v in knoten:
                teile(v, alt_der_anforderung, neu_der_anforderung)

    teile(k)
    return k, neu_von


@unittest.skipUnless(os.environ.get("GRUNDSCHUTZPP_CATALOG"), "GRUNDSCHUTZPP_CATALOG nicht gesetzt")
class Umnummerierung(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alt = g.normalisiere_bsi_format(json.loads(Path(os.environ["GRUNDSCHUTZPP_CATALOG"]).read_text(encoding="utf-8"))["catalog"])
        cls.neu, cls.neu_von = umnummeriert(cls.alt)
        cls.uuid_alt = {c["id"]: g.control_uuid(c) for gr in cls.alt["groups"] for c in g.collect_controls(gr)}
        cls.uuid_neu = {c["id"]: g.control_uuid(c) for gr in cls.neu["groups"] for c in g.collect_controls(gr)}

    def test_die_vorlage_ist_wirklich_eine_harte_umnummerierung(self):
        # Ohne genug Neuvergaben bewiese der Test nichts.
        vergeben = [i for i in self.uuid_alt if i in self.uuid_neu and self.uuid_alt[i] != self.uuid_neu[i]]
        frei = set(self.uuid_alt) - set(self.uuid_neu)
        self.assertGreater(len(vergeben), 300)
        self.assertGreater(sum(1 for a, n in self.neu_von.items() if a != n), 500)
        self.assertEqual(sorted(self.uuid_alt.values()), sorted(self.uuid_neu.values()))
        self.assertEqual(g.kennungen_probleme(self.neu), [])
        self.assertTrue(frei or vergeben)

    def test_aenderungsprotokoll_sieht_nur_umnummerierung(self):
        e = g.changelog_entry(self.alt, self.neu, "neu", "2030-01-02T00:00:00Z", "alt", {})
        self.assertEqual(e["neu"], [])
        self.assertEqual(e["entfernt"], [])
        self.assertEqual([a["id"] for a in e["aenderungen"]], [], "Umnummerierung als inhaltliche Aenderung gemeldet")
        self.assertEqual([t["pfad"] for t in e["technische_aenderungen"]], [])
        self.assertEqual(
            {(u["alt"], u["neu"]) for u in e["umnummeriert"]},
            {(a, n) for a, n in self.neu_von.items() if a != n},
        )
        vergeben = {i for i in self.uuid_alt if i in self.uuid_neu and self.uuid_alt[i] != self.uuid_neu[i]}
        self.assertEqual({v["id"] for v in e["neu_vergeben"]}, vergeben)
        for v in e["neu_vergeben"]:
            self.assertEqual(v["vorher_jetzt"], self.neu_von[v["id"]])

    def test_ziele_der_mapping_datei_bleiben_bei_derselben_anforderung(self):
        if not os.environ.get("GRUNDSCHUTZPP_MAPPING"):
            self.skipTest("GRUNDSCHUTZPP_MAPPING nicht gesetzt")
        roh = json.loads(Path(os.environ["GRUNDSCHUTZPP_MAPPING"]).read_text(encoding="utf-8"))
        a, b = copy.deepcopy(roh), copy.deepcopy(roh)
        g.resolve_mapping_targets(a, self.alt)
        g.resolve_mapping_targets(b, self.neu)
        paare = 0
        for ga, gb in zip(a["mapping-collection"]["mappings"], b["mapping-collection"]["mappings"]):
            for ma, mb in zip(ga.get("maps", []), gb.get("maps", [])):
                ta, tb = (ma.get("targets") or [{}])[0].get("id-ref"), (mb.get("targets") or [{}])[0].get("id-ref")
                if ta in self.uuid_alt:
                    paare += 1
                    self.assertEqual(self.uuid_neu.get(tb), self.uuid_alt[ta], f"{ta} -> {tb}")
        self.assertGreater(paare, 1000)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(os.environ.get("GRUNDSCHUTZPP_CATALOG"), "GRUNDSCHUTZPP_CATALOG nicht gesetzt")
class UuidWechsel(unittest.TestCase):
    """Bekommt eine unveraenderte Anforderung eine neue UUID, haelt das Aenderungsprotokoll an (changelog_entry())."""

    @classmethod
    def setUpClass(cls):
        cls.alt = g.normalisiere_bsi_format(json.loads(Path(os.environ["GRUNDSCHUTZPP_CATALOG"]).read_text(encoding="utf-8"))["catalog"])

    def neue_uuid(self, katalog, wie_viele):
        k = copy.deepcopy(katalog)
        controls = [c for gr in k["groups"] for c in g.collect_controls(gr)]
        for n, c in enumerate(controls[:wie_viele]):
            p = next(p for p in c["props"] if p["name"] == "alt-identifier")
            p["value"] = f"00000000-0000-4000-8000-{n:012d}"
        return k

    def test_gleicher_inhalt_unter_neuer_uuid_haelt_an(self):
        with self.assertRaises(SystemExit) as fehler:
            g.changelog_entry(self.alt, self.neue_uuid(self.alt, 2), "neu", "2030-01-02T00:00:00Z", "alt", {})
        self.assertIn("neue UUID", str(fehler.exception))

    def test_wirklich_neue_anforderung_haelt_nicht_an(self):
        # Neue UUID UND anderer Text: das ist eine neue Anforderung (wie DET.3.2 am 23.11.2026), kein Wechsel.
        k = self.neue_uuid(self.alt, 1)
        erste = next(c for gr in k["groups"] for c in g.collect_controls(gr))
        erste["title"] = erste["title"] + " (neu gefasst)"
        e = g.changelog_entry(self.alt, k, "neu", "2030-01-02T00:00:00Z", "alt", {})
        self.assertEqual(len(e["neu"]), 1)
        self.assertEqual(len(e["entfernt"]), 1)

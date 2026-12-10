"""Vergleichsseiten: die Zahlen zu Teilanforderungen mit und ohne Ziel stimmen.

Verglichen werden die geschriebenen Seiten mit einer eigenen Nachrechnung aus der Mapping-Datei. Beide
Wege teilen eine Annahme: dass Zuordnungen und Lueckenliste zusammen alle Teilanforderungen nennen.
Die prueft die Datei nicht selbst; dafuer stehen die Zahlen aus dem Kompendium 2023 im Generator
(KOMPENDIUM_ANFORDERUNGEN, KOMPENDIUM_TEILANFORDERUNGEN).
"""
import copy
import json
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
VERGLEICH = ROOT / "src" / "content" / "docs" / "vergleich"
sys.path.insert(0, str(ROOT / "scripts"))

ZUGEORDNET = re.compile(r'^<tr><td><(?:a|span) class="old-id"[^>]*>([^<]+)<', re.M)
OHNE = re.compile(r'^<tr><th scope="row"><span class="old-id">([^<]+)</span></th><td>([^<]+)</td><td>([^<]+)</td>', re.M)
KOPF = re.compile(r"verbindet (\d+) von (\d+) Teilanforderungen dieses Bausteins \(aus (\d+) von (\d+) Anforderungen\)")


def baustein(teil_id):
    return teil_id.split(".A")[0]


def anforderung(teil_id):
    return teil_id.split("-")[0]


class VergleichLuecken(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("GRUNDSCHUTZPP_MAPPING"):
            raise RuntimeError("GRUNDSCHUTZPP_MAPPING nicht gesetzt")
        cls.mapping = json.loads(Path(os.environ["GRUNDSCHUTZPP_MAPPING"]).read_text())
        gruppen = cls.mapping["mapping-collection"]["mappings"]
        cls.zugeordnet = {s["id-ref"] for g in gruppen for m in g["maps"] for s in m["sources"]}
        erste = gruppen[0]
        cls.alle = {s["id-ref"] for m in erste["maps"] for s in m["sources"]}
        cls.alle |= {i for b in erste["source-gap-summary"]["unmapped-controls"] for i in b["with-ids"]}
        cls.seiten = {}
        for pfad in VERGLEICH.glob("*.mdx"):
            if pfad.name != "index.mdx":
                text = pfad.read_text(encoding="utf-8")
                cls.seiten[baustein(ZUGEORDNET.search(text).group(1))] = text

    def test_jede_teilanforderung_steht_in_genau_einer_tabelle(self):
        self.assertGreater(len(self.seiten), 0)
        for name, text in self.seiten.items():
            mit = set(ZUGEORDNET.findall(text))
            ohne = {f"{a}-{t}" for a, _, teile in OHNE.findall(text) for t in teile.split(", ")}
            self.assertEqual(mit, {i for i in self.zugeordnet if baustein(i) == name}, name)
            self.assertEqual(mit & ohne, set(), name)
            self.assertEqual(mit | ohne, {i for i in self.alle if baustein(i) == name}, name)

    def test_zahlen_im_ersten_absatz_und_in_der_lueckentabelle(self):
        for name, text in self.seiten.items():
            alle = {i for i in self.alle if baustein(i) == name}
            mit = alle & self.zugeordnet
            erwartet = (len(mit), len(alle), len({anforderung(i) for i in mit}), len({anforderung(i) for i in alle}))
            self.assertEqual(tuple(map(int, KOPF.search(text).groups())), erwartet, name)
            for a, anteil, teile in OHNE.findall(text):
                gesamt = sum(anforderung(i) == a for i in alle)
                n = len(teile.split(", "))
                self.assertEqual(anteil, f"alle {gesamt}" if n == gesamt > 1 else f"{n} von {gesamt}", a)

    def test_zahlen_der_uebersicht(self):
        text = (VERGLEICH / "index.mdx").read_text(encoding="utf-8")
        m = re.search(r"Ein Ziel nennt es für (\d+) der (\d+) Teilanforderungen", text)
        self.assertEqual(tuple(map(int, m.groups())), (len(self.zugeordnet), len(self.alle)))

    def test_generator_bricht_bei_widerspruechlichen_listen_ab(self):
        import generate_docs

        generate_docs.read_mapping_luecken(self.mapping)  # unveraendert laeuft es

        def liste(daten, gruppe):
            return daten["mapping-collection"]["mappings"][gruppe]["source-gap-summary"]["unmapped-controls"][0]["with-ids"]

        fehlt = copy.deepcopy(self.mapping)
        liste(fehlt, 0).pop()
        doppelt = copy.deepcopy(self.mapping)
        liste(doppelt, 0).append(sorted(self.alle & self.zugeordnet)[0])
        zu_viel = copy.deepcopy(self.mapping)
        for gruppe in (0, 1):
            liste(zu_viel, gruppe).append("APP.1.1.A99-UA.1")
        for daten in (fehlt, doppelt, zu_viel):
            with self.assertRaises(SystemExit):
                generate_docs.read_mapping_luecken(daten)


if __name__ == "__main__":
    unittest.main()

"""Vergleichsseiten und "Vorgaenger"-Angaben zeigen auf die Anforderung, die das Mapping meint.

Das BSI hat nach Erstellung der Mapping-Datei IDs neu vergeben. Bis 2026-12-03 verknuepfte der
Generator ueber die ID und zeigte deshalb in Teilen auf eine andere Anforderung. Massgeblich ist die
UUID: alt-identifier in Mapping und Katalog.

Verglichen werden zwei unabhaengige Quellen: die geschriebenen Seiten und eine eigene Nachrechnung aus
Mapping-Datei und Katalog (ohne Code des Generators).
"""
import importlib.util
import json
import os
import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import bsi_roh  # Rohdaten des BSI lesbar machen, ohne den Generator (Format seit 2026-12-18)

DOCS = Path(__file__).resolve().parent.parent.parent / "src" / "content" / "docs"
ZEILE = re.compile(r'<tr><td><(?:a|span) class="old-id"[^>]*>([^<]+)<.*?<(?:a|span) class="new-id"[^>]*>([^<]+)<(.*?)</tr>', re.S)


def anforderungen(knoten):
    for c in knoten.get("controls", []):
        yield c
        yield from anforderungen(c)
    for g in knoten.get("groups", []):
        yield from anforderungen(g)


class MappingZiele(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("GRUNDSCHUTZPP_CATALOG"):
            raise RuntimeError("GRUNDSCHUTZPP_CATALOG nicht gesetzt")
        katalog = bsi_roh.lesbar(json.loads(Path(os.environ["GRUNDSCHUTZPP_CATALOG"]).read_text())["catalog"])
        nach_uuid = {
            p["value"]: c["id"] for c in anforderungen(katalog) for p in c.get("props", []) if p["name"] == "alt-identifier"
        }
        mapping = json.loads(Path(os.environ["GRUNDSCHUTZPP_MAPPING"]).read_text())
        # (alte ID, ID auf der Seite, ID im Mapping, im Katalog gefunden)
        cls.erwartet = []
        for gruppe in mapping["mapping-collection"]["mappings"]:
            for m in gruppe.get("maps", []):
                quelle, ziel = m.get("sources") or [{}], m.get("targets") or [{}]
                if not (m.get("relationship") and quelle[0].get("id-ref") and ziel[0].get("id-ref")):
                    continue
                uuid = next((p["value"] for p in ziel[0].get("props", []) if p["name"] == "alt-identifier"), None)
                im_mapping = ziel[0]["id-ref"]
                # Seit 2026-12-18 verweist das Mapping ueber "_<uuid>": die Kennung ist dann die der Anforderung mit
                # dieser UUID, eine Abweichung zwischen Mapping und Katalog gibt es nicht.
                if bsi_roh.UUID_ID.fullmatch(im_mapping):
                    im_mapping = nach_uuid.get(im_mapping[1:], im_mapping)
                cls.erwartet.append((quelle[0]["id-ref"], nach_uuid.get(uuid, im_mapping), im_mapping, uuid in nach_uuid))
        cls.zeilen = [m.groups() for s in sorted((DOCS / "vergleich").glob("*.mdx")) for m in ZEILE.finditer(s.read_text(encoding="utf-8"))]

    def test_gegenprobe_es_gibt_ziele_mit_uuid(self):
        # Ohne gefundene UUIDs verglichen die Tests darunter nur IDs mit sich selbst.
        self.assertGreater(sum(gefunden for *_, gefunden in self.erwartet), 0.9 * len(self.erwartet))

    def test_jede_zeile_zeigt_auf_die_gemeinte_anforderung(self):
        soll = Counter((a, n) for a, n, _, _ in self.erwartet)
        ist = Counter((a, n) for a, n, _ in self.zeilen)
        self.assertEqual(sum((ist - soll).values()), 0, f"falsch, z. B. {list(ist - soll)[:5]}")
        self.assertEqual(ist, soll)

    def test_abweichende_und_fehlende_ziele_sind_ausgewiesen(self):
        gezeigt = {(a, n): rest for a, n, rest in self.zeilen}
        for alt, neu, im_mapping, gefunden in self.erwartet:
            rest = gezeigt.get((alt, neu), "")
            if not gefunden:
                self.assertIn("nicht im aktuellen Katalog", rest, f"{alt} -> {neu}")
                self.assertNotIn("href=\"/grundschutzpp/", rest, f"{alt} -> {neu}")
            elif neu != im_mapping:
                self.assertIn(f"im Mapping: {im_mapping}<", rest, f"{alt} -> {neu}")

    def test_vorgaenger_im_katalog(self):
        soll = Counter((n, a) for a, n, _, gefunden in self.erwartet if gefunden)
        ist = Counter()
        for seite in (DOCS / "grundschutzpp").rglob("*.mdx"):
            teile = re.split(r'^#{2,6} .*\{#([A-Z]+\.[0-9.]+)\}$', seite.read_text(encoding="utf-8"), flags=re.M)
            for cid, block in zip(teile[1::2], teile[2::2]):
                for alt in re.findall(r'oldId: "([^"]+)"', block):
                    ist[(cid, alt)] += 1
        self.assertEqual(ist, soll, f"zu viel {list(ist - soll)[:5]}, fehlt {list(soll - ist)[:5]}")


class UuidWechsel(unittest.TestCase):
    """Gegentests: Der Generator bricht ab, wenn sich UUIDs aendern."""

    @classmethod
    def setUpClass(cls):
        pfad = Path(__file__).resolve().parent.parent / "generate_docs.py"
        spec = importlib.util.spec_from_file_location("generate_docs", pfad)
        cls.g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.g)

    def setUp(self):
        # Wie main(): Katalog und Mapping im Format seit 2026-12-18 erst uebersetzen.
        self.katalog = self.g.normalisiere_bsi_format(json.loads(Path(os.environ["GRUNDSCHUTZPP_CATALOG"]).read_text())["catalog"])
        self.mapping = self.g.normalisiere_mapping(json.loads(Path(os.environ["GRUNDSCHUTZPP_MAPPING"]).read_text()), self.katalog)
        ziele, _ = self.g.mapping_fingerabdruecke(self.mapping, self.katalog)
        self.zwei = [
            p for c in self.g.collect_controls(self.katalog) for p in c.get("props", [])
            if p["name"] == "alt-identifier" and p["value"] in ziele
        ][:2]
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.stand = Path(ordner.name) / "mapping-uuids.json"
        self.g.check_mapping_uuids(self.mapping, self.katalog, self.stand)

    def ziele(self):
        return [m["targets"][0] for g in self.mapping["mapping-collection"]["mappings"] for m in g["maps"]]

    def test_alte_id_im_mapping_wird_ueber_die_uuid_korrigiert(self):
        ziel = next(t for t in self.ziele() if self.g.ziel_uuid(t))
        richtig = ziel["id-ref"]
        ziel["id-ref"] = "ALT.0.0"
        self.g.resolve_mapping_targets(self.mapping, self.katalog)
        self.assertEqual(ziel["id-ref"], richtig)

    def test_umbenannte_eigenschaft_bricht_mit_voller_anzahl_ab(self):
        ziele = self.ziele()
        for t in ziele:
            for p in t.get("props", []):
                p["name"] = "anders"
        anzahl = len({t["id-ref"] for t in ziele} - self.g.MAPPING_ZIEL_OHNE_UUID)
        self.assertGreater(anzahl, 1)
        with self.assertRaisesRegex(SystemExit, f"Mapping: {anzahl} Ziele lassen sich nicht"):
            self.g.resolve_mapping_targets(self.mapping, self.katalog)

    def test_ziel_ohne_uuid_ausserhalb_der_liste_bricht_ab(self):
        ziel = next(t for t in self.ziele() if self.g.ziel_uuid(t))
        del ziel["props"]
        with self.assertRaisesRegex(SystemExit, "1 Ziele lassen sich nicht"):
            self.g.resolve_mapping_targets(self.mapping, self.katalog)

    def test_unveraendert_laeuft_durch(self):
        self.g.check_mapping_uuids(self.mapping, self.katalog, self.stand)
        self.g.resolve_mapping_targets(self.mapping, self.katalog)

    def test_neue_uuid_bricht_ab(self):
        self.zwei[0]["value"] = "00000000-0000-0000-0000-000000000000"
        with self.assertRaisesRegex(SystemExit, "lassen sich nicht ueber die UUID zuordnen"):
            self.g.resolve_mapping_targets(self.mapping, self.katalog)

    def test_vertauschte_uuids_brechen_ab_und_der_stand_bleibt(self):
        vorher = self.stand.read_text()
        a, b = self.zwei
        a["value"], b["value"] = b["value"], a["value"]
        with self.assertRaisesRegex(SystemExit, "unter einer anderen UUID"):
            self.g.check_mapping_uuids(self.mapping, self.katalog, self.stand)
        self.assertEqual(self.stand.read_text(), vorher)

    def test_entwurf_auch_ueber_review_status(self):
        sammlung = self.mapping["mapping-collection"]
        for g in sammlung["mappings"]:
            g["status"] = "complete"
        sammlung["provenance"]["status"] = "complete"
        sammlung["metadata"]["props"] = [{"name": "review-status", "value": "draft"}]
        self.g.read_mapping_info(self.mapping)
        self.assertTrue(self.g.MAPPING_INFO["draft"])
        self.assertEqual(self.g.MAPPING_INFO["merkmal"], "review-status: draft")
        sammlung["metadata"]["props"] = []
        self.g.read_mapping_info(self.mapping)
        self.assertFalse(self.g.MAPPING_INFO["draft"])

    def test_vergleich_nennt_die_frueher_falschen_ziele(self):
        index = (DOCS / "vergleich" / "index.mdx").read_text(encoding="utf-8")
        self.assertIn('href="/befunde/vergleich-falsche-ziele-nach-neuvergabe/"', index)

    def test_stand_ist_eingecheckt_und_aktuell(self):
        datei = DOCS.parent.parent / "data" / "mapping-uuids.json"
        ziele, _ = self.g.mapping_fingerabdruecke(self.mapping, self.katalog)
        self.assertEqual(json.loads(datei.read_text()), ziele)


if __name__ == "__main__":
    unittest.main()

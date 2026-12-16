"""Die JSON-Datei fuer Werkzeuge, grundschutzpp-katalog.json (ADR 0019).

0. Sie ist die Datei der Seite (grundschutzpp-anforderungen.json) plus die UUID je Anforderung und eine
   schema_version. Die Datei der Seite bekommt nie eine UUID.
1. Immer: die Katalogdatei ist in sich stimmig (jede Anforderung hat eine UUID in der richtigen Form, keine
   kommt zweimal vor).
2. Mit GRUNDSCHUTZPP_CATALOG (OSCAL-Katalog des BSI): jede UUID ist die Eigenschaft alt-identifier derselben
   Anforderung im Rohkatalog, auf einem eigenen Weg gelesen (ein allgemeiner Gang durch den Baum, nicht der
   Gang des Generators). Vertauschte UUIDs bleiben eindeutig und fallen nur hier auf.
3. Gegenproben: die Pruefung selbst muss anschlagen, wenn man die Daten absichtlich verdirbt.
"""
import copy
import json
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SEITE = ROOT / "public" / "downloads" / "grundschutzpp-anforderungen.json"
JSON = ROOT / "public" / "downloads" / "grundschutzpp-katalog.json"
OBERE_EBENE = {"schema_version", "stand", "quelle", "lizenz", "praktiken", "anforderungen", "festlegungen", "dokumente"}
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
ID = re.compile(r"[A-Z]+(?:\.[0-9]+)+")


def pruefe(zeilen, referenz=None, parameter_uuids=None):
    """Gibt eine Liste der Probleme zurueck. referenz: ID -> UUID aus dem Rohkatalog (oder None).
    parameter_uuids: die alt-identifier der Parameter (oder None). Auch Parameter tragen eine, im Katalog
    vor den Eigenschaften der Anforderung; keine UUID der Datei darf eine davon sein."""
    probleme = []
    if parameter_uuids is not None and {z.get("uuid") for z in zeilen} & set(parameter_uuids):
        probleme.append("eine uuid ist die alt-identifier eines Parameters")
    uuids = [z.get("uuid") for z in zeilen]
    if any(not isinstance(u, str) or not UUID.fullmatch(u) for u in uuids):
        probleme.append("eine uuid fehlt oder hat nicht die Form einer UUID")
    if len(set(uuids)) != len(uuids):
        probleme.append("eine uuid kommt zweimal vor")
    if len({z["id"] for z in zeilen}) != len(zeilen):
        probleme.append("eine id kommt zweimal vor")
    if referenz is not None and {z["id"]: z.get("uuid") for z in zeilen} != referenz:
        probleme.append("die uuid weicht vom Rohkatalog ab")
    return probleme


def uuids_im_rohkatalog(pfad):
    """ID -> UUID, auf eigenem Weg: jeder Knoten mit "class" und einer Anforderungs-ID, egal wo im Baum."""
    gefunden = {}

    def gehe(knoten):
        if isinstance(knoten, dict):
            kennung = knoten.get("id")
            if "class" in knoten and isinstance(kennung, str) and ID.fullmatch(kennung):
                werte = [p["value"] for p in knoten.get("props", []) if p.get("name") == "alt-identifier"]
                if len(werte) != 1:
                    raise AssertionError(f"{kennung}: {len(werte)} alt-identifier statt genau einer")
                gefunden[kennung] = werte[0]
            for wert in knoten.values():
                gehe(wert)
        elif isinstance(knoten, list):
            for wert in knoten:
                gehe(wert)

    gehe(json.loads(Path(pfad).read_text(encoding="utf-8")))
    return gefunden


def parameter_uuids_im_rohkatalog(pfad):
    """Alle alt-identifier, die an einem Parameter einer Anforderung haengen (nicht an der Anforderung)."""
    gefunden = set()

    def gehe(knoten):
        if isinstance(knoten, dict):
            if "class" in knoten and isinstance(knoten.get("id"), str) and ID.fullmatch(knoten["id"]):
                for par in knoten.get("params", []):
                    gefunden.update(p["value"] for p in par.get("props", []) if p.get("name") == "alt-identifier")
            for wert in knoten.values():
                gehe(wert)
        elif isinstance(knoten, list):
            for wert in knoten:
                gehe(wert)

    gehe(json.loads(Path(pfad).read_text(encoding="utf-8")))
    return gefunden


class UuidImExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.daten = json.loads(JSON.read_text(encoding="utf-8"))
        cls.zeilen = cls.daten["anforderungen"]

    def test_jede_anforderung_hat_eine_gueltige_eindeutige_uuid(self):
        self.assertEqual(pruefe(self.zeilen), [])

    def test_uuid_steht_direkt_nach_der_id(self):
        # Die Reihenfolge ist kein Vertrag, aber eine Aenderung faellt hier auf und wird bewusst gemacht.
        for z in self.zeilen[:5]:
            self.assertEqual(list(z)[:2], ["id", "uuid"])

    def test_schema_und_obere_ebene(self):
        self.assertEqual(self.daten["schema_version"], 1)
        self.assertEqual(set(self.daten), OBERE_EBENE)

    def test_gleicht_der_datei_der_seite_bis_auf_die_uuid(self):
        seite = json.loads(SEITE.read_text(encoding="utf-8"))
        ohne = [{k: v for k, v in z.items() if k != "uuid"} for z in self.zeilen]
        self.assertEqual(ohne, seite["anforderungen"])
        for feld in ("stand", "quelle", "lizenz", "praktiken", "festlegungen", "dokumente"):
            self.assertEqual(self.daten[feld], seite[feld], feld)

    def test_datei_der_seite_hat_keine_uuid(self):
        seite = json.loads(SEITE.read_text(encoding="utf-8"))
        self.assertFalse(any("uuid" in z for z in seite["anforderungen"]))
        self.assertNotIn("schema_version", seite)


class GegenprobenDerPruefung(unittest.TestCase):
    """Jede Pruefung muss auch scheitern koennen, sonst bestaetigt sie nichts."""

    @classmethod
    def setUpClass(cls):
        cls.zeilen = json.loads(JSON.read_text(encoding="utf-8"))["anforderungen"]
        cls.referenz = {z["id"]: z["uuid"] for z in cls.zeilen}

    def test_ausgangslage_ist_in_ordnung(self):
        self.assertEqual(pruefe(self.zeilen, self.referenz), [])

    def test_fehlende_uuid_faellt_auf(self):
        z = copy.deepcopy(self.zeilen)
        del z[3]["uuid"]
        self.assertTrue(pruefe(z, self.referenz))

    def test_falsche_form_faellt_auf(self):
        z = copy.deepcopy(self.zeilen)
        z[3]["uuid"] = z[3]["uuid"].upper()
        self.assertTrue(pruefe(z, self.referenz))

    def test_doppelte_uuid_faellt_auf(self):
        z = copy.deepcopy(self.zeilen)
        z[3]["uuid"] = z[4]["uuid"]
        self.assertTrue(pruefe(z, self.referenz))

    def test_uuid_eines_parameters_statt_der_anforderung_faellt_auf(self):
        z = copy.deepcopy(self.zeilen)
        parameter = {"1334b334-6fad-4595-97eb-3bb27c13e64b"}
        self.assertEqual(pruefe(z, parameter_uuids=parameter), [])
        z[3]["uuid"] = "1334b334-6fad-4595-97eb-3bb27c13e64b"
        self.assertTrue(pruefe(z, parameter_uuids=parameter))

    def test_uuid_in_der_seitendatei_faellt_auf(self):
        seite = json.loads(SEITE.read_text(encoding="utf-8"))["anforderungen"]
        seite[3]["uuid"] = self.zeilen[3]["uuid"]
        self.assertTrue(any("uuid" in z for z in seite))  # die Pruefung oben schlaegt hier an

    def test_abweichung_zur_seitendatei_faellt_auf(self):
        seite = json.loads(SEITE.read_text(encoding="utf-8"))["anforderungen"]
        z = copy.deepcopy(self.zeilen)
        z[3]["titel"] = "x"
        ohne = [{k: v for k, v in e.items() if k != "uuid"} for e in z]
        self.assertNotEqual(ohne, seite)

    def test_vertauschte_uuids_fallen_nur_im_vergleich_mit_dem_rohkatalog_auf(self):
        z = copy.deepcopy(self.zeilen)
        z[3]["uuid"], z[4]["uuid"] = z[4]["uuid"], z[3]["uuid"]
        self.assertEqual(pruefe(z), [])  # eindeutig und gueltig: ohne Referenz unsichtbar
        self.assertTrue(pruefe(z, self.referenz))


@unittest.skipUnless(os.environ.get("GRUNDSCHUTZPP_CATALOG"), "GRUNDSCHUTZPP_CATALOG nicht gesetzt")
class UuidGegenOscal(unittest.TestCase):
    def test_uuid_ist_die_alt_identifier_derselben_anforderung(self):
        referenz = uuids_im_rohkatalog(os.environ["GRUNDSCHUTZPP_CATALOG"])
        zeilen = json.loads(JSON.read_text(encoding="utf-8"))["anforderungen"]
        self.assertEqual({z["id"]: z["uuid"] for z in zeilen}, referenz)
        self.assertEqual(pruefe(zeilen, referenz), [])

    def test_keine_uuid_ist_die_eines_parameters(self):
        parameter = parameter_uuids_im_rohkatalog(os.environ["GRUNDSCHUTZPP_CATALOG"])
        # Der Katalog hat Parameter mit eigener alt-identifier (212 Anforderungen haben welche): ohne sie waere
        # die Pruefung leer und bestaetigte nichts.
        self.assertGreater(len(parameter), 100)
        zeilen = json.loads(JSON.read_text(encoding="utf-8"))["anforderungen"]
        self.assertEqual(pruefe(zeilen, parameter_uuids=parameter), [])


if __name__ == "__main__":
    unittest.main()

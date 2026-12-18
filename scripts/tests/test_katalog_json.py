"""Die JSON-Datei fuer Werkzeuge, grundschutzpp-katalog.json (ADR 0019).

0. Sie ist die Datei der Seite (grundschutzpp-anforderungen.json) plus die UUID je Anforderung und eine
   schema_version. Die Datei der Seite bekommt nie eine UUID.
1. Immer: die Katalogdatei ist in sich stimmig (jede Anforderung hat eine UUID in der richtigen Form, keine
   kommt zweimal vor).
2. Mit GRUNDSCHUTZPP_CATALOG (OSCAL-Katalog des BSI): jede UUID ist die Eigenschaft alt-identifier derselben
   Anforderung im Rohkatalog, auf einem eigenen Weg gelesen (ein allgemeiner Gang durch den Baum, nicht der
   Gang des Generators). Vertauschte UUIDs bleiben eindeutig und fallen nur hier auf.
3. Gegenproben: die Pruefung selbst muss anschlagen, wenn man die Daten absichtlich verdirbt.
4. Festlegungen: in der Datei fuer Werkzeuge traegt jede Zeile die eigene UUID ihres Parameters (parameter_uuid),
   die Datei der Seite nicht. Gegen den Rohkatalog in der Reihenfolge der Parameter je Anforderung gelesen.
"""
import copy
import json
import os
import re
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SEITE = ROOT / "public" / "downloads" / "grundschutzpp-anforderungen.json"
JSON = ROOT / "public" / "downloads" / "grundschutzpp-katalog.json"
OBERE_EBENE = {"schema_version", "stand", "stand_iso", "quelle", "lizenz", "praktiken", "gruppen", "tag_verzeichnis", "anforderungen", "festlegungen", "dokumente"}
# Felder, die nur die Datei fuer Werkzeuge hat (KATALOG_NUR_FELDER im Generator).
NUR_WERKZEUGE = ("uuid", "gruppe_id", "tags", "erlaeuterung", "ergebnis_zusatz")
NUR_WERKZEUGE_FESTLEGUNG = ("parameter_uuid",)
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


def kennung(knoten):
    """Die lesbare Kennung eines Knotens, auf eigenem Weg (ohne den Generator): bis 2026-12-17 die "id", seit dem
    BSI-Stand vom 2026-12-18 ist die id "_<uuid>" und die Kennung steht im Prop "label"."""
    i = knoten.get("id")
    if isinstance(i, str) and i.startswith("_"):
        werte = [p.get("value") for p in knoten.get("props", []) or [] if p.get("name") == "label"]
        return werte[0] if len(werte) == 1 else None
    return i


def uuids_im_rohkatalog(pfad):
    """ID -> UUID, auf eigenem Weg: jeder Knoten mit "class" und einer Anforderungs-ID, egal wo im Baum."""
    gefunden = {}

    def gehe(knoten):
        if isinstance(knoten, dict):
            k = kennung(knoten)
            if "class" in knoten and isinstance(k, str) and ID.fullmatch(k):
                werte = [p["value"] for p in knoten.get("props", []) if p.get("name") == "alt-identifier"]
                if len(werte) != 1:
                    raise AssertionError(f"{k}: {len(werte)} alt-identifier statt genau einer")
                gefunden[k] = werte[0]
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
            if "class" in knoten and isinstance(kennung(knoten), str) and ID.fullmatch(kennung(knoten)):
                for par in knoten.get("params", []):
                    gefunden.update(p["value"] for p in par.get("props", []) if p.get("name") == "alt-identifier")
            for wert in knoten.values():
                gehe(wert)
        elif isinstance(knoten, list):
            for wert in knoten:
                gehe(wert)

    gehe(json.loads(Path(pfad).read_text(encoding="utf-8")))
    return gefunden


def pruefe_festlegungen(festlegungen, referenz=None):
    """Probleme der parameter_uuid. referenz: Anforderungs-ID -> [(Platzhalter, UUID), ...] in der Reihenfolge der
    Parameter im Rohkatalog (oder None)."""
    probleme = []
    uuids = [f.get("parameter_uuid") for f in festlegungen]
    if any(not isinstance(u, str) or not UUID.fullmatch(u) for u in uuids):
        probleme.append("eine parameter_uuid fehlt oder hat nicht die Form einer UUID")
    if len(set(uuids)) != len(uuids):
        probleme.append("eine parameter_uuid kommt zweimal vor")
    if referenz is not None:
        je_id = {}
        for f in festlegungen:
            je_id.setdefault(f["id"], []).append((f["platzhalter"], f.get("parameter_uuid")))
        if je_id != referenz:
            probleme.append("die parameter_uuid weicht vom Rohkatalog ab")
    return probleme


def parameter_im_rohkatalog(pfad):
    """Anforderungs-ID -> [(label, alt-identifier), ...] je Parameter, in der Reihenfolge von "params"."""
    gefunden = {}

    def gehe(knoten):
        if isinstance(knoten, dict):
            if "class" in knoten and isinstance(kennung(knoten), str) and ID.fullmatch(kennung(knoten)) and knoten.get("params"):
                # Nur Parameter, die das Statement einsetzt: seit 2026-12-18 definiert das BSI zwei, die in keinem
                # Text stehen (DET.5.8.1, REA.2.7). Sie sind keine Festlegung.
                text = " ".join(t.get("prose", "") for t in knoten.get("parts", []) if t.get("name") == "statement")
                eingesetzt = [
                    (par.get("label"), next(p["value"] for p in par.get("props", []) if p.get("name") == "alt-identifier"))
                    for par in knoten["params"]
                    if f"insert: param, {par['id']} " in text
                ]
                if eingesetzt:
                    gefunden[kennung(knoten)] = eingesetzt
            for wert in knoten.values():
                gehe(wert)
        elif isinstance(knoten, list):
            for wert in knoten:
                gehe(wert)

    gehe(json.loads(Path(pfad).read_text(encoding="utf-8")))
    return gefunden


def pruefe_gruppen_und_tags(daten):
    """Probleme der Gruppen und Tags in sich. Die ID einer Gruppe ist eindeutig, ihre UUID nicht: Gruppen mit demselben
    Titel in verschiedenen Praktiken tragen dieselbe UUID. Eine UUID hat aber immer denselben Titel."""
    probleme = []
    gruppen, tags, zeilen = daten["gruppen"], daten["tag_verzeichnis"], daten["anforderungen"]
    ids = [g["id"] for g in gruppen]
    if len(set(ids)) != len(ids):
        probleme.append("zwei Gruppen tragen dieselbe id")
    titel_je_uuid = {}
    for g in gruppen:
        titel_je_uuid.setdefault(g["uuid"], set()).add(g["titel"])
    if any(len(t) != 1 for t in titel_je_uuid.values()):
        probleme.append("dieselbe Gruppen-uuid mit verschiedenen Titeln")
    if any(not UUID.fullmatch(g["uuid"]) for g in gruppen):
        probleme.append("eine Gruppen-uuid hat nicht die Form einer UUID")
    if {z["uuid"] for z in zeilen} & {g["uuid"] for g in gruppen}:
        probleme.append("die uuid einer Gruppe ist die einer Anforderung")
    # Seit dem BSI-Stand vom 2026-12-18 haengen Anforderungen auch direkt an einer Praktik; sie haben keine gruppe_id.
    if any(z["gruppe_id"] not in set(ids) for z in zeilen if "gruppe_id" in z):
        probleme.append("eine Anforderung nennt eine unbekannte Gruppe")
    if {z["gruppe_id"] for z in zeilen if "gruppe_id" in z} != set(ids):
        probleme.append("eine Gruppe ohne Anforderung")
    namen = [t["tag"] for t in tags]
    if len(set(namen)) != len(namen):
        probleme.append("ein Tag steht zweimal in der Tag-Liste")
    if any(t not in set(namen) for z in zeilen for t in z["tags"]):
        probleme.append("eine Anforderung nennt einen Tag, der nicht in der Liste steht")
    if any(len(set(z["tags"])) != len(z["tags"]) for z in zeilen):
        probleme.append("eine Anforderung nennt einen Tag zweimal")
    return probleme


def gruppen_im_rohkatalog(pfad):
    """Auf eigenem Weg aus dem Rohbaum: (Gruppen der zweiten Ebene, Gruppe je Anforderung, Tags je Anforderung)."""
    wurzel = json.loads(Path(pfad).read_text(encoding="utf-8"))["catalog"]
    gruppen, gruppe_von, tags = [], {}, {}

    def sammle(knoten, gid):
        for c in knoten.get("controls", []):
            gruppe_von[kennung(c)] = gid
            wert = next((p["value"] for p in c.get("props", []) if p.get("name") == "tags"), "")
            tags[kennung(c)] = [t.strip() for t in wert.split(",") if t.strip()]
            sammle(c, gid)
        for g in knoten.get("groups", []):
            sammle(g, gid)

    for praktik in wurzel["groups"]:
        sammle({"controls": praktik.get("controls", [])}, None)  # direkt an der Praktik: keine Gruppe
        for g in praktik.get("groups", []):
            u = [p["value"] for p in g.get("props", []) if p.get("name") == "alt-identifier"]
            gruppen.append({"id": kennung(g), "uuid": u[0], "titel": g["title"], "praktik_id": kennung(praktik)})
            sammle(g, kennung(g))
    return gruppen, gruppe_von, tags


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

    def test_gleicht_der_datei_der_seite_bis_auf_die_felder_fuer_werkzeuge(self):
        seite = json.loads(SEITE.read_text(encoding="utf-8"))
        ohne = [{k: v for k, v in z.items() if k not in NUR_WERKZEUGE} for z in self.zeilen]
        self.assertEqual(ohne, seite["anforderungen"])
        for feld in ("stand", "quelle", "lizenz", "praktiken", "dokumente"):
            self.assertEqual(self.daten[feld], seite[feld], feld)
        ohne_f = [{k: v for k, v in f.items() if k not in NUR_WERKZEUGE_FESTLEGUNG} for f in self.daten["festlegungen"]]
        self.assertEqual(ohne_f, seite["festlegungen"])
        # Gruppen, das Tag-Verzeichnis und stand_iso gibt es nur in der Datei fuer Werkzeuge.
        for feld in ("gruppen", "tag_verzeichnis", "stand_iso"):
            self.assertNotIn(feld, seite)

    def test_stand_iso_ist_dasselbe_datum_wie_stand(self):
        # Auf eigenem Weg: das deutsche Datum zerlegt, nicht mit dem Code des Generators.
        t, m, j = self.daten["stand"].split(".")
        self.assertEqual(self.daten["stand_iso"], f"{j}-{m}-{t}")
        date.fromisoformat(self.daten["stand_iso"])  # ein echtes Datum, nicht nur die Form

    def test_tags_heisst_nur_die_liste_an_der_anforderung(self):
        # Oben heisst die Liste der Tags mit Bedeutung tag_verzeichnis, damit "tags" nur eine Form hat.
        self.assertNotIn("tags", self.daten)
        self.assertTrue(all(isinstance(t, str) for z in self.zeilen for t in z["tags"]))

    def test_gruppen_und_tags_sind_in_sich_stimmig(self):
        self.assertEqual(pruefe_gruppen_und_tags(self.daten), [])

    def test_gruppen_id_ist_eindeutig_die_uuid_seit_dem_18_12(self):
        # Bis 2026-12-17 trugen Gruppen gleichen Titels dieselbe UUID (139 Gruppen, 135 UUIDs). Seit dem BSI-Stand vom
        # 2026-12-18 ist jede eindeutig; zugesagt ist das nicht, das Schema sagt es so. Aendert es sich wieder, schlaegt
        # dieser Test an und das Schema ist zu pruefen.
        uuids = {g["uuid"] for g in self.daten["gruppen"]}
        self.assertEqual(len(uuids), len(self.daten["gruppen"]))
        self.assertEqual(len({g["id"] for g in self.daten["gruppen"]}), len(self.daten["gruppen"]))

    def test_festlegungen_tragen_eine_gueltige_eindeutige_parameter_uuid(self):
        self.assertEqual(pruefe_festlegungen(self.daten["festlegungen"]), [])
        self.assertEqual(len(self.daten["festlegungen"]), 226)  # BSI-Stand vom 2026-12-18 (vorher 225)
        # Nicht die UUID einer Anforderung: das Feld heisst deshalb nicht "uuid".
        self.assertFalse({f["parameter_uuid"] for f in self.daten["festlegungen"]} & {z["uuid"] for z in self.zeilen})

    def test_datei_der_seite_hat_keine_parameter_uuid(self):
        seite = json.loads(SEITE.read_text(encoding="utf-8"))
        self.assertFalse(any(k in f for f in seite["festlegungen"] for k in NUR_WERKZEUGE_FESTLEGUNG))

    def test_datei_der_seite_hat_keine_uuid(self):
        seite = json.loads(SEITE.read_text(encoding="utf-8"))
        self.assertFalse(any(k in z for z in seite["anforderungen"] for k in NUR_WERKZEUGE))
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

    def test_gruppen_und_tags_gegenproben(self):
        d = json.loads(JSON.read_text(encoding="utf-8"))
        self.assertEqual(pruefe_gruppen_und_tags(d), [])

        def verdorben(aendere):
            x = copy.deepcopy(d)
            aendere(x)
            return pruefe_gruppen_und_tags(x)

        self.assertTrue(verdorben(lambda x: x["anforderungen"][3].update(gruppe_id="ZZ.9")))
        self.assertTrue(verdorben(lambda x: x["gruppen"].append(dict(x["gruppen"][0]))))  # dieselbe id zweimal
        self.assertTrue(verdorben(lambda x: x["gruppen"][0].update(uuid=x["gruppen"][1]["uuid"])))  # eine UUID, zwei Titel
        self.assertTrue(verdorben(lambda x: x["gruppen"][0].update(uuid="nicht-eine-uuid")))
        self.assertTrue(verdorben(lambda x: x["gruppen"][0].update(uuid=x["anforderungen"][0]["uuid"])))
        self.assertTrue(verdorben(lambda x: x["anforderungen"][3].update(tags=["Gibt es nicht"])))
        self.assertTrue(verdorben(lambda x: x["tag_verzeichnis"].append(dict(x["tag_verzeichnis"][0]))))
        self.assertTrue(verdorben(lambda x: x["gruppen"].append({"id": "ZZ.1", "uuid": "0" * 8 + "-0000-0000-0000-" + "0" * 12, "titel": "Leer", "praktik_id": "ZZ"})))
        # Zwei vertauschte gruppe_id sind in sich stimmig und fallen nur im Vergleich mit dem Rohkatalog auf:
        def tausche(x):
            a, b = x["anforderungen"][0], x["anforderungen"][-1]
            a["gruppe_id"], b["gruppe_id"] = b["gruppe_id"], a["gruppe_id"]
        self.assertNotEqual(d["anforderungen"][0]["gruppe_id"], d["anforderungen"][-1]["gruppe_id"])
        self.assertEqual(verdorben(tausche), [])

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

    def test_festlegungen_gegenproben(self):
        f = json.loads(JSON.read_text(encoding="utf-8"))["festlegungen"]
        referenz = {}
        for x in f:
            referenz.setdefault(x["id"], []).append((x["platzhalter"], x["parameter_uuid"]))
        self.assertEqual(pruefe_festlegungen(f, referenz), [])

        def verdorben(aendere):
            x = copy.deepcopy(f)
            aendere(x)
            return pruefe_festlegungen(x, referenz)

        self.assertTrue(verdorben(lambda x: x[3].pop("parameter_uuid")))
        self.assertTrue(verdorben(lambda x: x[3].update(parameter_uuid=x[3]["parameter_uuid"].upper())))
        self.assertTrue(verdorben(lambda x: x[3].update(parameter_uuid=x[4]["parameter_uuid"])))
        # Vertauscht: eindeutig und gueltig, faellt nur gegen die Referenz auf.
        def tausche(x):
            x[3]["parameter_uuid"], x[4]["parameter_uuid"] = x[4]["parameter_uuid"], x[3]["parameter_uuid"]
        x = copy.deepcopy(f)
        tausche(x)
        self.assertEqual(pruefe_festlegungen(x), [])
        self.assertTrue(verdorben(tausche))

    def test_vertauschte_uuids_fallen_nur_im_vergleich_mit_dem_rohkatalog_auf(self):
        z = copy.deepcopy(self.zeilen)
        z[3]["uuid"], z[4]["uuid"] = z[4]["uuid"], z[3]["uuid"]
        self.assertEqual(pruefe(z), [])  # eindeutig und gueltig: ohne Referenz unsichtbar
        self.assertTrue(pruefe(z, self.referenz))


@unittest.skipUnless(os.environ.get("GRUNDSCHUTZPP_CATALOG"), "GRUNDSCHUTZPP_CATALOG nicht gesetzt")
class UuidGegenOscal(unittest.TestCase):
    def test_gruppen_und_tags_gleichen_dem_rohkatalog(self):
        gruppen, gruppe_von, tags = gruppen_im_rohkatalog(os.environ["GRUNDSCHUTZPP_CATALOG"])
        d = json.loads(JSON.read_text(encoding="utf-8"))
        self.assertEqual(d["gruppen"], gruppen)
        self.assertEqual({z["id"]: z.get("gruppe_id") for z in d["anforderungen"]}, gruppe_von)
        self.assertEqual({z["id"]: z["tags"] for z in d["anforderungen"]}, tags)
        # Der Katalog hat sie, sonst waere die Pruefung leer.
        self.assertGreater(len(gruppen), 100)
        self.assertGreater(sum(1 for t in tags.values() if t), 100)


    def test_uuid_ist_die_alt_identifier_derselben_anforderung(self):
        referenz = uuids_im_rohkatalog(os.environ["GRUNDSCHUTZPP_CATALOG"])
        zeilen = json.loads(JSON.read_text(encoding="utf-8"))["anforderungen"]
        self.assertEqual({z["id"]: z["uuid"] for z in zeilen}, referenz)
        self.assertEqual(pruefe(zeilen, referenz), [])

    def test_parameter_uuid_ist_die_alt_identifier_desselben_parameters(self):
        referenz = parameter_im_rohkatalog(os.environ["GRUNDSCHUTZPP_CATALOG"])
        self.assertEqual(sum(len(v) for v in referenz.values()), 226)  # BSI-Stand vom 2026-12-18 (vorher 225)
        f = json.loads(JSON.read_text(encoding="utf-8"))["festlegungen"]
        self.assertEqual(pruefe_festlegungen(f, referenz), [])

    def test_keine_uuid_ist_die_eines_parameters(self):
        parameter = parameter_uuids_im_rohkatalog(os.environ["GRUNDSCHUTZPP_CATALOG"])
        # Der Katalog hat Parameter mit eigener alt-identifier (212 Anforderungen haben welche): ohne sie waere
        # die Pruefung leer und bestaetigte nichts.
        self.assertGreater(len(parameter), 100)
        zeilen = json.loads(JSON.read_text(encoding="utf-8"))["anforderungen"]
        self.assertEqual(pruefe(zeilen, parameter_uuids=parameter), [])


if __name__ == "__main__":
    unittest.main()


def hinweise_im_rohkatalog(pfad):
    """Auf eigenem Weg: Anforderungs-ID -> (Umsetzungshinweis, Ergebnis-Zusatz), Platzhalter als [label]."""
    wurzel = json.loads(Path(pfad).read_text(encoding="utf-8"))
    label, roh = {}, {}

    def gehe(knoten):
        if isinstance(knoten, dict):
            for par in knoten.get("params", []) or []:
                label[par["id"]] = par.get("label")
            if "class" in knoten and isinstance(kennung(knoten), str) and ID.fullmatch(kennung(knoten)):
                hinweis = "".join(t.get("prose", "") for t in knoten.get("parts", []) if t.get("name") == "guidance")
                zusatz = ""
                for t in knoten.get("parts", []):
                    if t.get("name") == "statement":
                        zusatz = next((p["value"] for p in t.get("props", []) if p.get("name") == "result_specification"), "")
                roh[kennung(knoten)] = (hinweis, zusatz)
            for wert in knoten.values():
                gehe(wert)
        elif isinstance(knoten, list):
            for wert in knoten:
                gehe(wert)

    gehe(wurzel)
    platz = re.compile(r"\{\{ *insert: *param, *([^ }]+) *\}\}")
    return {i: (" ".join(platz.sub(lambda m: f"[{label[m.group(1)]}]", h).split()), z) for i, (h, z) in roh.items()}


@unittest.skipUnless(os.environ.get("GRUNDSCHUTZPP_CATALOG"), "GRUNDSCHUTZPP_CATALOG nicht gesetzt")
class HinweisUndErgebnisZusatz(unittest.TestCase):
    """erlaeuterung und ergebnis_zusatz (seit 2026-12-18): dieselben Felder, die das Aenderungsprotokoll vergleicht."""

    @classmethod
    def setUpClass(cls):
        cls.zeilen = json.loads(JSON.read_text(encoding="utf-8"))["anforderungen"]
        cls.roh = hinweise_im_rohkatalog(os.environ["GRUNDSCHUTZPP_CATALOG"])

    def test_gleichen_dem_rohkatalog(self):
        self.assertEqual({z["id"]: (z["erlaeuterung"], z["ergebnis_zusatz"]) for z in self.zeilen}, self.roh)

    def test_es_gibt_sie_wirklich(self):
        # Gegen eine leere Spalte, die beide Wege gleich leer lesen: fast jede Anforderung hat einen Hinweis.
        self.assertGreater(sum(1 for z in self.zeilen if z["erlaeuterung"]), 900)
        self.assertGreater(sum(1 for z in self.zeilen if z["ergebnis_zusatz"]), 100)

    def test_stehen_nicht_in_der_datei_der_seite(self):
        seite = json.loads(SEITE.read_text(encoding="utf-8"))["anforderungen"]
        self.assertFalse(any("erlaeuterung" in z or "ergebnis_zusatz" in z for z in seite))

"""JSON-Schema fuer grundschutzpp-katalog.json (ADR 0019, Abschnitt Zusage).

Das Schema ist eine Datei fuer Dritte (Draft 2020-12, jeder echte Pruefer kann sie lesen). Hier prueft ein
kleiner Pruefer nur mit der Standardbibliothek, weil das CI fuer Python nichts installiert. Damit er nichts
still durchwinkt, kennt er nur eine feste Menge an Schluesselwoertern und lehnt jedes andere im Schema ab.

1. Die geschriebene Katalogdatei entspricht dem Schema.
2. Das Schema benutzt nur Schluesselwoerter, die der Pruefer versteht.
3. Gegenproben: verdorbene Daten muessen durchfallen, ein zusaetzliches Feld nicht.
"""
import copy
import json
import re
import unittest
from pathlib import Path

DOWNLOADS = Path(__file__).resolve().parent.parent.parent / "public" / "downloads"
SCHEMA = DOWNLOADS / "grundschutzpp-katalog.schema.json"
DATEI = DOWNLOADS / "grundschutzpp-katalog.json"

BEKANNT = {"$schema", "$id", "title", "description", "type", "required", "properties", "items", "enum", "const",
           "pattern", "minLength", "minItems"}


def schluesselwoerter(schema, pfad="#"):
    """Alle Schluesselwoerter, die im Schema ausserhalb von 'properties'-Namen stehen."""
    if isinstance(schema, dict):
        for k, v in schema.items():
            yield pfad, k
            if k == "properties":
                for name, teil in v.items():
                    yield from schluesselwoerter(teil, f"{pfad}/{name}")
            elif k == "items":
                yield from schluesselwoerter(v, f"{pfad}/[]")


TYPEN = {"object": dict, "array": list, "string": str, "integer": int}


def pruefe(wert, schema, pfad="$"):
    """Liste der Verstoesse. Nur die Schluesselwoerter aus BEKANNT."""
    fehler = []
    if "const" in schema and (wert != schema["const"] or type(wert) is not type(schema["const"])):
        fehler.append(f"{pfad}: nicht {schema['const']!r}")
    if "enum" in schema and wert not in schema["enum"]:
        fehler.append(f"{pfad}: {wert!r} nicht in {schema['enum']}")
    if "type" in schema:
        erwartet = TYPEN[schema["type"]]
        if not isinstance(wert, erwartet) or (erwartet is int and isinstance(wert, bool)):
            return fehler + [f"{pfad}: kein {schema['type']}"]
    if isinstance(wert, str):
        if "pattern" in schema and not re.search(schema["pattern"], wert):
            fehler.append(f"{pfad}: passt nicht zu {schema['pattern']}")
        if len(wert) < schema.get("minLength", 0):
            fehler.append(f"{pfad}: zu kurz")
    if isinstance(wert, list):
        if len(wert) < schema.get("minItems", 0):
            fehler.append(f"{pfad}: zu wenige Elemente")
        if "items" in schema:
            for i, e in enumerate(wert):
                fehler += pruefe(e, schema["items"], f"{pfad}[{i}]")
    if isinstance(wert, dict):
        for name in schema.get("required", []):
            if name not in wert:
                fehler.append(f"{pfad}: Feld {name} fehlt")
        for name, teil in schema.get("properties", {}).items():
            if name in wert:
                fehler += pruefe(wert[name], teil, f"{pfad}.{name}")
    return fehler


class KatalogSchema(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        cls.daten = json.loads(DATEI.read_text(encoding="utf-8"))

    def test_schluesselwoerter_sind_bekannt(self):
        unbekannt = [(p, k) for p, k in schluesselwoerter(self.schema) if k not in BEKANNT]
        self.assertEqual(unbekannt, [])

    def test_schema_verlangt_alle_felder_der_datei(self):
        # Ein Feld, das die Datei hat und das Schema nicht kennt, wuerde unbemerkt aus dem Vertrag fallen.
        # Pflicht ist nur, was auch aeltere Dateien hatten. gruppe_id, tags, gruppen und tag_verzeichnis sind spaeter
        # dazugekommen und stehen als optionale Eigenschaften im Schema: Ein Pflichtfeld wuerde fruehere gueltige Dateien
        # ablehnen, und das waere nach der Zusage (ADR 0019) eine Erhoehung der schema_version. stand_iso ist Pflicht: Es
        # kam vor der ersten Veroeffentlichung dazu, eine fruehere veroeffentlichte Datei ohne das Feld gibt es nicht.
        # erlaeuterung und ergebnis_zusatz (2026-12-18) ebenso, nachdem die Datei schon veroeffentlicht war.
        optional_zeile = {"gruppe_id", "tags", "erlaeuterung", "ergebnis_zusatz"}
        optional_oben = {"gruppen", "tag_verzeichnis"}
        zeile = self.schema["properties"]["anforderungen"]["items"]
        self.assertEqual(set(zeile["properties"]), set(self.daten["anforderungen"][0]))
        self.assertEqual(set(zeile["required"]), set(self.daten["anforderungen"][0]) - optional_zeile)
        self.assertEqual(set(self.schema["properties"]), set(self.daten))
        self.assertEqual(set(self.schema["required"]), set(self.daten) - optional_oben)

    def test_datei_entspricht_dem_schema(self):
        self.assertEqual(pruefe(self.daten, self.schema), [])

    def test_veroeffentlichte_kopie_gleicht_der_quelle(self):
        # Der Generator leert public/downloads bei jedem Lauf und kopiert das Schema aus scripts/ dorthin.
        quelle = Path(__file__).resolve().parent.parent / "grundschutzpp-katalog.schema.json"
        self.assertEqual(SCHEMA.read_bytes(), quelle.read_bytes())

    def test_schema_version_im_schema_ist_die_der_datei(self):
        self.assertEqual(self.schema["properties"]["schema_version"]["const"], self.daten["schema_version"])


class Gegenproben(unittest.TestCase):
    """Jede Pruefung muss auch scheitern koennen."""

    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        cls.daten = json.loads(DATEI.read_text(encoding="utf-8"))

    def verdorben(self, aendere):
        d = copy.deepcopy(self.daten)
        aendere(d)
        return pruefe(d, self.schema)

    def test_ausgangslage(self):
        self.assertEqual(pruefe(self.daten, self.schema), [])

    def test_zusaetzliches_feld_ist_erlaubt(self):
        def f(d):
            d["neu"] = 1
            d["anforderungen"][0]["neu"] = "x"
        self.assertEqual(self.verdorben(f), [])

    def test_fehlendes_feld_faellt_auf(self):
        self.assertTrue(self.verdorben(lambda d: d["anforderungen"][5].pop("uuid")))
        self.assertTrue(self.verdorben(lambda d: d.pop("lizenz")))

    def test_falscher_typ_faellt_auf(self):
        self.assertTrue(self.verdorben(lambda d: d["anforderungen"][5].update(zielobjekte="Server")))
        self.assertTrue(self.verdorben(lambda d: d["festlegungen"][0].update(nr="1")))
        self.assertTrue(self.verdorben(lambda d: d["dokumente"][0].update(anzahl=True)))

    def test_falsche_form_faellt_auf(self):
        u = self.daten["anforderungen"][5]["uuid"]
        self.assertTrue(self.verdorben(lambda d: d["anforderungen"][5].update(uuid=u.upper())))
        self.assertTrue(self.verdorben(lambda d: d["anforderungen"][5].update(aufwand="viel")))
        self.assertTrue(self.verdorben(lambda d: d["anforderungen"][5].update(id="gc.1")))
        self.assertTrue(self.verdorben(lambda d: d["anforderungen"][5].update(pflichtgrad="VIELLEICHT")))

    def test_aelteres_format_ohne_gruppen_und_tags_ist_weiter_gueltig(self):
        # Die Zusage: ein neues Feld bricht keinen bisherigen Leser, und eine fruehere Datei bleibt gueltig.
        def alt(d):
            del d["gruppen"]
            del d["tag_verzeichnis"]
            for z in d["anforderungen"]:
                z.pop("gruppe_id", None)  # fehlt seit 2026-12-18 schon bei Anforderungen ohne Gruppe
                del z["tags"]
                del z["erlaeuterung"]
                del z["ergebnis_zusatz"]
        self.assertEqual(self.verdorben(alt), [])

    def test_falsche_form_der_neuen_felder_faellt_auf(self):
        self.assertTrue(self.verdorben(lambda d: d["anforderungen"][5].update(gruppe_id="klein")))
        self.assertTrue(self.verdorben(lambda d: d["anforderungen"][5].update(tags="Cryptography")))
        self.assertTrue(self.verdorben(lambda d: d["anforderungen"][5].update(tags=[1])))
        self.assertTrue(self.verdorben(lambda d: d["gruppen"][0].pop("titel")))
        self.assertTrue(self.verdorben(lambda d: d["gruppen"][0].update(uuid="x")))
        self.assertTrue(self.verdorben(lambda d: d["tag_verzeichnis"][0].pop("bedeutung")))
        self.assertTrue(self.verdorben(lambda d: d.pop("stand_iso")))
        self.assertTrue(self.verdorben(lambda d: d.update(stand_iso=d["stand"])))  # deutsches Format statt ISO
        self.assertTrue(self.verdorben(lambda d: d.update(gruppen={})))
        self.assertTrue(self.verdorben(lambda d: d["festlegungen"][0].pop("parameter_uuid")))
        self.assertTrue(self.verdorben(lambda d: d["festlegungen"][0].update(parameter_uuid="x")))
        self.assertTrue(self.verdorben(lambda d: d["anforderungen"][5].update(erlaeuterung=None)))
        self.assertTrue(self.verdorben(lambda d: d["anforderungen"][5].update(ergebnis_zusatz=["x"])))

    def test_andere_schema_version_faellt_auf(self):
        self.assertTrue(self.verdorben(lambda d: d.update(schema_version=2)))
        self.assertTrue(self.verdorben(lambda d: d.update(schema_version=True)))

    def test_leere_liste_faellt_auf(self):
        self.assertTrue(self.verdorben(lambda d: d.update(anforderungen=[])))

    def test_unbekanntes_schluesselwort_im_schema_wird_erkannt(self):
        s = {"type": "object", "properties": {"a": {"type": "string", "maxLength": 3}}}
        self.assertIn(("#/a", "maxLength"), list(schluesselwoerter(s)))
        self.assertNotIn("maxLength", BEKANNT)


if __name__ == "__main__":
    unittest.main()

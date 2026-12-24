"""Die Zahlen der Methodik-Grafiken (src/data/methodik-zahlen.json) stimmen auf einem zweiten Weg.

Der Generator zaehlt aus dem Rohkatalog (OSCAL). Dieser Test zaehlt aus der exportierten Katalogdatei
(public/downloads/grundschutzpp-katalog.json), in der die Kategorien je Anforderung ("zielobjekte") und die
darunterliegenden Kategorien ("unterkategorien") schon aufgeloest stehen. Gemeinsame Annahme beider Wege: die
Zuordnung der Kategorien im Katalog des BSI. Der Test belegt nicht, dass die Zuordnung stimmt, nur dass die
Grafik zaehlt, was der Katalog sagt, und dass eine Anforderung bei Eltern- und Kindkategorie nur einmal zaehlt.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
ZAHLEN = ROOT / "src" / "data" / "methodik-zahlen.json"
KATALOG = ROOT / "public" / "downloads" / "grundschutzpp-katalog.json"
OHNE = ["Ohne Zielobjektkategorie"]


class MethodikZahlen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.z = json.loads(ZAHLEN.read_text(encoding="utf-8"))
        cls.k = json.loads(KATALOG.read_text(encoding="utf-8"))
        cls.a = cls.k["anforderungen"]

    def test_gleicher_stand(self):
        self.assertEqual(self.z["stand"], self.k["stand_iso"])

    def test_die_vier_gruppen_ergeben_den_katalog(self):
        self.assertEqual(self.z["gesamt"], len(self.a))
        self.assertEqual(sum(self.z["paket"].values()), len(self.a))

    def test_modalverben(self):
        """Verteilung MUSS, SOLLTE, KANN aus der exportierten Datei nachgezählt (Feld "pflichtgrad")."""
        gezaehlt = {v: sum(1 for x in self.a if x["pflichtgrad"] == v) for v in ("MUSS", "SOLLTE", "KANN")}
        self.assertEqual(self.z["modalverben"], gezaehlt)
        self.assertEqual(sum(self.z["modalverben"].values()), len(self.a))

    def test_mit_und_ohne_kategorie(self):
        mit = [x for x in self.a if x["zielobjekte"] != OHNE]
        self.assertEqual(self.z["paket"]["mit_kategorie"], len(mit))
        self.assertEqual(self.z["gesamt"] - self.z["paket"]["mit_kategorie"], len(self.a) - len(mit))

    def test_je_kategorie_direkt_und_anwendbar(self):
        for kat in self.z["kategorien"]:
            name = kat["name"]
            with self.subTest(name):
                direkt = sum(1 for x in self.a if name in x["zielobjekte"])
                anwendbar = sum(1 for x in self.a if name in x["zielobjekte"] or name in x["unterkategorien"])
                self.assertEqual(kat["direkt"], direkt)
                self.assertEqual(kat["anwendbar"], anwendbar)
                self.assertEqual(kat["direkt"] + kat["geerbt"], kat["anwendbar"])

    def test_beispiel_tannenhof_zaehlt_auf_dem_zweiten_weg_dasselbe(self):
        """Das Beispiel: je Asset und in der Vereinigung (jede Anforderung einmal) nach Sicherheitsstufe, aus der
        exportierten Katalogdatei nachgezählt. Gemeinsame Annahme: die Zuordnung der Kategorien im Katalog."""
        fakten = json.loads((ROOT / "src" / "lib" / "methodik-fakten.json").read_text(encoding="utf-8"))
        b = self.z["beispiel"]
        self.assertEqual([x["kategorie"] for x in b["assets"]], [x["kategorie"] for x in fakten["beispiel"]["assets"]])
        mit = [x for x in self.a if x["zielobjekte"] != OHNE]
        standard = "Standard-Sicherheitsstufe"
        vereinigt = {}
        for zeile in b["assets"]:
            treffer = {x["id"]: x["stufe"] for x in mit if zeile["kategorie"] in x["zielobjekte"] or zeile["kategorie"] in x["unterkategorien"]}
            vereinigt.update(treffer)
            self.assertEqual(zeile["standard"], sum(1 for v in treffer.values() if v == standard), zeile["kategorie"])
            self.assertEqual(zeile["erhoeht"], sum(1 for v in treffer.values() if v != standard), zeile["kategorie"])
        self.assertEqual(b["vereinigung"]["standard"], sum(1 for v in vereinigt.values() if v == standard))
        self.assertEqual(b["vereinigung"]["erhoeht"], sum(1 for v in vereinigt.values() if v != standard))
        self.assertLess(sum(b["vereinigung"].values()), sum(b["summe"].values()), "ohne Doppelzählung wäre es kein Beispiel")
        ohne = [x for x in self.a if x["zielobjekte"] == OHNE]
        self.assertEqual(b["ohne_kategorie"], {"standard": sum(1 for x in ohne if x["stufe"] == standard), "erhoeht": sum(1 for x in ohne if x["stufe"] != standard)})
        self.assertEqual(sum(b["ohne_kategorie"].values()), self.z["gesamt"] - self.z["paket"]["mit_kategorie"] - 0)

    def test_baum_ist_ein_baum(self):
        namen = {k["name"] for k in self.z["kategorien"]}
        self.assertEqual(len(namen), len(self.z["kategorien"]), "doppelter Name")
        for kat in self.z["kategorien"]:
            if kat["eltern"] is None:
                self.assertEqual(kat["ebene"], 1)
            else:
                eltern = next(k for k in self.z["kategorien"] if k["name"] == kat["eltern"])
                self.assertEqual(kat["ebene"], eltern["ebene"] + 1, kat["name"])
                self.assertGreaterEqual(kat["anwendbar"], eltern["anwendbar"], f"{kat['name']}: weniger als {kat['eltern']}")


if __name__ == "__main__":
    unittest.main()

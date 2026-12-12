"""scripts/lighthouse_melden.py: Abweichungen finden und das Issue richtig pflegen.

Gebaut mit kuenstlichen Berichten (echte liegen nicht im Repo). Die gh-Schicht wird durch einen Rekorder ersetzt:
geprueft wird, WELCHE Aufrufe das Skript machen, nicht ob gh funktioniert.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import lighthouse_melden as lm  # noqa: E402


def schreibe(ordner, modus, seiten, schwellen=None):
    """seiten: {pfad: [ (performance, accessibility, cls, tbt), ... Laeufe ]}"""
    b = Path(ordner) / "berichte" / modus
    b.mkdir(parents=True, exist_ok=True)
    n = 0
    for pfad, laeufe in seiten.items():
        for perf, a11y, cls, tbt in laeufe:
            n += 1
            (b / f"lauf{n}.report.json").write_text(json.dumps({
                "requestedUrl": f"http://localhost/{pfad.strip('/')}/index.html".replace("//", "/").replace("http:/", "http://") if pfad != "/" else "http://localhost/index.html",
                "categories": {"performance": {"score": perf}, "accessibility": {"score": a11y}, "best-practices": {"score": 1}, "seo": {"score": 1}},
                "audits": {"cumulative-layout-shift": {"numericValue": cls}, "total-blocking-time": {"numericValue": tbt}, "largest-contentful-paint": {"numericValue": 2500}},
            }))
    s = Path(ordner) / "schwellen"
    s.mkdir(exist_ok=True)
    for m in ("mobile", "desktop"):
        (s / f"{m}.json").write_text(json.dumps({"ci": {"assert": {"assertions": schwellen or {
            "categories:accessibility": ["error", {"minScore": 1}],
            "categories:best-practices": ["error", {"minScore": 1}],
            "categories:seo": ["error", {"minScore": 1}],
            "categories:performance": ["warn", {"minScore": 0.9}],
            "cumulative-layout-shift": ["warn", {"maxNumericValue": 0.1}],
        }}}}))


def pruefe(ordner):
    return lm.abweichungen(Path(ordner) / "berichte", lm.lese_schwellen(Path(ordner) / "schwellen"))


class Abweichungen(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)

    def test_langsame_seite_wird_mit_zahlen_gemeldet(self):
        schreibe(self.t.name, "mobile", {"/": [(0.98, 1, 0, 0)] * 3, "/grundschutzpp/konf/": [(0.67, 1, 0.008, 4243)] * 3})
        schreibe(self.t.name, "desktop", {"/": [(1, 1, 0, 0)] * 3, "/grundschutzpp/konf/": [(0.73, 1, 0, 804)] * 3})
        g = pruefe(self.t.name)
        self.assertEqual([(x["modus"], x["seite"], x["messgroesse"]) for x in g], [("mobile", "/grundschutzpp/konf/", "categories:performance"), ("desktop", "/grundschutzpp/konf/", "categories:performance")])
        self.assertEqual(lm.zahl(g[0]), ("67", "90"))
        self.assertEqual(g[0]["tbt"], 4243)

    def test_alles_in_den_schwellen_ergibt_keine_meldung(self):
        schreibe(self.t.name, "mobile", {"/": [(0.98, 1, 0, 0)] * 3, "/export/": [(0.97, 1, 0.009, 0)] * 3})
        schreibe(self.t.name, "desktop", {"/": [(1, 1, 0, 0)] * 3})
        self.assertEqual(pruefe(self.t.name), [])
        self.assertIn("within the thresholds", lm.text([]))

    def test_median_statt_bester_oder_schlechtester_lauf(self):
        schreibe(self.t.name, "mobile", {"/": [(0.95, 1, 0, 0), (0.95, 1, 0, 0), (0.50, 1, 0, 0)]})  # ein Ausreisser
        schreibe(self.t.name, "desktop", {"/": [(1, 1, 0, 0)]})
        self.assertEqual(pruefe(self.t.name), [])
        schreibe(self.t.name, "mobile", {"/": [(0.60, 1, 0, 0), (0.60, 1, 0, 0), (0.99, 1, 0, 0)]})  # zwei schlechte
        self.assertEqual(len(pruefe(self.t.name)), 1)

    def test_barrierefreiheit_unter_100_ist_eine_abweichung_der_stufe_error(self):
        schreibe(self.t.name, "mobile", {"/export/": [(0.97, 0.96, 0, 0)] * 3})
        schreibe(self.t.name, "desktop", {"/export/": [(1, 1, 0, 0)]})
        g = pruefe(self.t.name)
        self.assertEqual((g[0]["messgroesse"], g[0]["stufe"]), ("categories:accessibility", "error"))

    def test_schwellen_kommen_nur_aus_der_konfiguration(self):
        schreibe(self.t.name, "mobile", {"/x/": [(0.67, 1, 0, 0)] * 3}, schwellen={"categories:performance": ["warn", {"minScore": 0.5}]})
        schreibe(self.t.name, "desktop", {"/x/": [(0.67, 1, 0, 0)] * 3}, schwellen={"categories:performance": ["warn", {"minScore": 0.5}]})
        self.assertEqual(pruefe(self.t.name), [], "mit minScore 0.5 ist 0.67 in Ordnung: die Grenze darf nicht im Skript stehen")

    def test_layout_verschiebung_ueber_der_grenze(self):
        schreibe(self.t.name, "mobile", {"/y/": [(0.98, 1, 0.25, 0)] * 3})
        schreibe(self.t.name, "desktop", {"/y/": [(1, 1, 0, 0)]})
        self.assertEqual(pruefe(self.t.name)[0]["messgroesse"], "cumulative-layout-shift")

    def test_menge_aendert_sich_nicht_mit_den_zahlen_aber_mit_den_seiten(self):
        a = [{"modus": "mobile", "seite": "/a/", "messgroesse": "categories:performance", "wert": 0.67}]
        b = [{"modus": "mobile", "seite": "/a/", "messgroesse": "categories:performance", "wert": 0.71}]
        c = a + [{"modus": "mobile", "seite": "/b/", "messgroesse": "categories:performance", "wert": 0.8}]
        self.assertEqual(lm.menge(a), lm.menge(b))
        self.assertNotEqual(lm.menge(a), lm.menge(c))


class IssuePflege(unittest.TestCase):
    """Welche gh-Aufrufe macht pflege_issue? Der Rekorder liefert vorgegebene Antworten auf Suche und Ansicht."""

    G = [{"modus": "mobile", "seite": "/k/", "messgroesse": "categories:performance", "wert": 0.67, "grenze": 0.9, "art": "min", "stufe": "warn", "tbt": 1, "lcp": 1, "laeufe": 3}]

    def lauf(self, gefunden, offen, zuletzt=""):
        aufrufe = []

        def gh(*args, **kw):
            aufrufe.append(args)
            if args[:2] == ("issue", "list"):
                return str(offen) if offen else ""
            if args[:2] == ("issue", "view"):
                return zuletzt
            return ""

        with mock.patch.object(lm, "gh", gh):
            lm.pflege_issue(gefunden, "https://example/run")
        return [a[:2] for a in aufrufe if a[:2] != ("issue", "list")], aufrufe

    def test_abweichung_ohne_offenes_issue_legt_eins_an(self):
        kurz, _ = self.lauf(self.G, None)
        self.assertEqual(kurz, [("issue", "create")])

    def test_gleicher_stand_ergibt_keinen_zweiten_kommentar(self):
        kurz, _ = self.lauf(self.G, 7, zuletzt=lm.text(self.G))
        self.assertEqual(kurz, [("issue", "view")])

    def test_andere_menge_ergibt_einen_kommentar(self):
        andere = self.G + [dict(self.G[0], seite="/zweite/")]
        kurz, _ = self.lauf(andere, 7, zuletzt=lm.text(self.G))
        self.assertEqual(kurz, [("issue", "view"), ("issue", "comment")])

    def test_wieder_gruen_kommentiert_und_schliesst(self):
        kurz, _ = self.lauf([], 7, zuletzt=lm.text(self.G))
        self.assertEqual(kurz, [("issue", "view"), ("issue", "comment"), ("issue", "close")])

    def test_gruen_und_kein_issue_tut_nichts(self):
        kurz, _ = self.lauf([], None)
        self.assertEqual(kurz, [])

    def test_issue_wird_ueber_das_label_gesucht(self):
        _, aufrufe = self.lauf(self.G, None)
        suche = next(a for a in aufrufe if a[:2] == ("issue", "list"))
        self.assertIn("--label", suche)
        self.assertEqual(suche[suche.index("--label") + 1], "performance")


if __name__ == "__main__":
    unittest.main()

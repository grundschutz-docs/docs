"""Der Methodik-Bereich (Seiten, Datenquelle, Seitenleiste) ist in sich stimmig und nicht als Entwurf veröffentlicht.

Der Bereich liegt in src/content/docs/<basis>/ (im Entwurf methodik-neu, nach dem Austausch methodik). Jede
Tatsache steht einmal in src/lib/methodik-fakten.json; die Seiten und Bausteine zeigen sie nur an. Geprüft wird
ohne Build:

- Dateien und Seitenliste der Datenquelle sind dieselben, jede Seite trägt Kopf und Fuß mit ihrem eigenen Namen,
- jede Kapitelangabe nennt ein Kapitel, das der Standard 300-1 hat (Liste in der Datenquelle),
- Begriffe haben eine Kennung, einen Text und ein Kapitel, und "siehe auch" zeigt auf vorhandene Begriffe,
- die Schrittseiten haben die feste Gliederung in fester Reihenfolge,
- innerhalb des Bereichs verlinken die Seiten relativ (sonst bricht der Austausch des Ordnernamens die Links),
- jede Seite steht in der Seitenleiste,
- die Sperre: Ein Entwurf darf nicht in die veröffentlichte Fassung. Ohne METHODIK_ENTWURF_ERLAUBT=1 schlägt der
  Test fehl, solange der Bereich noch methodik-neu heißt oder "entwurf" in der Datenquelle an ist. Die CI setzt
  die Variable nicht; wer lokal am Entwurf arbeitet, setzt sie (scripts/pruefen-lokal.sh tut es nicht).
"""
import json
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
FAKTEN = ROOT / "src" / "lib" / "methodik-fakten.json"
DOCS = ROOT / "src" / "content" / "docs"
KONFIG = ROOT / "astro.config.mjs"
GLIEDERUNG = ["Ziel", "Eingaben", "Was zu tun ist", "Ergebnis", "Stolpersteine", "Im Standard und im Katalog"]


def lade():
    return json.loads(FAKTEN.read_text(encoding="utf-8"))


def bereich(fakten):
    return DOCS / fakten["basis"].strip("/")


def datei(fakten, slug):
    return bereich(fakten) / ((slug or "index") + ".mdx")


class Bereich(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = lade()
        cls.dir = bereich(cls.f)

    def test_dateien_und_seitenliste_sind_dieselben(self):
        slugs = [s["slug"] for s in self.f["seiten"]]
        self.assertEqual(len(slugs), len(set(slugs)), "doppelter Slug")
        vorhanden = {p.stem if p.stem != "index" else "" for p in self.dir.glob("*.mdx")}
        self.assertEqual(sorted(vorhanden), sorted(slugs))

    def test_kapitel_gibt_es_im_standard(self):
        gueltig = set(self.f["standard"]["kapitel"])
        self.assertEqual(len(gueltig), 52, "48 Kapitel und 4 Anhänge")
        genannt = [(s["slug"] or "Überblick", k) for s in self.f["seiten"] for k in s.get("kapitel", [])]
        genannt += [(f"Schritt {s['nr']}", s["kapitel"]) for s in self.f["schritte"]]
        genannt += [(b["id"], b["kapitel"]) for b in self.f["begriffe"]]
        self.assertEqual([w for w in genannt if w[1] not in gueltig], [])

    def test_schritte_und_reihenfolge(self):
        self.assertEqual([s["nr"] for s in self.f["schritte"]], [1, 2, 3, 4, 5])
        slugs = {s["slug"] for s in self.f["seiten"]}
        for s in self.f["schritte"]:
            self.assertIn(s["seite"], slugs, f"Schritt {s['nr']} ohne Seite")
        self.assertEqual(self.f["reihenfolge"], list(dict.fromkeys(s["seite"] for s in self.f["schritte"])))

    def test_begriffe(self):
        ids = [b["id"] for b in self.f["begriffe"]]
        self.assertEqual(len(ids), len(set(ids)), "doppelte Kennung")
        for b in self.f["begriffe"]:
            with self.subTest(b["id"]):
                self.assertRegex(b["id"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
                self.assertTrue(b["begriff"].strip() and b["text"].strip().endswith("."))
                self.assertTrue(set(b.get("siehe", [])) <= set(ids), "siehe auch: unbekannter Begriff")

    def test_jede_seite_hat_kopf_fuss_und_beschreibung(self):
        for s in self.f["seiten"]:
            slug = s["slug"]
            with self.subTest(slug or "Überblick"):
                text = datei(self.f, slug).read_text(encoding="utf-8")
                kopf = re.match(r"---\n(.*?)\n---\n", text, re.S)
                self.assertIsNotNone(kopf, "Frontmatter fehlt")
                self.assertRegex(kopf.group(1), r"(?m)^title: \"[^\"]+\"$")
                self.assertRegex(kopf.group(1), r"(?m)^description: \"[^\"]{40,200}\"$")
                self.assertIn(f'<MethodikKopf seite="{slug}" />', text)
                self.assertIn(f'<MethodikFuss seite="{slug}" />', text)

    def test_schrittseiten_haben_die_feste_gliederung(self):
        for s in self.f["seiten"]:
            if s["art"] != "schritt":
                continue
            with self.subTest(s["slug"]):
                text = datei(self.f, s["slug"]).read_text(encoding="utf-8")
                ueberschriften = re.findall(r"(?m)^## (.+)$", text)
                self.assertEqual(ueberschriften, GLIEDERUNG)

    def test_nur_relative_links_im_bereich(self):
        basis = self.f["basis"].strip("/")
        for datei_ in self.dir.glob("*.mdx"):
            text = datei_.read_text(encoding="utf-8")
            falsch = re.findall(r'(?:\]\(|href=")/(?:methodik|' + re.escape(basis) + r')(?:-neu)?/', text)
            self.assertEqual(falsch, [], f"{datei_.name}: absoluter Link in den Bereich, nur relative erlaubt")

    def test_jede_seite_steht_in_der_seitenleiste(self):
        konfig = KONFIG.read_text(encoding="utf-8")
        basis = self.f["basis"].strip("/")
        for s in self.f["seiten"]:
            slug = basis + ("/" + s["slug"] if s["slug"] else "")
            self.assertRegex(konfig, r"slug: '" + re.escape(slug) + r"'", f"{slug} fehlt in astro.config.mjs")

    def test_sperre_ein_entwurf_wird_nicht_veroeffentlicht(self):
        als_entwurf = self.f["basis"] == "/methodik-neu/"
        # Zusammenhang: Ordnername, Basis und Schalter gehören zusammen, sonst ist der Austausch halb gemacht.
        self.assertEqual(als_entwurf, self.f["entwurf"], "Ordnername und Schalter \"entwurf\" passen nicht zusammen")
        self.assertEqual(self.dir.name, self.f["basis"].strip("/"))
        if self.f["entwurf"]:
            self.assertEqual(
                os.environ.get("METHODIK_ENTWURF_ERLAUBT"), "1",
                "Der Methodik-Bereich ist noch Entwurf (methodik-neu, entwurf=true) und darf nicht in den "
                "veröffentlichten Stand. Lokal am Entwurf: METHODIK_ENTWURF_ERLAUBT=1 setzen.",
            )


if __name__ == "__main__":
    unittest.main()

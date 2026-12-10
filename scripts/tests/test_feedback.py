"""Das Rückmeldeformular erscheint genau dann auf der Seite, wenn FEEDBACK_URL gesetzt ist.

Gelesen wird der Build in dist/ (vorher `pnpm build`, mit derselben Umgebung wie dieser Test). Ohne Build
wird der Test übersprungen.

Mit FEEDBACK_URL: die Seite (deutsch und englisch) führt zur Adresse des Formulars, der Footer verweist je nach
Sprache auf die passende Fassung, und beide stehen in der Sitemap.
Ohne: weder Footer-Link noch Eintrag in der Sitemap, und die Seiten behaupten kein Formular. So zeigt ein Fork
nie auf den Dienst des Original-Betreibers, und eine Seite ohne Formular landet nicht in der Suchmaschine.
"""
import os
import re
import unittest
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent.parent / "dist"
FORMULAR = os.environ.get("FEEDBACK_URL", "").strip()
SEITE = "/was-fehlt-dir/"
# Seiten mit dem gemeinsamen Footer und der Seite, auf die er dort verweist: Startseite und eine
# Katalogseite deutsch, die Startseite englisch (mit der englischen Fassung der Seite).
MIT_FOOTER = {
    "index.html": SEITE,
    "grundschutzpp/gc/index.html": SEITE,
    "en/index.html": "/en" + SEITE,
}
SEITEN = {"was-fehlt-dir/index.html": "kein Rückmeldeformular eingerichtet", "en/was-fehlt-dir/index.html": "No feedback form is set up"}


def lies(pfad: str) -> str:
    return (DIST / pfad).read_text(encoding="utf-8")


@unittest.skipUnless(DIST.is_dir(), "dist/ fehlt, erst bauen")
class Rueckmeldeformular(unittest.TestCase):
    def test_die_seiten_gibt_es_immer(self):
        for seite in SEITEN:
            with self.subTest(seite=seite):
                self.assertTrue((DIST / seite).is_file())

    @unittest.skipUnless(FORMULAR, "FEEDBACK_URL nicht gesetzt")
    def test_mit_adresse_fuehren_die_seiten_zum_formular(self):
        # Mit Widget steht das Formular auf der Seite selbst, ohne führt ein Knopf in der Sprache der Seite hin.
        widget = bool(os.environ.get("FEEDBACK_FORM", "").strip())
        for seite, ohne in SEITEN.items():
            with self.subTest(seite=seite):
                html = lies(seite)
                knopf = f'href="{FORMULAR}?lang={"en" if seite.startswith("en/") else "de"}"'
                if widget:
                    self.assertIn("<leave-word", html)
                    self.assertNotIn(knopf, html)
                else:
                    self.assertIn(knopf, html)
                self.assertNotIn(ohne, html)

    @unittest.skipUnless(FORMULAR, "FEEDBACK_URL nicht gesetzt")
    def test_mit_adresse_verweist_der_footer_auf_die_passende_seite(self):
        for seite, ziel in MIT_FOOTER.items():
            with self.subTest(seite=seite):
                self.assertIn(f'href="{ziel}"', lies(seite))

    @unittest.skipUnless(FORMULAR, "FEEDBACK_URL nicht gesetzt")
    def test_mit_adresse_stehen_die_seiten_in_der_sitemap(self):
        sitemap = lies("sitemap-0.xml")
        for ziel in {SEITE, "/en" + SEITE}:
            with self.subTest(ziel=ziel):
                self.assertIn(f"<loc>https://grundschutz-docs.de{ziel}</loc>", sitemap)

    def test_datenschutz_beschreibt_das_formular_genau_dann_wenn_es_eines_gibt(self):
        for seite, anker in (("datenschutz/index.html", "rueckmeldeformular"), ("en/datenschutz/index.html", "feedback-form")):
            with self.subTest(seite=seite):
                self.assertEqual(f'id="{anker}"' in lies(seite), bool(FORMULAR))

    def test_grenzen_und_neu_verweisen_genau_dann_auf_die_seite(self):
        for seite, ziel in (("grenzen/index.html", SEITE), ("en/grenzen/index.html", "/en" + SEITE),
                            ("neu/index.html", SEITE), ("en/neu/index.html", "/en" + SEITE)):
            with self.subTest(seite=seite):
                # Zweimal: der Verweis im Text kommt zum Footer dazu.
                self.assertEqual(lies(seite).count(f'href="{ziel}"') >= 2, bool(FORMULAR))

    @unittest.skipIf(FORMULAR, "FEEDBACK_URL gesetzt")
    def test_ohne_adresse_gibt_es_keinen_verweis(self):
        for seite, ziel in MIT_FOOTER.items():
            with self.subTest(seite=seite):
                self.assertNotIn(f'href="{ziel}"', lies(seite))

    @unittest.skipIf(FORMULAR, "FEEDBACK_URL gesetzt")
    def test_ohne_adresse_sagen_die_seiten_das_und_stehen_nicht_in_der_sitemap(self):
        sitemap = lies("sitemap-0.xml")
        for seite, text in SEITEN.items():
            with self.subTest(seite=seite):
                html = lies(seite)
                self.assertIn(text, html)
                # Kein Knopf: kein Link, der auf einen externen Formular-Pfad zeigt.
                self.assertIsNone(re.search(r'href="https?://[^"]*/f/', html))
        for ziel in {SEITE, "/en" + SEITE}:
            with self.subTest(ziel=ziel):
                self.assertNotIn(ziel, sitemap)


if __name__ == "__main__":
    unittest.main()

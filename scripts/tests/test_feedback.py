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
        for seite, ohne in SEITEN.items():
            with self.subTest(seite=seite):
                html = lies(seite)
                self.assertIn(f'href="{FORMULAR}"', html)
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

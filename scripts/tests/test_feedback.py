"""Das Rückmeldeformular erscheint genau dann auf der Seite, wenn FEEDBACK_URL gesetzt ist.

Gelesen wird der Build in dist/ (vorher `pnpm build`, mit derselben Umgebung wie dieser Test). Ohne Build
wird der Test übersprungen.

Mit FEEDBACK_URL: die Seite /was-fehlt-dir/ führt zur Adresse des Formulars, der Footer verweist auf die Seite
(deutsch und englisch), und die Seite steht in der Sitemap.
Ohne: weder Footer-Link noch Eintrag in der Sitemap, und die Seite behauptet kein Formular. So zeigt ein Fork
nie auf den Dienst des Original-Betreibers, und eine Seite ohne Formular landet nicht in der Suchmaschine.
"""
import os
import re
import unittest
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent.parent / "dist"
FORMULAR = os.environ.get("FEEDBACK_URL", "").strip()
SEITE = "/was-fehlt-dir/"
LINK = f'href="{SEITE}"'
# Seiten mit dem gemeinsamen Footer: Startseite, eine Katalogseite, eine englische Seite.
MIT_FOOTER = ["index.html", "grundschutzpp/gc/index.html", "en/index.html"]


def lies(pfad: str) -> str:
    return (DIST / pfad).read_text(encoding="utf-8")


@unittest.skipUnless(DIST.is_dir(), "dist/ fehlt, erst bauen")
class Rueckmeldeformular(unittest.TestCase):
    def test_die_seite_gibt_es_immer(self):
        self.assertTrue((DIST / "was-fehlt-dir" / "index.html").is_file())

    @unittest.skipUnless(FORMULAR, "FEEDBACK_URL nicht gesetzt")
    def test_mit_adresse_fuehrt_die_seite_zum_formular(self):
        html = lies("was-fehlt-dir/index.html")
        self.assertIn(f'href="{FORMULAR}"', html)
        self.assertNotIn("kein Rückmeldeformular eingerichtet", html)

    @unittest.skipUnless(FORMULAR, "FEEDBACK_URL nicht gesetzt")
    def test_mit_adresse_verweist_der_footer_auf_die_seite(self):
        for seite in MIT_FOOTER:
            with self.subTest(seite=seite):
                self.assertIn(LINK, lies(seite))

    @unittest.skipUnless(FORMULAR, "FEEDBACK_URL nicht gesetzt")
    def test_mit_adresse_steht_die_seite_in_der_sitemap(self):
        self.assertIn(f"<loc>https://grundschutz-docs.de{SEITE}</loc>", lies("sitemap-0.xml"))

    @unittest.skipIf(FORMULAR, "FEEDBACK_URL gesetzt")
    def test_ohne_adresse_gibt_es_keinen_verweis(self):
        for seite in MIT_FOOTER:
            with self.subTest(seite=seite):
                self.assertNotIn(LINK, lies(seite))

    @unittest.skipIf(FORMULAR, "FEEDBACK_URL gesetzt")
    def test_ohne_adresse_sagt_die_seite_das_und_steht_nicht_in_der_sitemap(self):
        html = lies("was-fehlt-dir/index.html")
        self.assertIn("kein Rückmeldeformular eingerichtet", html)
        # Kein Knopf: kein Link, der auf einen externen Formular-Pfad zeigt.
        self.assertIsNone(re.search(r'href="https?://[^"]*/f/', html))
        self.assertNotIn(SEITE, lies("sitemap-0.xml"))


if __name__ == "__main__":
    unittest.main()

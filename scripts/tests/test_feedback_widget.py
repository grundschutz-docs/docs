"""Das eingebettete Widget (adr/0016, Stufe 1): wo es steht, was es bekommt, dass es die feste Kopie ist.

Gelesen wird der Build in dist/ (vorher `pnpm build`, mit derselben Umgebung wie dieser Test). Ohne Build wird der
Test übersprungen.

Mit FEEDBACK_URL und FEEDBACK_FORM: auf den acht Seiten der Stufe 1 steht genau ein <leave-word> mit der Form-ID und
dem Attribut `server` (die Herkunft des Dienstes, ohne Pfad), das Skript kommt von dieser Seite (nicht vom Dienst) und
ist byteweise die Kopie aus src/vendor/leaveword/. Auf anderen Seiten (Startseite, Katalog) steht es nicht.
Ohne eine der beiden Variablen: auf keiner Seite ein Widget und kein Skript, auch keine Überschrift.
"""
import hashlib
import os
import re
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent.parent
DIST = WURZEL / "dist"
URL = os.environ.get("FEEDBACK_URL", "").strip()
FORM = os.environ.get("FEEDBACK_FORM", "").strip()
AKTIV = bool(URL and FORM)
HERKUNFT = re.match(r"https?://[^/]+", URL).group(0) if URL else ""

MIT_WIDGET = [
    "was-fehlt-dir/index.html",
    "export/index.html",
    "ueber/index.html",
    "aenderungen/index.html",
    "neu/index.html",
    "en/was-fehlt-dir/index.html",
    "en/ueber/index.html",
    "en/neu/index.html",
]
OHNE_WIDGET = ["index.html", "en/index.html", "grundschutzpp/gc/index.html", "grenzen/index.html", "datenschutz/index.html"]
ELEMENT = re.compile(r"<leave-word\b[^>]*>")


def lies(pfad: str) -> str:
    return (DIST / pfad).read_text(encoding="utf-8")


@unittest.skipUnless(DIST.is_dir(), "dist/ fehlt, erst bauen")
class EingebettetesWidget(unittest.TestCase):
    @unittest.skipUnless(AKTIV, "FEEDBACK_URL und FEEDBACK_FORM nicht beide gesetzt")
    def test_die_seiten_der_stufe_1_haben_genau_ein_widget_mit_server(self):
        for seite in MIT_WIDGET:
            with self.subTest(seite=seite):
                elemente = ELEMENT.findall(lies(seite))
                self.assertEqual(len(elemente), 1, elemente)
                self.assertIn(f'form="{FORM}"', elemente[0])
                # Ohne `server` fragt das Widget bei der Herkunft der Kopie nach (404), das Absenden scheitert.
                self.assertIn(f'server="{HERKUNFT}"', elemente[0])

    @unittest.skipUnless(AKTIV, "FEEDBACK_URL und FEEDBACK_FORM nicht beide gesetzt")
    def test_das_skript_kommt_von_dieser_seite_und_ist_die_feste_kopie(self):
        kopie = (WURZEL / "src/vendor/leaveword/widget.js").read_bytes()
        for seite in MIT_WIDGET:
            with self.subTest(seite=seite):
                skripte = re.findall(r'<script[^>]*type="module"[^>]*src="([^"]+)"', lies(seite))
                widget = [s for s in skripte if s.startswith("/_astro/") and s.endswith(".js")]
                # Das Skript des Widgets ist das, dessen Datei die Kopie ist.
                treffer = [s for s in widget if (DIST / s.lstrip("/")).read_bytes() == kopie]
                self.assertEqual(len(treffer), 1, skripte)
                self.assertFalse([s for s in skripte if HERKUNFT in s], "Skript vom Dienst geladen")

    @unittest.skipUnless(AKTIV, "FEEDBACK_URL und FEEDBACK_FORM nicht beide gesetzt")
    def test_auf_anderen_seiten_steht_kein_widget(self):
        for seite in OHNE_WIDGET:
            with self.subTest(seite=seite):
                self.assertEqual(ELEMENT.findall(lies(seite)), [])

    @unittest.skipIf(AKTIV, "beide Variablen gesetzt")
    def test_ohne_eine_der_variablen_gibt_es_nichts(self):
        for seite in MIT_WIDGET + OHNE_WIDGET:
            with self.subTest(seite=seite):
                html = lies(seite)
                self.assertEqual(ELEMENT.findall(html), [])
                self.assertNotIn("rueckmeldung-titel", html)


class FesteKopie(unittest.TestCase):
    """Die Kopie in src/vendor/leaveword/ ist, was VERSION sagt, und trägt ihre Lizenz."""

    ORDNER = WURZEL / "src/vendor/leaveword"
    # SHA-256 des unveränderten Standardtextes der Apache License 2.0 (202 Zeilen, 11 358 Byte).
    LIZENZ_SHA256 = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"

    def test_hash_in_version_stimmt_mit_der_datei_ueberein(self):
        version = (self.ORDNER / "VERSION").read_text(encoding="utf-8")
        erwartet = re.search(r"^sha256 ([0-9a-f]{64})$", version, re.M).group(1)
        ist = hashlib.sha256((self.ORDNER / "widget.js").read_bytes()).hexdigest()
        self.assertEqual(ist, erwartet, "widget.js wurde geändert, ohne VERSION nachzuziehen (oder umgekehrt)")

    def test_die_kopie_traegt_den_lizenzhinweis_in_der_ersten_zeile(self):
        erste = (self.ORDNER / "widget.js").read_text(encoding="utf-8").split("\n", 1)[0]
        self.assertTrue(erste.startswith("/*! leaveword widget, Copyright"), erste[:80])
        self.assertIn("Apache License 2.0", erste)

    def test_lizenz_und_notice_liegen_daneben(self):
        lizenz = (self.ORDNER / "LICENSE").read_bytes()
        self.assertEqual(hashlib.sha256(lizenz).hexdigest(), self.LIZENZ_SHA256)
        notice = (self.ORDNER / "NOTICE").read_text(encoding="utf-8")
        self.assertIn("Apache License, Version 2.0", notice)
        self.assertIn("Copyright", notice)


if __name__ == "__main__":
    unittest.main()

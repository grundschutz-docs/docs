"""security.txt (RFC 9116): Pflichtfelder, Ablaufdatum, Adressen.

Die Datei public/.well-known/security.txt sagt, wohin man eine Sicherheitsluecke meldet. Der Katalog nennt das
in DET.5.9 ("Externe Schwachstellenmeldungen"). RFC 9116 verlangt ein Ablaufdatum (Expires), damit niemand einer
veralteten Datei traut; es soll weniger als ein Jahr in der Zukunft liegen.

Der Test faellt nur aus, wenn die Datei abgelaufen ist oder in weniger als 14 Tagen ablaeuft: das ist die Erinnerung,
sie zu erneuern. Bis dahin gibt er nur eine Warnung aus, damit ein Ablaufdatum keine unbeteiligten Aenderungen blockiert.
Liest ausserdem dist/, wenn vorhanden (sonst uebersprungen): Astro muss den Ordner .well-known mitkopieren.
"""
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
QUELLE = ROOT / "public" / ".well-known" / "security.txt"
DIST = ROOT / "dist" / ".well-known" / "security.txt"
HEUTE = datetime.now(timezone.utc)


def felder(text):
    """Feldname (kleingeschrieben) -> Liste der Werte; Kommentarzeilen werden ignoriert."""
    out = {}
    for zeile in text.splitlines():
        if not zeile.strip() or zeile.lstrip().startswith("#"):
            continue
        name, _, wert = zeile.partition(":")
        out.setdefault(name.strip().lower(), []).append(wert.strip())
    return out


def ablauf(text):
    wert = felder(text)["expires"][0]
    return datetime.fromisoformat(wert.replace("Z", "+00:00"))


class SecurityTxt(unittest.TestCase):
    def test_pflichtfelder_sind_da(self):
        f = felder(QUELLE.read_text(encoding="utf-8"))
        self.assertEqual(len(f.get("expires", [])), 1, "Expires muss genau einmal vorkommen")
        self.assertGreaterEqual(len(f.get("contact", [])), 1, "mindestens ein Contact")

    def test_contact_ist_eine_adresse_aber_keine_persoenliche_mail(self):
        # Die Trennung von Projekt und Person (Git-Identitaet) gilt auch hier: nur der Meldeweg von GitHub.
        for c in felder(QUELLE.read_text(encoding="utf-8"))["contact"]:
            self.assertTrue(c.startswith("https://"), c)
            self.assertNotIn("@", c, "keine Mailadresse in der security.txt")

    def test_canonical_und_policy(self):
        f = felder(QUELLE.read_text(encoding="utf-8"))
        self.assertEqual(f["canonical"], ["https://grundschutz-docs.de/.well-known/security.txt"])
        self.assertTrue(f["policy"][0].startswith("https://github.com/grundschutz-docs/docs/"))
        self.assertTrue((ROOT / "SECURITY.md").is_file(), "die Policy zeigt auf SECURITY.md, die es geben muss")

    def test_expires_ist_utc_und_weniger_als_ein_jahr_voraus(self):
        text = QUELLE.read_text(encoding="utf-8")
        self.assertRegex(felder(text)["expires"][0], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")
        self.assertLess(ablauf(text) - HEUTE, timedelta(days=366), "RFC 9116: weniger als ein Jahr in der Zukunft")

    def test_nicht_abgelaufen_und_nicht_kurz_davor(self):
        rest = ablauf(QUELLE.read_text(encoding="utf-8")) - HEUTE
        if rest < timedelta(days=60):
            print(f"WARNUNG: security.txt laeuft in {rest.days} Tagen ab, Expires erneuern.", file=sys.stderr)
        self.assertGreater(rest, timedelta(days=14), f"security.txt laeuft in {rest.days} Tagen ab: Expires erneuern")

    def test_gegenprobe_die_pruefung_erkennt_abgelaufen(self):
        abgelaufen = "Contact: https://example.org/x\nExpires: 2020-01-01T00:00:00Z\n"
        self.assertLess(ablauf(abgelaufen) - HEUTE, timedelta(days=14))
        self.assertEqual(felder("# nur ein Kommentar\n"), {})

    @unittest.skipUnless(DIST.parent.parent.is_dir(), "kein Build in dist/")
    def test_astro_kopiert_die_datei_in_den_build(self):
        self.assertTrue(DIST.is_file(), "dist/.well-known/security.txt fehlt: wurde der Ordner nicht mitkopiert?")
        self.assertEqual(DIST.read_text(encoding="utf-8"), QUELLE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

"""Das Beispiel im Hero der Startseite fuehrt zu einer Anforderung, die es gibt.

Die Karte "Auf dieser Seite" (CatalogPreview.astro) ist ein Link auf /grundschutzpp/<praktik>/#<ID>. Der
Pfad wird aus der ID gebildet, die der Generator in landing.json schreibt. Den Link prueft der
starlight-links-validator NICHT: er liest nur Links im Seiteninhalt, nicht im Hero (am 2026-12-11 mit
einem absichtlich falschen Anker getestet, der Build blieb gruen). Dieser Test liest darum das gebaute
HTML und prueft, dass die Zielseite da ist und den Anker traegt. Die 404-Seite zeigt dieselbe Karte mit
erfundenem Inhalt (ERR.1.1) und darf keinen Link haben.

Liest dist/, ohne Build wird uebersprungen (wie die anderen Tests, die dist/ brauchen).
"""
import html
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DIST = ROOT / "dist"
UPSTREAM = json.loads((ROOT / "src" / "data" / "upstream.json").read_text(encoding="utf-8"))


def link_der_karte(html):
    m = re.search(r'<a class="ctrl-link" href="([^"]+)"', html)
    return m.group(1) if m else None


def ziel_ist_in_ordnung(href):
    """True, wenn die Seite zum Pfad gebaut ist und den Anker (id) enthaelt."""
    pfad, _, anker = href.partition("#")
    seite = DIST / pfad.strip("/") / "index.html"
    if not seite.is_file() or not anker:
        return False
    return f'id="{anker}"' in seite.read_text(encoding="utf-8")


def text_des_auszugs(seite):
    """Der Text der Karte "Auszug aus dem Katalog" (rohes JSON), ohne Markup."""
    m = re.search(r'<figure class="pane pane-raw[^"]*"[^>]*>.*?<code[^>]*>(.*?)</code>', seite, re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", m.group(1))) if m else ""


def werte_der_karte(seite):
    """Was die Karte "Auf dieser Seite" zeigt: Kennung, Titel, Pillen, Satz."""
    m = re.search(r'<figure class="pane pane-read[^"]*".*?</figure>', seite, re.S)
    karte = m.group(0)
    def feld(muster):
        return html.unescape(re.search(muster, karte, re.S).group(1)).strip()
    roh = re.search(r'<p class="ctrl-title"[^>]*>(.*?)</p>', karte, re.S).group(1)
    roh = re.sub(r'<span class="sr-only"[^>]*>.*?</span>', "", roh, flags=re.S)  # Text nur fuer Screenreader
    titel = html.unescape(re.sub(r"<[^>]+>", "", roh)).strip()
    pillen = [html.unescape(x) for x in re.findall(r'<span class="ctrl-pill[^"]*"[^>]*>(.*?)</span>', karte)]
    return {
        "id": feld(r'<p class="ctrl-id"[^>]*>(.*?)</p>'),
        "titel": titel,
        "pflicht": pillen[0],
        "stufe": pillen[1].removeprefix("Stufe "),
        "aufwand": pillen[2].removeprefix("Aufwand "),
        "satz": feld(r"<blockquote[^>]*>(.*?)</blockquote>"),
    }


def fehlende_werte(auszug, werte):
    """Welche Werte der Karte kommen im Auszug nicht vor? (leere Liste = alles nachvollziehbar)"""
    return sorted(name for name, wert in werte.items() if wert not in auszug)


@unittest.skipUnless((DIST / "index.html").is_file(), "kein Build in dist/")
class StartseiteBeispiellink(unittest.TestCase):
    def test_startseite_hat_einen_link_und_das_ziel_gibt_es(self):
        href = link_der_karte((DIST / "index.html").read_text(encoding="utf-8"))
        self.assertIsNotNone(href, "kein Link an der Beispielkarte")  # sonst waere der Test trivial gruen
        self.assertTrue(ziel_ist_in_ordnung(href), f"Ziel fehlt oder ohne Anker: {href}")

    def test_gegenprobe_der_pruefung(self):
        # Die Pruefung selbst muss ein kaputtes Ziel erkennen, sonst sagt "gruen" nichts.
        self.assertFalse(ziel_ist_in_ordnung("/grundschutzpp/not/#NOT.4.10-gibt-es-nicht"))
        self.assertFalse(ziel_ist_in_ordnung("/grundschutzpp/gibt-es-nicht/#NOT.4.10"))
        self.assertFalse(ziel_ist_in_ordnung("/grundschutzpp/not/"))

    def test_jeder_wert_der_karte_steht_im_auszug(self):
        # Der Auszug soll zeigen, woraus die Karte besteht. Frueher brach er nach 20 Zeilen ab, bevor Stufe,
        # Aufwand, Pflichtgrad und Satz kamen: die "Verwandlung" liess sich nicht nachvollziehen.
        seite = (DIST / "index.html").read_text(encoding="utf-8")
        auszug, werte = text_des_auszugs(seite), werte_der_karte(seite)
        self.assertGreater(len(auszug), 100, "Auszug nicht gefunden")
        self.assertEqual(len(werte), 6)
        self.assertEqual(fehlende_werte(auszug, werte), [])

    def test_gegenprobe_fehlende_werte_werden_erkannt(self):
        werte = {"id": "NOT.4.10", "satz": "Notfallplanung SOLLTE etwas"}
        self.assertEqual(fehlende_werte('"id": "NOT.4.10"', werte), ["satz"])
        self.assertEqual(fehlende_werte("", werte), ["id", "satz"])

    def test_quelle_zeigt_auf_den_festen_stand_im_bsi_repo(self):
        seite = (DIST / "index.html").read_text(encoding="utf-8")
        erwartet = f"https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek/tree/{UPSTREAM['bsi_commit']}/control_layer/Grundschutz++"
        m = re.search(r'<p class="pane-quelle"[^>]*>\s*<a href="([^"]+)"', seite)
        self.assertIsNotNone(m, "kein Quellen-Link unter dem Auszug")
        self.assertEqual(html.unescape(m.group(1)), erwartet)
        self.assertRegex(UPSTREAM["bsi_commit"], r"^[0-9a-f]{40}$", "kein fester Commit: der Link wuerde wandern")

    def test_404_hat_keinen_link(self):
        for datei in (DIST / "404.html", DIST / "en" / "404.html"):
            if datei.is_file():
                text = datei.read_text(encoding="utf-8")
                self.assertNotIn('class="ctrl-link"', text, f"{datei.name}: erfundenes Beispiel darf nicht verlinkt sein")
                self.assertNotIn("pane-quelle", text, f"{datei.name}: erfundener Auszug darf keine BSI-Quelle nennen")


if __name__ == "__main__":
    unittest.main()

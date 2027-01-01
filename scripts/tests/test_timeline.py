"""Der Banner zeigt an jedem Tag eine echte Phase, nicht den Auffang-Eintrag "Übergangszeit".

TIMELINE (scripts/generate_docs.py) hat einen offenen Eintrag "Übergangszeit" (kein Ende), der
nur dazu da ist, dass der Banner nie leer ist. Fehlt für einen Zeitraum eine eigene Phase, springt
der Banner auf diesen Eintrag und sagt "Grundschutz++ ist in der Übergangszeit": für den BSI die
mehrjährige Weiternutzung des alten IT-Grundschutzes, keine Projektphase von Grundschutz++.
Das passierte nach dem Ende der it-sa-Phase (29.10.2026) bis zum 31.12.2026: zwei Monate, in denen
jeder Lauf des Generators ein anderes status.json schrieb als im Repository stand, und
generated.yml rot wurde.

Der Test geht jeden Tag von Projektbeginn bis Ende 2027 durch. Danach ist "Übergangszeit" gewollt.
"""
import importlib.util
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
AUFFANG = "Übergangszeit"
ERSTER_TAG, LETZTER_TAG = date(2026, 4, 1), date(2027, 12, 31)


def lade_generator():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("generate_docs", ROOT / "scripts" / "generate_docs.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class BannerPhase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = lade_generator()

    def test_jeder_tag_hat_eine_echte_phase(self):
        luecken, tag = [], ERSTER_TAG
        while tag <= LETZTER_TAG:
            phase = self.g.banner_phase(tag)
            if phase is None or phase[2] == AUFFANG:
                luecken.append(tag)
            tag += timedelta(days=1)
        # Gegenprobe: die Auswahl funktioniert, sie liefert fuer die meisten Tage eine Phase
        self.assertLess(len(luecken), (LETZTER_TAG - ERSTER_TAG).days)
        beschreibung = f"{luecken[0]} bis {luecken[-1]} ({len(luecken)} Tage)" if luecken else ""
        self.assertEqual(luecken, [], f"Banner springt auf '{AUFFANG}' oder bleibt leer: {beschreibung}")

    def test_early_adopter_erst_wenn_das_erste_quartal_vorbei_ist(self):
        # Das BSI nennt fuer den Beginn nur "1. Quartal 2027". Der Banner darf die Phase nicht vorher ausrufen.
        self.assertNotEqual(self.g.banner_phase(date(2027, 1, 1))[2], "Early-Adopter-Phase")
        self.assertNotEqual(self.g.banner_phase(date(2027, 3, 31))[2], "Early-Adopter-Phase")
        self.assertEqual(self.g.banner_phase(date(2027, 4, 1))[2], "Early-Adopter-Phase")
        # Auch die Zeitleiste darf sie vorher nicht als "läuft" zeigen (render_timeline nimmt den Beginn).
        beginn = next(e[0] for e in self.g.TIMELINE if e[2] == "Early-Adopter-Phase")
        self.assertGreaterEqual(beginn, date(2027, 4, 1))

    def test_wechselliste_fuer_den_browser_stimmt_an_jedem_tag(self):
        # Banner.astro nimmt den letzten Eintrag, dessen "ab" erreicht ist. Das muss an jedem Tag dasselbe
        # ergeben wie banner_phase().
        wechsel = self.g.banner_wechsel()
        tag = ERSTER_TAG
        while tag <= date(2032, 1, 31):
            gewaehlt = [w for w in wechsel if w["ab"] <= tag.isoformat()][-1]
            erwartet = {"ab": gewaehlt["ab"], **self.g.banner_felder(self.g.banner_phase(tag))}
            self.assertEqual(gewaehlt, erwartet, tag)
            tag += timedelta(days=1)

    def test_nach_2027_bleibt_der_auffang_eintrag(self):
        # Die Gegenseite: ab 2028 ist der Auffang-Eintrag gewollt, und er traegt weiter ein "Ende nicht festgelegt".
        phase = self.g.banner_phase(date(2028, 6, 1))
        self.assertIsNotNone(phase)
        self.assertEqual(phase[2], AUFFANG)

    def test_meilenstein_ohne_datum_steht_in_der_zeitleiste_aber_nie_im_banner(self):
        # Der BSI-Meilensteinplan nennt "2027 ff.: Internationalisierung des GS++, Integration anderer
        # Managementsysteme" ohne Datum. Er steht mit der Angabe des BSI in der Zeitleiste und ist nie eine
        # Banner-Phase: das BSI nennt weder Beginn noch Ende.
        eintraege = [e for e in self.g.TIMELINE if "Internationalisierung" in e[2]]
        self.assertEqual(len(eintraege), 1)
        eintrag = eintraege[0]
        self.assertEqual(eintrag[6], "2027 ff.")
        self.assertFalse(eintrag[7], "kein Banner-Eintrag")
        tag = ERSTER_TAG
        while tag <= date(2031, 12, 31):
            self.assertIsNot(self.g.banner_phase(tag), eintrag)
            tag += timedelta(days=30)

    def test_meilenstein_ohne_datum_steht_nie_als_laeuft(self):
        # Bis 2027-01-01 war der Platzhalter-Tag im Generator zugleich der Tag, an dem die Zeitleiste "läuft" zeigte.
        self.assertLessEqual(self.g.OHNE_BSI_DATUM, {e[6] for e in self.g.TIMELINE}, "Eintrag umbenannt?")
        for lang, wort in (("de", "Internationalisierung"), ("en", "Internationalisation")):
            tag = date(2026, 12, 31)
            while tag <= date(2031, 12, 31):
                zeile = [z for z in self.g.render_timeline(lang, tag).splitlines() if wort in z]
                self.assertEqual(len(zeile), 1, (lang, tag))
                self.assertNotIn("data-current", zeile[0], (lang, tag))
                self.assertNotIn("status-badge", zeile[0], (lang, tag))
                tag += timedelta(days=1)
        # Gegenseite: mit Datum des BSI bleibt die Anzeige.
        zeile = next(z for z in self.g.render_timeline("de", date(2027, 1, 1)).splitlines() if "<strong>Zertifizierbar<" in z)
        self.assertIn("status-badge", zeile)


if __name__ == "__main__":
    unittest.main()

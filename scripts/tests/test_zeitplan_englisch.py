"""Die englische Zeitplan-Seite sagt dasselbe wie die deutsche und ist wirklich englisch.

Beide Seiten kommen aus TIMELINE (scripts/generate_docs.py). Eine Uebersetzung kann trotzdem still
unvollstaendig bleiben: ein Eintrag behaelt den kurzen Satz, der nur fuer die Status-Leiste gedacht war,
eine Zeitangabe bleibt deutsch ("ab 01.01.2027"), oder ein neuer Eintrag hat keine englische Anzeige.
Der Test prueft das am erzeugten HTML der Zeitleiste und an den Quellen, ohne Build.
"""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
# Satzende: Punkt, Frage- oder Ausrufezeichen, danach Leerraum und ein Grossbuchstabe, Anfuehrungszeichen oder
# ein Tag (Datumspunkte wie "26.02.2027" zaehlen nicht, dort folgt eine Ziffer).
SATZENDE = re.compile(r"[.!?](?=\s+[A-ZÄÖÜ„“\"<]|$)")
# Deutsche Ordnungszahl vor Monat oder "Quartal" ("im 1. Quartal", "am 1. Januar"): kein Satzende.
ORDINAL = re.compile(r"\b(\d{1,2})\. (?=Quartal|Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)")
DEUTSCH = ("läuft", "Quartal", "mehrjährig", "Ende Januar", "ab 0", "ff.", "Das BSI hat", "Die ")


def lade_generator():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("generate_docs", ROOT / "scripts" / "generate_docs.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def eintraege(html):
    return re.findall(r"<li( data-current=\"true\")?>(.*?)</li>", html, flags=re.S)


class ZeitplanEnglisch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = lade_generator()
        cls.de = cls.g.render_timeline("de")
        cls.en = cls.g.render_timeline("en")

    def test_jeder_range_text_hat_eine_englische_form_und_keine_ist_uebrig(self):
        gebraucht = {e[6] for e in self.g.TIMELINE if e[6]}
        self.assertEqual(sorted(gebraucht - set(self.g.RANGE_TEXT_EN)), [], "range_text ohne englische Form")
        self.assertEqual(sorted(set(self.g.RANGE_TEXT_EN) - gebraucht), [], "englische Form ohne range_text (verwaist)")

    def test_gleiche_eintraege_gleiche_laufend_markierung(self):
        de, en = eintraege(self.de), eintraege(self.en)
        self.assertEqual(len(de), len(self.g.TIMELINE))
        self.assertEqual(len(en), len(de))
        self.assertEqual([m for m, _ in en], [m for m, _ in de], "andere Eintraege laufen als auf der deutschen Seite")

    def test_kein_deutsch_in_der_englischen_zeitleiste(self):
        text = re.sub(r"<[^>]+>", " ", self.en)
        self.assertEqual(re.findall(r"[äöüÄÖÜß]", text), [], "Umlaut: deutscher Text geblieben")
        gefunden = [w for w in DEUTSCH if w in text]
        self.assertEqual(gefunden, [], "deutsches Wort in der englischen Zeitleiste")

    def test_jeder_englische_text_ist_so_vollstaendig_wie_der_deutsche(self):
        # Gleich viele Saetze je Eintrag: ein beim Uebersetzen liegengebliebener Kurzsatz faellt auf.
        for eintrag in self.g.TIMELINE:
            start, label_de, detail_de, detail_en = eintrag[0], eintrag[2], eintrag[3], eintrag[5]
            sd, se = len(SATZENDE.findall(ORDINAL.sub(r'\1 ', detail_de))), len(SATZENDE.findall(detail_en))
            self.assertEqual(se, sd, f"{label_de} ({start}): {sd} Saetze deutsch, {se} englisch")
            self.assertTrue(detail_en.rstrip().endswith((".", ")")), f"{label_de}: englischer Text ohne Satzende")

    def test_erster_satz_der_status_leiste_bleibt_englisch_und_nicht_leer(self):
        for eintrag in self.g.TIMELINE:
            if eintrag[7]:
                satz = self.g.first_sentence(eintrag[5])
                self.assertTrue(satz and satz[0].isupper(), f"{eintrag[2]}: Leistentext '{satz}'")

    def test_englische_datumsformen(self):
        from datetime import date

        f, g = self.g.format_range_en, self.g
        self.assertEqual(f(date(2026, 4, 1), date(2026, 8, 31)), "Apr 2026 – Aug 2026")
        self.assertEqual(f(date(2026, 10, 27), date(2026, 10, 29)), "27–29 Oct 2026")
        self.assertEqual(f(date(2031, 11, 30), date(2031, 11, 30)), "30 Nov 2031")
        self.assertEqual(f(date(2027, 1, 1), None), "from Jan 2027")
        self.assertEqual(g.datum_en("24.12.2026"), "24 December 2026")

    def test_glossar_passt_zu_beiden_seiten(self):
        # Jeder deutsche Begriff (Klammer und Schrägstrich aufgelöst) steht auf der deutschen Seite, jeder englische
        # auf der englischen Zeitleiste: die Tabelle kann nicht von den Texten abweichen.
        de_text = re.sub(r"<[^>]+>", " ", self.de).lower()
        en_text = re.sub(r"<[^>]+>", " ", self.en).lower()
        for de, en in self.g.GLOSSAR_EN:
            for wort in re.split(r" / | \(", de.replace(")", "")):
                stamm = wort.replace("GS++-", "").lower()
                self.assertIn(stamm, de_text, f"deutscher Begriff nicht auf der deutschen Seite: {wort}")
            for wort in en.split(" / "):
                self.assertIn(wort.lower(), en_text, f"englischer Begriff nicht auf der englischen Seite: {wort}")

    def test_glossar_steht_auf_der_erzeugten_seite(self):
        seite = (ROOT / "src" / "content" / "docs" / "en" / "grundschutzpp" / "zeitplan.mdx").read_text(encoding="utf-8")
        self.assertIn("## Terms used on this page", seite)
        for de, en in self.g.GLOSSAR_EN:
            self.assertIn(f"| {de} | {en} |", seite)

    def test_erzeugte_seite_nennt_die_uebersetzung_und_das_original(self):
        seite = (ROOT / "src" / "content" / "docs" / "en" / "grundschutzpp" / "zeitplan.mdx").read_text(encoding="utf-8")
        self.assertIn("This page is our translation", seite)
        self.assertIn("](/grundschutzpp/zeitplan/)", seite)  # Verweis auf die deutsche Seite
        self.assertIn(self.g.BSI_MEILENSTEINE_URL, seite)
        self.assertIn(self.g.datum_en(self.g.BSI_MEILENSTEINE_STAND), seite)
        self.assertEqual(seite.count('<ul class="status-timeline">'), 1)


if __name__ == "__main__":
    unittest.main()

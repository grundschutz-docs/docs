"""Keine Steuer- und Richtungszeichen in den Dateien fuer Werkzeuge und im Aenderungsprotokoll (check_zeichen()).

Wer die Katalogdatei liest, zeigt die Texte oft in einer Konsole oder einem Editor an. Ein Steuerzeichen (zum
Beispiel ESC, das Konsolen als Befehl deuten) oder ein Richtungszeichen (Text erscheint anders, als er ist) in einem
BSI-Text wuerde still an alle Werkzeuge weitergehen, die die Datei lesen.
"""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
spec = importlib.util.spec_from_file_location("generate_docs", ROOT / "scripts" / "generate_docs.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


class Zeichen(unittest.TestCase):
    def test_echte_dateien_sind_sauber(self):
        for name in g.ZEICHEN_DATEIEN:
            self.assertEqual(g.unsichere_zeichen(json.loads((ROOT / "public" / "downloads" / name).read_text(encoding="utf-8"))), [], name)
        self.assertEqual(g.unsichere_zeichen(json.loads((ROOT / "src" / "data" / "changelog.json").read_text(encoding="utf-8"))), [])

    def test_jede_art_wird_gefunden_mit_pfad(self):
        for zeichen in ["\x1b", "\x00", "\t", "\r", "\x7f", "‮", "⁦", "‏", "؜"]:
            with self.subTest(hex(ord(zeichen))):
                funde = g.unsichere_zeichen({"anforderungen": [{"titel": "a" + zeichen + "b"}]})
                self.assertEqual(funde, [f"$.anforderungen[0].titel: U+{ord(zeichen):04X} an Stelle 1"])

    def test_auch_in_schluesseln(self):
        self.assertEqual(len(g.unsichere_zeichen({"a‮b": 1})), 1)

    def test_zeilenumbruch_und_umlaute_sind_erlaubt(self):
        self.assertEqual(g.unsichere_zeichen({"t": "Zeile 1\nZeile 2 mit Ä, ß, „Anführung“ und – Strich"}), [])

    def test_check_bricht_ab(self):
        ziel = g.EXPORT_OUT_DIR / g.ZEICHEN_DATEIEN[0]
        alt = ziel.read_bytes()
        try:
            daten = json.loads(alt)
            daten["anforderungen"][0]["titel"] += "‮"
            ziel.write_text(json.dumps(daten, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(SystemExit) as fehler:
                g.check_zeichen()
            self.assertIn("U+202E", str(fehler.exception))
        finally:
            ziel.write_bytes(alt)


if __name__ == "__main__":
    unittest.main()

"""Der Waechter fuer den BSI-Meilensteinplan erkennt Aenderungen und meldet eine unlesbare Seite.

Das Test-HTML bildet den Aufbau der BSI-Seite vom 2026-12-10 nach (Anker, Tabelle, Datum und Titel
als Absaetze in der ersten Zelle) mit erfundenem Text.
"""
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import check_bsi_milestones as w  # noqa: E402


def seite(termine, anker=w.ANKER):
    zeilen = "".join(
        f"<tr><td><p><strong>{d}</strong></p>\n<p>Titel {i}</p>\n</td><td>Text <abbr>{i}</abbr></td></tr>"
        for i, d in enumerate(termine)
    )
    return (
        '<table><tr><td>andere Tabelle davor</td></tr></table>'
        f'<h2><a id="{anker}"></a> Meilensteinplan (Stand Oktober 2026)</h2><p>Einleitung</p>'
        f"<table><tbody>{zeilen}</tbody></table><table><tr><td>danach</td></tr></table>"
    )


TERMINE = [f"{n}. Januar 2027" for n in range(1, 10)]


class Waechter(unittest.TestCase):
    def test_liest_ueberschrift_und_zeilen(self):
        plan = w.lies_plan(seite(TERMINE))
        self.assertEqual(plan["ueberschrift"], "Meilensteinplan (Stand Oktober 2026)")
        self.assertEqual(len(plan["zeilen"]), 9)
        self.assertEqual(plan["zeilen"][0], "1. Januar 2027 | Titel 0 | Text 0")

    def test_gleicher_plan_ist_unveraendert_ein_verschobener_termin_nicht(self):
        alt = w.lies_plan(seite(TERMINE))
        self.assertEqual(w.unterschied(alt, w.lies_plan(seite(TERMINE))), [])
        verschoben = ["Mitte Februar 2027", *TERMINE[1:]]
        zeilen = w.unterschied(alt, w.lies_plan(seite(verschoben)))
        self.assertIn("+Mitte Februar 2027 | Titel 0 | Text 0", zeilen)

    def test_umgebaute_seite_ist_ein_fehler_und_kein_unveraendert(self):
        for html in (seite(TERMINE, anker="plan"), seite(TERMINE[:3]), "<html>gesperrt</html>"):
            with self.assertRaises(ValueError):
                w.lies_plan(html)


    def test_jeder_fehler_ist_2_und_nie_geaendert(self):
        import http.client
        from unittest import mock

        for fehler in (http.client.IncompleteRead(b""), OSError("weg"), RuntimeError("unerwartet")):
            with mock.patch.object(w, "hole", side_effect=fehler), mock.patch("sys.stderr"):
                self.assertEqual(w.main([]), 2, type(fehler).__name__)
        with mock.patch.object(w, "hole", return_value=seite(TERMINE)), mock.patch("sys.stderr"):
            with mock.patch.object(w.json, "loads", side_effect=ValueError("kaputter Stand")):
                self.assertEqual(w.main([]), 2)


if __name__ == "__main__":
    unittest.main()

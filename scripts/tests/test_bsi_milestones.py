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


# --- Umfeld: Seiten, Downloads, Datum (Fall 2026-12-14: Tabelle unveraendert, neuer Link) ---

WURZEL = "https://bsi.example/Grundschutz-Plus-Plus/start_node.html"
BASIS_D = "https://bsi.example/Grundschutz-Plus-Plus/"
DL = "https://bsi.example/SharedDocs/Downloads/Grundschutz_PlusPlus/"


def wurzel(*links):
    anker = "".join(f'<a href="{h}">{t}</a>' for h, t in links)
    return seite(TERMINE) + f"<h1>Navigation und Service</h1><h1>Start</h1>{anker}<h1>Fußbereich</h1>"


def unterseite(titel, datum="", pdf=""):
    d = f"<p>Datum {datum}</p>" if datum else ""
    p = f'<a href="{pdf}">PDF herunterladen</a>' if pdf else ""
    return f"<h1>Navigation und Service</h1><h1>{titel}</h1>{d}{p}<h1>Fußbereich</h1>"


def umfeld(seiten):
    """lies_alles gegen erfundene Seiten; jede Adresse, die nicht in seiten steht, ist ein Fehler."""
    def laden(url):
        return seiten[url]
    return w.lies_alles(seiten[WURZEL], WURZEL, laden)


def lage(pdf_v="3", datum="14.12.2026", extra=()):
    seiten = {
        WURZEL: wurzel((BASIS_D + "schulung_node.html", "Schulungskonzept"), *extra),
        BASIS_D + "schulung_node.html": unterseite("Schulung", pdf="") + f'<a href="{DL}konzept.html?nn=99">Konzept</a>',
        DL + "konzept.html": unterseite("Konzept", datum, f"{DL}konzept.pdf?__blob=publicationFile&amp;v={pdf_v}"),
    }
    return seiten


class Umfeld(unittest.TestCase):
    def test_liest_seiten_titel_datum_und_dateien(self):
        plan = umfeld(lage())
        self.assertEqual(len(plan["seiten"]), 3)
        konzept = plan["seiten"][DL + "konzept.html"]
        self.assertEqual((konzept["titel"], konzept["datum"]), ("Konzept", "14.12.2026"))
        self.assertEqual(konzept["dateien"], [DL + "konzept.pdf?v=3"])

    def test_ein_neuer_link_bei_gleicher_tabelle_wird_gemeldet(self):
        alt = umfeld(lage())
        seiten = lage(extra=[(BASIS_D + "beispiel_node.html", "Anwendungsbeispiel BDIT")])
        seiten[BASIS_D + "beispiel_node.html"] = unterseite("Anwendungsbeispiel", "20.01.2027", f"{DL}bdit.pdf?v=1")
        neu = umfeld(seiten)
        self.assertEqual(alt["zeilen"], neu["zeilen"])  # die Tabelle ist gleich geblieben
        zeilen = w.unterschied(alt, neu)
        self.assertTrue(any("Link: Anwendungsbeispiel BDIT" in z and z.startswith("+") for z in zeilen), zeilen)
        self.assertTrue(any("Titel: Anwendungsbeispiel" in z and z.startswith("+") for z in zeilen), zeilen)

    def test_ersetztes_pdf_und_geaendertes_datum_werden_gemeldet(self):
        alt = umfeld(lage(pdf_v="3"))
        self.assertEqual(w.unterschied(alt, umfeld(lage(pdf_v="3"))), [])
        zeilen = w.unterschied(alt, umfeld(lage(pdf_v="4", datum="21.12.2026")))
        self.assertIn("+  Datei: " + DL + "konzept.pdf?v=4", zeilen)
        self.assertIn("-  Datum: 14.12.2026", zeilen)

    def test_entfernter_link_wird_gemeldet(self):
        mit = lage(extra=[(BASIS_D + "zweite_node.html", "Zweite")])
        mit[BASIS_D + "zweite_node.html"] = unterseite("Zweite")
        zeilen = w.unterschied(umfeld(mit), umfeld(lage()))
        self.assertTrue(any(z.startswith("-SEITE") and "zweite_node" in z for z in zeilen), zeilen)

    def test_fremde_und_nur_navigationslinks_zaehlen_nicht(self):
        fremd = [("https://bsi.example/Anderes/x.html", "Fremd"), ("#content", "Inhalt"),
                 (BASIS_D + "start_node.html#nav", "Menue"), ("https://bsi.example/dok/grundschutz-plus-plus", "kurz")]
        self.assertEqual(umfeld(lage(extra=fremd))["seiten"].keys(), umfeld(lage())["seiten"].keys())

    def test_nn_im_link_aendert_die_adresse_nicht(self):
        self.assertEqual(w.normal(f"{DL}a.html?nn=1#x", WURZEL), w.normal(f"{DL}a.html?nn=2", WURZEL))

    def test_nur_die_startseite_oder_zu_viele_seiten_sind_ein_fehler(self):
        with self.assertRaises(ValueError):
            umfeld({WURZEL: wurzel()})
        viele = {WURZEL: wurzel(*[(f"{BASIS_D}s{i}_node.html", f"S{i}") for i in range(w.MAX_SEITEN + 1)])}
        viele.update({f"{BASIS_D}s{i}_node.html": unterseite(f"S{i}") for i in range(w.MAX_SEITEN + 1)})
        with self.assertRaises(ValueError):
            umfeld(viele)

    def test_ein_alter_stand_ohne_seiten_zeigt_alle_als_neu(self):
        alt = w.lies_plan(seite(TERMINE))
        zeilen = w.unterschied(alt, umfeld(lage()))
        self.assertTrue(any(z.startswith("+SEITE") for z in zeilen))

    def test_unlesbare_unterseite_ist_2(self):
        from unittest import mock

        with mock.patch.object(w, "hole", side_effect=[wurzel((BASIS_D + "a_node.html", "A")), OSError("weg")]), \
                mock.patch("sys.stderr"):
            self.assertEqual(w.main([]), 2)


if __name__ == "__main__":
    unittest.main()

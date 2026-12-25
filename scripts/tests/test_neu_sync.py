"""Die deutsche und die englische Fassung von "Neu & nützlich" bleiben im Gleichschritt.

Wer nur eine Fassung pflegt, lässt die andere still veralten. Der Test liest beide Quelltexte (kein Build nötig)
und vergleicht, was sich nicht übersetzen lässt:

- die Daten der Einträge, in derselben Reihenfolge und neueste zuerst,
- die Gliederung (Zahl der Überschriften je Ebene),
- die Ziele der internen Links (ohne Sprachpräfix und Anker, also /daten/rag/ und /en/daten/rag/ zählen als dasselbe),
- je Eintrag die Zahl der Meldungen und die Link-Ziele, je Abschnitt die Zahl der Aufzählungspunkte (seit 2026-12-19:
  eine fehlende Meldung ohne Link oder ein Link im falschen Eintrag fiel vorher nicht auf).

Wortlaut und Übersetzung prüft er nicht.
"""
import re
import unittest
from datetime import date
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent.parent / "src" / "content" / "docs"
DE = DOCS / "neu.mdx"
EN = DOCS / "en" / "neu.mdx"

MONATE = {
    "Januar": 1, "Februar": 2, "März": 3, "April": 4, "Mai": 5, "Juni": 6, "Juli": 7, "August": 8,
    "September": 9, "Oktober": 10, "November": 11, "Dezember": 12,
    "January": 1, "February": 2, "March": 3, "May": 5, "June": 6, "July": 7, "October": 10, "December": 12,
}
# "**6. Dezember 2026**" (deutsch) und "**6 December 2026**" (englisch) stehen allein am Zeilenanfang; darunter je Meldung ein Aufzählungspunkt.
EINTRAG = re.compile(r"^\*\*(\d{1,2})\.? ([A-Za-zä]+) (\d{4})\*\*\\?$", re.MULTILINE)
UEBERSCHRIFT = re.compile(r"^(#{2,3}) ", re.MULTILINE)
LINK = re.compile(r"\]\((/[^)#\s]*)")


def lies(pfad: Path) -> str:
    return pfad.read_text(encoding="utf-8")


def daten(text: str) -> list[date]:
    out = []
    for tag, monat, jahr in EINTRAG.findall(text):
        out.append(date(int(jahr), MONATE[monat], int(tag)))
    return out


def gliederung(text: str) -> list[int]:
    ohne_kopf = text.split("---", 2)[2]
    return [len(m) for m in UEBERSCHRIFT.findall(ohne_kopf)]


def ziele(text: str) -> set[str]:
    return {re.sub(r"^/en(?=/)", "", z) for z in LINK.findall(text)}


KOMMENTAR = re.compile(r"\{/\*.*?\*/\}", re.DOTALL)


def eintraege(text: str) -> list[tuple[int, list[str]]]:
    """Je Eintrag (Datum): die Zahl der Meldungen (eine je Zeile) und die Link-Ziele, sortiert und ohne Sprachpräfix."""
    out: list[tuple[int, list[str]]] = []
    aktuell = None
    for zeile in KOMMENTAR.sub("", text).splitlines():
        if EINTRAG.match(zeile):
            aktuell = [0, []]
            out.append(aktuell)
        elif zeile.startswith("#"):
            aktuell = None
        elif aktuell is not None and zeile.strip():
            aktuell[0] += 1
            aktuell[1] += [re.sub(r"^/en(?=/)", "", z) for z in LINK.findall(zeile)]
    return [(n, sorted(z)) for n, z in out]


def punkte(text: str) -> list[int]:
    """Je Abschnitt "###": die Zahl der Aufzählungspunkte."""
    out: list[int] = []
    for zeile in KOMMENTAR.sub("", text).splitlines():
        if zeile.startswith("### "):
            out.append(0)
        elif zeile.startswith("## "):
            out.append(-1)  # Grenze, damit Punkte nicht über einen Hauptabschnitt hinweg gezählt werden
        elif zeile.startswith("- ") and out and out[-1] >= 0:
            out[-1] += 1
    return [n for n in out if n >= 0]


class NeuImGleichschritt(unittest.TestCase):
    def test_beide_seiten_haben_eintraege(self):
        self.assertGreater(len(daten(lies(DE))), 0)
        self.assertGreater(len(daten(lies(EN))), 0)

    def test_gleiche_daten_in_gleicher_reihenfolge(self):
        self.assertEqual(daten(lies(DE)), daten(lies(EN)))

    def test_neueste_eintraege_stehen_oben(self):
        for pfad in (DE, EN):
            with self.subTest(seite=pfad.name, sprache=pfad.parent.name):
                d = daten(lies(pfad))
                self.assertEqual(d, sorted(d, reverse=True))

    def test_gleiche_gliederung(self):
        self.assertEqual(gliederung(lies(DE)), gliederung(lies(EN)))

    def test_gleiche_link_ziele(self):
        de, en = ziele(lies(DE)), ziele(lies(EN))
        self.assertEqual(de - en, set(), "nur auf Deutsch verlinkt")
        self.assertEqual(en - de, set(), "nur auf Englisch verlinkt")


    # Gleich viele Daten, Überschriften und Links reichen nicht: Fehlt in einer Fassung eine Meldung ohne Link, oder steht
    # ein Link im falschen Eintrag, fiel das bisher nicht auf. Darum auch je Eintrag und je Abschnitt.
    def test_gleich_viele_meldungen_und_links_je_eintrag(self):
        de, en = eintraege(lies(DE)), eintraege(lies(EN))
        self.assertEqual(len(de), len(en))
        for d, (a, b) in zip(daten(lies(DE)), zip(de, en)):
            with self.subTest(eintrag=d.isoformat()):
                self.assertEqual(a[0], b[0], "Zahl der Meldungen")
                self.assertEqual(a[1], b[1], "Link-Ziele")

    def test_gleich_viele_punkte_je_abschnitt(self):
        self.assertEqual(punkte(lies(DE)), punkte(lies(EN)))

    def test_gegenproben(self):
        """Die neuen Prüfungen schlagen an, wenn man eine Fassung absichtlich verändert."""
        en = lies(EN)
        # eine Meldung ohne Link streichen
        zeilen = en.splitlines()
        i = next(k for k, z in enumerate(zeilen) if EINTRAG.match(z) and k + 2 < len(zeilen) and zeilen[k + 2].startswith("- "))
        ohne_meldung = "\n".join(zeilen[: i + 2] + zeilen[i + 3 :])
        self.assertNotEqual(eintraege(lies(DE)), eintraege(ohne_meldung))
        # einen Link in einen anderen Eintrag verschieben: Ziel bleibt auf der Seite, steht aber am falschen Datum
        de = lies(DE)
        verschoben = de.replace("[Daten für Sprachmodelle](/daten/rag/).", "Daten für Sprachmodelle.", 1).replace(
            "Das Änderungsprotokoll und die Befunde gibt es auch als Feed.",
            "Das Änderungsprotokoll und die Befunde gibt es auch als Feed, die [Daten](/daten/rag/) auch.", 1)
        self.assertNotEqual(de, verschoben, "Gegenprobe hat nichts verändert")
        self.assertEqual(ziele(de), ziele(verschoben), "Gegenprobe: alte Prüfung sieht es nicht")
        self.assertNotEqual(eintraege(de), eintraege(verschoben))
        # einen Aufzählungspunkt streichen
        ohne_punkt = re.sub(r"^- \*\*Drucken:.*$\n", "", de, count=1, flags=re.MULTILINE)
        self.assertNotEqual(de, ohne_punkt, "Gegenprobe hat nichts verändert")
        self.assertNotEqual(punkte(de), punkte(ohne_punkt))


if __name__ == "__main__":
    unittest.main()

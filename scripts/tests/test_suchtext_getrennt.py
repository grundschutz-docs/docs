"""Benachbarte Etiketten sind im gebauten HTML durch ein Leerzeichen getrennt.

Astro entfernt Leerraum zwischen Tags. Die Suche (Pagefind) liest den reinen Text und klebte dann zusammen,
was das CSS optisch trennt: in den Trefferausschnitten stand "SOLLTEStandard-SicherheitsstufeAufwand: 3",
"Faktoffengefunden 1. Oktober 2026. BetrifftGC.5.1" und "DET.4.1Überwachung der Protokollierung" (gefunden
2026-12-15). Die Komponenten setzen deshalb ein ausdrueckliches {' '}; in den Flex- und Grid-Containern wird
es nicht dargestellt.

Liest dist/ (vorher pnpm run build). Ohne dist/ schlaegt der Test fehl, statt still nichts zu pruefen.
"""
import re
import unittest
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent.parent / "dist"

# Ein schliessendes Tag direkt vor dem naechsten Etikett, ohne Leerraum dazwischen.
GEKLEBT = [
    ("Pillen", re.compile(r'</(?:span|a)><(?:span|a) class="pill"')),
    ("Befund: Wert und naechste Bezeichnung", re.compile(r"</dd><dt\b")),
    ("Befund: Bezeichnung und Wert", re.compile(r"</dt><dd\b")),
    ("Aenderungsprotokoll: ID und Titel", re.compile(r'</a><span class="cl-title"')),
]
# Welche Seiten das jeweilige Muster ueberhaupt enthalten muessen, damit der Test nicht ins Leere prueft.
STICHPROBE = {
    "Pillen": "grundschutzpp/ber/index.html",
    "Befund: Wert und naechste Bezeichnung": "befunde/gc-5-1-1-aufwand/index.html",
    "Befund: Bezeichnung und Wert": "befunde/gc-5-1-1-aufwand/index.html",
    "Aenderungsprotokoll: ID und Titel": "aenderungen/index.html",
}
VORHANDEN = {
    "Pillen": 'class="pill"',
    "Befund: Wert und naechste Bezeichnung": 'class="befund-details',
    "Befund: Bezeichnung und Wert": 'class="befund-details',
    "Aenderungsprotokoll: ID und Titel": 'class="cl-title"',
}


BEFUND_DETAILS = re.compile(r'<dl class="befund-details[^"]*">.*?</dl>', re.S)


def klebestellen(html):
    """Name -> Anzahl der Stellen, an denen zwei Etiketten ohne Trenner aufeinanderfolgen.

    dt/dd nur im Befund-Kasten: die "Legende der Kennzeichen" ist ebenfalls eine Definitionsliste, steht aber
    unter data-pagefind-ignore und erscheint nie in einem Suchausschnitt.
    """
    # data-astro-cid-* steht in jedem Tag und aendert nichts an der Frage; entfernen, damit die Muster kurz bleiben.
    html = re.sub(r" data-astro-cid-[a-z0-9]+(?:=\"true\")?", "", html)
    befund = "".join(BEFUND_DETAILS.findall(html))
    out = {}
    for name, muster in GEKLEBT:
        n = len(muster.findall(befund if name.startswith("Befund") else html))
        if n:
            out[name] = n
    return out


class SuchtextGetrennt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (DIST / "index.html").exists():
            raise RuntimeError("dist/ fehlt: erst pnpm run build")

    def test_ganze_seite(self):
        fehler = {}
        for datei in DIST.rglob("*.html"):
            gefunden = klebestellen(datei.read_text(encoding="utf-8"))
            if gefunden:
                fehler[str(datei.relative_to(DIST))] = gefunden
        self.assertEqual(fehler, {}, f"{len(fehler)} Seiten mit zusammengeklebten Etiketten, z. B. {list(fehler.items())[:3]}")

    def test_stichproben_enthalten_die_muster(self):
        for name, rel in STICHPROBE.items():
            with self.subTest(name):
                text = (DIST / rel).read_text(encoding="utf-8")
                self.assertIn(VORHANDEN[name], text, f"{rel}: Testannahme stimmt nicht mehr, das Muster prueft ins Leere")

    def test_gegenprobe(self):
        self.assertEqual(klebestellen('<span class="pill">SOLLTE</span><span class="pill">Stufe</span>'), {"Pillen": 1})
        self.assertEqual(klebestellen('<span class="pill">SOLLTE</span> <span class="pill">Stufe</span>'), {})
        self.assertEqual(
            klebestellen('<dl class="befund-details not-content"><dd>GC.5.1.2</dd><dt>Nachprüfbar an</dt></dl>'),
            {"Befund: Wert und naechste Bezeichnung": 1},
        )
        self.assertEqual(klebestellen("<dl><dd>Legende</dd><dt>KANN</dt></dl>"), {}, "Legende zaehlt nicht")
        self.assertEqual(klebestellen('<a class="cl-id">DET.4.1</a><span class="cl-title">X</span>'), {"Aenderungsprotokoll: ID und Titel": 1})
        self.assertEqual(
            klebestellen('<span class="pill" data-astro-cid-ab12>A</span><span class="pill" data-astro-cid-ab12="true">B</span>'),
            {"Pillen": 1},
        )


if __name__ == "__main__":
    unittest.main()

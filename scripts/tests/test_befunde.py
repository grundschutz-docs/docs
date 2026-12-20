"""Befunde: Frontmatter und <BefundMeta> sagen dasselbe, und "Betrifft" fuehrt zu den Seiten.

Jede Befund-Seite nennt typ, status, gefunden, behoben, betrifft und quelle zweimal: im Frontmatter (fuer
die Liste unter /befunde/) und als Props von <BefundMeta> (fuer die Anzeige auf der Seite). Beides
wird von Hand gepflegt und lief auseinander: editon-tippfehler-vergleichsseiten.mdx nannte
betrifft nur im Frontmatter, die Seite zeigte kein "Betrifft".
"""
import re
import unittest
from pathlib import Path

BEFUNDE = Path(__file__).resolve().parent.parent.parent / "src" / "content" / "docs" / "befunde"


def frontmatter_befund(text):
    fm = text.split("---")[1]
    felder = {}
    for schluessel in ("typ", "bereich", "status", "gefunden", "behoben", "quelle"):
        m = re.search(rf"^  {schluessel}: (.+)$", fm, re.M)
        felder[schluessel] = m.group(1).strip().strip("\"'") if m else None
    m = re.search(r"^  betrifft: \[(.*?)\]", fm, re.M | re.S)
    felder["betrifft"] = [x.strip() for x in m.group(1).split(",") if x.strip()] if m else []
    return felder


def komponenten_props(text):
    m = re.search(r"<BefundMeta(.*?)/>", text, re.S)
    props = m.group(1)
    felder = {}
    for schluessel in ("typ", "bereich", "status"):
        v = re.search(rf'{schluessel}="([^"]*)"', props)
        felder[schluessel] = v.group(1) if v else None
    v = re.search(r"gefunden=\{new Date\('([^']*)'\)\}", props)
    felder["gefunden"] = v.group(1) if v else None
    v = re.search(r"behoben=\{new Date\('([^']*)'\)\}", props)
    felder["behoben"] = v.group(1) if v else None
    v = re.search(r'quelle="([^"]*)"', props)
    felder["quelle"] = v.group(1) if v else None
    v = re.search(r"betrifft=\{\[(.*?)\]\}", props, re.S)
    felder["betrifft"] = [x.strip().strip("'\"") for x in v.group(1).split(",") if x.strip()] if v else []
    return felder


class BefundeKonsistenz(unittest.TestCase):
    def test_frontmatter_und_komponente_stimmen_ueberein(self):
        seiten = [p for p in sorted(BEFUNDE.glob("*.mdx")) if p.name != "index.mdx"]
        self.assertGreater(len(seiten), 8)
        abweichungen = []
        for seite in seiten:
            text = seite.read_text(encoding="utf-8")
            fm, comp = frontmatter_befund(text), komponenten_props(text)
            for schluessel in fm:
                if fm[schluessel] != comp[schluessel]:
                    abweichungen.append(f"{seite.name}: {schluessel}: Frontmatter {fm[schluessel]!r}, Komponente {comp[schluessel]!r}")
        self.assertEqual(abweichungen, [])

    def test_bereich_und_kanal_widersprechen_sich_nicht(self):
        """ADR 0021: Ein eigener Fehler (Kanal beginnt mit "Eigener Fehler") liegt nie im Bereich "bsi",
        und ein Befund in einem anderen Bereich ist immer ein eigener Fehler."""
        seiten = [p for p in sorted(BEFUNDE.glob("*.mdx")) if p.name != "index.mdx"]
        self.assertEqual(widersprueche(seiten), [])
        # Gegenprobe: ein eigener Fehler, als BSI-Befund eingetragen, wird gefunden.
        eigen = next(p for p in seiten if "\n    kanal: Eigener Fehler" in p.read_text(encoding="utf-8"))
        falsch = eigen.read_text(encoding="utf-8").replace("\n  bereich: website\n", "\n  bereich: bsi\n", 1)
        self.assertNotEqual(falsch, eigen.read_text(encoding="utf-8"), "Gegenprobe hat nichts veraendert")
        self.assertEqual(len(widersprueche([eigen], {eigen: falsch})), 1)


def widersprueche(seiten, ersatz=None):
    out = []
    for seite in seiten:
        text = (ersatz or {}).get(seite) or seite.read_text(encoding="utf-8")
        fm = text.split("---")[1]
        bereich = re.search(r"^  bereich: (.+)$", fm, re.M)
        kanal = re.search(r"^    kanal: (.+)$", fm, re.M)
        eigen = bool(kanal) and kanal.group(1).startswith("Eigener Fehler")
        if not bereich:
            out.append(f"{seite.name}: kein bereich")
        elif eigen == (bereich.group(1).strip() == "bsi"):
            out.append(f"{seite.name}: bereich {bereich.group(1).strip()} und Kanal {kanal.group(1) if kanal else '(keiner)'!r} passen nicht")
    return out


if __name__ == "__main__":
    unittest.main()

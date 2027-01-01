"""Die Seitenliste in a11y.test.cjs ist vollstaendig.

Neue Seiten mussten von Hand in die Liste. Am 2027-01-01 fehlten zehn, darunter zwei der Methodik. Regel:
- Jede einzeln angelegte Seite steht in PAGES.
- Ordner mit gleich gebauten Seiten (GRUPPEN) sind mit der Uebersicht und mindestens einer Einzelseite vertreten.
Gelesen werden die Quellen, nicht dist/: Englische Seiten ohne eigene Quelle zeigen den deutschen Inhalt und zaehlen nicht.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DOCS = ROOT / "src" / "content" / "docs"
SEITEN = ROOT / "src" / "pages"
GRUPPEN = ("befunde", "dokumente", "gefaehrdungen", "grundschutzpp", "vergleich", "zielobjekte")
SONDERFAELLE = {"/404/": "/404.html"}


def liste():
    text = (ROOT / "scripts" / "tests" / "a11y.test.cjs").read_text(encoding="utf-8")
    block = re.search(r"^const PAGES = \[\n(.*?)^\];", text, re.M | re.S).group(1)
    return re.findall(r"'([^']+)'", block)


def adresse(rel):
    teile = list(rel.with_suffix("").parts)
    if teile[-1] == "index":
        teile.pop()
    url = "/" + "".join(f"{t}/" for t in teile)
    return SONDERFAELLE.get(url, url)


def quellen():
    return sorted([adresse(p.relative_to(DOCS)) for p in DOCS.rglob("*.md*")]
                  + [adresse(p.relative_to(SEITEN)) for p in SEITEN.rglob("*.astro")])


def fehlend(alle, geprueft):
    geprueft = set(geprueft)
    aus = []
    for url in alle:
        gruppe = url.split("/")[1]
        if gruppe not in GRUPPEN and url not in geprueft:
            aus.append(url)
    for g in GRUPPEN:
        einzelne = {u for u in alle if u.startswith(f"/{g}/") and u != f"/{g}/"}
        if f"/{g}/" not in geprueft:
            aus.append(f"/{g}/")
        if not einzelne & geprueft:
            aus.append(f"/{g}/<Einzelseite>")
    return aus


class Seitenliste(unittest.TestCase):
    def test_keine_seite_vergessen(self):
        alle = quellen()
        self.assertGreater(len(alle), 250, "Quellen nicht gefunden")
        self.assertEqual(fehlend(alle, liste()), [], "fehlt in PAGES von a11y.test.cjs")

    def test_keine_doppelt(self):
        seiten = liste()
        self.assertEqual(sorted({u for u in seiten if seiten.count(u) > 1}), [])

    def test_gegenprobe(self):
        alle, seiten = quellen(), liste()
        for weg in ("/methodik/nichterfuellung/", "/en/impressum/", "/404.html", "/vergleich/"):
            self.assertEqual(fehlend(alle, [u for u in seiten if u != weg]), [weg])
        ohne = [u for u in seiten if not re.match(r"/befunde/.", u)]
        self.assertEqual(fehlend(alle, ohne), ["/befunde/<Einzelseite>"])
        self.assertEqual(fehlend([*alle, "/ganz-neu/"], seiten), ["/ganz-neu/"])


if __name__ == "__main__":
    unittest.main()

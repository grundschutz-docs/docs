"""Jede GitHub Action ist auf einen Commit gepinnt, nicht auf einen Tag.

Ein Tag wie actions/checkout@v7 laesst sich neu setzen; wer das Repository der Action uebernimmt, bringt
damit fremden Code in jeden Lauf. Ein Commit-Hash laesst sich nicht umbiegen. Dependabot aktualisiert
gepinnte Hashes wie Tags, wenn dahinter der Kommentar mit der Version steht ("@<hash> # v7.0.1").
Lokale Actions (uses: ./...) und Docker-Images (docker://...) sind ausgenommen.
"""
import re
import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent.parent / ".github" / "workflows"
USES = re.compile(r"^\s*(?:-\s*)?uses:\s*(\S+)(.*)$", re.M)


def probleme(text):
    out = []
    for ziel, rest in USES.findall(text):
        if ziel.startswith(("./", "docker://")):
            continue
        name, _, ref = ziel.partition("@")
        if not re.fullmatch(r"[0-9a-f]{40}", ref):
            out.append(f"{ziel}: nicht auf einen Commit gepinnt")
        elif not re.match(r"\s*#\s*v\d", rest):
            out.append(f"{ziel}: Versionskommentar fehlt (# vX.Y.Z), Dependabot braucht ihn")
    return out


class ActionsGepinnt(unittest.TestCase):
    def test_alle_workflows(self):
        dateien = sorted(WORKFLOWS.glob("*.yml"))
        self.assertTrue(dateien, "keine Workflows gefunden")
        gefunden = 0
        for datei in dateien:
            text = datei.read_text(encoding="utf-8")
            gefunden += len(USES.findall(text))
            with self.subTest(datei=datei.name):
                self.assertEqual(probleme(text), [])
        self.assertGreater(gefunden, 10, "Muster findet die uses:-Zeilen nicht mehr")

    def test_gegenprobe(self):
        self.assertEqual(len(probleme("      - uses: actions/checkout@v7\n")), 1)
        self.assertEqual(len(probleme("        uses: actions/checkout@main\n")), 1)
        self.assertEqual(len(probleme("      - uses: actions/checkout@" + "a" * 40 + "\n")), 1)
        self.assertEqual(probleme("      - uses: actions/checkout@" + "a" * 40 + " # v7.0.1\n"), [])
        self.assertEqual(probleme("      - uses: ./.github/actions/lokal\n"), [])


if __name__ == "__main__":
    unittest.main()

"""Jede Testdatei in scripts/tests/ wird von einem Workflow aufgerufen.

Ein Test, den keine CI startet, prueft nichts: er bleibt gruen, auch wenn das, was er schuetzt, laengst
kaputt ist. Bisher musste man daran denken, eine neue Datei in ci.yml (oder generated.yml) einzutragen.
Gezaehlt wird nur ein Aufruf in einer Befehlszeile oder in einer Testliste, nicht ein Kommentar.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
TESTS = ROOT / "scripts" / "tests"
WORKFLOWS = ROOT / ".github" / "workflows"
TESTDATEI = re.compile(r"^(test_.+\.py|.+\.test\.(?:cjs|mjs))$")


def ohne_kommentare(text):
    return "\n".join(zeile for zeile in text.splitlines() if not zeile.lstrip().startswith("#"))


def nicht_aufgerufen(namen, workflow_texte):
    alle = "\n".join(ohne_kommentare(t) for t in workflow_texte)
    return sorted(n for n in namen if not re.search(r"(?<![\w.-])" + re.escape(n) + r"(?![\w.-])", alle))


class TestsInCi(unittest.TestCase):
    def test_jede_testdatei_laeuft(self):
        namen = [p.name for p in TESTS.iterdir() if TESTDATEI.match(p.name)]
        self.assertGreater(len(namen), 40, "Muster findet die Testdateien nicht mehr")
        texte = [p.read_text(encoding="utf-8") for p in sorted(WORKFLOWS.glob("*.yml"))]
        self.assertEqual(nicht_aufgerufen(namen, texte), [], "in keinem Workflow aufgerufen")

    def test_gegenprobe(self):
        # Nur im Kommentar erwaehnt zaehlt nicht, ein Namensteil auch nicht.
        texte = ["run: |\n  python3 -B scripts/tests/test_a.py\n  # test_b.py faellt gerade aus\n  test_cc.py"]
        self.assertEqual(nicht_aufgerufen(["test_a.py", "test_b.py", "test_c.py"], texte), ["test_b.py", "test_c.py"])


if __name__ == "__main__":
    unittest.main()

"""Der Generator bricht ab, wenn das BSI-Repository ein flacher Klon ist.

Ein flacher Klon zeigt eine verkuerzte Historie, ohne sich zu beschweren. Am 2026-12-18 haette das Neuberechnen des
Aenderungsprotokolls deshalb beinahe sieben Eintraege verworfen, und eine Auswertung der Historie sah 6 statt 13
Staende. Der Test baut ein kleines Repository mit drei Staenden, klont es flach und erwartet den Abbruch; der volle
Klon muss alle drei Staende liefern. Kein Netz, nur git in einem temporaeren Ordner.
"""
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

PFAD = Path(__file__).resolve().parent.parent / "generate_docs.py"
spec = importlib.util.spec_from_file_location("generate_docs", PFAD)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


class FlacherKlon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        quelle = Path(cls.tmp.name) / "quelle"
        (quelle / "k").mkdir(parents=True)
        git(quelle, "init", "-q")
        for i in range(3):
            (quelle / "k" / "katalog.json").write_text('{"catalog": {"stand": %d}}\n' % i)
            git(quelle, "add", ".")
            git(quelle, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", f"stand {i}")
        cls.voll = Path(cls.tmp.name) / "voll"
        cls.flach = Path(cls.tmp.name) / "flach"
        subprocess.run(["git", "clone", "-q", str(quelle), str(cls.voll)], check=True)
        subprocess.run(["git", "clone", "-q", "--depth", "2", f"file://{quelle}", str(cls.flach)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_voller_klon_liefert_alle_staende(self):
        _, _, history = g.changelog_history(self.voll / "k" / "katalog.json")
        self.assertEqual(len(history), 3)

    def test_flacher_klon_bricht_ab(self):
        with self.assertRaises(SystemExit) as fehler:
            g.changelog_history(self.flach / "k" / "katalog.json")
        self.assertIn("flacher Klon", str(fehler.exception))
        self.assertIn("--unshallow", str(fehler.exception))

    def test_ohne_git_bleibt_es_beim_hinweis(self):
        # Liegt die Datei in keinem Repository, gibt es keine Historie, und das Protokoll bleibt unveraendert (wie bisher).
        datei = Path(self.tmp.name) / "lose" / "katalog.json"
        datei.parent.mkdir()
        datei.write_text("{}")
        self.assertEqual(g.changelog_history(datei), (None, None, []))


if __name__ == "__main__":
    unittest.main()

"""Das Aenderungsprotokoll bricht ab, wenn der Checkout von catalog flach ist.

Ein flacher Klon zeigt eine verkuerzte Historie, ohne sich zu beschweren. Am 2026-12-18 haette das Neuberechnen des
Aenderungsprotokolls deshalb beinahe sieben Eintraege verworfen (damals aus dem BSI-Repository). Seit Etappe 4
(catalog ADR 0005) kommt die Historie aus den freigegebenen Staenden in catalog (scripts/freigabe.py, geschichte()).
Der Test baut ein kleines Repository mit drei Commits, klont es flach und erwartet den Abbruch, bevor irgendein Stand
gelesen wird; der volle Klon ohne Freigaben liefert keinen Stand. Kein Netz, nur git in einem temporaeren Ordner.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import freigabe  # noqa: E402


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


class FlacherKlon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        quelle = Path(cls.tmp.name) / "quelle"
        quelle.mkdir()
        git(quelle, "init", "-q")
        for i in range(3):
            (quelle / "datei.txt").write_text(f"stand {i}\n")
            git(quelle, "add", ".")
            git(quelle, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", f"stand {i}")
        cls.voll = Path(cls.tmp.name) / "voll"
        cls.flach = Path(cls.tmp.name) / "flach"
        subprocess.run(["git", "clone", "-q", str(quelle), str(cls.voll)], check=True)
        subprocess.run(["git", "clone", "-q", "--depth", "2", f"file://{quelle}", str(cls.flach)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_flacher_checkout_bricht_ab(self):
        with self.assertRaises(SystemExit) as fehler:
            freigabe.geschichte(self.flach, freigabe.read_freigabe.CATALOG_PATH)
        self.assertIn("shallow", str(fehler.exception))
        self.assertIn("unshallow", str(fehler.exception))

    def test_voller_checkout_ohne_freigaben_liefert_keinen_stand(self):
        self.assertEqual(freigabe.geschichte(self.voll, freigabe.read_freigabe.CATALOG_PATH), [])


if __name__ == "__main__":
    unittest.main()

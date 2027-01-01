"""Die Uebergabe der erzeugten Dateien zwischen den Jobs "sync" und "pr" (scripts/sync_paket.py).

Der Job "pr" haelt den Schluessel der Sync-App. Er darf aus dem Paket nur regulaere Dateien unter den add-paths des
Pull-Request-Schritts uebernehmen; alles andere haelt an. Geloeschte Seiten muessen im Pull Request geloescht sein.
Gearbeitet wird in einem temporaeren Ordner mit dem echten Workflow, nie im Repository.
"""
import io
import shutil
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sync_paket as sp  # noqa: E402

ECHT = Path(__file__).resolve().parent.parent.parent


class SyncPaket(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.root = self.tmp / "repo"
        (self.root / ".github" / "workflows").mkdir(parents=True)
        shutil.copy(ECHT / ".github" / "workflows" / "sync-catalog.yml", self.root / ".github" / "workflows")
        self.alt_root, self.alt_wf = sp.ROOT, sp.WORKFLOW
        sp.ROOT, sp.WORKFLOW = self.root, self.root / ".github" / "workflows" / "sync-catalog.yml"
        self.addCleanup(self.zurueck)

    def zurueck(self):
        sp.ROOT, sp.WORKFLOW = self.alt_root, self.alt_wf

    def schreibe(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def test_hin_und_zurueck_mit_geloeschter_seite(self):
        self.schreibe("src/content/docs/grundschutzpp/gc.mdx", "neu")
        self.schreibe("src/data/upstream.json", "{}")
        self.schreibe("README.md", "nicht im Paket")
        tar = self.tmp / "p.tar"
        sp.pack(tar)
        with tarfile.open(tar) as tf:
            self.assertEqual(sorted(tf.getnames()), ["src/content/docs/grundschutzpp/gc.mdx", "src/data/upstream.json"])
        # Im Checkout des Jobs "pr": eine alte Seite, die es nicht mehr gibt, und eine alte Fassung.
        (self.root / "src/content/docs/grundschutzpp/gc.mdx").write_text("alt")
        self.schreibe("src/content/docs/grundschutzpp/weg.mdx", "entfernt")
        self.schreibe("src/content/docs/eigene-seite.mdx", "handgeschrieben, bleibt")
        sp.unpack(tar)
        self.assertEqual((self.root / "src/content/docs/grundschutzpp/gc.mdx").read_text(), "neu")
        self.assertFalse((self.root / "src/content/docs/grundschutzpp/weg.mdx").exists())
        self.assertTrue((self.root / "src/content/docs/eigene-seite.mdx").exists())
        self.assertTrue((self.root / "README.md").exists())

    def test_pull_request_nennt_den_zielbranch(self):
        """Der Job "pr" checkt einen Commit aus. create-pull-request bricht dann ohne "base" ab (Issue #217)."""
        text = (ECHT / ".github" / "workflows" / "sync-catalog.yml").read_text(encoding="utf-8")
        schritt = text.split("uses: peter-evans/create-pull-request@")
        self.assertEqual(len(schritt), 2, "genau ein Schritt mit create-pull-request erwartet")
        eingaben = schritt[1].split("\n      - name:")[0]
        self.assertRegex(eingaben, r"(?m)^          base: main$")

    def paket(self, name, typ=tarfile.REGTYPE, linkname=""):
        tar = self.tmp / "boese.tar"
        with tarfile.open(tar, "w") as tf:
            info = tarfile.TarInfo(name)
            info.type, info.linkname = typ, linkname
            data = b"x"
            info.size = len(data) if typ == tarfile.REGTYPE else 0
            tf.addfile(info, io.BytesIO(data) if typ == tarfile.REGTYPE else None)
        return tar

    def assertAbgelehnt(self, tar):
        with self.assertRaises(SystemExit) as cm:
            sp.unpack(tar)
        self.assertIn("refused", str(cm.exception))

    def test_datei_ausserhalb_der_add_paths(self):
        self.assertAbgelehnt(self.paket(".github/workflows/boese.yml"))

    def test_unterordner_von_src_data(self):
        self.assertAbgelehnt(self.paket("src/data/unter/x.json"))

    def test_punkt_punkt(self):
        self.assertAbgelehnt(self.paket("public/downloads/../../.github/workflows/boese.yml"))

    def test_absoluter_pfad(self):
        self.assertAbgelehnt(self.paket("/etc/x"))

    def test_link(self):
        self.assertAbgelehnt(self.paket("public/downloads/x.csv", tarfile.SYMTYPE, "/etc/passwd"))

    def test_harter_link(self):
        self.assertAbgelehnt(self.paket("public/downloads/x.csv", tarfile.LNKTYPE, "src/data/upstream.json"))


if __name__ == "__main__":
    unittest.main()

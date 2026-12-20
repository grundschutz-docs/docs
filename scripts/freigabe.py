"""The BSI's files for this site, only from a state released by grundschutz-docs/catalog (its ADR 0005 and 0006).

catalog is the only place that reads the BSI. This module reads a checkout of catalog: the files listed in
freigabe-bedarf.json, each checked by reader/read_freigabe.py (a copy of catalog's reader) for size and SHA-256, and
the earlier released states from catalog's history, each checked the same way.

    python3 scripts/freigabe.py <catalog checkout> <folder>

writes the checked files of the newest released state into <folder>, under their paths in the BSI's repository, so
that the generator and the tests read them through the GRUNDSCHUTZPP_* variables as before. Nothing else is read.
"""

import io
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "reader"))
import read_freigabe  # noqa: E402  (copy of catalog's reader, Apache-2.0)

FOLDER = "conformance/states/freigabe"
NEED_FILE = ROOT / "freigabe-bedarf.json"
CATALOG_REPOSITORY = "https://github.com/grundschutz-docs/catalog"


class Fehler(SystemExit):
    pass


def _git(repo, *args, text=True):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=text)
    if r.returncode != 0:
        err = r.stderr if text else r.stderr.decode("utf-8", "replace")
        raise Fehler(f"git {' '.join(args)} in {repo}: {err.strip()[:300]}")
    return r.stdout


def bedarf():
    try:
        return read_freigabe.read_need(str(NEED_FILE))
    except read_freigabe.Refused as e:
        raise Fehler(f"freigabe-bedarf.json refused: {e}") from None


def stand(repo, need=None):
    """The newest released state in the checkout repo, with the files of the need (or of freigabe-bedarf.json)."""
    checkout_pruefen(repo)
    try:
        return read_freigabe.read_state(str(Path(repo) / FOLDER), need or bedarf())
    except read_freigabe.Refused as e:
        raise Fehler(f"the released state in {repo} was refused: {e}") from None


# The order of the specification of catalog (freigabe-v1, section 2): every commit that changes freigabe.json.
_STAENDE = ["--topo-order", "--full-history", "--no-merges", "--format=%H", "--", f"{FOLDER}/freigabe.json"]


def freigabe_commit(repo):
    """The commit of catalog that released the state checked out: the newest one in the order of geschichte()."""
    commits = _git(repo, "log", *_STAENDE).split()
    if not commits:
        raise Fehler(f"no commit in {repo} releases a state (no history of {FOLDER}/freigabe.json)")
    return commits[0]


def checkout_pruefen(repo):
    """The checkout must show a released state: no change to the folder in the working tree, the folder at HEAD
    equal to the folder at the commit that released it, and that commit on catalog's main. Otherwise a branch of
    catalog, a candidate not yet merged, or a hand edit would reach the site."""
    if _git(repo, "status", "--porcelain", "--untracked-files=all", "--", FOLDER).strip():
        raise Fehler(f"{repo}: {FOLDER} has changes in the working tree; only a released state is read")
    commit = freigabe_commit(repo)
    if _git(repo, "rev-parse", f"HEAD:{FOLDER}").strip() != _git(repo, "rev-parse", f"{commit}:{FOLDER}").strip():
        raise Fehler(f"{repo}: {FOLDER} at HEAD differs from the state released at {commit[:12]}")
    main = next((r for r in ("origin/main", "refs/heads/main") if subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", r], capture_output=True).returncode == 0), None)
    if main is None:
        raise Fehler(f"{repo}: no main of catalog to check against (origin/main or main)")
    if subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, main]).returncode != 0:
        raise Fehler(f"{repo}: the state released at {commit[:12]} is not on catalog's {main}")
    return commit


def bereitstellen(repo, ziel):
    """Write the checked files of the newest released state into ziel, under their paths. Returns the state."""
    st = stand(repo)
    ziel = Path(ziel)
    for pfad, daten in st.dateien.items():
        datei = ziel / pfad
        datei.parent.mkdir(parents=True, exist_ok=True)
        if datei.exists() or datei.is_symlink():
            raise Fehler(f"{datei} exists already; the folder must be new")
        datei.write_bytes(daten)
    return st


def geschichte(repo, pfad):
    """[(bsi_commit, bsi_datum, bytes of pfad)] of every released state in which pfad changed, oldest first.

    Every state is taken from catalog's history (git archive at the commit that released it) and checked by the
    reader before it is used. A shallow checkout would hide states without saying so, so it stops.
    """
    if _git(repo, "rev-parse", "--is-shallow-repository").strip() == "true":
        raise Fehler(f"the checkout of catalog in {repo} is shallow: the history of the released states is incomplete. "
                     "Check it out with its full history (fetch-depth: 0, or git fetch --unshallow).")
    commits = list(reversed(_git(repo, "log", *_STAENDE).split()))
    out, vorher, gesehen, vorher_bsi = [], None, set(), None
    for c in commits:
        with tempfile.TemporaryDirectory() as t:
            # Unpacked by hand, not with extractall: every member must be a file or a folder below FOLDER, with no
            # absolute path and no "..", whatever Python version runs this (the "data" filter needs 3.12).
            with tarfile.open(fileobj=io.BytesIO(_git(repo, "archive", c, FOLDER, text=False))) as tf:
                for m in tf.getmembers():
                    name = m.name.rstrip("/")
                    teile = name.split("/")
                    erlaubt = (m.isdir() and (FOLDER == name or FOLDER.startswith(name + "/") or name.startswith(FOLDER + "/"))) \
                        or (m.isfile() and name.startswith(FOLDER + "/"))
                    if not erlaubt or name.startswith("/") or ".." in teile or "" in teile or ".git" in teile:
                        raise Fehler(f"catalog {c[:12]}: {m.name} is not a file or folder of {FOLDER}")
                    ziel = Path(t, *teile)
                    if m.isdir():
                        ziel.mkdir(parents=True, exist_ok=True)
                    else:
                        ziel.parent.mkdir(parents=True, exist_ok=True)
                        ziel.write_bytes(tf.extractfile(m).read())
            try:
                st = read_freigabe.read_state(str(Path(t) / FOLDER), [pfad])
            except read_freigabe.Refused as e:
                raise Fehler(f"the released state of catalog commit {c[:12]} was refused: {e}") from None
        # A BSI commit comes once: a state released again later (a revert in catalog) would set the change log back
        # without a word. catalog's own checks require every state to follow the one before; this one stops here too.
        # (The same BSI commit twice in a row is a corrected record of the same state, which is allowed.)
        if st.bsi_commit in gesehen and st.bsi_commit != vorher_bsi:
            raise Fehler(f"catalog {c[:12]} releases BSI commit {st.bsi_commit[:12]} again, after later states")
        gesehen.add(st.bsi_commit)
        vorher_bsi = st.bsi_commit
        daten = st.dateien[pfad]
        if daten != vorher:
            out.append((st.bsi_commit, st.bsi_datum, daten))
        vorher = daten
    return out


def herkunft(repo):
    """What src/data/upstream.json records: the released state and where it comes from."""
    st = stand(repo)
    return {
        "quelle": CATALOG_REPOSITORY,
        "catalog_commit": freigabe_commit(repo),
        "freigabe": st.kennung,
        "bsi_commit": st.bsi_commit,
        "bsi_datum": st.bsi_datum,
        "fb1": st.fb1,
        "dateien": sorted(st.dateien),
    }, st


def main(argv):
    if len(argv) != 3:
        print("usage: freigabe.py <catalog checkout> <new folder for the files>", file=sys.stderr)
        return 2
    st = bereitstellen(argv[1], argv[2])
    print(json.dumps({"freigabe": st.kennung, "bsi_commit": st.bsi_commit, "fb1": st.fb1,
                      "dateien": {p: len(b) for p, b in st.dateien.items()}}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

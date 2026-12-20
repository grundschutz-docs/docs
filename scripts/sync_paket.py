"""Hand the generated files from the job "sync" to the job "pr" of .github/workflows/sync-catalog.yml.

The job that reads the BSI's data and runs the generator holds no key; the job that holds the key of the sync app
runs no generator. Between them goes one tar file with exactly the files that match the add-paths of the pull
request step (the one list, which check_sync_paths() in the generator also checks):

    python3 -I scripts/sync_paket.py pack <tar>     # in the job "sync", after the generator
    python3 -I scripts/sync_paket.py unpack <tar>   # in the job "pr", on a fresh checkout

unpack removes every file that matches the patterns and puts in those of the tar, so removed pages are removed in
the pull request too. It accepts only regular files whose path matches a pattern; anything else stops it.
"""

import fnmatch
import io
import os
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "sync-catalog.yml"
MAX_BYTES = 512 << 20


def patterns():
    """The add-paths of the pull request step: lines indented by 12 spaces after "add-paths: |"."""
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = next(i for i, z in enumerate(lines) if z.strip().startswith("add-paths:"))
    out = []
    for z in lines[start + 1:]:
        if not z.startswith(" " * 12) and z.strip():
            break
        if z.strip():
            out.append(z.strip())
    if not out:
        raise SystemExit("sync-catalog.yml: add-paths is empty")
    return out


def matches(path, pats):
    """src/data/*.json matches only directly in src/data; dir/** matches everything below dir."""
    for p in pats:
        if p.endswith("/**"):
            if path.startswith(p[:-2]):
                return True
        elif "/" in p and fnmatch.fnmatchcase(path, p) and path.count("/") == p.count("/"):
            return True
    return False


def files(pats):
    out = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        rel_dir = Path(dirpath).relative_to(ROOT).as_posix()
        top = rel_dir.split("/")[0]
        if top in (".git", "node_modules", "catalog", "upstream", "dist") or "/.git" in f"/{rel_dir}":
            dirnames[:] = []
            continue
        for f in filenames:
            rel = f if rel_dir == "." else f"{rel_dir}/{f}"
            if matches(rel, pats):
                out.append(rel)
    return sorted(out)


def pack(tar_path):
    pats = patterns()
    names = files(pats)
    with tarfile.open(tar_path, "w") as tf:
        for rel in names:
            p = ROOT / rel
            if p.is_symlink() or not p.is_file():
                raise SystemExit(f"{rel} is not a regular file")
            tf.add(p, arcname=rel, recursive=False)
    print(f"packed {len(names)} files")


def unpack(tar_path):
    pats = patterns()
    if os.path.getsize(tar_path) > MAX_BYTES:
        raise SystemExit("the package is too large")
    with tarfile.open(tar_path, "r") as tf:
        members = tf.getmembers()
        for m in members:
            parts = m.name.split("/")
            if not m.isfile() or m.name.startswith("/") or ".." in parts or "" in parts or ".git" in parts \
                    or not matches(m.name, pats):
                raise SystemExit(f"refused: {m.name} (not a regular file under the add-paths)")
        for rel in files(pats):
            (ROOT / rel).unlink()
        for m in members:
            data = tf.extractfile(m).read()
            target = ROOT / m.name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_symlink():
                raise SystemExit(f"refused: {m.name} is a link in the checkout")
            target.write_bytes(data)
    print(f"unpacked {len(members)} files")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("pack", "unpack"):
        raise SystemExit("usage: sync_paket.py pack|unpack <tar>")
    {"pack": pack, "unpack": unpack}[sys.argv[1]](sys.argv[2])

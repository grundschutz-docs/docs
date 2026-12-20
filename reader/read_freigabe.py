# SPDX-FileCopyrightText: 2026 Bruno Deanoz
# SPDX-License-Identifier: Apache-2.0
# Reader for released BSI states, from https://github.com/grundschutz-docs/catalog (reader/read_freigabe.py).
# Written from docs/spec/freigabe-v1.md there, sections 3 and 6 to 10. A copy keeps these four lines unchanged.
"""Read a released BSI state and return exactly the files a program needs, each checked.

    state = read_state(folder, read_need("freigabe-bedarf.json"))
    state.kennung                     # fg1:..., the identifier of the state
    state.dateien[path]               # bytes of a requested file, size and SHA-256 checked
    state.bsi_commit, state.lizenz    # provenance, to be named when the data is passed on

Every problem raises Refused; there is no partial result. Standard library only.
Run as a program: python3 read_freigabe.py <folder> <need>  (exit 0 ok, 1 refused, 2 usage)
"""

import hashlib
import json
import os
import re
import stat
import sys
from dataclasses import dataclass
from datetime import datetime, timezone

FORMAT = 1
BSI_REPOSITORY = "https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek"
URHEBER = "Bundesamt für Sicherheit in der Informationstechnik (BSI)"
LIZENZ = "CC-BY-SA-4.0"
LIZENZ_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
CATALOG_PATH = "control_layer/Grundschutz++/Grundschutz++-resolved_catalog.json"
MAPPING_PATH = "control_layer/Mappings/IT-GS2023-zu-GSpp/ITGS-to-GS++-mapping_collection.json"
NAMESPACE_ENTRY = re.compile(r"documentation/namespaces/[A-Za-z0-9][A-Za-z0-9._-]*")
MAX_FILES = 64
MAX_FREIGABE_BYTES = 1 << 20
MAX_NEED_BYTES = 64 << 10
MAX_CATALOG_BYTES = 64 << 20
MAX_OTHER_BYTES = 16 << 20
# Settle time (specification, section 4): 12 hours for a BSI commit before this instant, 1 hour from then on.
RUHEFRIST_WECHSEL = datetime(2026, 12, 21, tzinfo=timezone.utc)
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
FB1 = re.compile(r"fb1:[0-9a-f]{64}")
RFC3339 = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,9})?(Z|[+-][0-9]{2}:[0-9]{2})")

FIELDS = {  # field: allowed types; a boolean is refused where a number is meant, although Python's bool is an int
    "format": (int,), "bsi_repository": (str,), "bsi_commit": (str,), "bsi_datum": (str,), "fb1": (str,),
    "ruhefrist_stunden": (int,), "ruhefrist_erfuellt": (bool,), "abgeloest_durch": (str, type(None)),
    "abgeloest_nach_minuten": (int, type(None)), "urheber": (str,), "lizenz": (str,), "lizenz_url": (str,),
    "veraendert": (bool,), "dateien": (list,),
}
DATEI_FIELDS = {"pfad": (str,), "groesse": (int,), "blob": (str,), "sha256": (str,)}
NEED_FIELDS = {"format": (int,), "dateien": (list,)}


class Refused(Exception):
    """The state or the need is not accepted. The message says why."""


@dataclass(frozen=True)
class State:
    kennung: str
    bsi_commit: str
    bsi_datum: str
    fb1: str
    urheber: str
    lizenz: str
    lizenz_url: str
    veraendert: bool
    dateien: dict  # path -> bytes, exactly the requested files


def _strict_json(data, what):
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise Refused(f"{what} is not UTF-8: {e}") from None
    if text.startswith("\ufeff"):
        raise Refused(f"{what} starts with a byte order mark")

    def pairs(items):
        obj = {}
        for k, v in items:
            if k in obj:
                raise Refused(f"{what} has the key {k!r} twice")
            obj[k] = v
        return obj

    def constant(name):
        raise Refused(f"{what} contains {name}, which is not JSON")

    try:
        return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except Refused:
        raise
    # ValueError covers invalid JSON and integers longer than Python converts; RecursionError deep nesting.
    except (ValueError, RecursionError) as e:
        raise Refused(f"{what} is not acceptable JSON: {type(e).__name__}: {str(e)[:200]}") from None


def _check_fields(obj, fields, what):
    if not isinstance(obj, dict):
        raise Refused(f"{what} is not a JSON object")
    missing = [k for k in fields if k not in obj]
    unknown = [k for k in obj if k not in fields]
    if missing or unknown:
        raise Refused(f"{what}: missing fields {missing}, unknown fields {unknown}")
    for k, types in fields.items():
        v = obj[k]
        if isinstance(v, bool) and bool not in types:
            raise Refused(f"{what}: {k} is a boolean")
        if not isinstance(v, types):
            raise Refused(f"{what}: {k} has the wrong type {type(v).__name__}")


def _short(v):
    """A value for a message: never the whole of a huge number or string."""
    r = repr(v)
    return r if len(r) <= 80 else r[:77] + "..."


def valid_path(p):
    """One of the inputs of the specification, section 1, in the form of section 5."""
    return p in (CATALOG_PATH, MAPPING_PATH) or NAMESPACE_ENTRY.fullmatch(p) is not None


def ruhefrist_fuer(bsi_datum):
    """The settle time in hours for a BSI commit with this committer date (specification, section 4)."""
    if not RFC3339.fullmatch(bsi_datum):
        raise Refused(f"bsi_datum {bsi_datum!r} is not an RFC 3339 date")
    s = bsi_datum.replace("Z", "+00:00")
    try:
        t = datetime.fromisoformat(s[:19] + s[-6:])  # without fractions of a second, which older Pythons refuse
    except ValueError:
        raise Refused(f"bsi_datum {bsi_datum!r} is not a valid date") from None
    return 12 if t < RUHEFRIST_WECHSEL else 1


def check_freigabe(f):
    """Every rule of the specification, section 3, that can be checked without the files."""
    _check_fields(f, FIELDS, "freigabe.json")
    if f["format"] != FORMAT:
        raise Refused(f"freigabe.json has format {_short(f['format'])}; this reader knows {FORMAT}")
    for k, want in (("bsi_repository", BSI_REPOSITORY), ("urheber", URHEBER), ("lizenz", LIZENZ),
                    ("lizenz_url", LIZENZ_URL)):
        if f[k] != want:
            raise Refused(f"freigabe.json: {k} is {_short(f[k])}, expected {want!r}")
    if f["veraendert"] is not False:
        raise Refused("freigabe.json says veraendert true; format 1 holds unchanged copies only")
    if not HEX40.fullmatch(f["bsi_commit"]) or not FB1.fullmatch(f["fb1"]):
        raise Refused("freigabe.json: bsi_commit or fb1 has the wrong form")
    stunden = ruhefrist_fuer(f["bsi_datum"])
    if f["ruhefrist_stunden"] != stunden:
        raise Refused(f"freigabe.json: ruhefrist_stunden is {_short(f['ruhefrist_stunden'])}, the BSI commit's date calls for {stunden}")
    durch, minuten = f["abgeloest_durch"], f["abgeloest_nach_minuten"]
    if f["ruhefrist_erfuellt"]:
        if durch is not None or minuten is not None:
            raise Refused("freigabe.json: ruhefrist_erfuellt is true, so abgeloest_durch and abgeloest_nach_minuten must be null")
    elif durch is None or minuten is None or not HEX40.fullmatch(durch) or not 0 <= minuten < stunden * 60:
        raise Refused("freigabe.json: ruhefrist_erfuellt is false, but abgeloest_durch or abgeloest_nach_minuten is wrong")
    dateien = f["dateien"]
    if not 1 <= len(dateien) <= MAX_FILES:
        raise Refused(f"freigabe.json lists {len(dateien)} files, expected 1 to {MAX_FILES}")
    previous = None
    for d in dateien:
        _check_fields(d, DATEI_FIELDS, "an entry of dateien")
        p = d["pfad"]
        if not valid_path(p):
            raise Refused(f"freigabe.json lists {_short(p)}, which is not an input path")
        if previous is not None and p.encode() <= previous.encode():
            raise Refused(f"freigabe.json: {p} is listed twice or out of order")
        previous = p
        limit = MAX_CATALOG_BYTES if p == CATALOG_PATH else MAX_OTHER_BYTES
        if not 0 <= d["groesse"] <= limit:
            raise Refused(f"{p}: size {_short(d['groesse'])} is outside 0 to {limit}")
        if not HEX40.fullmatch(d["blob"]) or not HEX64.fullmatch(d["sha256"]):
            raise Refused(f"{p}: blob or sha256 has the wrong form")
    paths = [d["pfad"] for d in dateien]
    if paths.count(CATALOG_PATH) != 1 or paths.count(MAPPING_PATH) != 1:
        raise Refused("freigabe.json must list exactly one catalog file and one mapping file")


def canonical(f):
    """The one byte form of freigabe.json (specification, section 3), as the Go code of catalog writes it: fields in
    the order of the specification, two spaces of indentation, non-ASCII as it is, no escaping of <, > and &, and
    U+2028 and U+2029 escaped (Go always escapes those two), one line feed at the end."""
    ordered = {k: f[k] for k in FIELDS}
    ordered["dateien"] = [{k: d[k] for k in DATEI_FIELDS} for d in f["dateien"]]
    text = json.dumps(ordered, indent=2, ensure_ascii=False).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return (text + "\n").encode("utf-8")


def _open_regular(open_file, what):
    """Open with open_file() and return the descriptor and its stat, if it is a regular file."""
    try:
        fd = open_file()
    except OSError as e:
        raise Refused(f"{what} cannot be opened as a regular file without following links: {e}") from None
    try:
        st = os.fstat(fd)  # the opened file itself: nothing can swap it between this check and the read
    except OSError as e:
        os.close(fd)
        raise Refused(f"{what} cannot be examined: {e}") from None
    if not stat.S_ISREG(st.st_mode):
        os.close(fd)
        raise Refused(f"{what} is not a regular file")
    return fd, st


def _read_at_most(fd, limit, what):
    """At most limit + 1 bytes: one more than allowed shows that there are too many."""
    chunks, total = [], 0
    try:
        while total <= limit:
            chunk = os.read(fd, min(1 << 20, limit + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
    except OSError as e:
        raise Refused(f"{what} cannot be read: {e}") from None
    finally:
        os.close(fd)
    return b"".join(chunks)


# O_NONBLOCK: opening a FIFO must not wait; for a regular file it changes nothing. O_NOCTTY: opening a tty device
# must not attach it to the process. Neither is a regular file, so both are refused after the open.
_FILE_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0)


def _open_in(folder_fd, path):
    """Open path below the folder without following any link, component by component."""
    parts = path.split("/")
    fd = os.dup(folder_fd)
    try:
        for part in parts[:-1]:
            nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nxt
        return os.open(parts[-1], _FILE_FLAGS, dir_fd=fd)
    finally:
        os.close(fd)


def read_need(path):
    """The list of requested paths from a freigabe-bedarf.json (specification, section 8)."""
    _require_platform()
    fd, st = _open_regular(lambda: os.open(path, _FILE_FLAGS), "the need")
    if st.st_size > MAX_NEED_BYTES:
        os.close(fd)
        raise Refused(f"the need is larger than {MAX_NEED_BYTES} bytes")
    data = _read_at_most(fd, MAX_NEED_BYTES, "the need")
    if len(data) > MAX_NEED_BYTES:
        raise Refused(f"the need is larger than {MAX_NEED_BYTES} bytes")
    need = _strict_json(data, "the need")
    _check_fields(need, NEED_FIELDS, "the need")
    if need["format"] != FORMAT:
        raise Refused(f"the need has format {_short(need['format'])}; this reader knows {FORMAT}")
    files = need["dateien"]
    if not 1 <= len(files) <= MAX_FILES:
        raise Refused(f"the need lists {len(files)} files, expected 1 to {MAX_FILES}")
    for p in files:
        if not isinstance(p, str) or not valid_path(p):
            raise Refused(f"the need lists {_short(p)}, which is not an input path")
    if files != sorted(set(files), key=lambda s: s.encode("utf-8")):
        raise Refused("the paths of the need are not unique and sorted by their bytes")
    return list(files)


def _require_platform():
    if not (os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_DIRECTORY")
            and hasattr(os, "O_NONBLOCK")):
        raise Refused("this platform cannot open files without following links; the reader refuses to run")


def _read_file(folder_fd, d):
    path, size = d["pfad"], d["groesse"]
    fd, st = _open_regular(lambda: _open_in(folder_fd, path), path)
    if st.st_size != size:
        os.close(fd)
        raise Refused(f"{path} has {st.st_size} bytes, freigabe.json says {size}")
    data = _read_at_most(fd, size, path)
    if len(data) != size:
        raise Refused(f"{path}: read {len(data)} bytes, freigabe.json says {size}")
    if hashlib.sha256(data).hexdigest() != d["sha256"]:
        raise Refused(f"{path}: SHA-256 differs from freigabe.json")
    return data


def read_state(folder, need):
    """The requested files of the released state in folder (specification, sections 6 to 9)."""
    _require_platform()
    try:
        folder_fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    except OSError as e:
        raise Refused(f"the folder cannot be opened: {e}") from None
    try:
        fd, st = _open_regular(lambda: _open_in(folder_fd, "freigabe.json"), "freigabe.json")
        if st.st_size > MAX_FREIGABE_BYTES:
            os.close(fd)
            raise Refused(f"freigabe.json is larger than {MAX_FREIGABE_BYTES} bytes")
        raw = _read_at_most(fd, MAX_FREIGABE_BYTES, "freigabe.json")
        if len(raw) > MAX_FREIGABE_BYTES:
            raise Refused(f"freigabe.json is larger than {MAX_FREIGABE_BYTES} bytes")
        f = _strict_json(raw, "freigabe.json")
        check_freigabe(f)
        # The identifier is the SHA-256 of these bytes: one state must have one identifier, so any other byte form
        # (line endings converted, JSON written anew by a program) is refused rather than given a second identifier.
        if raw != canonical(f):
            raise Refused("freigabe.json is not in the byte form of the specification, section 3")
        listed = {d["pfad"]: d for d in f["dateien"]}
        dateien = {}
        for p in need:
            if p not in listed:
                raise Refused(f"{p} is requested but not in this released state (removed or renamed by the BSI?)")
            dateien[p] = _read_file(folder_fd, listed[p])
    finally:
        os.close(folder_fd)
    return State(
        kennung="fg1:" + hashlib.sha256(raw).hexdigest(), bsi_commit=f["bsi_commit"], bsi_datum=f["bsi_datum"],
        fb1=f["fb1"], urheber=f["urheber"], lizenz=f["lizenz"], lizenz_url=f["lizenz_url"],
        veraendert=f["veraendert"], dateien=dateien,
    )


def main(argv):
    if len(argv) != 3:
        print("usage: read_freigabe.py <folder of a released state> <freigabe-bedarf.json>", file=sys.stderr)
        return 2
    try:
        state = read_state(argv[1], read_need(argv[2]))
    except Refused as e:
        print(f"read_freigabe: refused: {e}", file=sys.stderr)
        return 1
    print(json.dumps({
        "kennung": state.kennung, "bsi_commit": state.bsi_commit, "bsi_datum": state.bsi_datum,
        "dateien": {p: len(b) for p, b in state.dateien.items()},
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

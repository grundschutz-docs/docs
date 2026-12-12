#!/usr/bin/env python3
"""Lighthouse-Ergebnisse gegen die Schwellen pruefen und bei Abweichungen ein Issue pflegen.

Liest die Berichte, die `lhci autorun` schreibt (lhci-report/mobile und lhci-report/desktop, je mit manifest.json und
einem *.report.json je Lauf), und die Schwellen aus .github/lighthouse/mobile.json und desktop.json. Die Schwellen stehen
nur dort: es gibt keine zweite Liste, die auseinanderlaufen koennte.

Warum es das gibt: Auf /grundschutzpp/konf/ lag die Performance wochenlang bei 67 (mobil) und 73 (Desktop), obwohl alle
anderen Seiten bei 97 bis 100 liegen. Die Schwelle (0,9) ist eine Warnung, der Job blockiert nicht, und eine Warnung liest
niemand. Dieses Skript macht daraus ein Issue.

Aufruf:
  python3 scripts/lighthouse_melden.py [--berichte lhci-report] [--schwellen .github/lighthouse]      # nur ausgeben
  python3 scripts/lighthouse_melden.py --issue                                                       # Issue pflegen (gh)

Mit --issue: ein offenes Issue pro Problem (Titel TITEL, Label performance).
  - Abweichungen und kein offenes Issue: anlegen.
  - Abweichungen, offenes Issue, andere Menge als zuletzt gezeigt: ein Kommentar (nur bei Aenderung).
  - Keine Abweichungen, offenes Issue: ein Kommentar und schliessen.
Die Menge wird an einer Kennung im Text erkannt (<!-- lighthouse-menge:HASH -->), nicht an Zahlen, die bei jedem Lauf
etwas schwanken.

Je Seite und Messgroesse gilt der MEDIAN der Laeufe (der Runner schwankt; LHCI selbst nimmt den besten Lauf).
"""
import argparse
import hashlib
import json
import statistics
import subprocess
import sys
from pathlib import Path

TITEL = "Lighthouse: pages below the thresholds"
LABEL = "performance"
KENNUNG = "lighthouse-menge"
NAMEN = {"performance": "Performance", "accessibility": "Accessibility", "best-practices": "Best practices", "seo": "SEO"}


def lese_schwellen(ordner):
    """modus -> {Messgroesse: (Grenze, Stufe)}; Messgroessen: 'categories:performance' (minScore), 'cumulative-layout-shift' (max)."""
    out = {}
    for modus in ("mobile", "desktop"):
        konfig = json.loads((Path(ordner) / f"{modus}.json").read_text(encoding="utf-8"))
        out[modus] = {}
        for name, (stufe, opt) in konfig["ci"]["assert"]["assertions"].items():
            if "minScore" in opt:
                out[modus][name] = ("min", opt["minScore"], stufe)
            elif "maxNumericValue" in opt:
                out[modus][name] = ("max", opt["maxNumericValue"], stufe)
    return out


def seite_aus(url):
    teil = url.split("://", 1)[-1].split("/", 1)[-1]
    teil = teil.removesuffix("index.html").strip("/")
    return "/" + teil + ("/" if teil else "")


def lese_laeufe(ordner, modus):
    """Seite -> Liste von Laeufen {Kategorien, cls, tbt, lcp}. Fehlende Ordner ergeben leere Ergebnisse."""
    basis = Path(ordner) / modus
    laeufe = {}
    for bericht in sorted(basis.glob("*.report.json")):
        d = json.loads(bericht.read_text(encoding="utf-8"))
        a = d["audits"]
        laeufe.setdefault(seite_aus(d["requestedUrl"]), []).append(
            {
                "kategorien": {k: v["score"] for k, v in d["categories"].items()},
                "cumulative-layout-shift": a["cumulative-layout-shift"]["numericValue"],
                "tbt": a["total-blocking-time"]["numericValue"],
                "lcp": a["largest-contentful-paint"]["numericValue"],
            }
        )
    return laeufe


def abweichungen(ordner, schwellen):
    """Liste von Abweichungen: Modus, Seite, Messgroesse, Wert (Median), Grenze, Stufe, Kontext (TBT, LCP)."""
    gefunden = []
    for modus in ("mobile", "desktop"):
        for seite, laeufe in sorted(lese_laeufe(ordner, modus).items()):
            for name, (art, grenze, stufe) in schwellen[modus].items():
                if name.startswith("categories:"):
                    werte = [l["kategorien"][name.split(":", 1)[1]] for l in laeufe]
                else:
                    werte = [l[name] for l in laeufe]
                wert = statistics.median(werte)
                schlecht = wert < grenze if art == "min" else wert > grenze
                if schlecht:
                    gefunden.append(
                        {"modus": modus, "seite": seite, "messgroesse": name, "wert": wert, "grenze": grenze, "art": art, "stufe": stufe,
                         "tbt": statistics.median(l["tbt"] for l in laeufe), "lcp": statistics.median(l["lcp"] for l in laeufe), "laeufe": len(laeufe)}
                    )
    return gefunden


def menge(gefunden):
    """Kennung der Menge der Abweichungen (Modus, Seite, Messgroesse), unabhaengig von den Zahlen."""
    schluessel = sorted(f"{g['modus']}|{g['seite']}|{g['messgroesse']}" for g in gefunden)
    return hashlib.sha1("\n".join(schluessel).encode()).hexdigest()[:12]


def zahl(g):
    if g["messgroesse"].startswith("categories:"):
        return f"{g['wert'] * 100:.0f}", f"{g['grenze'] * 100:.0f}"
    return f"{g['wert']:.3f}", f"{g['grenze']:.3f}"


def text(gefunden, lauf_url=None):
    zeilen = [f"<!-- {KENNUNG}:{menge(gefunden)} -->", ""]
    if not gefunden:
        return "\n".join(zeilen + ["All pages are within the thresholds again."]) + "\n"
    zeilen += [
        "Lighthouse measured pages below the thresholds in `.github/lighthouse/`.",
        "",
        "| Page | Mode | Measure | Value | Threshold | Level | Blocking time (ms) | LCP (ms) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for g in gefunden:
        wert, grenze = zahl(g)
        name = NAMEN.get(g["messgroesse"].split(":", 1)[-1], g["messgroesse"])
        zeilen.append(f"| `{g['seite']}` | {g['modus']} | {name} | {wert} | {'≥' if g['art'] == 'min' else '≤'} {grenze} | {g['stufe']} | {g['tbt']:.0f} | {g['lcp']:.0f} |")
    zeilen += [
        "",
        "Value is the median of the runs on the CI runner (a shared machine, the numbers vary). "
        "The longest main-thread task is also checked by `scripts/tests/layout-thrash.test.cjs`, which blocks a pull request.",
    ]
    if lauf_url:
        zeilen += ["", f"Run: {lauf_url}"]
    return "\n".join(zeilen) + "\n"


# ---- gh (nur mit --issue, in der CI) ------------------------------------------------------------------------------
def gh(*args, **kw):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True, **kw).stdout


def pflege_issue(gefunden, lauf_url):
    body = text(gefunden, lauf_url)
    nummer = gh("issue", "list", "--state", "open", "--label", LABEL, "--search", f'"{TITEL}" in:title', "--json", "number", "--jq", ".[0].number // empty").strip()
    if not nummer:
        if gefunden:
            gh("issue", "create", "--title", TITEL, "--label", LABEL, "--body", body)
            print("Issue angelegt.")
        else:
            print("Keine Abweichungen, kein offenes Issue.")
        return
    letzte = gh("issue", "view", nummer, "--json", "body,comments", "--jq", "[.body, .comments[].body] | last")
    gezeigt = letzte.split(f"{KENNUNG}:", 1)[-1].split(" ", 1)[0] if KENNUNG in letzte else ""
    if gezeigt == menge(gefunden):
        print(f"Issue #{nummer} zeigt diesen Stand schon.")
    elif gefunden:
        gh("issue", "comment", nummer, "--body", body)
        print(f"Issue #{nummer} kommentiert (die Menge hat sich geaendert).")
    else:
        gh("issue", "comment", nummer, "--body", body)
        gh("issue", "close", nummer)
        print(f"Issue #{nummer} geschlossen (alles wieder in den Schwellen).")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--berichte", default="lhci-report")
    p.add_argument("--schwellen", default=".github/lighthouse")
    p.add_argument("--issue", action="store_true", help="Issue per gh pflegen (sonst nur ausgeben)")
    p.add_argument("--lauf-url", default=None)
    a = p.parse_args(argv)
    gefunden = abweichungen(a.berichte, lese_schwellen(a.schwellen))
    print(text(gefunden, a.lauf_url))
    if a.issue:
        pflege_issue(gefunden, a.lauf_url)
    return 0


if __name__ == "__main__":
    sys.exit(main())

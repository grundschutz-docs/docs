"""Jede gebaute Seite hat eine Content-Security-Policy, die genau ihre Skripte erlaubt.

scripts/csp.mjs schreibt die Richtlinie nach dem Build. Dieser Test rechnet auf einem zweiten Weg nach
(Python statt Node, eigene Erkennung der Skripte): Fehlt einer Seite die Richtlinie, steht sie hinter einem
Skript oder fehlt der Hash eines Inline-Skripts, blockiert der Browser etwas oder schuetzt nichts.
Gemeinsame Annahme beider Wege: was zwischen <script> und </script> steht, ist der Text, den der Browser hasht.
Das prueft nur der Browser-Test (csp.test.cjs).

Liest dist/ (vorher pnpm run build). Ohne dist/ schlaegt der Test fehl, statt still nichts zu pruefen.
"""
import base64
import hashlib
import re
import unittest
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent.parent / "dist"
META = re.compile(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', re.I)
SKRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script\b[^>]*>", re.S | re.I)
NICHT_AUSGEFUEHRT = re.compile(r'type="(application/(ld\+)?json|text/pagefind-template)"', re.I)


def sha(text):
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode() + "'"


def probleme(html):
    metas = META.findall(html)
    if len(metas) != 1:
        return [f"{len(metas)} CSP-meta statt 1"]
    out = []
    policy = metas[0]
    direktiven = {d.split(" ", 1)[0]: d for d in policy.split("; ")}
    script_src = direktiven.get("script-src", "")
    if not script_src:
        out.append("kein script-src")
    if "'unsafe-inline'" in script_src or "'unsafe-eval'" in script_src:
        out.append("script-src erlaubt unsafe-inline/unsafe-eval")
    if direktiven.get("object-src") != "object-src 'none'":
        out.append("object-src nicht 'none'")
    erstes = html.find("<script")
    if erstes != -1 and html.find("Content-Security-Policy") > erstes:
        out.append("CSP steht hinter dem ersten Skript")
    erlaubt = set(script_src.split())
    for attrs, body in SKRIPT.findall(html):
        if "src=" in attrs or NICHT_AUSGEFUEHRT.search(attrs) or not body:
            continue
        if sha(body) not in erlaubt:
            out.append(f"Inline-Skript ohne Hash: {body.strip()[:60]!r}")
    return out


class Csp(unittest.TestCase):
    def test_jede_seite(self):
        seiten = sorted(DIST.rglob("*.html"))
        self.assertGreater(len(seiten), 400, "dist/ fehlt oder ist unvollstaendig (pnpm run build)")
        fehler = {}
        for p in seiten:
            pr = probleme(p.read_text(encoding="utf-8"))
            if pr:
                fehler[str(p.relative_to(DIST))] = pr
        self.assertEqual(dict(list(fehler.items())[:10]), {}, f"{len(fehler)} Seiten mit Problemen")

    def test_gegenprobe(self):
        html = (DIST / "index.html").read_text(encoding="utf-8")
        self.assertEqual(probleme(html), [])
        # Ein Hash fehlt.
        policy = META.search(html).group(1)
        erster_hash = re.search(r"'sha256-[^']+'", policy).group(0)
        self.assertTrue(any("ohne Hash" in p for p in probleme(html.replace(erster_hash, "", 1))))
        # Ein neues Inline-Skript ohne Hash.
        self.assertTrue(any("ohne Hash" in p for p in probleme(html.replace("</body>", "<script>x()</script></body>"))))
        # unsafe-inline in script-src.
        self.assertTrue(probleme(html.replace("script-src 'self'", "script-src 'self' 'unsafe-inline'")))
        # Keine Richtlinie.
        self.assertTrue(probleme(META.sub("", html)))


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Baut src/assets/fonts/pfeile.woff2: nur die Pfeile, die Karla und Fraunces nicht enthalten.

Masse in Einheiten von Karla (2000 je Geviert): Die Strichstaerke folgt Karlas Bindestrich ueber die
Gewichtsachse, damit ein Pfeil in fettem Text nicht duenner wirkt als die Buchstaben; der Kopf waechst
etwas mit. Gerade Strichenden. Braucht fonttools und brotli.  Aufruf: python3 design/pfeile-schrift.py
"""
import math
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import newTable
from fontTools.ttLib.tables.TupleVariation import TupleVariation

MITTE, KOPF, RAND = 540, 410, 100  # Schaftmitte, halbe Kopfhoehe und Kopflaenge bei 400, Seitenabstand
STAERKE = {200: 65, 400: 136, 800: 280}  # Karlas Bindestrich je Gewicht
# Zwischen 400 und 800 ist Karla nicht linear (500: 166, 600: 187, 700: 206)
AVAR = {-1.0: -1.0, 0.0: 0.0, 0.25: 0.208, 0.5: 0.354, 0.75: 0.486, 1.0: 1.0}
BREITE = {"arrowleft": 1700, "arrowright": 1700, "arrowboth": 2000}
ZEICHEN = {0x2190: "arrowleft", 0x2192: "arrowright", 0x2194: "arrowboth"}


def spitze_rechts(x, t):
    """Punkte der rechten Spitze bei x, von der oberen zur unteren Schaftkante; Armende senkrecht zum Strich."""
    hoch = KOPF + (t - 136) * 0.6
    lang = KOPF + (t - 136) * 0.48
    arm = math.hypot(hoch, lang)
    innen_x = x - lang - t * hoch / arm
    innen_y = MITTE + hoch - t * lang / arm
    ecke_x = innen_x + (innen_y - (MITTE + t / 2)) / (hoch / arm) * lang / arm
    oben = [(ecke_x, MITTE + t / 2), (innen_x, innen_y), (x - lang, MITTE + hoch), (x, MITTE)]
    return oben + [(px, 2 * MITTE - py) for px, py in reversed(oben[:-1])]


def spitze_links(x, t):
    """Gespiegelt, von der unteren zur oberen Schaftkante."""
    return [(2 * x - px, 2 * MITTE - py) for px, py in spitze_rechts(x, t)]


def formen(t):
    rechts = BREITE["arrowright"] - RAND
    return {
        ".notdef": [],
        "arrowleft": [(rechts, MITTE + t / 2), (rechts, MITTE - t / 2), *spitze_links(RAND, t)],
        "arrowright": [(RAND, MITTE - t / 2), (RAND, MITTE + t / 2), *spitze_rechts(rechts, t)],
        "arrowboth": [*spitze_rechts(BREITE["arrowboth"] - RAND, t), *spitze_links(RAND, t)],
    }


def glyphe(punkte):
    stift = TTGlyphPen(None)
    if punkte:
        punkte = [(round(x), round(y)) for x, y in punkte]
        stift.moveTo(punkte[0])
        for punkt in punkte[1:]:
            stift.lineTo(punkt)
        stift.closePath()
    return stift.glyph()


meister = {gewicht: {n: glyphe(p) for n, p in formen(t).items()} for gewicht, t in STAERKE.items()}
basis = meister[400]
namen = list(basis)

fb = FontBuilder(2000, isTTF=True)
fb.setupGlyphOrder(namen)
fb.setupCharacterMap(ZEICHEN)
fb.setupGlyf(basis)
fb.setupHorizontalMetrics({n: (BREITE.get(n, 600), getattr(basis[n], "xMin", 0)) for n in namen})
fb.setupHorizontalHeader(ascent=1834, descent=-504)
fb.setupNameTable({"familyName": "GSDocs Pfeile", "styleName": "Regular"})
fb.setupOS2(sTypoAscender=1834, sTypoDescender=-504, usWinAscent=1834, usWinDescent=504)
fb.setupPost()
fb.setupFvar([("wght", 200, 400, 800, "Weight")], [])
abweichungen = {}
for name in namen[1:]:
    abweichungen[name] = []
    for gewicht, bereich in ((200, (-1.0, -1.0, 0.0)), (800, (0.0, 1.0, 1.0))):
        deltas = [(a - c, b - d) for (a, b), (c, d) in zip(meister[gewicht][name].coordinates, basis[name].coordinates)]
        abweichungen[name].append(TupleVariation({"wght": bereich}, deltas + [(0, 0)] * 4))
fb.setupGvar(abweichungen)
fb.font["avar"] = newTable("avar")
fb.font["avar"].segments = {"wght": AVAR}
fb.font.flavor = "woff2"
fb.font.recalcTimestamp = False
fb.font["head"].created = fb.font["head"].modified = 3_000_000_000  # fest, damit gleiche Eingabe gleiche Datei ergibt
ziel = Path(__file__).resolve().parent.parent / "src" / "assets" / "fonts" / "pfeile.woff2"
fb.save(ziel)
print(ziel.name, ziel.stat().st_size, "Byte")

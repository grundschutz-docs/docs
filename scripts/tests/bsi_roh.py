"""Rohdaten des BSI lesbar machen, ohne den Generator (fuer die Tests, die bewusst einen eigenen Weg gehen).

Seit dem BSI-Stand vom 2026-12-18 ist die "id" von Praktiken, Gruppen, Anforderungen und Parametern "_<uuid>", die
lesbare Kennung steht im Prop "label". Diese zweite, eigene Umsetzung ersetzt die id von Gruppen und Anforderungen
durch das label und Verweise "#_<uuid>" durch "#<Kennung>". Der Generator hat dafuer normalisiere_bsi_format(); dass
beide dasselbe ergeben, prueft test_bsi_format.py. Aeltere Staende kommen unveraendert zurueck."""
import copy
import re

UUID_ID = re.compile(r"_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def kennung(knoten):
    i = knoten.get("id")
    if isinstance(i, str) and UUID_ID.fullmatch(i):
        werte = [p.get("value") for p in knoten.get("props", []) or [] if p.get("name") == "label"]
        if len(werte) != 1:
            raise AssertionError(f"{i}: {len(werte)} label statt genau einem")
        return werte[0]
    return i


def lesbar(katalog):
    """Kopie des Katalogs (der Inhalt von "catalog") mit lesbaren ids; Parameter behalten ihre id."""
    k = copy.deepcopy(katalog)
    alt_zu_neu = {}

    def gehe(knoten):
        for teil in ("groups", "controls"):
            for x in knoten.get(teil, []) or []:
                neu = kennung(x)
                alt_zu_neu[x["id"]] = neu
                if UUID_ID.fullmatch(str(x["id"])) and teil == "controls":
                    x["props"] = [p for p in x.get("props", []) if p.get("name") != "label"]
                x["id"] = neu
                gehe(x)

    gehe(k)

    def verweise(knoten):
        for teil in ("groups", "controls"):
            for x in knoten.get(teil, []) or []:
                for link in x.get("links", []) or []:
                    h = link.get("href", "")
                    if h.startswith("#") and h[1:] in alt_zu_neu:
                        link["href"] = "#" + alt_zu_neu[h[1:]]
                verweise(x)

    verweise(k)
    return k

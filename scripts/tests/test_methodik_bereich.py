"""Der Methodik-Bereich (Seiten, Datenquelle, Seitenleiste) ist in sich stimmig und nicht als Entwurf veröffentlicht.

Der Bereich liegt in src/content/docs/<basis>/ (im Entwurf methodik-neu, nach dem Austausch methodik). Jede
Tatsache steht einmal in src/lib/methodik-fakten.json; die Seiten und Bausteine zeigen sie nur an. Geprüft wird
ohne Build:

- Dateien und Seitenliste der Datenquelle sind dieselben, jede Seite trägt den Kopf mit ihrem eigenen Namen,
- jede Kapitelangabe nennt ein Kapitel, das der Standard 300-1 hat (Liste in der Datenquelle),
- Begriffe haben eine Kennung, einen Text und ein Kapitel, und "siehe auch" zeigt auf vorhandene Begriffe,
- die Schrittseiten haben die feste Gliederung in fester Reihenfolge,
- Links in den Bereich sind absolut und tragen die aktuelle Basis (der Link-Prüfer des Projekts verbietet relative
  Links); nach dem Austausch des Ordnernamens darf "methodik-neu" nirgends mehr im Quelltext stehen,
- jede Seite steht in der Seitenleiste,
- die Sperre: Ein Entwurf darf nicht in die veröffentlichte Fassung. Ohne METHODIK_ENTWURF_ERLAUBT=1 schlägt der
  Test fehl, solange der Bereich noch methodik-neu heißt oder "entwurf" in der Datenquelle an ist. Die CI setzt
  die Variable nicht; wer lokal am Entwurf arbeitet, setzt sie (scripts/pruefen-lokal.sh tut es nicht).
"""
import json
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
FAKTEN = ROOT / "src" / "lib" / "methodik-fakten.json"
DOCS = ROOT / "src" / "content" / "docs"
KONFIG = ROOT / "astro.config.mjs"
sys.path.insert(0, str(ROOT / "scripts"))
import zeichnungen_verzeichnis  # noqa: E402

GLIEDERUNG = ["Ziel", "Eingaben", "Was zu tun ist", "Ergebnis", "Stolpersteine", "Im Standard und im Katalog"]


def lade():
    return json.loads(FAKTEN.read_text(encoding="utf-8"))


def bereich(fakten):
    return DOCS / fakten["basis"].strip("/")


def datei(fakten, slug):
    return bereich(fakten) / ((slug or "index") + ".mdx")


class Bereich(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = lade()
        cls.dir = bereich(cls.f)

    def test_dateien_und_seitenliste_sind_dieselben(self):
        slugs = [s["slug"] for s in self.f["seiten"]]
        self.assertEqual(len(slugs), len(set(slugs)), "doppelter Slug")
        vorhanden = {p.stem if p.stem != "index" else "" for p in self.dir.glob("*.mdx")}
        self.assertEqual(sorted(vorhanden), sorted(slugs))

    def test_kapitel_gibt_es_im_standard(self):
        gueltig = set(self.f["standard"]["kapitel"])
        self.assertEqual(len(gueltig), 52, "48 Kapitel und 4 Anhänge")
        genannt = [(s["slug"] or "Überblick", k) for s in self.f["seiten"] for k in s.get("kapitel", [])]
        genannt += [(f"Schritt {s['nr']}", s["kapitel"]) for s in self.f["schritte"]]
        genannt += [(b["id"], b["kapitel"]) for b in self.f["begriffe"]]
        genannt += [("ketten", self.f["ketten"]["kapitel"]), ("risiko", self.f["risiko"]["kapitel"]), ("nichterfuellung", self.f["nichterfuellung"]["kapitel"]), ("geschaeftsprozess", self.f["geschaeftsprozess"]["kapitel"]), ("entscheidungen", self.f["entscheidungen"]["kapitel"])]
        genannt += [("entscheidung " + p["was"], p["kap"]) for p in self.f["entscheidungen"]["punkte"]]
        genannt += [("umsetzung " + x["name"], x["kap"]) for x in self.f["umsetzung"]["stationen"]] + [("umsetzung prüfung", self.f["umsetzung"]["pruefung"]["kap"]), ("umsetzung rück", self.f["umsetzung"]["rueck"]["kap"])]
        u = self.f["ueberwachung"]
        genannt += [("überwachung " + x["name"], x["kap"]) for x in u["pruefen"] + u["verbessern"]] + [("überwachung plan", u["plan"]["kap"]), ("überwachung risiko", u["risiko"]["kap"]), ("überwachung auslöser", u["risiko"]["quelle"])]
        w = self.f["wirkung"]
        genannt += [("wirkung " + e["name"], k.strip()) for e in w["ergebnisse"] for k in e["kap"].split(",")] + [("wirkung rück", w["rueck"]["kap"]), ("wirkung ziel", w["ziel"]["kap"])]
        genannt += [("auslöser " + str(a["nr"]), k.strip()) for a in self.f["risiko"]["ausloeser"] for k in a["quelle"].split(",")]
        self.assertEqual([w for w in genannt if w[1] not in gueltig], [])

    def test_schritte(self):
        self.assertEqual([s["nr"] for s in self.f["schritte"]], [1, 2, 3, 4, 5])
        slugs = {s["slug"] for s in self.f["seiten"]}
        for s in self.f["schritte"]:
            self.assertIn(s["seite"], slugs, f"Schritt {s['nr']} ohne Seite")

    def test_abhaengigkeitsketten(self):
        """Die Zeichnung zu 3.2: bei hohem Schutzbedarf die Kette, bei normalem nur ein Teil davon (ein Minimum)."""
        k = self.f["ketten"]
        n = len(k["glieder"])
        self.assertEqual(n, 5)
        for art in ("hoch", "normal"):
            for von, nach in k[art]:
                self.assertTrue(0 <= von < nach < n, f"{art}: {von}->{nach}")
        self.assertEqual(k["hoch"], [[i, i + 1] for i in range(n - 1)], "hoher Schutzbedarf: lückenlose Kette")
        # normal: nur Paare zwischen Gliedern, die es auch bei hohem Schutzbedarf gibt, und keines mit dem Geschäftsprozess
        self.assertTrue(all(0 not in paar for paar in k["normal"]), "normal: der Geschäftsprozess gehört nicht dazu (3.2)")
        self.assertEqual(len(k["normal"]), 2)

    def test_kein_wort_klebt_am_span_nach_dem_zeilenumbruch(self):
        """Astro entfernt Leerraum am Zeilenende vor einem Tag: "von\n<span>fünf</span>" wird zu "vonfünf". Es ist
        dreimal passiert (alle in Bildtiteln). Zwischen Wort und Span muss {' '} stehen."""
        klebt = []
        for f in sorted((ROOT / "src" / "components").glob("Methodik*.astro")):
            text = f.read_text(encoding="utf-8")
            for m in re.finditer(r"[^\s{}>]\n[ \t]*<span", text):
                klebt.append(f"{f.name}: ...{text[max(0, m.start() - 20):m.end()].strip()!r}")
        self.assertEqual(klebt, [])

    def test_mindestkriterien_phasen_und_ausloeser(self):
        """Anhang 3: 35 Kriterien in vier Phasen und einer phasenübergreifenden Gruppe ohne Lücke; die drei Auslöser liegen in der letzten Phase."""
        r = self.f["risiko"]
        naechstes = 1
        for ph in r["phasen"]:
            self.assertEqual(ph["von"], naechstes, f"{ph['name']}: Lücke oder Überlappung")
            self.assertLessEqual(ph["von"], ph["bis"])
            naechstes = ph["bis"] + 1
        self.assertEqual(naechstes - 1, r["anzahl"])
        self.assertEqual(r["anzahl"], 35)
        letzte = r["phasen"][-1]
        self.assertEqual([a["nr"] for a in r["ausloeser"]], [32, 33, 34])
        for a in r["ausloeser"]:
            self.assertTrue(letzte["von"] <= a["nr"] <= letzte["bis"])
        # Neutralität (Aufträge je Seite): in den Auslösern kein "dauerhaft" als eigene Kategorie
        self.assertTrue(all("dauerhaft" not in a["text"].lower() for a in r["ausloeser"]))

    def test_ablauf_nach_4_1_2_bleibt_neutral(self):
        """Regeln aus arbeit/methodik-seitenauftraege.md: das Kapitel steht im Titel, "dauerhaft" nie allein, genau ein
        goldener Zweig, und der Hinweis der Zeichnung nennt 4.1.1 und 2.11."""
        n = self.f["nichterfuellung"]
        self.assertEqual(n["kapitel"], "4.1.2")
        self.assertEqual([a["verb"] for a in n["aeste"]], ["KANN", "SOLLTE", "SOLLTE", "MUSS"])
        self.assertEqual(sum(1 for a in n["aeste"] if a.get("gold")), 1)
        texte = " ".join([n["vorweg"], n["hinweis"]] + [a.get("bedingung") or "" for a in n["aeste"]] + [f for a in n["aeste"] for f in a["folgen"]])
        self.assertNotIn("dauerhaft", texte.lower(), "bare 'dauerhaft' ist ein eigener Begriff je Kapitel")
        self.assertNotRegex(texte.lower(), r"widersprüch|unklar|\bsomit\b|\balso\b")
        for k in ("4.1.1", "2.11"):
            self.assertIn(k, n["hinweis"])

    def test_offenes_risiko_geht_an_die_institutionsleitung(self):
        """4.1.1: Das noch nicht mitigierte Risiko eingeplanter Anforderungen wird der Institutionsleitung mitgeteilt, sie
        traegt es. 2.11: Sie gibt das identifizierte Risiko frei. Ging beim Umbau am 2026-12-25 auf den deutschen Seiten
        verloren (Befund methodik-offenes-risiko-institutionsleitung)."""
        docs = Path(__file__).resolve().parents[2] / "src" / "content" / "docs"
        for name in ("nichterfuellung", "realisierung", "beispiel"):
            text = (docs / "methodik" / f"{name}.mdx").read_text(encoding="utf-8")
            self.assertRegex(text, r"noch nicht mitigierte.{0,80}Risiko identifizieren und der Institutionsleitung mitteilen", name)
            self.assertRegex(text, r"(muss die Institutionsleitung tragen|[Ss]ie muss das Risiko tragen|die es tragen muss)", name)
        for name in ("nichterfuellung", "realisierung"):
            text = (docs / "methodik" / f"{name}.mdx").read_text(encoding="utf-8")
            self.assertRegex(text, r"Das identifizierte Risiko muss die Institutionsleitung freigeben|die Institutionsleitung muss das identifizierte Risiko freigeben", name)
        englisch = (docs / "en" / "methodik.mdx").read_text(encoding="utf-8")
        self.assertRegex(englisch, r"communicated to top management\. Top management has to bear the risk")
        self.assertRegex(englisch, r"top management has to approve the identified risk \(2\.11\)")

    def test_zeichnungen_haben_eine_nummer_und_eine_quelle(self):
        """Das Planschild jeder Zeichnung (Nummer, Quelle) kommt aus der Datenquelle: Nummern eindeutig und lückenlos,
        jede Quelle nennt Kapitel, die der Standard hat."""
        z = self.f["zeichnungen"]
        self.assertEqual(sorted(v["nr"] for v in z.values()), list(range(1, len(z) + 1)))
        gueltig = set(self.f["standard"]["kapitel"])
        for name, v in z.items():
            for teil in v["quelle"].replace("Kapitel ", "").split(", "):
                self.assertIn(teil, gueltig, f"{name}: {teil}")

    def test_jede_zeichnung_hat_eine_komponente_und_steht_einmal_auf_einer_seite(self):
        """Nichts vergessen: Das Verzeichnis (aus dem Quelltext abgeleitet) und die Datenquelle stimmen überein.
        Jede Nummer hat genau eine Komponente, jede Zeichnungs-Komponente hat eine Nummer, jede Zeichnung steht
        genau einmal auf genau einer Seite."""
        liste = zeichnungen_verzeichnis.verzeichnis()
        for z in liste:
            self.assertEqual(len(z["komponenten"]), 1, f"{z['id']}: Komponenten {z['komponenten']}")
            self.assertEqual(len(z["orte"]), 1, f"{z['id']}: Orte {z['orte']}")
        mit_nummer = {k for z in liste for k in z["komponenten"]}
        alle = {k for ks in zeichnungen_verzeichnis.komponenten_je_zeichnung().values() for k in ks}
        self.assertEqual(alle - mit_nummer, set(), "Komponente zeichnet, steht aber nicht in der Datenquelle")
        ids = set(zeichnungen_verzeichnis.komponenten_je_zeichnung())
        self.assertEqual(ids - set(self.f["zeichnungen"]), set(), "id ohne Eintrag in der Datenquelle")

    def test_verzeichnis_der_zeichnungen_nennt_die_wirkliche_seite(self):
        """Die Seitenangabe im Zeichnungsverzeichnis (Datenquelle) stimmt mit dem überein, was im Quelltext eingebaut ist."""
        slugs = {s["slug"] for s in self.f["seiten"]}
        for z in zeichnungen_verzeichnis.verzeichnis():
            eintrag = self.f["zeichnungen"][z["id"]]
            self.assertTrue(eintrag["kurz"].strip(), f"{z['id']}: kein Kurztitel")
            self.assertIn(eintrag["seite"], slugs, f"{z['id']}: Seite unbekannt")
            self.assertEqual([o[0] for o in z["orte"]], [eintrag["seite"] or "index"], z["id"])

    def test_wirkungskette_ausloeser_stimmen_mit_dem_lineal_ueberein(self):
        """Die drei Auslöser der Wirkungskette sind genau die Kriterien 32 bis 34 des Lineals, je an einem Ergebnis."""
        w = self.f["wirkung"]
        nr = sorted(e["ausloeser"] for e in w["ergebnisse"] if e["ausloeser"])
        self.assertEqual(nr, sorted(a["nr"] for a in self.f["risiko"]["ausloeser"]))
        self.assertTrue(all(e["kurz"].strip() for e in w["ergebnisse"] if e["ausloeser"]))
        schritte = [e["schritt"] for e in w["ergebnisse"]]
        self.assertEqual(schritte, sorted(schritte), "Ergebnisse folgen den Schritten")

    def test_beispiel_assets_passen_zu_kategorien_und_prozessen(self):
        """Tannenhof: jedes Asset nennt eine Kategorie des Katalogs und bekannte Prozesse; der Serverraum trägt beide."""
        bsp = self.f["beispiel"]
        zahlen = json.loads((ROOT / "src" / "data" / "methodik-zahlen.json").read_text(encoding="utf-8"))
        kategorien = {k["name"] for k in zahlen["kategorien"]}
        ids = {p["id"] for p in bsp["prozesse"]}
        for a in bsp["assets"]:
            self.assertIn(a["kategorie"], kategorien, a["name"])
            self.assertTrue(a["prozesse"] and set(a["prozesse"]) <= ids, a["name"])
        self.assertEqual([a["kategorie"] for a in bsp["assets"]], [a["kategorie"] for a in zahlen["beispiel"]["assets"]],
                         "Zahlen veraltet: Generator neu laufen lassen")
        self.assertEqual(next(a for a in bsp["assets"] if a["kategorie"] == "Serverräume")["prozesse"], list(ids and [p["id"] for p in bsp["prozesse"]]))

    def test_aussagen_nach_dem_gegenlesen_gegen_den_standard(self):
        """Korrekturen aus dem Gegenlesen gegen den Standardtext (2026-12-24), damit sie nicht zurückkehren:
        2.10 nennt die Themen "insbesondere" (nicht abschließend), 4.3 verlangt die dokumentierende oder prüfende Person
        (nicht die verantwortliche), die Vorschläge aus 6.3 gehen in einen eigenen Plan, der in den Umsetzungsplan
        aufgenommen wird, und die Einleitung von Kapitel 6 nennt Schwachstellen und geänderte Bedrohungslagen."""
        f = self.f
        self.assertIn("relevanten", f["entscheidungen"]["leitung"])
        komp = (ROOT / "src" / "components" / "MethodikEntscheidungen.astro").read_text(encoding="utf-8")
        self.assertIn("Unter anderem", komp)
        self.assertIn("nicht abschließend", komp)
        notizen = {x["kap"]: x["notiz"] for x in f["umsetzung"]["stationen"]}
        self.assertIn("prüfende Person", notizen["4.3"])
        self.assertNotIn("verantwortlich", notizen["4.3"])
        self.assertIn("Vorgehen", notizen["4.4"])
        self.assertIn("Korrektur- und Verbesserungsplan", f["umsetzung"]["rueck"]["text"])
        self.assertIn("Korrektur- und Verbesserungsplan", f["wirkung"]["rueck"]["text"])
        self.assertIn("Schwachstellen", f["ueberwachung"]["risiko"]["text"])
        self.assertEqual(f["ueberwachung"]["risiko"]["quelle"], "6")

    def test_umbruchfunktion_liefert_keine_leere_zeile(self):
        """Ein zu langes erstes Wort darf keine leere Zeile vorwegschieben (Fall "Kontinuierliche Verbesserung")."""
        text = (ROOT / "src" / "lib" / "zeichnen.ts").read_text(encoding="utf-8")
        self.assertIn("if (zeile && (zeile + ' ' + wort)", text, "umbrechen() schiebt eine leere Zeile vor")

    def test_keine_komponente_hat_eine_eigene_kopie_der_hilfen(self):
        """umbrechen() und die Stationszeichen stehen einmal (src/lib/zeichnen.ts, MethodikAbb.astro), nicht je Komponente."""
        for f in sorted((ROOT / "src" / "components").glob("Methodik*.astro")):
            text = f.read_text(encoding="utf-8")
            self.assertNotIn("const umbrechen", text, f"{f.name}: eigene Kopie von umbrechen()")
            if f.name != "MethodikAbb.astro":
                for kl in ("mk-punkt-tinte", "mk-nr-gross", "mk-nr", "mk-name", "mk-kursiv", "mk-kursiv-klein", "mk-modal"):
                    self.assertNotRegex(text, r"\.mk-abb \." + kl + r"\s*[,{]", f"{f.name}: eigene Regel für .{kl}")
            else:
                self.assertIn(".mk-abb .mk-punkt-tinte", text)

    def test_geschaeftsprozess_vier_kriterien_fuenf_angaben(self):
        """Anhang 2: vier Kriterien, fünf Angaben (die Zahlen stehen im Bildtitel)."""
        g = self.f["geschaeftsprozess"]
        self.assertEqual(len(g["kriterien"]), 4)
        self.assertEqual(len(g["felder"]), 5)
        self.assertTrue(all(k["kurz"].strip() and k["text"].strip() for k in g["kriterien"]))
        self.assertTrue(all(f["name"].strip() and f["text"].strip() for f in g["felder"]))

    def test_fuenf_entscheidungen_der_leitung(self):
        """2.10: die Leitung entscheidet über fünf Dinge; die Verben sind "festlegen" oder "freigeben"."""
        e = self.f["entscheidungen"]
        self.assertEqual(len(e["punkte"]), 5)
        self.assertTrue(all(p["verb"] in ("festlegen", "freigeben") for p in e["punkte"]))

    def test_umsetzung_fuenf_stationen_in_reihenfolge(self):
        """Kapitel 4: fünf Stationen 4.1 bis 4.5 in dieser Reihenfolge."""
        k = [x["kap"] for x in self.f["umsetzung"]["stationen"]]
        self.assertEqual(k, ["4.1", "4.2", "4.3", "4.4", "4.5"])

    def test_ueberwachung_kapitel_5_und_6_vollstaendig(self):
        """5.1 bis 5.5 und 6.1 bis 6.4 in dieser Reihenfolge; die Modalverben sind je Kapitel gemischt, keines gilt als einziger "muss"-Block."""
        u = self.f["ueberwachung"]
        self.assertEqual([x["kap"] for x in u["pruefen"]], ["5.1", "5.2", "5.3", "5.4", "5.5"])
        self.assertEqual([x["kap"] for x in u["verbessern"]], ["6.1", "6.2", "6.3", "6.4"])
        self.assertNotRegex(" ".join(x["modal"] for x in u["pruefen"]), r"einzig", "5.4 ist nicht der einzige muss-Block (5.2.1 hat auch müssen)")

    def test_begriffe(self):
        ids = [b["id"] for b in self.f["begriffe"]]
        self.assertEqual(len(ids), len(set(ids)), "doppelte Kennung")
        for b in self.f["begriffe"]:
            with self.subTest(b["id"]):
                self.assertRegex(b["id"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
                self.assertTrue(b["begriff"].strip() and b["text"].strip().endswith("."))
                self.assertTrue(set(b.get("siehe", [])) <= set(ids), "siehe auch: unbekannter Begriff")

    def test_jede_seite_hat_kopf_und_beschreibung(self):
        for s in self.f["seiten"]:
            slug = s["slug"]
            with self.subTest(slug or "Überblick"):
                text = datei(self.f, slug).read_text(encoding="utf-8")
                kopf = re.match(r"---\n(.*?)\n---\n", text, re.S)
                self.assertIsNotNone(kopf, "Frontmatter fehlt")
                self.assertRegex(kopf.group(1), r"(?m)^title: \"[^\"]+\"$")
                self.assertRegex(kopf.group(1), r"(?m)^description: \"[^\"]{40,200}\"$")
                self.assertIn(f'<MethodikKopf seite="{slug}" />', text)

    def test_schrittseiten_haben_die_feste_gliederung(self):
        for s in self.f["seiten"]:
            if s["art"] != "schritt":
                continue
            with self.subTest(s["slug"]):
                text = datei(self.f, s["slug"]).read_text(encoding="utf-8")
                ueberschriften = re.findall(r"(?m)^## (.+)$", text)
                self.assertEqual(ueberschriften, GLIEDERUNG)

    def test_links_in_den_bereich_tragen_die_aktuelle_basis(self):
        basis = self.f["basis"]
        for datei_ in self.dir.glob("*.mdx"):
            text = datei_.read_text(encoding="utf-8")
            for ziel in re.findall(r'(?:\]\(|href=")(/methodik(?:-neu)?/)', text):
                self.assertEqual(ziel, basis, f"{datei_.name}: Link auf {ziel}, die Basis ist {basis}")

    def test_nach_dem_austausch_bleibt_kein_methodik_neu_im_quelltext(self):
        if self.f["basis"] == "/methodik-neu/":
            self.skipTest("noch Entwurf")
        reste = [str(p.relative_to(ROOT)) for p in list((ROOT / "src").rglob("*")) + [KONFIG]
                 if p.is_file() and p.suffix in {".mdx", ".md", ".astro", ".ts", ".json", ".mjs"}
                 and "methodik-neu" in p.read_text(encoding="utf-8")]
        self.assertEqual(reste, [], "Reste des Entwurfsnamens nach dem Austausch")

    def test_blaettern_beginnt_und_endet_im_bereich(self):
        """Starlight blättert in der Reihenfolge der Seitenleiste. Der Überblick darf nicht auf die alte Seite
        zurückführen (prev: false), der Spickzettel nicht auf die nächste Gruppe (next: false)."""
        erste = datei(self.f, "").read_text(encoding="utf-8")
        letzte = datei(self.f, self.f["seiten"][-1]["slug"]).read_text(encoding="utf-8")
        self.assertRegex(erste.split("---")[1], r"(?m)^prev: false$")
        self.assertRegex(letzte.split("---")[1], r"(?m)^next: false$")

    def test_jede_seite_steht_in_der_seitenleiste(self):
        konfig = KONFIG.read_text(encoding="utf-8")
        basis = self.f["basis"].strip("/")
        for s in self.f["seiten"]:
            slug = basis + ("/" + s["slug"] if s["slug"] else "")
            self.assertRegex(konfig, r"slug: '" + re.escape(slug) + r"'", f"{slug} fehlt in astro.config.mjs")

    def test_sperre_ein_entwurf_wird_nicht_veroeffentlicht(self):
        als_entwurf = self.f["basis"] == "/methodik-neu/"
        # Zusammenhang: Ordnername, Basis und Schalter gehören zusammen, sonst ist der Austausch halb gemacht.
        self.assertEqual(als_entwurf, self.f["entwurf"], "Ordnername und Schalter \"entwurf\" passen nicht zusammen")
        self.assertEqual(self.dir.name, self.f["basis"].strip("/"))
        if self.f["entwurf"]:
            self.assertEqual(
                os.environ.get("METHODIK_ENTWURF_ERLAUBT"), "1",
                "Der Methodik-Bereich ist noch Entwurf (methodik-neu, entwurf=true) und darf nicht in den "
                "veröffentlichten Stand. Lokal am Entwurf: METHODIK_ENTWURF_ERLAUBT=1 setzen.",
            )



class Seitenleiste(unittest.TestCase):
    """SeitenleisteListe.astro ist von Starlights SidebarSublist abgeleitet (Kommentar: "0.43.3"). Nach einem Update
    der Bibliothek driftet die Kopie still ab: Dieser Test faellt auf, damit jemand SidebarSublist.astro der neuen
    Version gegen die Kopie liest."""

    def test_abgeleitet_von_der_installierten_starlight_version(self):
        paket = ROOT / "node_modules" / "@astrojs" / "starlight" / "package.json"
        if not paket.exists():
            self.skipTest("node_modules fehlt (pnpm install)")
        installiert = json.loads(paket.read_text(encoding="utf-8"))["version"]
        quelle = (ROOT / "src" / "components" / "SeitenleisteListe.astro").read_text(encoding="utf-8")
        genannt = re.search(r"SidebarSublist \(([\d.]+)\)", quelle)
        self.assertIsNotNone(genannt, "Version im Kopfkommentar von SeitenleisteListe.astro nicht gefunden")
        self.assertEqual(
            genannt.group(1), installiert,
            "Starlight wurde aktualisiert: SidebarSublist.astro der neuen Version mit SeitenleisteListe.astro "
            "vergleichen, Änderungen übernehmen und die Version im Kopfkommentar nachziehen.",
        )


if __name__ == "__main__":
    unittest.main()

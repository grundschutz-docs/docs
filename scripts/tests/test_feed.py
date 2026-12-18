"""Der Feed des Änderungsprotokolls (/aenderungen/feed.xml) ist gültig und stimmt mit den Daten überein.

Der Feed wird von src/lib/feed.ts geschrieben, ohne Paket. Der klassische Fehler bei selbst
gebauten Feeds ist ein "&" oder "<" im Text, das nicht maskiert ist: ein Reader lehnt dann den
ganzen Feed ab. In den echten Daten kommt das nicht vor (der Feed enthält nur IDs, Zählungen und
Feldnamen), deshalb prüft der zweite Teil den Generator mit absichtlich schwierigen Daten.

Der erste Teil liest den fertigen dist/-Ordner und vergleicht ihn mit src/data/changelog.json.
Vor dem Lauf: pnpm run build.
"""
import json
import re
import subprocess
import unittest
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DIST = ROOT / "dist"
ATOM = "{http://www.w3.org/2005/Atom}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
QUELLE = "Quelle: BSI Stand-der-Technik-Bibliothek (CC BY-SA 4.0)"


def lade_eintraege():
    return json.loads((ROOT / "src" / "data" / "changelog.json").read_text())["eintraege"]


def mit_aenderungen(e):
    return len(e["neu"]) + len(e["entfernt"]) + len(e["aenderungen"]) > 0


def feed_aus_generator(eintraege):
    """Ruft changelogFeed() aus src/lib/feed.ts mit beliebigen Daten auf (Node strippt die Typen)."""
    skript = (
        "import('./src/lib/feed.ts').then(m => process.stdout.write("
        "m.changelogFeed(JSON.parse(process.argv[1]), 'https://beispiel.test/')))"
    )
    return subprocess.run(
        ["node", "-e", skript, json.dumps(eintraege)], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout


class FeedImBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        datei = DIST / "aenderungen" / "feed.xml"
        if not datei.exists():
            raise RuntimeError("dist/aenderungen/feed.xml fehlt: erst pnpm run build")
        cls.text = datei.read_text()
        cls.channel = ET.fromstring(cls.text).find("channel")
        cls.items = cls.channel.findall("item")
        cls.eintraege = sorted(
            [e for e in lade_eintraege() if mit_aenderungen(e)], key=lambda e: e["veroeffentlicht"], reverse=True
        )

    def test_ein_eintrag_je_stand_mit_aenderungen(self):
        self.assertEqual([i.findtext("guid") for i in self.items], ["bsi-commit-" + e["commit"] for e in self.eintraege])

    def test_staende_ohne_aenderung_fehlen(self):
        leer = [e["commit"] for e in lade_eintraege() if not mit_aenderungen(e)]
        self.assertTrue(leer, "Die Daten haben keinen Stand ohne Änderung mehr: Test prüft nichts")
        for commit in leer:
            self.assertNotIn(commit[:7], self.text)

    def test_ids_sind_eindeutig_und_keine_links(self):
        guids = [i.findtext("guid") for i in self.items]
        self.assertEqual(len(guids), len(set(guids)))
        for i in self.items:
            self.assertEqual(i.find("guid").get("isPermaLink"), "false")

    def test_links_zeigen_auf_vorhandene_anker(self):
        seite = (DIST / "aenderungen" / "index.html").read_text()
        for i, e in zip(self.items, self.eintraege):
            anker = "stand-" + e["commit"][:7]
            self.assertTrue(i.findtext("link").endswith("/aenderungen/#" + anker), i.findtext("link"))
            self.assertIn(f'id="{anker}"', seite)

    def test_datum_ist_das_des_bsi_nicht_die_build_zeit(self):
        for i, e in zip(self.items, self.eintraege):
            soll = datetime.fromisoformat(e["veroeffentlicht"].replace("Z", "+00:00"))
            self.assertEqual(parsedate_to_datetime(i.findtext("pubDate")), soll)
        self.assertEqual(self.channel.findtext("lastBuildDate"), self.items[0].findtext("pubDate"))

    def test_zahl_im_titel_ist_die_zahl_der_aenderungen(self):
        for i, e in zip(self.items, self.eintraege):
            self.assertIn(f"{len(e['aenderungen'])} geänderte Anforderung", i.findtext("title"))

    def test_kein_wortlaut_des_bsi_im_feed(self):
        # Im Feed stehen ID, aktueller Titel der Anforderung und die Namen der geänderten Felder. Der alte
        # und neue Text der Änderungen (Anforderung, Erläuterung, Ergebnis ...) und der alte Titel nicht.
        # Titel, die der Feed absichtlich nennt (je Stand der damals gültige), sind die Ausnahme: ein alter
        # Titel kann in einem früheren Stand genau so stehen.
        erlaubt = {a["titel"] for e in self.eintraege for a in e["aenderungen"] if a.get("titel")}
        geprueft = 0
        for e in self.eintraege:
            for a in e["aenderungen"]:
                for f in a["felder"]:
                    for text in (f.get("alt", ""), f.get("neu", "")):
                        # Beginnt ein Text mit einem Titel, den der Feed nennen darf (DET.5.9: die Erlaeuterung beginnt
                        # mit "Externe Schwachstellenmeldungen", dem Titel), sagen die ersten 30 Zeichen nichts.
                        if len(text) >= 30 and text not in erlaubt and not any(t.startswith(text[:30]) for t in erlaubt):
                            geprueft += 1
                            self.assertFalse(text[:30] in self.text, f"{a['id']} / {f['name']}: {text[:30]!r} steht im Feed")
        self.assertGreater(geprueft, 20, "zu wenige Texte geprueft: der Test prueft nichts")

    def test_quelle_steht_in_jedem_eintrag_und_im_kanal(self):
        self.assertIn(QUELLE, self.channel.findtext("description"))
        for i in self.items:
            self.assertIn(QUELLE, i.findtext("description"))

    def test_jeder_link_im_inhalt_zeigt_auf_einen_vorhandenen_anker(self):
        # Ein toter Anker faellt Abonnenten auf: die ID gibt es im Katalog nicht (mehr) oder die Praktik
        # ist falsch geschrieben. Geprueft gegen das gebaute dist/, nicht gegen die Daten.
        gesehen = 0
        for i in self.items:
            html = i.find(CONTENT).text
            for pfad, anker in re.findall(r'href="https://[^/"]+(/[^"#]*)#([^"]+)"', html):
                seite = (DIST / pfad.strip("/") / "index.html").read_text()
                self.assertIn(f'id="{anker}"', seite, f"{pfad}#{anker}")
                gesehen += 1
        self.assertGreater(gesehen, 20, "zu wenige Links geprueft: der Test prueft nichts")

    def test_je_geaenderter_id_ein_link_mit_den_feldnamen(self):
        for i, e in zip(self.items, self.eintraege):
            html = i.find(CONTENT).text
            self.assertEqual(html.count("<li>"), len(e["aenderungen"]))
            for a in e["aenderungen"]:
                self.assertIn(f">{a['id']}</a>", html)

    def test_kategorien_sind_die_betroffenen_praktiken(self):
        for i, e in zip(self.items, self.eintraege):
            soll = {a["praktik"] for a in e["aenderungen"]}
            self.assertEqual({c.text for c in i.findall("category")}, soll)

    def test_kanal_hat_ttl_und_urheberhinweis(self):
        self.assertEqual(self.channel.findtext("ttl"), "1440")
        self.assertIn("CC BY-SA 4.0", self.channel.findtext("copyright"))

    def test_selbstverweis_und_sprache(self):
        self.assertEqual(self.channel.find(ATOM + "link").get("rel"), "self")
        self.assertTrue(self.channel.find(ATOM + "link").get("href").endswith("/aenderungen/feed.xml"))
        self.assertEqual(self.channel.findtext("language"), "de")

    def test_startseite_verweist_auf_den_feed(self):
        for seite in ("index.html", "en/index.html"):
            html = (DIST / seite).read_text()
            self.assertIn('rel="alternate" type="application/rss+xml"', html, seite)
            self.assertIn("/aenderungen/feed.xml", html, seite)


BEFUNDE = ROOT / "src" / "content" / "docs" / "befunde"


def lade_befunde():
    """Frontmatter jedes Befunds (die Felder, die der Feed braucht)."""
    out = []
    for datei in sorted(BEFUNDE.glob("*.mdx")):
        if datei.name == "index.mdx":
            continue
        fm = datei.read_text(encoding="utf-8").split("---")[1]

        def feld(name, tief=2, fm=fm):  # fm binden: die Funktion gehoert zu genau dieser Datei
            m = re.search("^" + " " * tief + name + r": (.+)$", fm, re.M)
            return m.group(1).strip().strip("\"'") if m else None

        out.append(
            {
                "slug": datei.stem,
                "titel": re.search(r"^title: (.+)$", fm, re.M).group(1).strip(),
                "status": feld("status"),
                "gefunden": feld("gefunden"),
                "behoben": feld("behoben"),
                "meldung": re.search(r"^    datum: (.+)$", fm, re.M).group(1).strip() if re.search(r"^  meldung:", fm, re.M) else None,
            }
        )
    return out


class BefundeFeed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        datei = DIST / "befunde" / "feed.xml"
        if not datei.exists():
            raise RuntimeError("dist/befunde/feed.xml fehlt: erst pnpm run build")
        cls.text = datei.read_text()
        cls.channel = ET.fromstring(cls.text).find("channel")
        cls.items = cls.channel.findall("item")
        cls.befunde = lade_befunde()
        cls.guids = [i.findtext("guid") for i in cls.items]

    def test_jeder_befund_hat_genau_eine_neu_meldung(self):
        self.assertGreater(len(self.befunde), 8)
        for b in self.befunde:
            self.assertEqual(self.guids.count(f"befund-{b['slug']}-neu"), 1, b["slug"])

    def test_ids_sind_eindeutig(self):
        self.assertEqual(len(self.guids), len(set(self.guids)))

    def test_ereignisse_entsprechen_den_daten(self):
        # gemeldet/behoben gibt es nur, wenn das Datum nach dem Fund liegt; sonst steht der Stand im Titel
        # der Neu-Meldung ("bereits behoben"). Nichts wird erfunden: ohne Datum im Frontmatter keine Meldung.
        erwartet = set()
        for b in self.befunde:
            erwartet.add(f"befund-{b['slug']}-neu")
            if b["meldung"] and b["meldung"] > b["gefunden"]:
                erwartet.add(f"befund-{b['slug']}-gemeldet")
            if b["behoben"] and b["behoben"] > b["gefunden"]:
                erwartet.add(f"befund-{b['slug']}-behoben")
        self.assertEqual(set(self.guids), erwartet)

    def test_behoben_im_titel_wenn_am_selben_tag(self):
        gesehen = 0
        for b in self.befunde:
            if b["behoben"] and b["behoben"] == b["gefunden"]:
                item = self.items[self.guids.index(f"befund-{b['slug']}-neu")]
                self.assertIn("(bereits behoben)", item.findtext("title"), b["slug"])
                gesehen += 1
        self.assertGreater(gesehen, 0, "kein Befund am selben Tag behoben: Test prueft nichts")

    def test_status_behoben_und_datum_gehoeren_zusammen(self):
        for b in self.befunde:
            self.assertEqual(b["status"] == "behoben", b["behoben"] is not None, b["slug"])

    def test_daten_sind_die_aus_dem_frontmatter(self):
        by_guid = {i.findtext("guid"): i for i in self.items}
        for b in self.befunde:
            soll = datetime.fromisoformat(b["gefunden"]).replace(tzinfo=timezone.utc)
            self.assertEqual(parsedate_to_datetime(by_guid[f"befund-{b['slug']}-neu"].findtext("pubDate")), soll)
        self.assertEqual(self.channel.findtext("lastBuildDate"), self.items[0].findtext("pubDate"))

    def test_neueste_zuerst(self):
        daten = [parsedate_to_datetime(i.findtext("pubDate")) for i in self.items]
        self.assertEqual(daten, sorted(daten, reverse=True))

    def test_links_zeigen_auf_vorhandene_befund_seiten(self):
        for i in self.items:
            link = i.findtext("link")
            self.assertTrue(link.startswith("https://") and "/befunde/" in link, link)
            pfad = link.split("/befunde/")[1].strip("/")
            self.assertTrue((DIST / "befunde" / pfad / "index.html").exists(), link)

    def test_kein_eigener_fehler_als_gemeldet_bezeichnet(self):
        # muss-zahlen-gf-seite: meldung steht nur wegen des Schemas, gemeldet wurde nichts.
        titel = self.items[self.guids.index("befund-muss-zahlen-gf-seite-neu")].findtext("title")
        self.assertNotIn("gemeldet", titel)

    def test_kanal(self):
        self.assertEqual(self.channel.findtext("language"), "de")
        self.assertEqual(self.channel.findtext("ttl"), "1440")
        self.assertTrue(self.channel.find(ATOM + "link").get("href").endswith("/befunde/feed.xml"))

    def test_startseite_verweist_auf_beide_feeds(self):
        for seite in ("index.html", "en/index.html"):
            html = (DIST / seite).read_text()
            self.assertIn("/befunde/feed.xml", html, seite)


class SichtbarerHinweis(unittest.TestCase):
    """Der Kasten "Abonnieren" auf den beiden Seiten und die Links dorthin im Footer."""

    def test_kasten_hat_anker_und_feed_adresse(self):
        for seite, feed in (("aenderungen", "/aenderungen/feed.xml"), ("befunde", "/befunde/feed.xml")):
            html = (DIST / seite / "index.html").read_text()
            self.assertIn('id="abonnieren"', html, seite)
            self.assertIn(f'data-feed-url="https://grundschutz-docs.de{feed}"', html, seite)
            self.assertIn(f'href="{feed}"', html, seite)
            # Bedienung, kein Inhalt: der Kasten steht nicht im Suchindex.
            self.assertRegex(html, r'<aside[^>]*id="abonnieren"[^>]*data-pagefind-ignore', seite)

    def test_footer_verweist_auf_die_kaesten_auf_jeder_seite(self):
        for seite in ("index.html", "en/index.html", "grundschutzpp/konf/index.html"):
            html = (DIST / seite).read_text()
            self.assertIn('href="/aenderungen/#abonnieren"', html, seite)
            self.assertRegex(html, r'href="(/en)?/befunde/#abonnieren"', seite)

    def test_englischer_footer_nennt_die_feeds_als_deutsch(self):
        html = (DIST / "en" / "index.html").read_text()
        self.assertIn("Subscribe: catalog changes (German, RSS)", html)
        self.assertIn("/en/befunde/#abonnieren", html)
        self.assertTrue((DIST / "en" / "befunde" / "index.html").exists())
        self.assertIn('id="abonnieren"', (DIST / "en" / "befunde" / "index.html").read_text())


class GeneratorMitSchwierigenDaten(unittest.TestCase):
    """Ein Feed, der bei Sonderzeichen ungültig wird, wird von Readern komplett abgelehnt."""

    SCHWIERIG = [
        {
            "commit": "abcdef1234567890" * 2 + "abcdefgh",
            "veroeffentlicht": "2026-11-05T08:00:00Z",
            "neu": [{}],
            "entfernt": [{}, {}],
            "aenderungen": [
                {"id": "A&B.1 <x>", "felder": [{"name": 'Ergebnis & "Zusatz" <neu>'}, {"name": "Steuer\x01zeichen\x0b"}]},
            ],
        },
    ]

    def test_sonderzeichen_ergeben_gueltiges_xml(self):
        wurzel = ET.fromstring(feed_aus_generator(self.SCHWIERIG))
        beschreibung = wurzel.find("channel/item/description").text
        self.assertIn("A&B.1 <x>", beschreibung)
        self.assertIn('Ergebnis & "Zusatz" <neu>', beschreibung)
        self.assertNotIn("\x01", beschreibung)

    def test_neu_und_entfernt_stehen_im_titel(self):
        titel = ET.fromstring(feed_aus_generator(self.SCHWIERIG)).findtext("channel/item/title")
        self.assertIn("1 geänderte Anforderung", titel)
        self.assertIn("1 neue Anforderung", titel)
        self.assertIn("2 entfernte Anforderungen", titel)

    def test_mehr_als_zwoelf_ids_werden_gekuerzt(self):
        e = dict(self.SCHWIERIG[0])
        e["aenderungen"] = [{"id": f"X.{n}", "felder": [{"name": "Titel"}]} for n in range(20)]
        beschreibung = ET.fromstring(feed_aus_generator([e])).findtext("channel/item/description")
        self.assertIn("X.11", beschreibung)
        self.assertNotIn("X.12,", beschreibung)
        self.assertIn("und 8 weitere", beschreibung)

    def test_ohne_staende_bleibt_der_feed_gueltig(self):
        wurzel = ET.fromstring(feed_aus_generator([]))
        self.assertEqual(wurzel.findall("channel/item"), [])


if __name__ == "__main__":
    unittest.main()

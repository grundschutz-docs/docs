"""Startet ein echtes nginx mit docker/nginx.conf und prueft, was ausgeliefert wird.

Gebraucht wird ein nginx im PATH und seine mime.types (Standard /etc/nginx/mime.types,
sonst NGINX_MIME_TYPES). Fehlt nginx, schlaegt der Test fehl, statt still zu bestehen.

Nur die Zeilen `listen` und `root` der Konfiguration werden fuer den Test ersetzt.
"""
import gzip
import zlib
import http.client
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
MIME_TYPES = os.environ.get("NGINX_MIME_TYPES", "/etc/nginx/mime.types")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class NginxAuslieferung(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("nginx"):
            raise RuntimeError("nginx nicht gefunden: ohne nginx laesst sich die Konfiguration nicht pruefen")
        cls.tmp = Path(tempfile.mkdtemp())
        cls.tmp.chmod(0o755)  # die nginx-Worker laufen unter einem anderen Benutzer
        site = cls.tmp / "html"
        (site / "downloads").mkdir(parents=True)
        (site / "index.html").write_text("<!doctype html><title>x</title>" + "x" * 2000)
        csv_quelle = next((ROOT / "public" / "downloads").glob("*.csv"))
        shutil.copy(csv_quelle, site / "downloads" / "anforderungen.csv")
        json_quelle = next((ROOT / "public" / "downloads").glob("*.json"))
        shutil.copy(json_quelle, site / "downloads" / "anforderungen.json")
        (site / "_astro").mkdir()
        (site / "_astro" / "a.js").write_text("x" * 2000)
        (site / "pagefind").mkdir()
        (site / "pagefind" / "p.json").write_text("{}")
        (site / "pagefind" / "index").mkdir()
        (site / "pagefind" / "index" / "de_3b60196.pf_index").write_text("x")
        (site / "aenderungen").mkdir()
        (site / "aenderungen" / "ids.json").write_text("{}")
        (site / "suche").mkdir()
        (site / "suche" / "ids.json").write_text("{}")
        (site / ".well-known").mkdir()
        shutil.copy(ROOT / "public" / ".well-known" / "security.txt", site / ".well-known" / "security.txt")
        (site / "404.html").write_text("<!doctype html><title>404</title>Seite nicht gefunden")
        (site / "en" / "404").mkdir(parents=True)
        (site / "en" / "404" / "index.html").write_text("<!doctype html><title>404</title>Page not found")
        for ordner in ("aenderungen", "befunde"):
            (site / ordner).mkdir(exist_ok=True)
            (site / ordner / "feed.xml").write_text('<?xml version="1.0"?><rss version="2.0"><channel>' + "<item/>" * 300 + "</channel></rss>")
        (site / "sitemap-0.xml").write_text('<?xml version="1.0"?><urlset>' + "<url/>" * 300 + "</urlset>")
        (site / "bild.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg">' + "<g/>" * 500 + "</svg>")

        cls.port = free_port()
        conf = (ROOT / "docker" / "nginx.conf").read_text()
        conf = re.sub(r"listen\s+8080;", f"listen 127.0.0.1:{cls.port};", conf)
        conf = re.sub(r"root\s+/usr/share/nginx/html;", f"root {site};", conf)
        conf = conf.replace("/var/log/nginx/access.log", str(cls.tmp / "access.log"))
        (cls.tmp / "site.conf").write_text(conf)
        # nginx loest das relative include der Konfiguration gegen den Ordner der Hauptdatei auf,
        # im Image ist das /etc/nginx.
        (cls.tmp / "snippets").mkdir()
        shutil.copy(ROOT / "docker" / "security-headers.conf", cls.tmp / "snippets" / "security-headers.conf")
        (cls.tmp / "nginx.conf").write_text(
            f"pid {cls.tmp}/nginx.pid;\nerror_log {cls.tmp}/error.log warn;\nevents {{}}\n"
            f"http {{\n include {MIME_TYPES};\n default_type application/octet-stream;\n access_log off;\n"
            f" client_body_temp_path {cls.tmp}/b; proxy_temp_path {cls.tmp}/p; fastcgi_temp_path {cls.tmp}/f;\n"
            f" uwsgi_temp_path {cls.tmp}/u; scgi_temp_path {cls.tmp}/s;\n"
            f" include {cls.tmp}/site.conf;\n}}\n"
        )
        cls.test = subprocess.run(
            ["nginx", "-t", "-p", str(cls.tmp), "-c", str(cls.tmp / "nginx.conf")],
            capture_output=True,
            text=True,
        )
        cls.proc = subprocess.Popen(
            ["nginx", "-p", str(cls.tmp), "-c", str(cls.tmp / "nginx.conf"), "-g", "daemon off;"],
            stderr=subprocess.DEVNULL,
        )
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", cls.port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=10)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", path, headers={"Accept-Encoding": "gzip"})
        res = conn.getresponse()
        body = res.read()
        headers = {k.lower(): v for k, v in res.getheaders()}
        conn.close()
        return res.status, headers, body

    def test_security_txt_wird_als_text_ausgeliefert(self):
        # RFC 9116: unter /.well-known/security.txt, als text/plain. Ein Punkt-Ordner wird von manchen Konfigurationen
        # (location ~ /\\.) gesperrt; hier darf das nicht passieren. Der Kurzlink-Block darf ihn nicht greifen.
        status, headers, body = self.get("/.well-known/security.txt")
        self.assertEqual(status, 200)
        self.assertTrue(headers["content-type"].startswith("text/plain"), headers["content-type"])
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertIn(b"Contact:", body)

    def test_zugriffsprotokoll_ohne_adresse_und_browserkennung(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/?protokoll", headers={"X-Forwarded-For": "203.0.113.7", "User-Agent": "Kennung-X", "Referer": "https://quelle.example/"})
        conn.getresponse().read()
        conn.close()
        time.sleep(0.2)
        zeilen = [z for z in (self.tmp / "access.log").read_text().splitlines() if "?protokoll" in z]
        self.assertEqual(len(zeilen), 1, zeilen)
        for verboten in ("203.0.113.7", "127.0.0.1", "Kennung-X", "quelle.example"):
            self.assertNotIn(verboten, zeilen[0])

    def test_konfiguration_ohne_warnung(self):
        self.assertEqual(self.test.returncode, 0, self.test.stderr)
        self.assertNotIn("duplicate MIME type", self.test.stderr)

    def test_csv_wird_als_csv_ausgeliefert_und_komprimiert(self):
        status, headers, body = self.get("/downloads/anforderungen.csv")
        self.assertEqual(status, 200)
        self.assertTrue(headers["content-type"].startswith("text/csv"), headers["content-type"])
        self.assertEqual(headers.get("content-encoding"), "gzip")
        gzip.decompress(body)  # ist wirklich gzip

    def test_feeds_werden_als_rss_ausgeliefert_und_komprimiert(self):
        for pfad in ("/aenderungen/feed.xml", "/befunde/feed.xml"):
            with self.subTest(pfad=pfad):
                status, headers, body = self.get(pfad)
                self.assertEqual(status, 200)
                self.assertTrue(headers["content-type"].startswith("application/rss+xml"), headers["content-type"])
                self.assertEqual(headers.get("content-encoding"), "gzip")
                self.assertIn(b"<rss", gzip.decompress(body))
                # Die Location hat kein eigenes add_header: die Header des server-Blocks gelten weiter.
                self.assertEqual(headers.get("x-content-type-options"), "nosniff")

    def test_andere_xml_dateien_bleiben_xml(self):
        # Absicherung gegen eine zu breite Feed-Regel: die Sitemap behaelt ihren Typ.
        status, headers, _ = self.get("/sitemap-0.xml")
        self.assertEqual(status, 200)
        self.assertTrue(headers["content-type"].startswith("text/xml"), headers["content-type"])

    def test_kompression_ist_stufe_6_nicht_die_schwaechste(self):
        # nginx komprimiert standardmaessig mit Stufe 1 (KONF: 141 KB statt 101 KB). Geprueft an einem
        # Text, der sich stark wiederholt, wie die Katalogseiten: Stufe 6 muss merklich kleiner sein.
        zeilen = "".join(f"<p class=\"pill\" data-n=\"{i % 120}\">Hinweis Nummer {i % 120}: " + "abc " * 20 + "</p>\n" for i in range(6000))
        (self.tmp / "html" / "gross.csv").write_text(zeilen)
        status, headers, body = self.get("/gross.csv")
        self.assertEqual(status, 200)
        stufe1 = zlib.compressobj(1, zlib.DEFLATED, 31)
        eins = len(stufe1.compress(zeilen.encode()) + stufe1.flush())
        self.assertLess(len(body), eins * 0.95, f"{len(body)} Byte, Stufe 1 waere {eins}")

    def test_vary_accept_encoding(self):
        _, headers, _ = self.get("/")
        self.assertIn("accept-encoding", headers.get("vary", "").lower())

    def test_adresse_ohne_schraegstrich_wird_relativ_umgeleitet(self):
        # Hinter dem Proxy (Traefik: https, Port 443) darf nginx keine absolute Adresse bauen. Mit dem
        # Standard stand dort "http://host:8080/befunde/": von außen nicht erreichbar, tot für Besucher
        # und Suchmaschinen (Logo-Link /en der englischen Seiten).
        for pfad in ("/befunde", "/aenderungen"):
            with self.subTest(pfad=pfad):
                status, headers, _ = self.get(pfad)
                self.assertEqual(status, 301, pfad)
                self.assertEqual(headers.get("location"), pfad + "/", pfad)

    def test_json_behaelt_seinen_typ(self):
        # Absicherung gegen eine zu breite CSV-Regel: andere Downloads bleiben, was sie sind.
        status, headers, _ = self.get("/downloads/anforderungen.json")
        self.assertEqual(status, 200)
        self.assertTrue(headers["content-type"].startswith("application/json"), headers["content-type"])

    def test_svg_wird_komprimiert(self):
        status, headers, _ = self.get("/bild.svg")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("content-encoding"), "gzip")

    def test_html_bleibt_komprimiert(self):
        # text/html komprimiert nginx immer, auch ohne Eintrag in gzip_types.
        status, headers, _ = self.get("/")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("content-encoding"), "gzip")

    def test_kurzlink_leitet_auf_die_anforderung_um(self):
        # grundschutz-docs.de/GC.5.1.1 -> Seite der Praktik, Anker = ID (relativ, wie die anderen Weiterleitungen).
        faelle = {
            "/GC.5.1.1": "/grundschutzpp/gc/#GC.5.1.1",
            "/GC.5.1.1/": "/grundschutzpp/gc/#GC.5.1.1",
            "/BES.7.4.12": "/grundschutzpp/bes/#BES.7.4.12",
            "/KONF.1.2.3.4": "/grundschutzpp/konf/#KONF.1.2.3.4",
            "/GC.5": "/grundschutzpp/gc/#GC.5",  # Gruppen-Ueberschrift hat denselben Anker-Aufbau
            "/gc.5.1.1": "/grundschutzpp/gc/#GC.5.1.1",
            "/Gc.5.1.1/": "/grundschutzpp/gc/#GC.5.1.1",
            "/konf.1.2.3.4": "/grundschutzpp/konf/#KONF.1.2.3.4",
        }
        for pfad, ziel in faelle.items():
            with self.subTest(pfad=pfad):
                status, headers, _ = self.get(pfad)
                self.assertEqual(status, 302, pfad)
                self.assertEqual(headers.get("location"), ziel, pfad)
                self.assertEqual(headers.get("x-content-type-options"), "nosniff")

    def test_kurzlink_fuer_jede_anforderung_des_katalogs(self):
        # Jede Kennung des Katalogs fuehrt zur Seite ihrer Praktik, wie die Exportdatei sie nennt. Nicht ueber das
        # Praefix der Kennung: seit dem 18.12.2026 stehen RISK.1.x in RRM und RBT. Kommt beim BSI eine Praktik oder
        # eine solche Ausnahme dazu, muss sie in der map von docker/nginx.conf stehen, sonst wird dieser Test rot.
        import json
        zeilen = json.loads((ROOT / "public" / "downloads" / "grundschutzpp-anforderungen.json").read_text())["anforderungen"]
        self.assertGreater(len(zeilen), 900, "zu wenige Kennungen: der Test prueft nichts")
        for z in zeilen:
            with self.subTest(id=z["id"]):
                status, headers, _ = self.get(f"/{z['id']}")
                self.assertEqual(status, 302)
                self.assertEqual(headers.get("location"), f"/grundschutzpp/{z['praktik_id'].lower()}/#{z['id']}")
        for z in zeilen[:: max(1, len(zeilen) // 25)]:  # klein geschrieben: eine Stichprobe genuegt
            _, klein, _ = self.get(f"/{z['id'].lower()}")
            self.assertEqual(klein.get("location"), f"/grundschutzpp/{z['praktik_id'].lower()}/#{z['id']}")

    def test_alte_seite_risk_fuehrt_zum_risikomanagement(self):
        for pfad in ("/grundschutzpp/risk/", "/grundschutzpp/risk", "/grundschutzpp/RISK/"):
            with self.subTest(pfad=pfad):
                status, headers, _ = self.get(pfad)
                self.assertEqual(status, 302, pfad)
                self.assertEqual(headers.get("location"), "/grundschutzpp/#risikomanagement")
        # Eine RISK-Kennung, die es nicht gibt, bleibt 404 (keine Seite, die es nicht gibt).
        self.assertEqual(self.get("/RISK.1.2")[0], 404)

    def test_rag_ist_nach_daten_rag_umgezogen(self):
        for pfad, ziel in (("/rag/", "/daten/rag/"), ("/rag", "/daten/rag/"), ("/en/rag/", "/en/daten/rag/"),
                           ("/en/rag", "/en/daten/rag/"), ("/rag/?utm_source=x", "/daten/rag/?utm_source=x")):
            with self.subTest(pfad=pfad):
                status, headers, _ = self.get(pfad)
                self.assertEqual(status, 301, pfad)
                self.assertEqual(headers.get("location"), ziel)
        # Nur genau diese Adressen: das Ziel selbst und Pfade darunter werden nicht umgeleitet.
        for pfad in ("/daten/rag/", "/en/daten/rag/", "/rag/x/", "/en/rag/x/"):
            with self.subTest(pfad=pfad):
                self.assertNotIn(self.get(pfad)[0], (301, 302), pfad)

    def test_kurzlink_unbekannte_praefixe_bleiben_404(self):
        # Kein Weiterleiten auf eine Seite, die es nicht gibt.
        for pfad in ("/XYZ.1.1", "/xyz.1.1", "/GC", "/GC.", "/GC.a.b", "/GC.5.1.1.x"):
            with self.subTest(pfad=pfad):
                status, _, _ = self.get(pfad)
                self.assertEqual(status, 404, pfad)

    # Sicherheits-Header: auf jeder Antwort, auch dort, wo ein location-Block eigene
    # add_header-Zeilen hat (dann vererbt nginx die vom server-Block nicht).
    HEADER = {
        "x-content-type-options": "nosniff",
        "referrer-policy": "strict-origin-when-cross-origin",
        "cross-origin-opener-policy": "same-origin",
        "x-frame-options": "DENY",
        # Stufe 1 von 3 (siehe docker/security-headers.conf). Beim Anheben hier mitziehen; ohne
        # includeSubDomains und preload, beides waere schwer zurueckzunehmen.
        "strict-transport-security": "max-age=300",
    }

    def pruefe_header(self, pfad, status):
        got, headers, _ = self.get(pfad)
        self.assertEqual(got, status, pfad)
        for name, wert in self.HEADER.items():
            self.assertEqual(headers.get(name), wert, f"{pfad}: {name}")
        self.assertIn("frame-ancestors 'none'", headers.get("content-security-policy", ""), pfad)
        self.assertIn("camera=()", headers.get("permissions-policy", ""), pfad)

    def test_sicherheitsheader_ueberall(self):
        for pfad, status in [
            ("/", 200),
            ("/downloads/anforderungen.csv", 200),
            ("/_astro/a.js", 200),
            ("/pagefind/p.json", 200),
            ("/pagefind/index/de_3b60196.pf_index", 200),
            ("/downloads/anforderungen.json", 200),
            ("/aenderungen/ids.json", 200),
            ("/gibt-es-nicht/", 404),
            ("/en/gibt-es-nicht/", 404),
        ]:
            with self.subTest(pfad=pfad):
                self.pruefe_header(pfad, status)

    def test_cache_header_bleiben(self):
        _, headers, _ = self.get("/_astro/a.js")
        self.assertIn("immutable", headers.get("cache-control", ""))
        # Pagefind: Dateien mit Hash im Namen lange, der Rest mit festem Namen nur mit Nachfrage.
        _, headers, _ = self.get("/pagefind/index/de_3b60196.pf_index")
        self.assertIn("immutable", headers.get("cache-control", ""))
        for pfad in ("/pagefind/p.json", "/downloads/anforderungen.csv", "/downloads/anforderungen.json", "/aenderungen/ids.json", "/suche/ids.json"):
            with self.subTest(pfad=pfad):
                _, headers, _ = self.get(pfad)
                self.assertEqual(headers.get("cache-control"), "no-cache", pfad)

    def test_keine_nginx_version(self):
        _, headers, _ = self.get("/")
        self.assertEqual(headers.get("server"), "nginx")  # ohne Versionsnummer
        _, _, body = self.get("/gibt-es-nicht/")
        self.assertNotRegex(body.decode("utf-8", "replace"), r"nginx/\d")
    def test_fehlerseite_deutsch_und_englisch(self):
        status, _, body = self.get("/gibt-es-nicht/")
        self.assertEqual(status, 404)
        self.assertIn("Seite nicht gefunden", gzip.decompress(body).decode() if body[:2] == b"\x1f\x8b" else body.decode())
        status, _, body = self.get("/en/gibt-es-nicht/")
        self.assertEqual(status, 404)
        text = gzip.decompress(body).decode() if body[:2] == b"\x1f\x8b" else body.decode()
        self.assertIn("Page not found", text)
        self.assertNotIn("Seite nicht gefunden", text)

    def test_englische_seiten_werden_ausgeliefert(self):
        status, _, _ = self.get("/en/404/")
        self.assertEqual(status, 200)


if __name__ == "__main__":
    unittest.main()

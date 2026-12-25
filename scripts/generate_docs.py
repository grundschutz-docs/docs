#!/usr/bin/env python3
"""
Liest den Grundschutz++-resolved_catalog.json (OSCAL) und generiert daraus
lesbare .mdx-Seiten fuer Starlight: eine Seite je Praktik, die drei
Rollen-Einstiegsseiten, und die Vergleichsseiten Altes Kompendium ↔
Grundschutz++ (eine Uebersicht plus eine Seite je altem Baustein).

.mdx statt .md, damit die generierten Seiten echte Komponenten nutzen
koennen (<ControlMeta> fuer Pflicht/Stufe/Aufwand, <PdcaCycle>, Filter).

Die Daten des BSI kommen nur aus einem Stand, den grundschutz-docs/catalog freigegeben hat (dessen ADR 0005 und 0006),
geprueft durch reader/read_freigabe.py (scripts/freigabe.py). Lokal liegt catalog als Ordner `Grundschutz-Catalog`
neben diesem Repo (oder GRUNDSCHUTZPP_FREIGABE_REPO nennt den Checkout, mit ganzer Historie):

    cd Grundschutz-Catalog && git pull
    python3 ../Grundschutz-Docs/scripts/generate_docs.py
    cd ../Grundschutz-Docs && pnpm run build   # oder: pnpm run dev
"""
import copy
import csv
import difflib
import functools
import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.parse
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# The checkout of grundschutz-docs/catalog whose released state this run reads (with full history, for the change log).
FREIGABE_REPO = Path(os.environ.get("GRUNDSCHUTZPP_FREIGABE_REPO", REPO_ROOT / "Grundschutz-Catalog"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import freigabe  # noqa: E402  (scripts/freigabe.py)


def _eingabe_ordner():
    """The folder the GRUNDSCHUTZPP_* defaults point into. In CI the workflow prepares it (scripts/freigabe.py) and sets
    every variable. Locally, without them, the checked files of the released state are written into a new temporary
    folder here. There is no default into a clone of the BSI's repository any more: catalog is the only reader of it."""
    if os.environ.get("GRUNDSCHUTZPP_CATALOG"):
        return Path("/nonexistent/use-the-GRUNDSCHUTZPP-variables")
    # Without a checkout of catalog (tests that only import this module, a CI job without it) the paths point nowhere;
    # whatever reads them then fails with a missing file, not at import.
    if not (FREIGABE_REPO / freigabe.FOLDER / "freigabe.json").exists():
        return Path(f"/nonexistent/no-released-state-in/{FREIGABE_REPO}")
    import atexit
    import shutil
    import tempfile
    ordner = Path(tempfile.mkdtemp(prefix="freigabe-"))
    atexit.register(shutil.rmtree, ordner, True)
    freigabe.bereitstellen(FREIGABE_REPO, ordner)
    return ordner


_EINGABE = _eingabe_ordner()
DEFAULT_CATALOG_FILE = (
    _EINGABE / "control_layer" / "Grundschutz++" / "Grundschutz++-resolved_catalog.json"
)
DEFAULT_BASETHREATS_FILE = (
    _EINGABE / "documentation" / "namespaces" / "basethreats.csv"
)
DEFAULT_TAGS_FILE = (
    _EINGABE / "documentation" / "namespaces" / "tags.csv"
)
# Lokal: die geprueften Dateien des freigegebenen Stands in einem temporaeren Ordner (_eingabe_ordner). In CI setzt
# der Workflow jede Variable auf den Ordner, den scripts/freigabe.py vorbereitet hat (sync-catalog.yml, generated.yml).
CATALOG_FILE = Path(os.environ["GRUNDSCHUTZPP_CATALOG"]) if os.environ.get("GRUNDSCHUTZPP_CATALOG") else DEFAULT_CATALOG_FILE
BASETHREATS_FILE = (
    Path(os.environ["GRUNDSCHUTZPP_BASETHREATS"]) if os.environ.get("GRUNDSCHUTZPP_BASETHREATS") else DEFAULT_BASETHREATS_FILE
)
TAGS_FILE = Path(os.environ["GRUNDSCHUTZPP_TAGS"]) if os.environ.get("GRUNDSCHUTZPP_TAGS") else DEFAULT_TAGS_FILE
# Die Praktiken mit ihrem Schwerpunkt (Methodik, Organisatorisch, Technisch, ...) und ihrer Reihenfolge. Die Einordnung
# auf den Rollenseiten kommt von hier, nicht aus einer Liste von Hand (die wich bis 2026-12-18 bei ASST, TEST und NOT
# vom BSI ab, und die Devs-Seite behauptete, das BSI kenne diese Einteilung nicht).
DEFAULT_PRACTICES_FILE = _EINGABE / "documentation" / "namespaces" / "practices.csv"
PRACTICES_FILE = (
    Path(os.environ["GRUNDSCHUTZPP_PRACTICES"]) if os.environ.get("GRUNDSCHUTZPP_PRACTICES") else DEFAULT_PRACTICES_FILE
)
DEFAULT_TARGETS_FILE = (
    _EINGABE / "documentation" / "namespaces" / "target_object_categories.csv"
)
TARGETS_FILE = (
    Path(os.environ["GRUNDSCHUTZPP_TARGETS"]) if os.environ.get("GRUNDSCHUTZPP_TARGETS") else DEFAULT_TARGETS_FILE
)
DEFAULT_MAPPING_FILE = (
    _EINGABE / "control_layer" / "Mappings" / "IT-GS2023-zu-GSpp" / "ITGS-to-GS++-mapping_collection.json"
)
MAPPING_FILE = Path(os.environ["GRUNDSCHUTZPP_MAPPING"]) if os.environ.get("GRUNDSCHUTZPP_MAPPING") else DEFAULT_MAPPING_FILE
# data/bsi-kompendium-2023-bausteine.json: eigene, einmal von BSIs
# Bausteine-Uebersichtsseite gescrapte Lookup-Tabelle (Baustein-ID -> PDF-URL),
# siehe adr/0005-vorgaenger-anforderung-alt-neu.md. Lag frueher bewusst ausserhalb
# beider Repos ("externe Referenzdaten") -- das scheiterte am ersten echten
# CI-Lauf von sync-catalog.yml, der nur je Checkout, nicht auf die lokale
# Festplatte des Maintainers zugreifen kann. Jetzt Teil dieses Repos, siehe
# commit message fuer die Umstellung.
DEFAULT_BAUSTEINE_LINKS_FILE = Path(__file__).resolve().parent.parent / "data" / "bsi-kompendium-2023-bausteine.json"
BAUSTEINE_LINKS_FILE = (
    Path(os.environ["BSI_BAUSTEINE_LINKS"]) if os.environ.get("BSI_BAUSTEINE_LINKS") else DEFAULT_BAUSTEINE_LINKS_FILE
)
OUT_DIR = Path(__file__).resolve().parent.parent / "src" / "content" / "docs" / "grundschutzpp"
# Rollen-Seiten (ADR-0007) in einem eigenen Unterordner (eigene Sidebar-Gruppe).
EN_OUT_DIR = Path(__file__).resolve().parent.parent / "src" / "content" / "docs" / "en" / "grundschutzpp"
ROLLEN_OUT_DIR = Path(__file__).resolve().parent.parent / "src" / "content" / "docs" / "rollen"
VERGLEICH_OUT_DIR = Path(__file__).resolve().parent.parent / "src" / "content" / "docs" / "vergleich"
ZIELOBJEKTE_OUT_DIR = Path(__file__).resolve().parent.parent / "src" / "content" / "docs" / "zielobjekte"
DOKUMENTE_OUT_DIR = Path(__file__).resolve().parent.parent / "src" / "content" / "docs" / "dokumente"
GEFAEHRDUNGEN_OUT_DIR = Path(__file__).resolve().parent.parent / "src" / "content" / "docs" / "gefaehrdungen"
DATA_OUT_DIR = Path(__file__).resolve().parent.parent / "src" / "data"
CONTROL_META_IMPORT = "import ControlMeta from '../../../components/ControlMeta.astro';\n"
KENNZEICHEN_LEGENDE_IMPORT = "import KennzeichenLegende from '../../../components/KennzeichenLegende.astro';\n"
# Alle erzeugten Seiten liegen in einem Unterordner von src/content/docs/
# (grundschutzpp/, rollen/, vergleich/, ...), daher ueberall drei Ebenen hoch:
# src/content/docs/vergleich/index.mdx -> src/components/
VERGLEICH_FILTER_IMPORT = "import VergleichFilter from '../../../components/VergleichFilter.astro';\n"
PDCA_CYCLE_IMPORT = "import PdcaCycle from '../../../components/PdcaCycle.astro';\n"

PARAM_RE = re.compile(r"\{\{\s*insert:\s*param,\s*([a-zA-Z0-9._-]+)\s*\}\}")
# Die zweite Form der Platzhalter: das Label selbst in doppelten Klammern, z. B. "{{regelmaessig}}" im Ergebnis und
# Ergebnis-Zusatz. Bis 2026-12-19 blieb sie in CSV, JSON und Aenderungsprotokoll roh stehen (gefunden beim Vergleich
# mit einem unabhaengigen Faktenbuch); dargestellt wird sie wie die insert-Form als [Label].
LABEL_PH_RE = re.compile(r"\{\{(?!\s*insert:)([^{}]*)\}\}")


def label_platzhalter(text, fmt="[{}]"):
    """Platzhalter der Label-Form als [Label] (oder fmt), sonst nichts veraendert."""
    return LABEL_PH_RE.sub(lambda m: fmt.format(m.group(1).strip()), text) if text else text

# Zeitplan nach dem Meilensteinplan des BSI ("Meilensteinplan (Stand Oktober
# 2026)" auf BSI_MEILENSTEINE_URL), die it-sa-Daten zusaetzlich nach BSIs
# it-sa-Seite. Geprueft am 2026-10-18 gegen den Rohtext beider Seiten.
#
# Nur Termine, die das BSI selbst nennt. Frueher standen hier "Uebergangsphase
# 04/2026 - 12/2029" und "Ablösung ab 01/2029" aus Fachpublikationen -- beide
# Daten stehen beim BSI nicht (es nennt die Uebergangszeit nur "mehrjaehrig",
# ohne Enddatum), und die 12/2029 stand als Banner ueber jeder Seite. Das BSI
# passt den Plan laufend an: vor jeder Aenderung hier die Quelle neu lesen
# und BSI_MEILENSTEINE_STAND setzen.
#     (start, end, label_de, detail_de, label_en, detail_en, range_text, banner)
#
# range_text ersetzt die aus start/end berechnete Anzeige (z. B. wenn das BSI
# nur "1. Quartal 2027" nennt oder die Uebergangszeit kein Enddatum hat).
# start/end steuern dann nur "laeuft" und den Banner. banner=False: Meilensteine,
# die nicht als "Grundschutz++ ist in ..." im Banner stehen sollen.
#
# The English fields back the sitewide Banner.astro status strip (shown on
# /en/ pages too) and, since 2026-12-24, the English page /en/grundschutzpp/zeitplan/
# (render_timeline("en")). The zeitplan page used to stay German-only like the
# catalog; but its readers include people abroad, and the status strip on every
# English page pointed to a German page. The BSI publishes no English milestone
# plan, so the translation is ours and the page says so. The first sentence of
# each detail_en is what the strip shows (first_sentence()): keep the most
# important statement first, as in German. Keeping the translation right next
# to the German text it belongs to is what stops it from drifting out of sync
# the way the banner's old hand-written text once did (see write_status_data()'s
# docstring). The English form of every range_text is in RANGE_TEXT_EN.
#
# Reihenfolge = Anzeigereihenfolge. Bei gleich langen laufenden Phasen gewinnt
# im Banner der spaetere Eintrag, darum steht die Uebergangszeit (Auffang
# fuer alle Luecken, ohne Enddatum) ganz am Ende.
BSI_MEILENSTEINE_URL = (
    "https://www.bsi.bund.de/DE/Themen/Unternehmen-und-Organisationen/"
    "Standards-und-Zertifizierung/Grundschutz-in-der-Informationssicherheit/"
    "Grundschutz-Plus-Plus/grundschutz-plus-plus_node.html"
)
# Die Seite des BSI zu Schulungskonzept, Curriculum und Pruefungsbedingungen (verlinkt unter "Weitere
# Informationen" auf der Grundschutz++-Seite). Verlinkt wird diese Seite, nicht die PDFs: Links auf
# Downloads fallen bei den Nutzungsbedingungen des BSI unter die Download-Regeln.
BSI_SCHULUNG_URL = (
    "https://www.bsi.bund.de/DE/Themen/Unternehmen-und-Organisationen/"
    "Standards-und-Zertifizierung/Grundschutz-in-der-Informationssicherheit/"
    "Grundschutz-Plus-Plus/Schulungskonzept_GS-PlusPlus/schulungskonzept_gs-plusplus_node.html"
)
BSI_MEILENSTEINE_STAND = "24.12.2026"
TIMELINE = [
    (
        date(2026, 4, 1), date(2026, 8, 31),
        "Pilotierungsphase", "Pilotpartner aus Verwaltung und Wirtschaft erproben die Methodik.",
        "pilot phase", "Pilot partners from public administration and industry are testing the methodology.",
        None, True,
    ),
    (
        date(2026, 9, 1), date(2026, 10, 26),
        "Weiterentwicklung nach der Pilotierung",
        "Die Methodik war zur Veröffentlichung auf der it-sa am 27.10.2026 vorgesehen. Die Erkenntnisse aus der Erprobung flossen in sie ein.",
        "post-pilot refinement phase",
        "The methodology was due to be published at it-sa on 27 October 2026. Findings from the pilot fed into it.",
        None, True,
    ),
    (
        date(2026, 10, 27), date(2026, 10, 29),
        "Veröffentlichungswoche der Methodik auf der it-sa",
        "Das BSI hat die Methodik am 26.10.2026 als BSI-Standard 300-1 veröffentlicht und sie auf der it-sa 2026 in Nürnberg vorgestellt.",
        "launch week at it-sa",
        "The BSI published the methodology as BSI Standard 300-1 on 26 October 2026 and presented it at it-sa 2026 in Nuremberg.",
        None, True,
    ),
    (
        # Schliesst die Luecke zwischen dem Ende der it-sa-Phase (29.10.) und dem Beginn der
        # naechsten Phase (01.01.2027), in der der Banner sonst auf den Auffang-Eintrag
        # "Uebergangszeit" sprang. Der Beginn am 30.10. ist kein BSI-Datum, sondern der Tag
        # nach der it-sa; die Bezeichnung beschreibt, sie ist kein Begriff des BSI.
        date(2026, 10, 30), date(2026, 12, 31),
        "Phase nach der Veröffentlichung von BSI-Standard 300-1",
        "Das BSI hat die Methodik am 26.10.2026 als BSI-Standard 300-1 veröffentlicht. Schulungskonzepte hat das BSI im Dezember 2026 veröffentlicht, ein Anwendungsbeispiel hat es für Ende Januar 2027 angekündigt.",
        "phase after the publication of BSI Standard 300-1",
        "The BSI published the methodology as BSI Standard 300-1 on 26 October 2026. The BSI published training concepts in December 2026 and has announced a worked example for the end of January 2027.",
        None, True,
    ),
    (
        # Der Meilensteinplan nennt weiter "Mitte Dezember 2026". Die drei Dokumente liegen auf der BSI-Seite
        # "Schulungskonzept Grundschutz++" (Download-Seiten "Datum 14.12.2026"); in den PDFs steht "Version 1.0,
        # 09.12.2026, Initiale Veroeffentlichung" (gelesen am 24.12.2026); die Dateien auf dem Server sind vom
        # 21.12.2026 (Last-Modified). Wann sie zuerst oeffentlich waren, ist nicht belegt; darum steht hier
        # das Datum der Download-Seiten und die Version, kein "veroeffentlicht am". Der Plan selbst zieht den
        # Termin nicht nach; seit 2026-12-24 beobachtet check_bsi_milestones.py auch die Seiten darum.
        date(2026, 12, 14), date(2026, 12, 14),
        "Schulungskonzepte",
        "Das BSI bietet das Schulungskonzept und das Curriculum Grundschutz++ sowie die Prüfungsbedingungen für den GS++-Praktiker zum Download an, jeweils als Version 1.0 vom 09.12.2026. Die Download-Seiten tragen das Datum 14.12.2026. "
        f'Alle drei stehen auf der Seite <a href="{BSI_SCHULUNG_URL}" target="_blank" rel="noopener noreferrer">Schulungskonzept Grundschutz++</a> des BSI.',
        "training concepts",
        "The BSI offers the Grundschutz++ training concept and curriculum and the exam conditions for the GS++ practitioner for download, each as version 1.0 of 9 December 2026. The download pages are dated 14 December 2026. "
        f'All three are on the BSI page <a href="{BSI_SCHULUNG_URL}" target="_blank" rel="noopener noreferrer">Schulungskonzept Grundschutz++</a> (German).',
        "14.12.2026", False,
    ),
    (
        date(2027, 1, 1), None,
        "Zertifizierbar",
        "Zertifizierungsanträge nach ISO 27001 auf Basis von Grundschutz++ können gestellt werden, ebenso für die Zertifizierung zum GS++-Berater und -Auditteamleiter.",
        "certifiable",
        "Certification applications under ISO 27001 based on Grundschutz++ can be submitted, as can applications for certification as a GS++ consultant and audit team leader.",
        "ab 01.01.2027", False,
    ),
    (
        # Das BSI datiert den Beginn der Early-Adopter-Phase nur auf das 1. Quartal 2027. Bis dessen Ende
        # steht deshalb diese beschreibende Phase im Banner (kein Begriff des BSI).
        date(2027, 1, 1), date(2027, 3, 31),
        "Phase nach dem Beginn der Zertifizierbarkeit",
        "Laut Meilensteinplan des BSI ist Grundschutz++ ab dem 01.01.2027 zertifizierbar. Die Early-Adopter-Phase soll im 1. Quartal 2027 beginnen.",
        "phase after certification opens",
        "According to the BSI's milestone plan, Grundschutz++ is certifiable from 1 January 2027. The early-adopter phase is due to start in the first quarter of 2027.",
        None, True,
    ),
    (
        # Das BSI nennt nur "Ende Januar 2027". Die Tage 25. bis 31.01. sind kein BSI-Datum, sie
        # steuern nur die Anzeige "laeuft"; die Spalte zeigt range_text.
        date(2027, 1, 25), date(2027, 1, 31),
        "Anwendungsbeispiel",
        "Das BSI hat für Ende Januar 2027 ein Anwendungsbeispiel anhand der fiktiven Beispielbehörde „BDIT“ angekündigt. Im Meilensteinplan Stand Oktober 2026 stand dafür noch Dezember 2026.",
        "worked example",
        "The BSI has announced a worked example for the end of January 2027, based on the fictitious example agency “BDIT”. The BSI milestone plan of October 2026 still gave December 2026 for it.",
        "Ende Januar 2027", False,
    ),
    (
        date(2027, 4, 1), date(2027, 12, 31),
        "Early-Adopter-Phase",
        "Anwender setzen die erste anwendbare Version der Methodik ein. Im 1. Quartal startet außerdem die Fortbildung zum GS++-Berater und -Auditteamleiter für bereits zertifizierte Personen.",
        "early-adopter phase",
        "Early adopters apply the first usable version of the methodology. In the first quarter, training as GS++ consultant and audit team leader also starts for persons who are already certified.",
        "1. Quartal – 12/2027", True,
    ),
    (
        date(2027, 2, 26), date(2027, 3, 31),
        "Leistungsmessung",
        "Ab 26.02.2027 ist das Konzept zur Leistungsmessung des ISMS in der Methodik, bis 31.03.2027 sollen alle Anforderungen der Methodik-Praktiken Leistungskennzahlen haben.",
        "performance measurement",
        "From 26 February 2027 the concept for measuring the performance of the ISMS (information security management system) is part of the methodology, and by 31 March 2027 every requirement of the methodology practices is to have performance indicators.",
        "26.02. – 31.03.2027", False,
    ),
    (
        # Der Meilensteinplan des BSI nennt "2027 ff." ohne Datum. Als Einzeltag eingetragen, wie das Ende
        # der Zertifizierbarkeit unten: nie ein Banner, und "laeuft" nur an diesem einen Tag, nicht dauerhaft,
        # denn das BSI nennt weder Beginn noch Ende. Angezeigt wird range_text.
        date(2027, 1, 1), date(2027, 1, 1),
        "Internationalisierung des GS++ und Integration anderer Managementsysteme",
        "Das BSI nennt dafür kein Datum, nur „2027 ff.“.",
        "internationalisation of GS++ and integration of other management systems",
        "The BSI gives no date, only “2027 and following”.",
        "2027 ff.", False,
    ),
    (
        date(2031, 11, 30), date(2031, 11, 30),
        "Ende der Zertifizierbarkeit nach bisherigem IT-Grundschutz",
        "Fünf Jahre nach Veröffentlichung von Grundschutz++. Ein Enddatum für die Übergangszeit selbst nennt das BSI nicht.",
        "end of certifiability under the previous IT-Grundschutz",
        "Five years after the publication of Grundschutz++. The BSI names no end date for the transition period itself.",
        "30.11.2031", False,
    ),
    (
        # start nur fuer den Banner (Auffang fuer alle Luecken zwischen den
        # Phasen oben); angezeigt wird range_text, denn das BSI nennt weder
        # Beginn noch Ende.
        date(2026, 4, 1), None,
        "Übergangszeit", "Der bisherige IT-Grundschutz bleibt laut BSI anwendbar.",
        "transition period", "The previous IT-Grundschutz remains applicable, according to the BSI.",
        "mehrjährig, Ende nicht festgelegt", True,
    ),
]

# Die Praktiken des Managementsystems: Schwerpunkt "Methodik" in practices.csv des BSI. main() fuellt die Menge
# (praktiken_einordnung). Fuenf davon nennt der Katalog den PDCA-Zyklus (z. B. VRB: "schließt den PDCA-Zyklus ab"),
# siehe PDCA_SEQUENCE.
MANAGEMENT_CYCLE_IDS = set()


def prop(node, name):
    for p in node.get("props", []):
        if p.get("name") == name:
            return p
    return None


def prop_value(node, name):
    p = prop(node, name)
    return p.get("value") if p else None


UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def control_uuid(control):
    """UUID einer Anforderung: die Eigenschaft alt-identifier des Controls.

    Die lesbare ID wird vom BSI neu vergeben (am 2026-11-23 trugen 13 IDs danach eine andere
    Anforderung), die UUID blieb dabei bei allen 1000 Anforderungen erhalten. Wer einen Stand an eine
    Anforderung bindet, nimmt deshalb die UUID. Fehlt sie oder sieht sie anders aus, bricht der Lauf ab,
    statt einen leeren Wert zu schreiben."""
    value = prop_value(control, "alt-identifier")
    if not value or not UUID_RE.fullmatch(value):
        raise SystemExit(f"Anforderung {control.get('id')}: keine gueltige UUID in alt-identifier ({value!r})")
    return value


def group_uuid(group):
    """UUID einer Gruppe: die Eigenschaft alt-identifier der Gruppe. Wie bei der Anforderung bricht der Lauf ab,
    wenn sie fehlt oder anders aussieht."""
    value = prop_value(group, "alt-identifier")
    if not value or not UUID_RE.fullmatch(value):
        raise SystemExit(f"Gruppe {group.get('id')}: keine gueltige UUID in alt-identifier ({value!r})")
    return value


def katalog_gruppen(catalog):
    """Die Gruppen unterhalb der Praktiken (zweite Ebene des Katalogs), in der Reihenfolge des Katalogs."""
    return [
        {"id": g["id"], "uuid": group_uuid(g), "titel": g.get("title", ""), "praktik_id": praktik["id"]}
        for praktik in catalog["groups"]
        for g in praktik.get("groups", []) or []
    ]


def gruppe_je_control(catalog):
    """ID der Gruppe der zweiten Ebene je Anforderung, auch fuer Unteranforderungen."""
    je = {}
    for praktik in catalog["groups"]:
        for g in praktik.get("groups", []) or []:
            for c in collect_controls(g):
                je[c["id"]] = g["id"]
    return je


def control_tags(control):
    """Die Tags einer Anforderung in der Reihenfolge des Katalogs (Eigenschaft "tags", durch Komma getrennt)."""
    return [t.strip() for t in (prop_value(control, "tags") or "").split(",") if t.strip()]


def group_description(group):
    """Die Beschreibung einer Praktik: bis 2026-12-17 in den remarks ihres labels, seit 2026-12-18 im Teil
    "overview". Ohne diese zweite Stelle fielen die Einleitungen aller Praktik-Seiten still weg."""
    label_prop = prop(group, "label")
    if label_prop and label_prop.get("remarks"):
        return label_prop.get("remarks")
    return part_text(group, "overview")


def mdx_safe(text):
    if not text:
        return text
    # MDX interpretiert { und } als JS-Ausdruck-Grenzen und < als möglichen
    # JSX-Tag-Start (z. B. bricht "Latenz < Antwortzeit" sonst den Build,
    # siehe ARCH-Gruppe). Im Katalog kommt das aktuell selten vor (geprüft),
    # aber falls ein künftiges Upstream-Update mehr davon einführt, brechen
    # wir damit nicht den Build, sondern zeigen ein literales Zeichen.
    text = text.replace("{", "\\{").replace("}", "\\}")
    return text.replace("<", "&lt;")


# Zeichen, die MDX oder Markdown in einem Titel deuten wuerde. Titel stehen unmaskiert in Ueberschriften,
# Tabellen und Links; mdx_safe() greift nur bei den Texten. "<" und "{" braechen den Build mit einer
# unklaren MDX-Meldung, "*", "_", "`" und "[" ]" wuerden still als Formatierung erscheinen.
TITEL_SONDERZEICHEN = re.compile(r"[<{}*_`\[\]]")


def titel_probleme(catalog):
    """IDs von Praktiken und Anforderungen, deren Titel ein solches Zeichen enthaelt."""

    def knoten(n):
        for g in n.get("groups", []):
            yield g
            yield from knoten(g)
        for c in n.get("controls", []):
            yield c
            yield from knoten(c)

    return [f"{n['id']} ({n['title']!r})" for n in knoten(catalog) if TITEL_SONDERZEICHEN.search(n.get("title", ""))]


# Lesbare Kennungen, wie sie der Generator heute ueberall als Seitenadresse, Anker und Feld "id" benutzt.
KENNUNG_GRUPPE = re.compile(r"[A-Z]+(?:\.[0-9]+)*")
KENNUNG_ANFORDERUNG = re.compile(r"[A-Z]+(?:\.[0-9]+)+")
KENNUNG_PARAMETER = re.compile(r"[a-z0-9.]+-prm[0-9]+")


def kennungen_probleme(catalog):
    """Gruppen, Anforderungen und Parameter, deren "id" keine lesbare Kennung ist.

    Seit 2026-12-18 fuehrt das BSI "_<uuid>" als id und die lesbare Kennung im Prop "label", auch bei Untergruppen
    vollstaendig ("GC.1", vorher nur "1"). normalisiere_bsi_format() setzt das label als id ein; diese Pruefung laeuft
    danach und meldet ein label, das keine lesbare Kennung ist. Das label einer Anforderung kann sich je Profil
    aendern; gelesen wird nur der Katalog des Profils Grundschutz++."""
    probleme = []

    def gehe(knoten):
        for g in knoten.get("groups", []) or []:
            if not KENNUNG_GRUPPE.fullmatch(str(g.get("id"))):
                probleme.append(f"Gruppe {g.get('id')!r}")
            gehe(g)
        for c in knoten.get("controls", []) or []:
            if not KENNUNG_ANFORDERUNG.fullmatch(str(c.get("id"))):
                probleme.append(f"Anforderung {c.get('id')!r}")
            for par in c.get("params", []) or []:
                # Seit 2026-12-18 "_<uuid>": erlaubt, wenn es die eigene alt-identifier des Parameters ist (die id
                # erscheint nicht auf den Seiten, Platzhalter im Text verweisen auf sie).
                if not (KENNUNG_PARAMETER.fullmatch(str(par.get("id"))) or par.get("id") == f"_{prop_value(par, 'alt-identifier')}"):
                    probleme.append(f"Parameter {par.get('id')!r}")
            gehe(c)

    gehe(catalog)
    return probleme


# Seit dem Stand vom 2026-12-18 (BSI-Commit 6d4a2b8) ist die "id" in OSCAL "_<uuid>" (die alt-identifier), und die
# lesbare Kennung steht im Prop "label". Das ist das Zielbild, auf das kennungen_probleme() gewartet hat.
OSCAL_UUID_ID = re.compile(r"_([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")


def _oscal_knoten(node):
    for g in node.get("groups", []) or []:
        yield g
        yield from _oscal_knoten(g)
    for c in node.get("controls", []) or []:
        yield c
        yield from _oscal_knoten(c)


def ist_uuid_format(catalog):
    """True, wenn Gruppen und Anforderungen "_<uuid>" als id tragen (Format seit 2026-12-18)."""
    return any(OSCAL_UUID_ID.fullmatch(str(k.get("id"))) for k in _oscal_knoten(catalog))


def normalisiere_bsi_format(catalog):
    """Der Katalog im Format vor 2026-12-18: lesbare Kennung als "id" von Gruppen und Anforderungen.

    Das BSI fuehrt seit 2026-12-18 "_<uuid>" als id und die lesbare Kennung im Prop "label". Seitenadressen, Anker,
    das Feld "id" der Exportdateien und das Aenderungsprotokoll bauen auf der lesbaren Kennung auf. Statt sie an
    jeder Stelle umzubauen, uebersetzt diese Funktion am Eingang:
    - Gruppen und Anforderungen: id <- label. Bei Anforderungen faellt das Prop "label" weg (es ist jetzt die id),
      damit der Knoten aussieht wie vorher und das Aenderungsprotokoll keine Formatumstellung als Aenderung meldet.
    - Verweise "#_<uuid>" in links -> "#<Kennung>".
    Parameter behalten "_<uuid>" als id: sie erscheint nirgends auf den Seiten, und Platzhalter im Text verweisen
    auf genau diese id. Ein Katalog im alten Format kommt unveraendert zurueck (dasselbe Objekt).

    Abbruch statt Raten: ein Knoten ohne genau ein label, eine id, die nicht "_" + alt-identifier ist, eine Kennung,
    die zweimal vorkommt, ein Verweis auf eine unbekannte id. Gepruefte Annahme, die alle Leser des Katalogs teilen
    (Hauptlauf, die Nachrechnungen ueber den Rohtext, das Aenderungsprotokoll): label ist die lesbare Kennung. Ein
    zweiter Weg ohne diese Funktion steht in scripts/tests/test_bsi_format.py."""
    if not ist_uuid_format(catalog):
        return catalog
    cat = copy.deepcopy(catalog)
    lesbar, probleme = {}, []
    for k in _oscal_knoten(cat):
        labels = [p for p in k.get("props", []) or [] if p.get("name") == "label"]
        uuid = prop_value(k, "alt-identifier")
        if len(labels) != 1 or not labels[0].get("value"):
            probleme.append(f"{k.get('id')}: nicht genau ein label")
            continue
        if k.get("id") != f"_{uuid}" or not OSCAL_UUID_ID.fullmatch(str(k.get("id"))):
            probleme.append(f"{k.get('id')} ({labels[0]['value']}): id ist nicht _<alt-identifier>")
        lesbar[k["id"]] = labels[0]["value"]
    zaehler = {}
    for v in lesbar.values():
        zaehler[v] = zaehler.get(v, 0) + 1
    doppelt = sorted(v for v, n in zaehler.items() if n > 1)
    if doppelt:
        probleme.append(f"Kennungen doppelt: {doppelt[:5]}")
    for k in _oscal_knoten(cat):
        for link in k.get("links", []) or []:
            ziel = str(link.get("href", ""))
            if ziel.startswith("#_") and ziel[1:] not in lesbar:
                probleme.append(f"{lesbar.get(k.get('id'), k.get('id'))}: Verweis {ziel} auf keine Gruppe oder Anforderung")
    if probleme:
        raise SystemExit(
            f"Katalog im Format \"_<uuid>\" laesst sich nicht sicher uebersetzen ({len(probleme)} Probleme):\n  - "
            + "\n  - ".join(probleme[:12])
        )
    for k in _oscal_knoten(cat):
        alte_id = k["id"]
        k["id"] = lesbar[alte_id]
        if "class" in k:  # eine Anforderung (Gruppen haben keine class)
            k["props"] = [p for p in k["props"] if p.get("name") != "label"]
        for link in k.get("links", []) or []:
            ziel = str(link.get("href", ""))
            if ziel.startswith("#_"):
                link["href"] = "#" + lesbar[ziel[1:]]
    return cat


def normalisiere_mapping(mapping, catalog):
    """Ziele der Mapping-Datei mit "id-ref": "_<uuid>" (seit 2026-12-18) bekommen die lesbare Kennung aus dem
    (normalisierten) Katalog, ueber die UUID. Unbekannte UUIDs bleiben, wie sie sind; resolve_mapping_targets()
    arbeitet ohnehin ueber alt-identifier und meldet sie."""
    kennung = {control_uuid(c): c["id"] for g in catalog["groups"] for c in collect_controls(g)}
    for m in mapping.get("mapping-collection", {}).get("mappings", []):
        for eintrag in m.get("maps", []):
            for ziel in eintrag.get("targets", []):
                treffer = OSCAL_UUID_ID.fullmatch(str(ziel.get("id-ref", "")))
                if treffer and treffer.group(1) in kennung:
                    ziel["id-ref"] = kennung[treffer.group(1)]
    return mapping


_KATALOG_TEXT = {}


def roher_knoten(uuid):
    """Die Anforderung mit dieser UUID, wie sie in der Datei des BSI steht (ohne Uebersetzung)."""
    def suche(knoten):
        for teil in ("groups", "controls"):
            for x in knoten.get(teil, []) or []:
                if "class" in x and prop_value(x, "alt-identifier") == uuid:
                    return x
                gefunden = suche(x)
                if gefunden:
                    return gefunden
        return None

    gefunden = suche(json.loads(CATALOG_FILE.read_text())["catalog"])
    if gefunden is None:
        raise SystemExit(f"Beispiel der Startseite: UUID {uuid} nicht in der Datei des BSI")
    return gefunden


def katalog_text():
    """Der Rohtext des Katalogs fuer die Nachrechnungen, die bewusst nicht ueber collect_controls() gehen. Im Format
    seit 2026-12-18 ist es der Text des uebersetzten Katalogs (normalisiere_bsi_format), sonst die Datei, wie sie ist."""
    if CATALOG_FILE not in _KATALOG_TEXT:
        raw = CATALOG_FILE.read_text()
        daten = json.loads(raw)
        if ist_uuid_format(daten["catalog"]):
            daten["catalog"] = normalisiere_bsi_format(daten["catalog"])
            raw = json.dumps(daten, ensure_ascii=False, indent=2)
        _KATALOG_TEXT[CATALOG_FILE] = raw
    return _KATALOG_TEXT[CATALOG_FILE]


# Anforderungen, deren statement-Prop "practice" nicht den Titel ihrer Praktik im Baum nennt. Jeder Eintrag gilt nur,
# solange genau dieser Wert dort steht; aendert das BSI ihn oder kommt eine Abweichung dazu, bricht der Lauf ab.
PRACTICE_PROP_ABWEICHUNG_BEKANNT = {
    "RISK.1.1": "Risikomanagement",  # Baum: RRM Rahmenwerk des Risikomanagements (BSI-Stand 2026-12-18)
    "RISK.1.3": "Risikomanagement",
    "RISK.1.5": "Risikomanagement",
    "RISK.1.10": "Risikomanagement",  # Baum: RBT Risikobehandlung
}


def practice_prop_probleme(catalog):
    """Abweichungen zwischen dem Prop "practice" und dem Titel der Praktik, in der die Anforderung steht."""
    gefunden = {}
    for praktik in catalog["groups"]:
        for c in collect_controls(praktik):
            wert = part_prop_value(c, "statement", "practice")
            if wert is not None and wert != praktik["title"]:
                gefunden[c["id"]] = wert
    if not gefunden and not any(part_prop_value(c, "statement", "practice") for c in collect_controls(catalog)):
        return []  # Stand vor 2026-12-18: das Prop gibt es nicht
    if gefunden != PRACTICE_PROP_ABWEICHUNG_BEKANNT:
        return [f"gefunden {sorted(gefunden.items())}, bekannt {sorted(PRACTICE_PROP_ABWEICHUNG_BEKANNT.items())}"]
    return []


def check_practice_prop(catalog):
    probleme = practice_prop_probleme(catalog)
    if probleme:
        raise SystemExit("Prop \"practice\" passt nicht zur Praktik im Baum (PRACTICE_PROP_ABWEICHUNG_BEKANNT): " + probleme[0])


def check_kennungen(catalog):
    probleme = kennungen_probleme(catalog)
    if probleme:
        raise SystemExit(
            f"{len(probleme)} Kennungen sind nicht mehr lesbar: {probleme[:5]}\n"
            "Vermutlich hat das BSI auf \"_<uuid>\" als id umgestellt (Zielbild in der Stand-der-Technik-"
            "Bibliothek, documentation/datamodel/OSCAL-Felder-BSI.md). Seitenadressen, Anker und das Feld \"id\" "
            "der Exportdateien bauen auf der lesbaren Kennung auf. Erst klaeren, woher sie jetzt kommt (Prop "
            "\"label\"?) und ob sie je Profil stabil ist, dann umbauen. Nicht still weiterbauen."
        )


def check_titel(catalog):
    probleme = titel_probleme(catalog)
    if probleme:
        raise SystemExit(
            f"{len(probleme)} Titel mit Zeichen, die MDX oder Markdown deuten wuerde: {probleme[:5]}\n"
            "Bisher kam das nicht vor. Entscheiden, wie diese Titel maskiert werden (ueberall, wo Titel "
            "ausgegeben werden), dann TITEL_SONDERZEICHEN anpassen."
        )


def substitute_params(text, params_by_id):
    if not text:
        return text

    def repl(m):
        pid = m.group(1)
        label = params_by_id.get(pid, pid)
        return f"*[{label}]*"

    return mdx_safe(label_platzhalter(PARAM_RE.sub(repl, text), "*[{}]*"))


def part_text(control, name):
    for part in control.get("parts", []):
        if part.get("name") == name:
            return part.get("prose", "")
    return None


def part_prop_value(control, part_name, prop_name):
    for part in control.get("parts", []):
        if part.get("name") == part_name:
            for p in part.get("props", []):
                if p.get("name") == prop_name:
                    return p.get("value")
    return None


def attr_escape(value):
    return value.replace("&", "&amp;").replace('"', "&quot;")


def pagefind_section(label):
    # Kein Text, der irgendwem fehlt oder vorgelesen werden muesste -- ein
    # leeres Element, das nur den data-pagefind-meta-Schluessel traegt. Macht
    # den Seitentyp (Anforderung/Vergleich/Rolle/Befund) im Suchergebnis
    # unterscheidbar, ohne dass man erst draufklicken muesste. Siehe
    # Search.astro, Template-Zweig fuer meta.section.
    return f'<span data-pagefind-meta="section:{label}"></span>\n\n'


def load_basethreats():
    with BASETHREATS_FILE.open(newline="", encoding="utf-8") as f:
        return {row["ID"]: row["Begriff"] for row in csv.DictReader(f)}


def load_basethreat_definitions():
    """ID -> (Begriff, Definition) der elementaren Gefaehrdungen aus basethreats.csv des BSI."""
    with BASETHREATS_FILE.open(newline="", encoding="utf-8") as f:
        return {row["ID"]: (row["Begriff"], row["Definition"].strip()) for row in csv.DictReader(f)}


def threats_hint(threats, basethreats_by_id):
    ids = [t.strip() for t in threats.split(",") if t.strip()]
    labeled = [f"{tid} – {basethreats_by_id[tid]}" for tid in ids if tid in basethreats_by_id]
    return " · ".join(labeled) if labeled else None


def load_tags():
    with TAGS_FILE.open(newline="", encoding="utf-8") as f:
        return {row["Tag"]: row["Bedeutung"] for row in csv.DictReader(f)}


# Zielobjektkategorien (ZOK) aus der CSV des BSI: Name -> Definition, Beispiele,
# Elternkategorie, Synonyme. Wie BAUSTEIN_TITLES einmal in main() befuellt, damit
# die Zielobjekte nicht durch render_group/render_control/render_control_meta
# gereicht werden muessen. Die Zuordnung zur Anforderung steht im Katalog selbst
# (statement-Prop "target_object_categories", bei 636 von 1000 Anforderungen);
# die CSV liefert nur die Erklaerung dazu.
TARGETS = {}


def load_targets():
    with TARGETS_FILE.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    name_by_uuid = {row["UUID"]: row["Zielobjekt"] for row in rows}
    return {
        row["Zielobjekt"]: {
            "definition": row["Definition"].strip(),
            "example": row["Beispiel"].strip(),
            "parent": name_by_uuid.get(row["ChildOfUUID"]),
            "synonyms": row["Synonyme"].strip(),
        }
        for row in rows
    }


def control_targets(control):
    value = part_prop_value(control, "statement", "target_object_categories")
    return [t.strip() for t in value.split(",") if t.strip()] if value else []


def target_hint(name):
    # Erster Satz der Definition, dann Beispiele und die Elternkategorie: die
    # volle Definition ist bei "Anwendungen" ueber 400 Zeichen -- zu lang fuer
    # einen Tooltip, und die Pille soll erklaeren, nicht die Seite sprengen.
    info = TARGETS.get(name)
    if not info:
        return None
    parts = [first_sentence(info["definition"])]
    if info["example"]:
        parts.append(f"Beispiele: {info['example']}.")
    if info["parent"]:
        parts.append(f"Teil von: {info['parent']}.")
    return " ".join(p for p in parts if p)


def inherited_targets(control):
    """Kategorien unterhalb der direkt zugeordneten (STM.2.1.4.1), ohne diese selbst.
    Nur fuer die unsichtbaren Suchfilter-Marken: ein Pagefind-Filter hing sonst nur an
    der direkten Angabe, "Webserver" fand 6 statt 87 Anforderungen."""
    direkt = set(control_targets(control))
    descendants = export_target_descendants()
    return sorted({d for t in direkt for d in descendants.get(t, [])} - direkt)


def render_targets_prop(control):
    # Eigenes Array wie bei tags: jede Kategorie bekommt ihre eigene Pille und
    # ihren eigenen Pagefind-Filterwert.
    names = control_targets(control)
    if not names:
        return None
    items = []
    for name in names:
        obj = f"{{ name: {jsx_string(name)}, slug: {jsx_string(tag_slug(name))}"
        hint = target_hint(name)
        if hint:
            obj += f", hint: {jsx_string(hint)}"
        synonyms = (TARGETS.get(name) or {}).get("synonyms")
        if synonyms:
            obj += f", synonyms: {jsx_string(synonyms)}"
        obj += " }"
        items.append(obj)
    return "[" + ", ".join(items) + "]"


# Handkuratiert, nicht alle ~50 vergebenen Tags: deckt die Begriffe ab, bei
# denen die Alltags-/Geschaeftssprache nachweislich von der Katalog-Formulierung
# abweicht (siehe Pagefind-Suchtest 2026-10-01 -- "was muss ich fuer
# Lieferanten beachten" fand trotz 125 zugeordneter Anforderungen zum Tag
# "Lieferketten" null Treffer). Recherchiert gegen BSI-eigene NIS-2-Papiere
# und etablierte Fachbegriffe, nicht geraten. "Physical Access Control" hat
# bewusst nur "Zutrittskontrolle", nicht "Zugangskontrolle" -- das bezeichnet
# im Deutschen (und in der DSGVO-Terminologie) digitalen, nicht physischen
# Zugang; eine Vermischung wuerde Treffer in die falsche Richtung ziehen.
TAG_SYNONYMS = {
    "Lieferketten": "Lieferanten, Zulieferer, Dienstleister, Supply Chain",
    "Hochverfügbarkeit": "Ausfallsicherheit, Redundanz",
    "Password Policy": "Passwortrichtlinie, Passwortregeln",
    "Insider Threat": "interne Bedrohung, Innentäter",
    "Bring Your Own Device": "BYOD, private Geräte, eigene Geräte",
    "Compliance-Management": "Regelkonformität, Vorschrifteneinhaltung",
    "Physical Access Control": "Zutrittskontrolle, Gebäudesicherheit",
    "Advanced Persistent Threats (APT)": "gezielter Angriff, staatlich gesteuerter Angreifer",
    "Exit-Strategie": "Anbieterwechsel, Vendor Lock-in, Vertragsende Dienstleister",
    "Kompetenzmanagement": "Schulung, Weiterbildung, Qualifikation",
}


def tag_slug(name):
    """Anker-ID eines Themen-Tags auf /grundschutzpp/themen/ ("Password Policy" -> "password-policy").

    Umlaute ausgeschrieben statt verworfen, sonst wuerde "Hochverfügbarkeit"
    zu "hochverf-gbarkeit" und die Anker waeren schwer zu lesen.
    """
    text = name.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def render_tags_prop(control, tags_by_id):
    # Eigenes Array statt eines einzelnen String-Props wie bei "threats": jedes
    # Tag braucht seinen eigenen data-pagefind-filter-Wert (eine Pagefind-
    # Filter-Facette je Element, kein kommagetrennter Wert in einem Attribut),
    # und damit auch seine eigene Pille mit eigenem Tooltip statt einem
    # gemeinsamen, zusammengewuerfelten Hint-Text.
    value = prop_value(control, "tags")
    if not value:
        return None
    names = [t.strip() for t in value.split(",") if t.strip()]
    if not names:
        return None
    items = []
    for name in names:
        obj = f"{{ name: {jsx_string(name)}, slug: {jsx_string(tag_slug(name))}"
        hint = tags_by_id.get(name)
        if hint:
            obj += f", hint: {jsx_string(hint)}"
        synonyms = TAG_SYNONYMS.get(name)
        if synonyms:
            obj += f", synonyms: {jsx_string(synonyms)}"
        obj += " }"
        items.append(obj)
    return "[" + ", ".join(items) + "]"


# Ziel-IDs des Mappings, nach resolve_mapping_targets(): umnummeriert[(alt, heutige ID)] = ID im Mapping;
# ungeklaert = {(alt, ID im Mapping)} ohne UUID oder mit einer UUID, die der Katalog nicht kennt.
MAPPING_ZIELE = {"umnummeriert": {}, "ungeklaert": set()}
MAPPING_KORREKTUR_DATUM = "3. Dezember 2026"
# Ziel-IDs, die die Mapping-Datei ohne UUID nennt und die der Katalog nicht hat. Jedes andere Ziel, das
# sich nicht ueber die UUID zuordnen laesst, bricht den Lauf ab. Erst nach Pruefung ergaenzen.
MAPPING_ZIEL_OHNE_UUID = {"VRB.1.2"}


def ziel_uuid(target):
    """UUID eines Mapping-Ziels; wie im Katalog heisst die Eigenschaft alt-identifier.

    Bis zur Mapping-Datei gsmap-oscal-export-v1 hiess sie oscal_uuid.
    """
    return next((p["value"] for p in target.get("props", []) if p.get("name") == "alt-identifier"), None)


def resolve_mapping_targets(mapping_data, catalog):
    """Ordnet jedes Mapping-Ziel ueber die UUID der heutigen Katalog-ID zu.

    Das BSI hat nach Erstellung der Mapping-Datei IDs neu vergeben: dieselbe ID kann heute eine andere
    Anforderung bezeichnen. Massgeblich ist deshalb die UUID (alt-identifier in Mapping und Katalog), nie
    die ID allein. Aendert die Ziel-IDs in mapping_data an Ort und Stelle.
    """
    nach_uuid = {}
    for control in collect_controls(catalog):
        for prop in control.get("props", []):
            if prop.get("name") == "alt-identifier":
                nach_uuid[prop["value"]] = control["id"]
    MAPPING_ZIELE["umnummeriert"].clear()
    MAPPING_ZIELE["ungeklaert"].clear()
    nicht_zuordenbar = set()  # (ID im Mapping, UUID oder "ohne UUID")
    katalog_ids = set(nach_uuid.values())
    for group in mapping_data["mapping-collection"]["mappings"]:
        for m in group.get("maps", []):
            sources, targets = m.get("sources") or [], m.get("targets") or []
            if not sources or not targets or not targets[0].get("id-ref"):
                continue
            old_id, im_mapping = sources[0].get("id-ref"), targets[0]["id-ref"]
            uuid = ziel_uuid(targets[0])
            heute = nach_uuid.get(uuid)
            if heute is None:
                MAPPING_ZIELE["ungeklaert"].add((old_id, im_mapping))
                bekannt = uuid is None and im_mapping in MAPPING_ZIEL_OHNE_UUID and im_mapping not in katalog_ids
                if not bekannt:
                    nicht_zuordenbar.add((im_mapping, uuid or "ohne UUID"))
            elif heute != im_mapping:
                MAPPING_ZIELE["umnummeriert"][(old_id, heute)] = im_mapping
                targets[0]["id-ref"] = heute
    if nicht_zuordenbar:
        liste = ", ".join(f"{i} ({u})" for i, u in sorted(nicht_zuordenbar)[:10])
        raise SystemExit(
            f"Mapping: {len(nicht_zuordenbar)} Ziele lassen sich nicht ueber die UUID zuordnen: {liste}\n"
            "Pruefen, ob sich das Format der Mapping-Datei geaendert hat und was mit diesen Anforderungen "
            "passiert ist."
        )


def mapping_fingerabdruecke(mapping_data, catalog):
    """UUID jedes Mapping-Ziels -> Fingerabdruck aus Titel und Anforderungstext.

    Parameter-Platzhalter enthalten die ID und werden entfernt, sonst aenderte schon eine
    Umnummerierung den Fingerabdruck.
    """
    ziele = {
        ziel_uuid(t)
        for group in mapping_data["mapping-collection"]["mappings"]
        for m in group.get("maps", [])
        for t in m.get("targets", [])[:1]
        if ziel_uuid(t)
    }
    alle = {}
    for control in collect_controls(catalog):
        uuid = next((p["value"] for p in control.get("props", []) if p.get("name") == "alt-identifier"), None)
        text = " ".join(p.get("prose", "") for p in control.get("parts", []) if p.get("name") == "statement")
        inhalt = control.get("title", "") + "\n" + re.sub(r"\{\{.*?\}\}", "", text)
        alle[uuid] = hashlib.sha256(inhalt.encode("utf-8")).hexdigest()[:16]
    return {u: alle[u] for u in sorted(ziele) if u in alle}, alle


def check_mapping_uuids(mapping_data, catalog, stand_datei):
    """Bricht ab, wenn der Inhalt eines Mapping-Ziels jetzt unter einer anderen UUID steht.

    Dann bezeichnete die UUID nicht mehr dieselbe Anforderung, und die Seiten zeigten gueltig
    aussehende, falsche Ziele. Verglichen wird mit dem zuletzt eingecheckten Stand (stand_datei),
    der nur nach bestandener Pruefung neu geschrieben wird.
    """
    ziele, alle = mapping_fingerabdruecke(mapping_data, catalog)
    if stand_datei.exists():
        vorher = json.loads(stand_datei.read_text())
        heute = {}
        for uuid, abdruck in alle.items():
            heute.setdefault(abdruck, set()).add(uuid)
        gewandert = sorted(u for u, abdruck in vorher.items() if heute.get(abdruck) and u not in heute[abdruck])
        if gewandert:
            raise SystemExit(
                f"Mapping: der Inhalt von {len(gewandert)} Zielen steht jetzt unter einer anderen UUID: "
                f"{', '.join(gewandert[:10])}\nZuordnung pruefen; erst danach {stand_datei.name} loeschen "
                "und neu erzeugen."
            )
    stand_datei.write_text(json.dumps(ziele, indent="\t") + "\n")


def build_predecessor_index(mapping_data):
    index = {}
    for group in mapping_data["mapping-collection"]["mappings"]:
        for m in group.get("maps", []):
            rel = m.get("relationship")
            sources = m.get("sources", [])
            targets = m.get("targets", [])
            if not sources or not targets or not rel:
                continue
            old_id = sources[0].get("id-ref")
            new_id = targets[0].get("id-ref")
            if not old_id or not new_id or (old_id, new_id) in MAPPING_ZIELE["ungeklaert"]:
                continue
            index.setdefault(new_id, []).append((old_id, rel))
    return index


def baustein_id_from_itgs_id(itgs_id):
    # "OPS.1.1.5.A3-UA.1" -> "OPS.1.1.5" (Baustein-Teil vor der ersten Anforderungsnummer)
    m = re.match(r"^([A-Z]+(?:\.[0-9]+)+)\.A", itgs_id)
    return m.group(1) if m else None


# Die zehn Schichten des alten IT-Grundschutz-Kompendiums. Nur zum Gruppieren
# der Baustein-Uebersicht -- das Kompendium selbst wird nirgends reproduziert.
KOMPENDIUM_LAYERS = {
    "ISMS": "Sicherheitsmanagement",
    "ORP": "Organisation und Personal",
    "CON": "Konzeption und Vorgehensweisen",
    "OPS": "Betrieb",
    "DER": "Detektion und Reaktion",
    "APP": "Anwendungen",
    "SYS": "IT-Systeme",
    "IND": "Industrielle IT",
    "NET": "Netze und Kommunikation",
    "INF": "Infrastruktur",
}


def baustein_slug(baustein_id):
    # "OPS.1.1.5" -> "ops-1-1-5"
    return baustein_id.lower().replace(".", "-")


# Offizielle Titel aus data/bsi-kompendium-2023-bausteine.json ("titel"),
# von main() gefuellt. Vorrang vor der Ableitung aus dem Dateinamen: die ist
# ASCII-transliteriert (Gebaeude, Speicherloesungen), verliert Bindestriche
# (DNS Server, WLAN Betrieb) und haengt teils "2023" an -- bei 49 von 111
# Bausteinen wich das vom Titel auf BSIs eigener Seite ab.
BAUSTEIN_TITLES = {}


def baustein_title(baustein_id, url):
    """Offizieller Baustein-Titel; Notnagel: aus dem BSI-PDF-Dateinamen ableiten.

    Die Ableitung unten ist nur noch der Fallback fuer einen Baustein ohne
    Eintrag in "titel" (main() bricht in dem Fall ohnehin ab).

    bsi-kompendium-2023-bausteine.json enthaelt nur ID -> PDF-URL, aber der
    Dateiname traegt den Titel mit ("OPS_1_1_5_Protokollierung_Edition_2023
    .pdf" -> "Protokollierung"). Fuer alle 111 Bausteine geprueft.

    Bekannte Grenze: Bindestriche zusammengesetzter Titel gehen im
    Dateinamen verloren. "Netzarchitektur und -design" laesst sich aus dem
    folgenden Kleinbuchstaben rekonstruieren, "Prozessleit- und
    Automatisierungstechnik" nicht -- dort haengt der Bindestrich am ersten
    Wort und ist spurlos weg.
    """
    if baustein_id in BAUSTEIN_TITLES:
        return BAUSTEIN_TITLES[baustein_id]
    if not url:
        return ""
    name = urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]
    # "Editi?on": BSI hat einen Teil der eigenen PDF-Dateinamen als
    # "..._Editon_2023.pdf" hochgeladen (ohne das zweite i) -- die echte Datei
    # heisst wirklich so, nicht nur der Link ist vertippt (ORP.2/3/4/5
    # geprueft: "Edition" liefert 404, "Editon" das PDF). Ohne das "i?" bleibt
    # "_Editon_2023" im Titel stehen, weil es nicht mehr matcht.
    name = re.sub(r"(?:_Editi?on_\d{4})?\.pdf$", "", name)
    prefix = baustein_id.replace(".", "_") + "_"
    if name.startswith(prefix):
        name = name[len(prefix) :]
    title = name.replace("_", " ").strip()
    return re.sub(r"\bund ([a-zäöü])", r"und -\1", title)


# Beispiel-Control für den Startseiten-Vergleich "Rohes OSCAL ↔ gelesene
# Anforderung". Bewusst eine kurze Anforderung aus dem Managementsystem, deren
# Begriff jede:r ISB kennt. Verschwindet die ID aus dem Katalog, bricht der
# Generator mit einer Meldung ab, statt die Startseite still leerzulassen.
# Das Beispiel auf der Startseite ist das erste und oft einzige, das jemand
# von diesem Katalog sieht -- es muss ohne Vorwissen verstaendlich sein.
# Vorher UMS.1.2 ("Umsetzung SOLLTE das bestehende Restrisiko durch die nicht
# umgesetzten Anforderungen festlegen"), was durch das BSI-Satzmuster
# "[Praktikname] MUSS/SOLLTE [Verbphrase]" grammatisch schief wirkt: die
# Praktik ist Subjekt, aber "Umsetzung" ist kein Handelnder. Das betrifft alle
# Anforderungen, laesst sich also nicht wegaufbereiten -- aber das Schaufenster
# muss nicht ausgerechnet ein Exemplar zeigen, an dem es auffaellt.
# Festgelegt ueber die UUID, nicht die ID: Am 2026-12-18 wurde "Getrennte Aufbewahrung" von NOT.4.10 zu NOT.4.6.1,
# und NOT.4.10 bezeichnet seitdem eine andere Anforderung. Ueber die ID haette die Startseite still gewechselt.
LANDING_SAMPLE_UUID = "c272387e-88de-4794-a223-c502c136a501"  # Getrennte Aufbewahrung

# Ueberschriften der Rollenseiten mit Umlauten brauchen eine explizite,
# transliterierte Anker-ID -- der Auto-Slugger wuerde "%C3%BC" erzeugen. Als
# Liste statt als verstreute Literale, damit Pruefung 8 sie gegen die
# geschriebenen Dateien halten kann.
ROLLEN_ANKER = {
    "geschaeftsfuehrung.mdx": ("bin-ich-ueberhaupt-betroffen", "was-schreibt-das-gesetz-vor", "haftung"),
    "isb.mdx": ("werkzeuge-fuer-den-alltag",),
}


# Meta-Descriptions der Praktik-Seiten, die wir bewusst kuerzen. Der Katalogtext
# ist 213-284 Zeichen lang; Suchergebnisse schneiden bei etwa 155-160 ab, bevor
# der Zweck der Praktik kommt (2026-10-14). Die Seiten werden erzeugt, und der
# taegliche Workflow sync-catalog.yml laeuft den Generator erneut -- eine von
# Hand in der .mdx gekuerzte Beschreibung waere beim naechsten Lauf wieder weg.
#
# "original" ist der Katalogtext, den wir ersetzen. Weicht der Katalog spaeter
# davon ab (das BSI aendert die Beschreibung), meldet der Generator das, statt
# unseren Text stillschweigend ueber die neue Fassung zu legen. Die Override
# gilt nur fuer die Meta-Description, nicht fuer die Praktik-Listen auf den
# Uebersichts- und Rollenseiten.
DESCRIPTION_OVERRIDES = {
    "KONF": {
        "original": "Die Praktik Konfiguration stellt sicher, dass IT-Komponenten – wie Anwendungen und IT-Systeme – gemäß den festgelegten Informationssicherheitsrichtlinien eingerichtet und kontinuierlich gepflegt werden, um Sicherheitslücken durch fehlerhafte oder unsichere Einstellungen zu vermeiden.",
        "text": "Praktik Konfiguration: IT-Komponenten gemäß Sicherheitsrichtlinien einrichten und pflegen, um Lücken durch unsichere Einstellungen zu vermeiden.",
    },
    "TEST": {
        "original": "Die Praktik \"Änderungen und Tests\" stellt sicher, dass alle geplanten Veränderungen an Informationssystemen systematisch und kontrolliert ablaufen, um ungewollte Störungen, Sicherheitsrisiken oder Compliance-Verstöße zu vermeiden (Change Management).",
        "text": "Praktik Änderungen und Tests: geplante Änderungen an Informationssystemen kontrolliert umsetzen (Change Management), ohne Störungen und Risiken.",
    },
    "REA": {
        "original": "Die Praktik Sicherheitsvorfallsbehandlung sorgt dafür, dass Informationssicherheitsvorfälle effizient erkannt, gemeldet, analysiert und behoben werden, um Schäden zu minimieren und den Normalbetrieb so schnell wie möglich wiederherzustellen.",
        "text": "Praktik Sicherheitsvorfallsbehandlung: Vorfälle effizient erkennen, melden, analysieren und beheben, um Schäden gering zu halten.",
    },
    "NOT": {
        "original": "Die Notfallplanung stellt sicher, dass bei schwerwiegenden Störungen oder Krisen schnell und koordiniert reagiert wird, um den Fortbestand kritischer Geschäftsprozesse und die Wiederherstellung der betroffenen Systeme zu gewährleisten.",
        "text": "Notfallplanung: bei schweren Störungen schnell und koordiniert reagieren, kritische Geschäftsprozesse sichern und Systeme wiederherstellen.",
    },
    "PERF": {
        "original": "Die Praktik Monitoring-Evaluation stellt durch kontinuierliche Überwachung und systematische Bewertung sicher, dass die implementierten Sicherheitsmaßnahmen wirksam sind und die Sicherheitsziele der Organisation erreicht werden.",
        "text": "Praktik Monitoring-Evaluation: durch laufende Überwachung und Bewertung prüfen, ob Sicherheitsmaßnahmen wirken und Ziele erreicht werden.",
    },
    "ARCH": {
        "original": "Die Praktik Architektur definiert die grundlegende Struktur sowie die Sicherheitsprinzipien der IT-Infrastruktur und leitet daraus Anforderungen für einzelne IT-Komponenten ab – etwa für Anwendungen oder IT-Systeme.",
        "text": "Praktik Architektur: Struktur und Sicherheitsprinzipien der IT-Infrastruktur festlegen und daraus Anforderungen für IT-Komponenten ableiten.",
    },
    "UMS": {
        "original": "Die Praktik Umsetzung sorgt für die systematische Planung, Implementierung und Dokumentation von Anforderungen bzw. der Sicherheitsmaßnahmen, die aus der Strukturmodellierung und Risikobewertung abgeleitet wurden.",
        "text": "Praktik Umsetzung: Anforderungen und Sicherheitsmaßnahmen aus Strukturmodellierung und Risikobewertung planen, umsetzen und dokumentieren.",
    },
}


def find_control(catalog, control_id):
    def walk(node):
        for control in node.get("controls", []) or []:
            if control["id"] == control_id:
                return control
            hit = walk(control)
            if hit:
                return hit
        return None

    for group in catalog.get("groups", []) or []:
        hit = walk(group)
        if hit:
            return hit
        for subgroup in group.get("groups", []) or []:
            hit = walk(subgroup)
            if hit:
                return hit
    return None


def trim_prose(node, limit=150):
    """Kopie des Controls mit gekürzter Prosa — der Roh-JSON-Ausschnitt auf der
    Startseite soll die *Struktur* zeigen, nicht eine Textwand sein."""
    clone = json.loads(json.dumps(node))
    for part in clone.get("parts", []) or []:
        prose = part.get("prose")
        if prose and len(prose) > limit:
            part["prose"] = prose[:limit].rstrip() + " …"
    clone.pop("controls", None)
    return clone


def write_landing_data(catalog, control_index, by_baustein, all_mappings, params_by_id, baustein_links):
    """Zahlen und Beispiel für die Startseite (LandingStats/CatalogPreview).

    Wird generiert statt von Hand gepflegt, damit die Zahlen auf der
    Startseite nicht irgendwann etwas anderes behaupten als der Katalog.
    """
    sample = next((c for c in collect_controls(catalog) if control_uuid(c) == LANDING_SAMPLE_UUID), None)
    if sample is None:
        raise SystemExit(
            f"Startseiten-Beispiel (UUID {LANDING_SAMPLE_UUID}) existiert im Katalog nicht mehr. "
            "LANDING_SAMPLE_UUID in scripts/generate_docs.py auf eine aktuelle, kurze "
            "Anforderung setzen."
        )

    # Zaehler und Nenner muessen aus derselben Welt stammen: taucht ein
    # zugeordneter Baustein nicht in der Kompendium-Liste auf, waere die Quote
    # groesser als 100 % oder schlicht falsch.
    unbekannt = sorted(set(by_baustein) - set(baustein_links))
    if unbekannt:
        raise SystemExit(
            "Zugeordnete Bausteine fehlen in bsi-kompendium-2023-bausteine.json, "
            f"die Abdeckungsquote waere falsch: {', '.join(unbekannt)}"
        )

    data = {
        "stats": {
            "controls": len(control_index),
            "practices": len(catalog.get("groups", []) or []),
            "bausteine": len(by_baustein),
            # Ohne Nenner ist "94 Bausteine" keine Abdeckungsangabe, sondern
            # eine Zahl ohne Bezug -- man kann nicht einschaetzen, ob das viel
            # oder wenig ist. Der Nenner ist die Bausteinliste des Kompendiums
            # 2023, die hier ohnehin schon fuer die PDF-Links geladen wird.
            "bausteine_gesamt": len(baustein_links),
            # Bewusst die Zuordnungen, die auch wirklich auf einer Seite stehen,
            # nicht alle 1185 aus der Datei — ein paar davon haben keine
            # auswertbare Baustein-ID und tauchen nirgends auf. Eine Zahl auf
            # der Startseite muss zählen, was man tatsächlich findet.
            "mappings": sum(len(entries) for entries in by_baustein.values()),
        },
        "sample": {
            "id": sample["id"],
            "title": sample["title"],
            "statement": substitute_params(part_text(sample, "statement"), params_by_id),
            "modal_verb": part_prop_value(sample, "statement", "modal_verb") or "",
            "sec_level": prop_value(sample, "sec_level") or "",
            "effort_level": prop_value(sample, "effort_level") or "",
            # Der Auszug heisst auf der Startseite "Auszug aus dem Katalog" und verlinkt die Datei des BSI: er kommt
            # deshalb aus der Datei, wie sie ist, nicht aus der Uebersetzung (normalisiere_bsi_format). Seit dem
            # 2026-12-18 steht dort "_<uuid>" als id und die Kennung im Prop label.
            "raw": json.dumps(trim_prose(roher_knoten(control_uuid(sample))), indent=2, ensure_ascii=False),
        },
    }
    DATA_OUT_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_OUT_DIR / "landing.json").write_text(
        json.dumps(data, indent="\t", ensure_ascii=False) + "\n"
    )
    return data["stats"]


def write_bausteine_data(by_baustein, baustein_links):
    """ID, Titel und Seite der Bausteine mit Vergleichsseite fuer die Suche.

    Search.astro springt damit bei einer eingetippten alten Baustein-ID
    direkt auf die Vergleichsseite. Pagefind allein trifft "inf 2" oder
    "OPS 1.1.5" nicht zuverlaessig, weil es an Leerzeichen und Punkten in
    Woerter zerlegt.
    """
    data = [
        {
            "id": baustein_id,
            "title": baustein_title(baustein_id, baustein_links.get(baustein_id)),
            "slug": baustein_slug(baustein_id),
        }
        for baustein_id in sorted(by_baustein)
    ]
    # Bausteine ohne Zuordnung im BSI-Mapping: keine Seite ("slug" leer), aber
    # die Suche soll ehrlich antworten statt zu schweigen.
    data += [
        {
            "id": baustein_id,
            "title": baustein_title(baustein_id, baustein_links.get(baustein_id)),
            "slug": "",
        }
        for baustein_id in sorted(set(baustein_links) - set(by_baustein))
    ]
    DATA_OUT_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_OUT_DIR / "bausteine.json").write_text(
        json.dumps(data, indent="\t", ensure_ascii=False) + "\n"
    )
    return data


def write_alte_anforderungen(all_mappings):
    """Je alter Teilanforderung ihre Ziele laut Mapping, fuer die Direktantwort der Suche.

    Eine leere Liste heisst: die Datei nennt kein Ziel. Quelle fuer die Menge der Teilanforderungen
    ist LUECKEN (read_mapping_luecken), damit auch die ohne Ziel und die Bausteine ohne Seite dabei sind.
    """
    ziele = {}
    for alt_id, _rel, neu_id in all_mappings:
        ziele.setdefault(alt_id, set()).add(neu_id)
    data = {}
    for teil_ids in LUECKEN["alle"].values():
        for teil_id in teil_ids:
            data.setdefault(anforderung_von(teil_id), {})[teil_id.rsplit(".", 1)[1]] = sorted(
                ziele.get(teil_id, ()), key=natural_id_key
            )
    data = {
        a: {n: data[a][n] for n in sorted(data[a], key=int)} for a in sorted(data, key=natural_id_key)
    }
    teile = sum(len(t) for t in data.values())
    mit_ziel = sum(1 for t in data.values() for z in t.values() if z)
    if (len(data), teile, mit_ziel) != (KOMPENDIUM_ANFORDERUNGEN, KOMPENDIUM_TEILANFORDERUNGEN, len(ziele)):
        raise SystemExit(
            f"alte-anforderungen.json: {len(data)} Anforderungen, {teile} Teilanforderungen, {mit_ziel} mit "
            f"Ziel; erwartet {KOMPENDIUM_ANFORDERUNGEN}, {KOMPENDIUM_TEILANFORDERUNGEN}, {len(ziele)}"
        )
    (DATA_OUT_DIR / "alte-anforderungen.json").write_text(
        json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n"
    )


def praktik_je_anforderung(catalog):
    """Anforderungs-ID -> ID der Praktik, in der sie steht (aus dem Baum, nicht aus der ID). Seit 2026-12-18 stehen
    RISK.1.x in den Praktiken RRM und RBT: das Praefix der ID ist nicht mehr die Praktik."""
    return {c["id"]: g["id"] for g in catalog["groups"] for c in collect_controls(g)}


def praktik_von(control_id):
    """Die Praktik einer Anforderung ueber CONTROL_INDEX (main() fuellt ihn), nicht ueber das Praefix der ID. Fuer eine
    ID, die nicht im Katalog steht (ein Ziel der Mapping-Datei, das es nicht mehr gibt, MAPPING_UUID_BEKANNT_FEHLEND),
    gibt es keinen Baum; dann bleibt nur das Praefix, wie bisher."""
    if control_id in CONTROL_INDEX:
        return CONTROL_INDEX[control_id]["slug"].upper()
    return control_id.split(".")[0]


def build_control_index(catalog):
    """control-id -> {slug, title} der Gruppenseite, auf der das Control steht.

    Basis fuer die Anker-Links: ohne das zeigen die Vergleichsseiten nur auf
    die Gruppenseite und man landet oben auf 150 KB Text.
    """
    index = {}

    def walk(node, slug):
        for control in node.get("controls", []) or []:
            index[control["id"]] = {"slug": slug, "title": control.get("title", "")}
            walk(control, slug)

    for group in catalog.get("groups", []) or []:
        slug = group["id"].lower()
        walk(group, slug)
        for subgroup in group.get("groups", []) or []:
            walk(subgroup, slug)
    return index


def control_link(control_id, control_index, old_id=None):
    """Link auf das Control selbst (Gruppenseite + Anker), mit Titel als Text."""
    entry = control_index.get(control_id)
    # Ungeklaert: auch dann nicht verlinken, wenn die ID heute wieder vergeben ist.
    if not entry or (old_id, control_id) in MAPPING_ZIELE["ungeklaert"]:
        # Das Mapping des BSI (Entwurf) nennt Ziel-IDs, die der Katalog nicht hat. Ohne diese Zeile
        # stand die ID als reiner Text ohne Link da, obwohl die Uebersicht "mit Link" verspricht.
        return (
            f'<span class="new-id">{control_id}</span>'
            ' <span class="zeile-zusatz">nicht im aktuellen Katalog · '
            '<a href="/befunde/mapping-datei-ist-entwurf/">Befund</a></span>'
        )
    href = f"/grundschutzpp/{entry['slug']}/#{control_id}"
    title = entry["title"]
    suffix = f" <span class=\"new-title\">{title}</span>" if title else ""
    im_mapping = MAPPING_ZIELE["umnummeriert"].get((old_id, control_id))
    if im_mapping:
        suffix += f' <span class="zeile-zusatz">im Mapping: {im_mapping}</span>'
    return f'<a class="new-id" href="{href}">{control_id}</a>{suffix}'


# OSCAL-Beziehungstypen sind englisches Standard-Vokabular -- für die
# Vergleichsseite (Vergleich.mdx wird als reines HTML/Markdown geschrieben,
# nicht über ControlMeta.astro) übersetzt anzeigen, analog zu den
# deutschen Labels in ControlMeta.astro. `data-rel` bleibt englisch (CSS-
# Selektor-Matching gegen custom.css unverändert).
# Richtung nach der offiziellen OSCAL-Mapping-Spezifikation (NIST, $schema
# in der Mapping-Datei): "source [relationship] target" -- hier ist die
# Quelle immer die alte, das Ziel die neue Anforderung. subset-of: die
# alte ist Teilbereich der neuen (neue deckt mehr ab). superset-of: die
# alte deckte mehr ab als die neue (neue ist enger gefasst).
RELATIONSHIP_LABELS = {
    "equal-to": "identisch mit",
    "equivalent-to": "entspricht",
    "subset-of": "Teilbereich von",
    "superset-of": "umfasst",
    "intersects-with": "überschneidet sich mit",
}


def relationship_label(rel):
    return RELATIONSHIP_LABELS.get(rel, rel)


def jsx_string(value):
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_predecessors_prop(control_id, predecessor_index, baustein_links):
    entries = predecessor_index.get(control_id)
    if not entries:
        return None
    items = []
    for old_id, rel in entries:
        baustein_id = baustein_id_from_itgs_id(old_id)
        link = baustein_links.get(baustein_id) if baustein_id else None
        obj = f"{{ oldId: {jsx_string(old_id)}, relationship: {jsx_string(rel)}"
        if link:
            obj += f", link: {jsx_string(link)}"
        # Zusaetzlich zum externen BSI-PDF ein interner Link auf die eigene
        # Vergleichsseite (alle Zuordnungen dieses Bausteins) -- die gab es
        # bisher nur in der Gegenrichtung (control_link() auf den Vergleichs-
        # seiten). Ohne das war die Anforderungsseite eine Sackgasse fuer
        # jeden, der von hier aus den vollen Alt-Kontext sehen wollte.
        if baustein_id:
            obj += f", vergleichHref: {jsx_string(f'/vergleich/{baustein_slug(baustein_id)}/')}"
        obj += " }"
        items.append(obj)
    return "[" + ", ".join(items) + "]"


def render_control_meta(control, basethreats_by_id, tags_by_id, predecessor_index, baustein_links):
    modal_verb = part_prop_value(control, "statement", "modal_verb")
    sec_level = prop_value(control, "sec_level")
    effort = prop_value(control, "effort_level")
    threats = prop_value(control, "threats")
    tags = render_tags_prop(control, tags_by_id)
    targets = render_targets_prop(control)
    inherited = inherited_targets(control)
    dokument = part_prop_value(control, "statement", "documentation")
    predecessors = render_predecessors_prop(control["id"], predecessor_index, baustein_links)
    if not (modal_verb or sec_level or effort or threats or tags or targets or predecessors):
        return None
    attrs = []
    if modal_verb:
        attrs.append(f'modalVerb="{attr_escape(modal_verb)}"')
    if sec_level:
        attrs.append(f'secLevel="{attr_escape(sec_level)}"')
    if effort:
        attrs.append(f'effort="{attr_escape(effort)}"')
    if threats:
        attrs.append(f'threats="{attr_escape(threats)}"')
        hint = threats_hint(threats, basethreats_by_id)
        if hint:
            attrs.append(f'threatsHint="{attr_escape(hint)}"')
    if tags:
        attrs.append(f"tags={{{tags}}}")
    if targets:
        attrs.append(f"targets={{{targets}}}")
        if inherited:
            attrs.append("inheritedTargets={[" + ", ".join(jsx_string(n) for n in inherited) + "]}")
    else:
        # Keine Zielobjektkategorie: laut Standard 300-1 (3.4.1) gehoert die
        # Anforderung in jedes Anforderungspaket. 364 von 1000 Anforderungen.
        attrs.append("noTarget")
    if dokument:
        attrs.append("document={{ name: " + jsx_string(dokument) + ", slug: " + jsx_string(tag_slug(dokument)) + " }}")
    if predecessors:
        attrs.append(f"predecessors={{{predecessors}}}")
    return f"<ControlMeta {' '.join(attrs)} />\n"


def heading_anchor(id_):
    """{#id}-Ueberschriften-Attribut, nativ vom Satteri-Markdown-Prozessor
    geparst (markdown.processor in astro.config.mjs, features.headingAttributes).
    Satteri konsumiert die {}-Syntax vor MDX' eigenem Ausdrucks-Scanner --
    kein HTML-Entity-Escaping noetig, mit Build + Link-Validator bestaetigt."""
    return f"{{#{id_}}}"


# Verweise zwischen Anforderungen laut Katalog (OSCAL "links"): rel "required" = Voraussetzung, rel "related" =
# verwandt. Gefuellt in main(), gelesen in render_control() (ADR-0015).
ZUSAMMENHANG = {}
CONTROL_INDEX = {}  # control-id -> {slug, title}, gesetzt in main() (render_control hat ihn nicht als Parameter)


def build_zusammenhang(catalog):
    """control-id -> {"voraussetzung": [ids], "voraussetzung_von": [ids], "verwandt": [ids]}.

    "voraussetzung" und "verwandt" stehen so im Katalog (Verweis von dieser Anforderung aus). "voraussetzung_von"
    ist die Gegenrichtung von "required". "verwandt" zeigt beide Richtungen von "related": der Katalog nennt
    nur 96 von 210 Verweisen auch in der Gegenrichtung, "verwandt" ist aber seiner Natur nach gegenseitig."""
    out = {}

    def eintrag(cid):
        return out.setdefault(cid, {"voraussetzung": set(), "voraussetzung_von": set(), "verwandt": set()})

    for control in collect_controls(catalog):
        cid = control["id"]
        for link in control.get("links", []) or []:
            ziel = link.get("href", "").lstrip("#")
            if link.get("rel") == "required":
                eintrag(cid)["voraussetzung"].add(ziel)
                eintrag(ziel)["voraussetzung_von"].add(cid)
            elif link.get("rel") == "related":
                eintrag(cid)["verwandt"].add(ziel)
                eintrag(ziel)["verwandt"].add(cid)
    return {cid: {k: sorted(v, key=natural_id_key) for k, v in e.items()} for cid, e in out.items()}


ZUSAMMENHANG_ARTEN = (
    ("voraussetzung", "Voraussetzung laut Katalog"),
    ("voraussetzung_von", "Ist Voraussetzung für"),
    ("verwandt", "Verwandt laut Katalog"),
)


def render_zusammenhang(control_id, control_index):
    """Zeilen unter den Kennzeichen einer Anforderung: Voraussetzungen, wofuer sie Voraussetzung ist, Verwandte."""
    eintrag = ZUSAMMENHANG.get(control_id)
    if not eintrag:
        return None
    zeilen = []
    for art, titel in ZUSAMMENHANG_ARTEN:
        ids = eintrag[art]
        if not ids:
            continue
        links = ", ".join(
            f'<a href="/grundschutzpp/{control_index[i]["slug"]}/#{i}" title="{attr_escape(control_index[i]["title"])}">{i}</a>'
            for i in ids
        )
        zeilen.append(f'<p class="zusammenhang not-content" data-art="{art}" data-pagefind-ignore><span>{titel}:</span> {links}</p>\n')
    return "".join(zeilen) or None


def render_control(control, level, params_by_id, basethreats_by_id, tags_by_id, predecessor_index, baustein_links):
    heading = "#" * min(level, 6)
    # {#...} setzt die Anker-ID explizit statt sie Starlights Auto-Slug zu
    # ueberlassen (der slugifiziert den ganzen Titel, z. B.
    # "det31--verfahren-und-regelungen") -- das aendert sich, sobald das BSI
    # eine Formulierung anfasst, und genau darauf zeigen die ~1200 Links der
    # Vergleichsseiten. Die Control-ID ist stabil, also ankern wir daran.
    # Satteris headingAttributes-Feature macht daraus die tatsaechliche
    # Element-ID, auch in Starlights eigener "Auf dieser Seite"-Navigation.
    lines = [
        f"{heading} {control['id']} – {control['title']} {heading_anchor(control['id'])}\n",
        # Reine Such-Gewichtung, keine neue Information: Pagefind gewichtet
        # Ueberschriften schon mit 7.0 (h1) bis 2.0 (h6) -- auf einer
        # Vergleichsseite kann dieselbe ID aber in einer dichten Tabelle
        # mehrfach auftauchen und die Einzel-Ueberschrift der echten
        # Anforderung trotzdem ueberholen (beobachtet: GC.5.1.1 rangierte
        # hinter einer Seite, die die ID nur in einer Mapping-Zeile nennt).
        # Deshalb hier zusaetzlich zur Skala 10.0 (quadratisch, ~100x
        # Standardtext). aria-hidden, weil die ID in der Ueberschrift bereits
        # vorgelesen wird -- Screenreader sollen sie nicht doppelt hoeren.
        f'<span class="sr-only" aria-hidden="true" data-pagefind-weight="10">{control["id"]}</span>\n',
    ]

    meta = render_control_meta(control, basethreats_by_id, tags_by_id, predecessor_index, baustein_links)
    if meta:
        lines.append(meta)
    zusammenhang = render_zusammenhang(control["id"], CONTROL_INDEX)
    if zusammenhang:
        lines.append(zusammenhang)

    statement = substitute_params(part_text(control, "statement"), params_by_id)
    if statement:
        lines.append(f"> {statement}\n")

    guidance = substitute_params(part_text(control, "guidance"), params_by_id)
    if guidance:
        lines.append(f"{guidance}\n")

    for sub in control.get("controls", []):
        lines.append(render_control(sub, level + 1, params_by_id, basethreats_by_id, tags_by_id, predecessor_index, baustein_links))

    return "\n".join(lines)


def render_group(group, level, params_by_id, basethreats_by_id, tags_by_id, predecessor_index, baustein_links, include_heading=True):
    lines = []
    if include_heading:
        heading = "#" * min(level, 6)
        # Gleicher Grund wie bei render_control: stabile ID statt Starlights
        # Auto-Slug aus dem Titeltext (siehe heading_anchor()).
        lines.append(f"{heading} {group['id']} {group['title']} {heading_anchor(group['id'])}\n")

    desc = mdx_safe(group_description(group))
    if desc:
        lines.append(f"{desc}\n")

    for control in group.get("controls", []):
        lines.append(render_control(control, level + 1, params_by_id, basethreats_by_id, tags_by_id, predecessor_index, baustein_links))

    for sub in group.get("groups", []):
        lines.append(render_group(sub, level + 1, params_by_id, basethreats_by_id, tags_by_id, predecessor_index, baustein_links))

    return "\n".join(lines)


def build_params_index(catalog):
    index = {}
    def walk(node):
        for p in node.get("params", []):
            index[p["id"]] = p.get("label", p["id"])
        for c in node.get("controls", []):
            walk(c)
        for g in node.get("groups", []):
            walk(g)
    for g in catalog["groups"]:
        walk(g)
    return index


def param_uuid(param):
    """UUID eines Parameters: seine eigene Eigenschaft alt-identifier (nicht die der Anforderung). Wie bei der
    Anforderung bricht der Lauf ab, wenn sie fehlt oder anders aussieht."""
    value = prop_value(param, "alt-identifier")
    if not value or not UUID_RE.fullmatch(value):
        raise SystemExit(f"Parameter {param.get('id')}: keine gueltige UUID in alt-identifier ({value!r})")
    return value


def build_param_details(catalog):
    """Parameter-ID -> {"label", "vorgabe", "uuid"}. "vorgabe" ist der Wert, den der Katalog selbst festlegt
    (OSCAL "values"), sonst leer. Das trifft im Katalog nur auf zwei Parameter zu."""
    index = {}

    def walk(node):
        for p in node.get("params", []):
            index[p["id"]] = {
                "label": p.get("label", p["id"]),
                "vorgabe": ", ".join(p.get("values") or []),
                "uuid": param_uuid(p),
            }
        for c in node.get("controls", []):
            walk(c)
        for g in node.get("groups", []):
            walk(g)

    for g in catalog["groups"]:
        walk(g)
    return index


def yaml_quote(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


# Abkürzungen, die auf einen Punkt enden, ohne einen Satz zu beenden. Ohne
# diese Liste bricht first_sentence() mitten im Satz ab und die
# Meta-Description der Seite landet als Fragment in der Google-Vorschau
# ("... Dokumentation von Anforderungen bzw." — UMS, 2026-09-29).
SENTENCE_ABBREVS = (
    "bzw.", "ggf.", "etc.", "ca.", "inkl.", "exkl.", "vgl.", "sog.", "evtl.",
    "insb.", "Nr.", "Abs.", "Art.", "Kap.", "ff.",
    "z. B.", "z.B.", "u. a.", "u.a.", "d. h.", "d.h.", "i. d. R.", "u. U.",
)
# Bewusst nicht in der Liste: "S." (Seite) und "max."/"min." — die würden
# auch das Ende echter Sätze verschlucken ("... und IDS.", "... auf ein
# Minimum.") und kosten mehr, als sie retten.

# Einzelbuchstabe + Punkt ("z.", "B.", "u.") — die Hälften gesperrter
# Abkürzungen, wenn der Text sie mit schmalem Leerzeichen schreibt.
SINGLE_LETTER_ABBREV_RE = re.compile(r"\b[A-Za-zÄÖÜäöü]\.$")


def first_sentence(text):
    if not text:
        return ""
    for match in re.finditer(r"[.!?](\s|$)", text):
        candidate = text[: match.end()].strip()
        if candidate.endswith(SENTENCE_ABBREVS):
            continue
        if SINGLE_LETTER_ABBREV_RE.search(candidate):
            continue
        return candidate
    return text


def format_range(start, end):
    if end is None:
        return f"ab {start.strftime('%m/%Y')}"
    if start.year == end.year and start.month == end.month:
        return f"{start.day}.–{end.day}.{start.strftime('%m.%Y')}"
    return f"{start.strftime('%m/%Y')} – {end.strftime('%m/%Y')}"


MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
# Die englische Form jedes range_text aus TIMELINE. test_zeitplan_englisch.py prueft, dass keiner fehlt.
RANGE_TEXT_EN = {
    "14.12.2026": "14 Dec 2026",
    "ab 01.01.2027": "from 1 Jan 2027",
    "Ende Januar 2027": "end of January 2027",
    "1. Quartal – 12/2027": "Q1 – Dec 2027",
    "26.02. – 31.03.2027": "26 Feb – 31 Mar 2027",
    "2027 ff.": "2027 and following",
    "30.11.2031": "30 Nov 2031",
    "mehrjährig, Ende nicht festgelegt": "multi-year, no end date set",
}


# Unsere englischen Begriffe fuer deutsche BSI-Woerter (das BSI kennt nur die deutschen). Quelle fuer die Tabelle
# "Terms used on this page" und fuer jede weitere englische Seite, die diese Woerter braucht (z. B. eine Seite zu
# Schulung und Pruefung): dort dieselben Begriffe nehmen, nicht neu uebersetzen. test_zeitplan_englisch.py prueft,
# dass jeder deutsche Begriff auf der deutschen und jeder englische auf der englischen Zeitplan-Seite vorkommt.
GLOSSAR_EN = [
    ("Praktiker (GS++-Praktiker)", "GS++ practitioner"),
    ("Berater (GS++-Berater)", "GS++ consultant"),
    ("Auditteamleiter", "audit team leader"),
    ("Schulungskonzept", "training concept"),
    ("Prüfungsbedingungen", "exam conditions"),
    ("Anwendungsbeispiel", "worked example"),
    ("Beispielbehörde", "example agency"),
    ("Leistungsmessung", "performance measurement"),
    ("Leistungskennzahlen", "performance indicators"),
    ("zertifizierbar / Zertifizierbarkeit", "certifiable / certifiability"),
    ("Übergangszeit", "transition period"),
]


def glossar_tabelle_en():
    """Markdown-Tabelle der Begriffe; die Klammerzusaetze im deutschen Begriff stehen nur in der Tabelle."""
    zeilen = ["| German (BSI) | English (our rendering) |", "|---|---|"]
    zeilen += [f"| {de} | {en} |" for de, en in GLOSSAR_EN]
    return "\n".join(zeilen)


def format_range_en(start, end):
    """Wie format_range(), englisch: 'Apr 2026 – Aug 2026', '27–29 Oct 2026', 'from Jan 2027'."""
    if end is None:
        return f"from {MONTHS_EN[start.month - 1]} {start.year}"
    if start.year == end.year and start.month == end.month:
        mon = f"{MONTHS_EN[start.month - 1]} {start.year}"
        return f"{start.day} {mon}" if start.day == end.day else f"{start.day}–{end.day} {mon}"
    return f"{MONTHS_EN[start.month - 1]} {start.year} – {MONTHS_EN[end.month - 1]} {end.year}"


def datum_en(tt_mm_jjjj):
    """'24.12.2026' -> '24 December 2026'."""
    tag, monat, jahr = (int(x) for x in tt_mm_jjjj.split("."))
    namen = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
             "October", "November", "December"]
    return f"{tag} {namen[monat - 1]} {jahr}"


def render_timeline(lang="de"):
    today = date.today()
    lines = ['<ul class="status-timeline">']
    en = lang == "en"
    for start, end, label_de, detail_de, label_en, detail_en, range_text, _banner in TIMELINE:
        is_current = start <= today and (end is None or today <= end)
        status = ' data-current="true"' if is_current else ""
        badge = f'<span class="status-badge">{"ongoing" if en else "läuft"}</span>' if is_current else ""
        if en:
            label, detail = label_en[0].upper() + label_en[1:], detail_en
            rng = RANGE_TEXT_EN[range_text] if range_text else format_range_en(start, end)
        else:
            label, detail, rng = label_de, detail_de, range_text or format_range(start, end)
        lines.append(
            f'<li{status}><span class="status-range">{rng}</span>'
            f"<strong>{label}</strong>{badge}<p>{detail}</p></li>"
        )
    lines.append("</ul>\n")
    return "\n".join(lines)


def banner_phase(day):
    """Der TIMELINE-Eintrag, der an diesem Tag im Banner steht, oder None.

    Kuerzeste laufende Phase gewinnt; bei Gleichstand der spaetere Eintrag (siehe
    Kommentar an TIMELINE). Eigene Funktion, damit sich fuer jeden Tag pruefen laesst,
    was der Banner zeigen wuerde (scripts/tests/test_timeline.py)."""
    laufend = [
        entry
        for entry in TIMELINE
        if entry[7] and entry[0] <= day and (entry[1] is None or day <= entry[1])
    ]
    if not laufend:
        return None
    return min(reversed(laufend), key=lambda p: (p[1] - p[0]).days if p[1] else 10**6)


def banner_felder(phase):
    """Was die Status-Leiste von einem TIMELINE-Eintrag zeigt."""
    _start, end, label, detail, label_en, detail_en, _range_text, _banner = phase
    return {
        "phase": label,
        "bis": end.strftime("%m/%Y") if end else None,
        # Die Leiste steht auf jeder Seite und soll ein dezenter Hinweis bleiben,
        # keine zweite Ueberschrift: nur der erste Satz des Detailtexts. Darum
        # steht in TIMELINE die wichtigste Aussage immer zuerst.
        "detail": first_sentence(detail),
        "phase_en": label_en,
        "detail_en": first_sentence(detail_en),
    }


def banner_wechsel():
    """Ab welchem Tag was in der Status-Leiste steht, aufsteigend.

    Die Seite wird nur beim Deploy neu gebaut. Mit dieser Liste waehlt der Browser den heute gueltigen
    Eintrag selbst (Banner.astro); die Auswahlregel bleibt allein in banner_phase().
    """
    tage = set()
    for start, end, *_rest, banner in TIMELINE:
        if banner:
            tage.add(start)
            if end:
                tage.add(end + timedelta(days=1))
    wechsel = []
    for tag in sorted(tage):
        phase = banner_phase(tag)
        if phase is None:
            continue
        felder = banner_felder(phase)
        if not wechsel or {k: v for k, v in wechsel[-1].items() if k != "ab"} != felder:
            wechsel.append({"ab": tag.isoformat(), **felder})
    return wechsel


def write_status_data():
    """Aktuelle Phase fuer die sitewide Status-Leiste (Banner.astro).

    Der Banner stand bis 2026-10-01 als fester Text im Bauteil und behauptete
    danach weiter "aktuell in der Pilotphase (bis 30.9.2026)" -- auf einer
    Seite, deren Thema Fristen sind, der teuerste denkbare Fehler: er steht
    ueber allem und widersprach der eigenen, datumsgesteuerten Zeitleiste.
    Jetzt kommt beides aus TIMELINE, damit es nicht wieder auseinanderlaufen
    kann.

    Mehrere Phasen koennen gleichzeitig laufen (Pilot- und Uebergangsphase
    ueberlappten von 04/2026 bis 09/2026). Fuer die Leiste gewinnt die
    kuerzeste laufende Phase -- die spezifischste Aussage, und dieselbe Wahl,
    die vorher von Hand getroffen war.
    """
    today = date.today()
    phase = banner_phase(today)
    if phase is None:
        raise SystemExit(
            f"Keine Phase in TIMELINE umfasst heute ({today.isoformat()}). "
            "Die Status-Leiste haette nichts anzuzeigen -- TIMELINE in "
            "scripts/generate_docs.py fortschreiben."
        )
    data = {**banner_felder(phase), "wechsel": banner_wechsel()}
    DATA_OUT_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_OUT_DIR / "status.json").write_text(
        json.dumps(data, indent="\t", ensure_ascii=False) + "\n"
    )
    return data


def render_index_section(heading, intro, entries):
    lines = [f"## {heading}\n", f"{intro}\n", '<ul class="practice-index">']
    for gid, title, slug, summary in entries:
        lines.append(
            f'<li><a href="/grundschutzpp/{slug}/"><span class="practice-id">{gid}</span> {title}</a>'
            f"<p>{summary}</p></li>"
        )
    lines.append("</ul>\n")
    return "\n".join(lines)


# --- Export (CSV/JSON) --------------------------------------------------------
# Download-Dateien fuer den IT-Grundschutz-Check: alle Anforderungen, je Praktik
# eine Datei, dazu die JSON-Datei, aus der die Exportseite im Browser filtert.
# Liegt in public/, wird also unveraendert ausgeliefert. Der Dateistand kommt aus
# dem Katalog (metadata.last-modified), nicht aus dem Tagesdatum: sonst aenderte
# jeder Sync-Lauf alle Dateien, auch wenn der Katalog gleich geblieben ist.
EXPORT_OUT_DIR = Path(__file__).resolve().parent.parent / "public" / "downloads"
EXPORT_SITE_URL = os.environ.get("SITE_URL", "https://grundschutz-docs.de").rstrip("/")
EXPORT_NO_TARGET = "Ohne Zielobjektkategorie"
EXPORT_LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
EXPORT_SOURCE_URL = "https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek"
DEFAULT_DOCUMENTATION_FILE = (
    _EINGABE / "documentation" / "namespaces" / "documentation_guidelines.csv"
)
DOCUMENTATION_FILE = (
    Path(os.environ["GRUNDSCHUTZPP_DOCUMENTATION"])
    if os.environ.get("GRUNDSCHUTZPP_DOCUMENTATION")
    else DEFAULT_DOCUMENTATION_FILE
)

# Reihenfolge = Spalten in der CSV. Die vier Leerspalten dahinter sind fuer den
# Soll-Ist-Abgleich gedacht und gehoeren nicht zum Katalog.
EXPORT_COLUMNS = [
    "ID", "Titel", "Praktik", "Anforderung", "Pflichtgrad", "Sicherheitsstufe", "Aufwand",
    "Zielobjektkategorien", "Gilt auch für Unterkategorien", "Ergebnis", "Dokumentiert in", "Gefährdungen",
    "Voraussetzungen", "Vorgänger im Kompendium 2023", "Seite",
]
EXPORT_WORKSHEET_COLUMNS = ["Umsetzungsstatus", "Bewertet am", "Verantwortlich", "Frist", "Bemerkung"]
EXPORT_SOURCE_COLUMN = "Quelle"
# Version der Form von grundschutzpp-katalog.json. Eine Aenderung, die bestehende Leser bricht, erhoeht sie.
KATALOG_SCHEMA_VERSION = 1
# Felder, die nur die Zeilen der Datei fuer Werkzeuge haben. Die Datei der Seite bekommt keines davon.
# erlaeuterung (Umsetzungshinweis, OSCAL "guidance") und ergebnis_zusatz ("result_specification") vergleicht auch das
# Aenderungsprotokoll; Werkzeuge sollen dieselben Felder sehen. Die Datei der Seite bleibt ohne sie (Tabellenbreite).
KATALOG_NUR_FELDER = ("uuid", "gruppe_id", "tags", "erlaeuterung", "ergebnis_zusatz")
# Dasselbe fuer die Zeilen der Festlegungen.
FESTLEGUNG_NUR_FELDER = ("parameter_uuid",)
KATALOG_SCHEMA_NAME = "grundschutzpp-katalog.schema.json"


def load_documentation_guidelines():
    # documentation_guidelines.csv des BSI: Dokumenttyp -> Beschreibung, Kategorie,
    # Zielgruppe. Die Tabelle ist beim BSI nicht fertig: einzelne Zeilen tragen "???".
    # Die gelten hier als "unbekannt" und werden nicht als Text uebernommen.
    def clean(value):
        value = (value or "").strip()
        return "" if value == "???" else value

    with DOCUMENTATION_FILE.open(newline="", encoding="utf-8") as f:
        return {
            row["Begriff"].strip(): {
                "beschreibung": clean(row["Definition"]),
                "kategorie": clean(row["Kategorie"]),
                "zielgruppe": clean(row["Zielgruppe"]),
            }
            for row in csv.DictReader(f)
        }


def export_stand(catalog):
    iso = catalog["metadata"]["last-modified"][:10]
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def export_source_note(stand):
    return (
        f"BSI Grundschutz++ (Anwenderkatalog), Stand {stand}, © BSI-Bund, CC BY-SA 4.0 "
        f"({EXPORT_LICENSE_URL}); bearbeitet (Auswahl, Spalten) von grundschutz-docs.de; "
        f"Original: {EXPORT_SOURCE_URL}"
    )


def mit_platzhaltern(text, params_by_id):
    """Platzhalter als [Label], sonst nichts veraendert (kein Zusammenfassen von Leerraum). Fuer Ergebnis und
    Ergebnis-Zusatz: seit dem BSI-Stand vom 2026-12-18 setzen auch sie Parameter ein, vorher nie."""
    if not text:
        return text
    return label_platzhalter(PARAM_RE.sub(lambda m: f"[{params_by_id.get(m.group(1), m.group(1))}]", text))


def export_plain_text(text, params_by_id):
    # Klartext fuer Tabellen: Parameter als [Label], wie in der RAG-Datei.
    if not text:
        return ""
    return " ".join(label_platzhalter(PARAM_RE.sub(lambda m: f"[{params_by_id.get(m.group(1), m.group(1))}]", text)).split())


@functools.cache
def export_target_descendants():
    """Zielobjektkategorie -> alle Kategorien darunter (Kinder, Enkel, ...), aus der Hierarchie
    der BSI-Tabelle (TARGETS).

    Warum: Der Katalog verlangt in STM.2.1.4.1 ("Vererbung von Zielobjektkategorien"),
    dass ein Asset auch die in der Hierarchie uebergeordneten Kategorien erhaelt. Eine
    Anforderung fuer "Anwendungen" gilt damit auch fuer ein Asset der Kategorie
    "Webserver". Wer nur die direkt zugeordnete Kategorie auswertet, uebersieht sie."""
    def ancestors(name):
        out, seen, parent = [], set(), TARGETS[name]["parent"]
        while parent and parent not in seen:
            out.append(parent)
            seen.add(parent)
            parent = TARGETS[parent]["parent"]
        return out

    return {name: sorted(other for other in TARGETS if name in ancestors(other)) for name in TARGETS}


def export_rows(catalog, params_by_id, basethreats_by_id, predecessor_index, fuer_werkzeuge=False):
    descendants = export_target_descendants()
    gruppen_von = gruppe_je_control(catalog) if fuer_werkzeuge else {}
    # Seit 2026-12-18 haengen Anforderungen auch direkt an einer Praktik, ohne Gruppe der zweiten Ebene (RRM, RBT).
    # Sie bekommen keine gruppe_id; jede andere Anforderung ohne Gruppe bricht den Lauf ab.
    ohne_gruppe = {
        c["id"] for praktik in catalog["groups"] for direkt in praktik.get("controls", []) or [] for c in [direkt, *collect_controls(direkt)]
    }
    rows = []
    for group in catalog["groups"]:
        slug = group["id"].lower()
        for control in collect_controls(group):
            cid = control["id"]
            threat_ids = [t.strip() for t in (prop_value(control, "threats") or "").split(",") if t.strip()]
            sec = prop_value(control, "sec_level")
            direct_targets = control_targets(control)
            zeile = (
                {
                    "id": cid,
                    "titel": control.get("title", ""),
                    "praktik_id": group["id"],
                    "praktik": f"{group['id']} {group['title']}",
                    "anforderung": export_plain_text(part_text(control, "statement"), params_by_id),
                    "pflichtgrad": part_prop_value(control, "statement", "modal_verb") or "",
                    "stufe": SEC_LEVEL_LABELS.get(sec, sec or ""),
                    "aufwand": prop_value(control, "effort_level") or "",
                    "zielobjekte": direct_targets or [EXPORT_NO_TARGET],
                    # Kategorien darunter, fuer die die Anforderung wegen der Vererbung ebenfalls gilt
                    "unterkategorien": sorted(
                        {d for c in direct_targets for d in descendants.get(c, [])} - set(direct_targets)
                    ),
                    "ergebnis": mit_platzhaltern(part_prop_value(control, "statement", "result"), params_by_id) or "",
                    "dokument": part_prop_value(control, "statement", "documentation") or "",
                    "gefaehrdungen": [f"{t} – {basethreats_by_id[t]}" for t in threat_ids if t in basethreats_by_id],
                    # IDs der Anforderungen, die der Katalog als Voraussetzung nennt (OSCAL-Verweis "required", ADR-0015)
                    "voraussetzungen": list(ZUSAMMENHANG.get(cid, {}).get("voraussetzung", [])),
                    "vorgaenger": [
                        f"{old} ({relationship_label(rel)})" for old, rel in predecessor_index.get(cid, [])
                    ],
                    "seite": f"{EXPORT_SITE_URL}/grundschutzpp/{slug}/#{cid}",
                }
            )
            if fuer_werkzeuge:
                # Zusaetzliche Felder nur fuer die Datei fuer Werkzeuge (KATALOG_NUR_FELDER): uuid direkt hinter der
                # ID, gruppe_id und tags hinter praktik, erlaeuterung hinter anforderung, ergebnis_zusatz hinter ergebnis. Sonst gleiche Felder in gleicher Reihenfolge wie in der
                # Datei der Seite, die davon nichts bekommt.
                if cid not in gruppen_von and cid not in ohne_gruppe:
                    raise SystemExit(f"Anforderung {cid}: liegt in keiner Gruppe der zweiten Ebene")
                neu = {}
                for k, v in zeile.items():
                    neu[k] = v
                    if k == "id":
                        neu["uuid"] = control_uuid(control)
                    if k == "praktik":
                        if cid in gruppen_von:
                            neu["gruppe_id"] = gruppen_von[cid]
                        neu["tags"] = control_tags(control)
                    if k == "anforderung":
                        neu["erlaeuterung"] = export_plain_text(part_text(control, "guidance"), params_by_id)
                    if k == "ergebnis":
                        neu["ergebnis_zusatz"] = (
                            mit_platzhaltern(part_prop_value(control, "statement", "result_specification"), params_by_id) or ""
                        )
                zeile = neu
            rows.append(zeile)
    return rows


def export_festlegungen(catalog, param_details, fuer_werkzeuge=False):
    """Alle Parameter, die eine Organisation selbst festlegen muss: eine Zeile je Platzhalter, in der
    Reihenfolge der Anforderung und des Textes. Quelle ist der Katalog (OSCAL "params"), nicht der
    Text der Anforderung. Hat der Katalog den Wert schon festgelegt, steht er unter "vorgabe".

    fuer_werkzeuge: zusaetzlich "parameter_uuid", die eigene UUID des Parameters (FESTLEGUNG_NUR_FELDER).
    Nicht "uuid": "id" ist hier die Kennung der Anforderung, ein Feld "uuid" daneben laese sich als deren UUID."""
    out = []
    for group in catalog["groups"]:
        for control in collect_controls(group):
            text = part_text(control, "statement") or ""
            for nr, m in enumerate(PARAM_RE.finditer(text), start=1):
                detail = param_details[m.group(1)]
                zeile = {"id": control["id"], "nr": nr, "platzhalter": detail["label"], "vorgabe": detail["vorgabe"]}
                if fuer_werkzeuge:
                    zeile["parameter_uuid"] = detail["uuid"]
                out.append(zeile)
    return out


def export_name_key(name):
    # Die einzige erlaubte Abweichung zwischen zwei Dokumentnamen: Gross-/Kleinschreibung,
    # Leerzeichen und Bindestriche. Alles andere gilt als anderer Name.
    return name.casefold().replace(" ", "").replace("-", "")


def export_documents(rows, guidelines, praktik_order):
    """Eine Zeile je Dokumenttyp, auf den Anforderungen einzahlen.

    Die Anforderung nennt im Katalog das Dokument, in dem ihr Ergebnis festgehalten
    werden soll (statement-Prop "documentation"). Hier wird das umgedreht: Welche
    Dokumente muss es geben, und wie viele Anforderungen haengen daran?

    Die Namen im Katalog und in documentation_guidelines.csv stimmen nicht immer
    ueberein ("Beschaffungskriterien" gegen "Leistungsbeschreibung"). Beschreibung,
    Kategorie und Zielgruppe gibt es nur, wenn der Name entweder exakt gleich ist
    ("exakt") oder sich ausschliesslich in Gross-/Kleinschreibung, Leerzeichen und
    Bindestrichen unterscheidet ("schreibweise"). Dafuer muessen alle vier gelten:
      1. der Name steht nicht schon exakt in der Tabelle (exakt hat Vorrang),
      2. die Namen sind nach export_name_key() gleich,
      3. genau ein Begriff der Tabelle passt (bei zwei gilt keiner),
      4. dieser Begriff wird im Katalog nicht selbst exakt verwendet, sonst bekaemen
         zwei Dokumenttypen dieselbe Beschreibung.
    Alles andere bleibt ohne Beschreibung ("") -- geraten wird nicht.
    """
    by_name = {}
    for row in rows:
        if not row["dokument"]:
            continue
        entry = by_name.setdefault(row["dokument"], {"anzahl": 0, "muss": 0, "praktiken": set()})
        entry["anzahl"] += 1
        entry["muss"] += row["pflichtgrad"] == "MUSS"
        entry["praktiken"].add(row["praktik_id"])
    used = set(by_name)
    by_key = {}
    for begriff in guidelines:
        by_key.setdefault(export_name_key(begriff), []).append(begriff)
    docs = []
    for name, entry in by_name.items():
        if name in guidelines:
            bsi_name, zuordnung = name, "exakt"
        else:
            kandidaten = [b for b in by_key.get(export_name_key(name), []) if b not in used]
            bsi_name, zuordnung = (kandidaten[0], "schreibweise") if len(kandidaten) == 1 else ("", "")
        info = guidelines.get(bsi_name)
        docs.append(
            {
                "dokument": name,
                "anzahl": entry["anzahl"],
                "muss": entry["muss"],
                "praktiken": sorted(entry["praktiken"], key=praktik_order.index),
                "beschreibung": info["beschreibung"] if info else "",
                "kategorie": info["kategorie"] if info else "",
                "zielgruppe": info["zielgruppe"] if info else "",
                "zuordnung": zuordnung,
                "bsi_name": bsi_name,
            }
        )
    docs.sort(key=lambda d: (-d["anzahl"], d["dokument"]))
    return docs


def export_csv_line(row, source_note):
    return [
        row["id"], row["titel"], row["praktik"], row["anforderung"], row["pflichtgrad"], row["stufe"],
        row["aufwand"], "; ".join(row["zielobjekte"]), "; ".join(row["unterkategorien"]),
        row["ergebnis"], row["dokument"],
        "; ".join(row["gefaehrdungen"]), "; ".join(row["voraussetzungen"]), "; ".join(row["vorgaenger"]), row["seite"],
        *[""] * len(EXPORT_WORKSHEET_COLUMNS),
        source_note,
    ]


def write_export_csv(path, rows, source_note):
    # Deutsches Excel erwartet Semikolon als Trenner und UTF-8 mit BOM, sonst
    # stehen alle Spalten in einer Zelle bzw. die Umlaute sind kaputt.
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\r\n")
        w.writerow(EXPORT_COLUMNS + EXPORT_WORKSHEET_COLUMNS + [EXPORT_SOURCE_COLUMN])
        for row in rows:
            w.writerow(export_csv_line(row, source_note))


def export_license(stand):
    """Alle Hinweise zu Quelle und Lizenz an einer Stelle.

    LIZENZ.txt, das Info-Blatt der Excel-Datei und die JSON-Datei lesen von hier.
    Stuende der Text an drei Stellen, liefen sie bei der naechsten Aenderung
    auseinander, und die Quellenangabe waere in einer der Dateien falsch."""
    return {
        "stand": stand,
        "urheber": "Bundesamt für Sicherheit in der Informationstechnik (BSI-Bund)",
        "werk": "Grundschutz++ (Anwenderkatalog), OSCAL-Katalog",
        "original": EXPORT_SOURCE_URL,
        "lizenz": "Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)",
        "lizenz_url": EXPORT_LICENSE_URL,
        "aenderungen": (
            "Diese Dateien sind eine Bearbeitung des Originals und keine Datei des BSI. Sie wurden von "
            "grundschutz-docs.de aus dem Katalog erzeugt: Auswahl der Felder, Texte ohne Formatierung, "
            "Parameter als [Platzhalter], Zielobjektkategorien, Ergebnis, Dokument, Gefährdungen und die ID "
            "der Vorgänger-Anforderung aus dem Mapping ergänzt, Spalten für die eigene Arbeit angehängt. "
            "Der Inhalt der Anforderungen ist nicht verändert."
        ),
        "dokumente": (
            "Das Excel-Blatt \"Dokumente\" fasst zusammen, in welchen Dokumenten der Katalog Ergebnisse "
            "festhalten lässt. Beschreibung, Kategorie und Zielgruppe eines Dokumenttyps stammen aus "
            "documentation_guidelines.csv des BSI (ebenfalls CC BY-SA 4.0). Sie werden einem Dokumenttyp nur "
            "zugeordnet, wenn der Name dort exakt vorkommt oder sich nur in Groß-/Kleinschreibung, Leerzeichen "
            "und Bindestrichen unterscheidet; die Spalte \"Hinweis zur Beschreibung\" sagt, wie es zustande "
            "kam. Bei allen anderen Dokumenttypen bleibt die Beschreibung leer."
        ),
        "eigene_werte": (
            "Umsetzungsstatus: Erfüllt, Nicht erfüllt und Nicht anwendbar sind die Statuswerte des "
            "BSI-Standards 300-1 (4.1.1). \"In Umsetzung\" ergänzt grundschutz-docs.de, weil der Standard "
            "Anforderungen kennt, die noch nicht erfüllt, aber schon in der Umsetzungsplanung sind. "
            "Die Liste \"Vorhanden\" (Ja, Teilweise, Nein) ist eine Wahl von grundschutz-docs.de und "
            "stammt nicht aus dem Katalog oder dem Standard des BSI. Die Spalte \"Bewertet am\" ist ein Feld "
            "für dein eigenes Datum (TT.MM.JJJJ oder JJJJ-MM-TT) und stammt ebenfalls nicht vom BSI."
        ),
        "weitergabe": (
            "Die Bearbeitung steht ebenfalls unter CC BY-SA 4.0. Wer sie weitergibt, nennt das BSI als "
            "Urheber, verweist auf die Lizenz und gibt eigene Änderungen an."
        ),
        "nicht_enthalten": (
            "Text des IT-Grundschutz-Kompendiums 2023 und des BSI-Standards 300-1. Für diese gelten die "
            "Nutzungsbedingungen des BSI, nicht CC BY-SA. In der Spalte \"Vorgänger im Kompendium 2023\" "
            "stehen nur die IDs der alten Teilanforderungen."
        ),
        "hinweis": "Diese Dateien sind kein offizielles Angebot des BSI und keine Rechtsberatung.",
    }


def export_license_text(stand, lizenz):
    import textwrap

    def absatz(titel, text):
        return textwrap.fill(f"{titel} {text}", width=92, subsequent_indent=" " * (len(titel) + 1)) + "\n\n"

    return (
        "Grundschutz++ – Anforderungen als Tabelle (CSV und Excel)\n"
        "===========================================================\n\n"
        f"Datenstand des Katalogs: {stand}\n\n"
        f"Urheber:   {lizenz['urheber']}\n"
        f"Werk:      {lizenz['werk']}\n"
        f"Original:  {lizenz['original']}\n"
        f"Lizenz:    {lizenz['lizenz']}\n"
        f"           {lizenz['lizenz_url']}\n\n"
        + absatz("Änderungen:", lizenz["aenderungen"])
        + absatz("Dokumente:", lizenz["dokumente"])
        + absatz("Eigene Werte:", lizenz["eigene_werte"])
        + absatz("Weitergabe:", lizenz["weitergabe"])
        + absatz("Nicht enthalten:", lizenz["nicht_enthalten"])
        + lizenz["hinweis"]
        + "\n"
    )


def write_export_data(catalog, params_by_id, basethreats_by_id, predecessor_index, guidelines):
    param_details = build_param_details(catalog)
    stand = export_stand(catalog)
    note = export_source_note(stand)
    lizenz = export_license(stand)
    rows = export_rows(catalog, params_by_id, basethreats_by_id, predecessor_index)
    rows_katalog = export_rows(catalog, params_by_id, basethreats_by_id, predecessor_index, fuer_werkzeuge=True)
    # Dieselbe Funktion, dieselben Zeilen: bis auf die Felder nur fuer Werkzeuge duerfen sie sich nicht unterscheiden.
    assert [{k: v for k, v in z.items() if k not in KATALOG_NUR_FELDER} for z in rows_katalog] == rows
    praktik_order = [g["id"] for g in catalog["groups"]]
    dokumente = export_documents(rows, guidelines, praktik_order)
    festlegungen = export_festlegungen(catalog, param_details)
    festlegungen_katalog = export_festlegungen(catalog, param_details, fuer_werkzeuge=True)
    assert [{k: v for k, v in z.items() if k not in FESTLEGUNG_NUR_FELDER} for z in festlegungen_katalog] == festlegungen

    EXPORT_OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in EXPORT_OUT_DIR.glob("*"):
        old.unlink()

    write_export_csv(EXPORT_OUT_DIR / "grundschutzpp-anforderungen.csv", rows, note)
    by_praktik = {}
    for row in rows:
        by_praktik.setdefault(row["praktik_id"], []).append(row)
    for pid, praktik_rows in by_praktik.items():
        write_export_csv(EXPORT_OUT_DIR / f"grundschutzpp-anforderungen-{pid.lower()}.csv", praktik_rows, note)

    (EXPORT_OUT_DIR / "grundschutzpp-anforderungen.json").write_text(
        json.dumps(
            {
                "stand": stand,
                "quelle": note,
                "lizenz": lizenz,
                "spalten": EXPORT_COLUMNS,
                "arbeitsspalten": EXPORT_WORKSHEET_COLUMNS,
                "praktiken": [{"id": g["id"], "titel": g["title"]} for g in catalog["groups"]],
                "anforderungen": rows,
                "festlegungen": festlegungen,
                "dokumente": dokumente,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        + "\n",
        encoding="utf-8",
    )

    # Fuer Werkzeuge: dieselben Daten wie die Datei der Seite, dazu die UUID je Anforderung und eine
    # schema_version als fester Vertrag (ADR 0019). Die Seite laedt diese Datei nie.
    (EXPORT_OUT_DIR / "grundschutzpp-katalog.json").write_text(
        json.dumps(
            {
                "schema_version": KATALOG_SCHEMA_VERSION,
                "stand": stand,
                # Dasselbe Datum fuer Werkzeuge in ISO 8601 (JJJJ-MM-TT), direkt aus dem Katalog, nicht aus "stand".
                "stand_iso": catalog["metadata"]["last-modified"][:10],
                "quelle": note,
                "lizenz": lizenz,
                "praktiken": [{"id": g["id"], "titel": g["title"]} for g in catalog["groups"]],
                "gruppen": katalog_gruppen(catalog),
                # Nicht "tags": so heisst schon die Liste der Tag-Namen an jeder Anforderung.
                "tag_verzeichnis": [{"tag": t, "bedeutung": b} for t, b in load_tags().items()],
                "anforderungen": rows_katalog,
                "festlegungen": festlegungen_katalog,
                "dokumente": dokumente,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        + "\n",
        encoding="utf-8",
    )

    (EXPORT_OUT_DIR / "LIZENZ.txt").write_text(export_license_text(stand, lizenz), encoding="utf-8")

    # Das Schema ist von Hand geschrieben und liegt ausserhalb dieses Ordners, den der Generator leert. Hier wird
    # es nur veroeffentlicht (kopiert), damit der Ordner weiter ganz erzeugt ist.
    (EXPORT_OUT_DIR / KATALOG_SCHEMA_NAME).write_bytes((Path(__file__).resolve().parent / KATALOG_SCHEMA_NAME).read_bytes())
    per_schreibweise = [f"{d['dokument']} -> {d['bsi_name']}" for d in dokumente if d["zuordnung"] == "schreibweise"]
    ohne_beschreibung = [d["dokument"] for d in dokumente if not d["zuordnung"]]
    if per_schreibweise:
        print(
            f"HINWEIS: {len(per_schreibweise)} Dokumenttypen nur ueber die Schreibweise der BSI-Tabelle "
            f"zugeordnet: {'; '.join(per_schreibweise)}",
            file=sys.stderr,
        )
    if ohne_beschreibung:
        print(
            f"HINWEIS: {len(ohne_beschreibung)} Dokumenttypen aus dem Katalog stehen nicht unter "
            f"diesem Namen in documentation_guidelines.csv (keine Beschreibung im Export): "
            f"{', '.join(ohne_beschreibung)}",
            file=sys.stderr,
        )
    return {
        "anforderungen": len(rows),
        "praktiken": len(by_praktik),
        "dokumente": len(dokumente),
        "stand": stand,
    }


# Zeichen, die in Daten fuer Werkzeuge nichts verloren haben: Steuerzeichen (ausser Zeilenumbruch) und die
# Richtungszeichen, mit denen sich Text in einer Konsole oder einem Editor anders anzeigen laesst, als er ist
# ("Trojan Source"). Der Katalog hatte am 2026-12-18 keines davon.
RICHTUNGSZEICHEN = set("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u200e\u200f\u061c")
ZEICHEN_DATEIEN = ("grundschutzpp-katalog.json", "grundschutzpp-anforderungen.json")


def unsichere_zeichen(wert, pfad="$"):
    """Liste "Pfad: U+XXXX an Stelle N" fuer jedes unzulaessige Zeichen in Schluesseln und Werten."""
    funde = []
    if isinstance(wert, dict):
        for k, v in wert.items():
            funde += unsichere_zeichen(k, f"{pfad}.<schluessel>")
            funde += unsichere_zeichen(v, f"{pfad}.{k}")
    elif isinstance(wert, list):
        for i, v in enumerate(wert):
            funde += unsichere_zeichen(v, f"{pfad}[{i}]")
    elif isinstance(wert, str):
        for i, z in enumerate(wert):
            if (unicodedata.category(z) == "Cc" and z != "\n") or z in RICHTUNGSZEICHEN:
                funde.append(f"{pfad}: U+{ord(z):04X} an Stelle {i}")
    return funde


def check_zeichen():
    """Liest die Dateien fuer Werkzeuge und das Aenderungsprotokoll zurueck und bricht bei einem unzulaessigen Zeichen
    ab. Ein BSI-Update, das eines einschleppt, soll nicht still an Werkzeuge anderer weitergehen."""
    probleme = []
    for pfad in [EXPORT_OUT_DIR / n for n in ZEICHEN_DATEIEN] + [CHANGELOG_FILE]:
        if pfad.exists():
            probleme += [f"{pfad.name} {f}" for f in unsichere_zeichen(json.loads(pfad.read_text(encoding="utf-8")))]
    if probleme:
        raise SystemExit(
            f"{len(probleme)} unzulaessige Zeichen (Steuer- oder Richtungszeichen) in Dateien fuer Werkzeuge:\n  - "
            + "\n  - ".join(probleme[:10])
            + "\nHerkunft im BSI-Katalog pruefen, dann entscheiden, ob und wie das Zeichen ersetzt wird."
        )


def check_export(catalog):
    """Liest die fertigen Export-Dateien zurueck und zaehlt gegen den *Rohtext*
    des Katalogs -- nicht gegen collect_controls(), das der Export selbst nutzt.
    Gleiche Regel wie bei check_invariants: ein Test auf demselben Codepfad
    bestaetigt nur den gemeinsamen Fehler."""
    problems = []
    raw = katalog_text()
    # Anforderungen tragen direkt nach der ID ein "class", Untergruppen (ARCH.1)
    # nicht -- ohne diese Unterscheidung kaemen 160 Gruppen-IDs dazu.
    raw_ids = set(re.findall(r'"id": "([A-Z]+(?:\.[0-9]+)+)",\s*"class":', raw))
    raw_rows = raw.count('"name": "modal_verb"')
    # Je Eigenschafts-Objekt, unabhaengig von der Reihenfolge der Schluessel: Das BSI schreibt "value" seit
    # dem Katalog vom 4.12.2026 vor "ns".
    raw_muss = sum('"value": "MUSS"' in o for o in re.findall(r'\{[^{}]*"name": "modal_verb"[^{}]*\}', raw))
    raw_targets = raw.count('"name": "target_object_categories"')
    raw_documented = raw.count('"name": "documentation"')
    raw_results = raw.count('"name": "result"')

    with (EXPORT_OUT_DIR / "grundschutzpp-anforderungen.csv").open(newline="", encoding="utf-8-sig") as f:
        table = list(csv.reader(f, delimiter=";"))
    head, body = table[0], table[1:]
    if (EXPORT_OUT_DIR / "grundschutzpp-anforderungen.csv").read_bytes()[:3] != b"\xef\xbb\xbf":
        problems.append("CSV ohne UTF-8-BOM: Excel zeigt Umlaute falsch")
    expected_head = EXPORT_COLUMNS + EXPORT_WORKSHEET_COLUMNS + [EXPORT_SOURCE_COLUMN]
    if head != expected_head:
        problems.append("CSV-Kopfzeile weicht von EXPORT_COLUMNS ab")
    if any(len(r) != len(head) for r in body):
        problems.append("CSV: Zeilen mit falscher Spaltenzahl")

    # Spalten ueber den Namen ansprechen: bei einer neuen Spalte darf die Pruefung
    # nicht stillschweigend die falsche lesen.
    col = {name: i for i, name in enumerate(head)}
    ids = [r[col["ID"]] for r in body]
    if len(body) != raw_rows:
        problems.append(f"CSV hat {len(body)} Zeilen, der Katalogtext hat {raw_rows} modal_verb-Eintraege")
    if len(set(ids)) != len(ids):
        problems.append("CSV: doppelte IDs")
    if set(ids) != raw_ids:
        problems.append(
            f"CSV-IDs und Katalog-IDs weichen ab (nur CSV: {sorted(set(ids) - raw_ids)[:3]}, "
            f"nur Katalog: {sorted(raw_ids - set(ids))[:3]})"
        )
    muss = sum(1 for r in body if r[col["Pflichtgrad"]] == "MUSS")
    if muss != raw_muss:
        problems.append(f"CSV hat {muss} MUSS, der Katalogtext {raw_muss}")
    with_target = sum(1 for r in body if r[col["Zielobjektkategorien"]] != EXPORT_NO_TARGET)
    if with_target != raw_targets:
        problems.append(f"CSV hat {with_target} Zeilen mit Zielobjekt, der Katalogtext {raw_targets}")
    if any("{{" in r[col["Anforderung"]] or "insert:" in r[col["Anforderung"]] for r in body):
        problems.append("CSV: unersetzter Parameter im Anforderungstext")
    if any(r[col["Anforderung"]] == "" or r[col["Pflichtgrad"]] not in {"MUSS", "SOLLTE", "KANN"} for r in body):
        problems.append("CSV: leerer Anforderungstext oder unbekannter Pflichtgrad")

    # Ergebnis und Dokument: jede Anforderung hat im Katalog genau ein Ergebnis, ein
    # Dokument nur 961 von 1000. Beide Zahlen aus dem Rohtext gezaehlt.
    with_result = sum(1 for r in body if r[col["Ergebnis"]])
    documented = sum(1 for r in body if r[col["Dokumentiert in"]])
    if with_result != raw_results:
        problems.append(f"CSV hat {with_result} Zeilen mit Ergebnis, der Katalogtext {raw_results}")
    if documented != raw_documented:
        problems.append(f"CSV hat {documented} Zeilen mit Dokument, der Katalogtext {raw_documented}")
    # CSV-Injection: eine Zelle, die mit = + - @ beginnt, wuerde Excel als Formel lesen.
    if any(cell[:1] in "=+-@" for r in body for cell in r[: len(EXPORT_COLUMNS)] if cell):
        problems.append("CSV: Zelle beginnt mit = + - oder @ (Excel liest das als Formel)")

    # Vererbung der Zielobjektkategorien (STM.2.1.4.1): die Spalte "Gilt auch fuer
    # Unterkategorien" wird auf einem anderen Weg nachgerechnet als der Export sie
    # erzeugt: Hierarchie ueber UUID/ChildOfUUID aus der frisch gelesenen CSV (der Export
    # arbeitet mit Namen), direkte Zuordnungen aus dem Rohbaum des Katalogs.
    with TARGETS_FILE.open(newline="", encoding="utf-8") as fh:
        ziel_rows = list(csv.DictReader(fh))
    kinder_von, name_von, uuid_von = {}, {}, {}
    for zr in ziel_rows:
        kinder_von.setdefault(zr["ChildOfUUID"], []).append(zr["UUID"])
        name_von[zr["UUID"]] = zr["Zielobjekt"]
        uuid_von[zr["Zielobjekt"]] = zr["UUID"]

    def unterhalb(uuid):
        gefunden, offen = set(), list(kinder_von.get(uuid, []))
        while offen:
            k = offen.pop()
            if k not in gefunden:
                gefunden.add(k)
                offen.extend(kinder_von.get(k, []))
        return {name_von[k] for k in gefunden}

    erwartet_unter = {}

    def sammle(knoten):
        for c in knoten.get("controls", []):
            st = next(p for p in c["parts"] if p["name"] == "statement")
            v = next((x["value"] for x in st["props"] if x["name"] == "target_object_categories"), "")
            direkt = [x.strip() for x in v.split(",") if x.strip()]
            erwartet_unter[c["id"]] = sorted({n for d in direkt for n in unterhalb(uuid_von[d])} - set(direkt))
            sammle(c)
        for g in knoten.get("groups", []):
            sammle(g)

    sammle(json.loads(raw)["catalog"])
    # Beispiel in Text der Exportseite, der Komponente und des Info-Blatts ("Webserver" unter
    # "Anwendungen"): aendert das BSI die Hierarchie, muss der Text geaendert werden.
    if TARGETS.get("Webserver", {}).get("parent") != "Anwendungen":
        problems.append(
            "Das Beispiel 'Webserver' unter 'Anwendungen' (export.mdx, ExportTabelle.astro, "
            "export-workbook.js) stimmt nicht mehr zur Hierarchie des BSI: Texte anpassen"
        )
    if not any(erwartet_unter.values()):
        problems.append("Vererbung: keine einzige Unterkategorie gefunden, Hierarchie leer gelesen?")
    ist_unter = {
        r[col["ID"]]: sorted(x for x in r[col["Gilt auch für Unterkategorien"]].split("; ") if x) for r in body
    }
    if ist_unter != erwartet_unter:
        falsch = sorted(i for i in erwartet_unter if ist_unter.get(i) != erwartet_unter[i])[:3]
        problems.append(f"CSV: Spalte 'Gilt auch fuer Unterkategorien' weicht von der Nachrechnung ab (z. B. {falsch})")

    # Dieselbe Nachrechnung gegen die unsichtbaren Suchfilter-Marken (inheritedTargets) auf den
    # geschriebenen Katalogseiten: Pro Anforderung genau die Unterkategorien, die auch die
    # CSV-Spalte nennt. Aus dem Text zurueckgelesen, nicht aus dem Generatorcode.
    gelesen_marken, aktuell = {}, None
    for seite in OUT_DIR.glob("*.mdx"):
        for zeile in seite.read_text().splitlines():
            m = re.search(r"\{#([A-Z]+(?:\.[0-9]+)+)\}\s*$", zeile)
            if m and zeile.startswith("#"):
                aktuell = m.group(1)
            elif zeile.startswith("<ControlMeta ") and aktuell:
                im = re.search(r"inheritedTargets=\{\[(.*?)\]\}", zeile)
                gelesen_marken[aktuell] = sorted(re.findall(r'"([^"]+)"', im.group(1))) if im else []
                aktuell = None
    erwartet_marken = {i: v for i, v in erwartet_unter.items()}
    if gelesen_marken != erwartet_marken:
        falsch = sorted(i for i in erwartet_marken if gelesen_marken.get(i) != erwartet_marken[i])[:3]
        problems.append(f"Suchfilter: geerbte Zielobjekt-Marken auf den Katalogseiten weichen von der Nachrechnung ab (z. B. {falsch})")

    # Jede Datei je Praktik zusammen ergibt wieder die Gesamtdatei.
    summe = 0
    for datei in EXPORT_OUT_DIR.glob("grundschutzpp-anforderungen-*.csv"):
        with datei.open(newline="", encoding="utf-8-sig") as f:
            summe += len(list(csv.reader(f, delimiter=";"))) - 1
    if summe != len(body):
        problems.append(f"Praktik-Dateien ergeben {summe} Zeilen, die Gesamtdatei {len(body)}")

    # Der Link in der Spalte "Seite" muss auf einen existierenden Anker zeigen.
    for r in body:
        m = re.match(r".*/grundschutzpp/([a-z]+)/#(.+)$", r[col["Seite"]])
        seite = OUT_DIR / f"{m.group(1)}.mdx" if m else None
        if not m or not seite.exists() or f"{{#{m.group(2)}}}" not in seite.read_text():
            problems.append(f"CSV: Link fuer {r[0]} zeigt auf keinen Anker ({r[col['Seite']]})")
            break

    daten = json.loads((EXPORT_OUT_DIR / "grundschutzpp-anforderungen.json").read_text())
    if [a["id"] for a in daten["anforderungen"]] != ids:
        problems.append("JSON und CSV nennen verschiedene Anforderungen oder eine andere Reihenfolge")
    if {a["id"]: a["unterkategorien"] for a in daten["anforderungen"]} != erwartet_unter:
        problems.append("JSON: 'unterkategorien' weicht von der Nachrechnung ab")

    # UUID je Anforderung (alt-identifier), auf einem eigenen Weg aus dem Rohbaum gelesen, nicht ueber
    # collect_controls() und nicht ueber control_uuid(): Jede Anforderung traegt genau eine UUID, die JSON-Datei
    # nennt zu jeder ID genau diese, die Form stimmt, und keine UUID kommt zweimal vor.
    roh_uuid = {}
    # Auch die Parameter einer Anforderung ("params", im Katalog vor "props") tragen eine eigene
    # alt-identifier. Gemeint ist die der Anforderung selbst. Wer "die erste alt-identifier nach der ID" liest,
    # nimmt bei 212 Anforderungen die des Parameters.
    roh_param_uuid = set()
    # Fuer die Festlegungen: UUID eines Parameters -> (Kennung seiner Anforderung, label des Parameters).
    roh_param = {}
    # Umsetzungshinweis und Ergebnis-Zusatz je Anforderung, roh (Platzhalter noch als insert), und die Labels aller
    # Parameter: fuer die Felder erlaeuterung und ergebnis_zusatz der Datei fuer Werkzeuge.
    roh_text, roh_label = {}, {}

    def lies_uuid(knoten):
        if isinstance(knoten, dict):
            kennung = knoten.get("id")
            if "class" in knoten and isinstance(kennung, str) and re.fullmatch(r"[A-Z]+(?:\.[0-9]+)+", kennung):
                roh_uuid[kennung] = [p.get("value") for p in knoten.get("props", []) if p.get("name") == "alt-identifier"]
                roh_param_uuid.update(
                    p.get("value")
                    for par in knoten.get("params", [])
                    for p in par.get("props", [])
                    if p.get("name") == "alt-identifier"
                )
                for par in knoten.get("params", []):
                    roh_label[par.get("id")] = par.get("label")
                    for p in par.get("props", []):
                        if p.get("name") == "alt-identifier":
                            roh_param.setdefault(p.get("value"), []).append((kennung, par.get("label")))
                teile = {t.get("name"): t for t in knoten.get("parts", [])}
                zusatz = [p.get("value") for p in teile.get("statement", {}).get("props", []) if p.get("name") == "result_specification"]
                roh_text[kennung] = (teile.get("guidance", {}).get("prose", ""), zusatz[0] if zusatz else "")
            for wert in knoten.values():
                lies_uuid(wert)
        elif isinstance(knoten, list):
            for wert in knoten:
                lies_uuid(wert)

    lies_uuid(json.loads(raw))
    # Parameter, die definiert, aber nicht im Anforderungstext eingesetzt sind (auf dem eigenen Weg, ueber den Rohtext):
    # UUID des Parameters -> Anforderung. Bekannte stehen in PARAMETER_UNBENUTZT_BEKANNT, jeder andere ist ein Fehler.
    roh_unbenutzt = {}

    def lies_unbenutzt(knoten):
        if isinstance(knoten, dict):
            if "class" in knoten:
                text = " ".join(t.get("prose", "") for t in knoten.get("parts", []) if t.get("name") == "statement")
                for par in knoten.get("params", []):
                    if f"insert: param, {par.get('id')} " not in text:
                        for q in par.get("props", []):
                            if q.get("name") == "alt-identifier":
                                roh_unbenutzt[q.get("value")] = knoten.get("id")
            for wert in knoten.values():
                lies_unbenutzt(wert)
        elif isinstance(knoten, list):
            for wert in knoten:
                lies_unbenutzt(wert)

    lies_unbenutzt(json.loads(raw))
    if set(roh_uuid) != raw_ids:
        problems.append("UUID-Pruefung: der zweite Lesepfad findet andere Anforderungen als die ID-Zaehlung")
    if any(len(w) != 1 for w in roh_uuid.values()):
        problems.append("Katalog: eine Anforderung traegt nicht genau eine alt-identifier-UUID")
    katalog_pfad = EXPORT_OUT_DIR / "grundschutzpp-katalog.json"
    if not katalog_pfad.exists():
        problems.append("grundschutzpp-katalog.json fehlt")
        katalog = {"anforderungen": []}
    else:
        katalog = json.loads(katalog_pfad.read_text())
        # Die Datei der Seite bekommt nie eine UUID, die Datei fuer Werkzeuge gleicht ihr bis auf die UUID.
        if any(k in a for a in daten["anforderungen"] for k in KATALOG_NUR_FELDER) or any(k in daten for k in ("gruppen", "tag_verzeichnis", "stand_iso")):
            problems.append("grundschutzpp-anforderungen.json (Datei der Seite) enthaelt ein Feld nur fuer Werkzeuge")
        if katalog.get("schema_version") != KATALOG_SCHEMA_VERSION:
            problems.append("grundschutzpp-katalog.json: schema_version fehlt oder stimmt nicht")
        if set(katalog) != {"schema_version", "stand", "stand_iso", "quelle", "lizenz", "praktiken", "gruppen", "tag_verzeichnis", "anforderungen", "festlegungen", "dokumente"}:
            problems.append("grundschutzpp-katalog.json: die obersten Felder stimmen nicht")
        if [{k: v for k, v in a.items() if k not in KATALOG_NUR_FELDER} for a in katalog["anforderungen"]] != daten["anforderungen"]:
            problems.append("grundschutzpp-katalog.json weicht ohne die Felder nur fuer Werkzeuge von den Anforderungen der Seitendatei ab")
        if any(list(a)[:2] != ["id", "uuid"] for a in katalog["anforderungen"]):
            problems.append("grundschutzpp-katalog.json: uuid steht nicht direkt hinter id")
        for feld in ("stand", "quelle", "lizenz", "praktiken", "dokumente"):
            if katalog.get(feld) != daten.get(feld):
                problems.append(f"grundschutzpp-katalog.json: '{feld}' weicht von der Seitendatei ab")
        fest_k = katalog.get("festlegungen") or []
        if [{k: v for k, v in f.items() if k not in FESTLEGUNG_NUR_FELDER} for f in fest_k] != daten.get("festlegungen"):
            problems.append("grundschutzpp-katalog.json: 'festlegungen' weichen ohne parameter_uuid von der Seitendatei ab")
        if any(k in f for f in daten.get("festlegungen") or [] for k in FESTLEGUNG_NUR_FELDER):
            problems.append("grundschutzpp-anforderungen.json (Datei der Seite) enthaelt eine parameter_uuid")
        # stand_iso auf dem umgekehrten Weg: das deutsche Datum der Seitendatei zurueck in ein Datum gerechnet.
        try:
            iso_aus_stand = datetime.strptime(daten.get("stand", ""), "%d.%m.%Y").date().isoformat()
        except ValueError:
            iso_aus_stand = None
        if not isinstance(katalog.get("stand_iso"), str) or katalog.get("stand_iso") != iso_aus_stand:
            problems.append("grundschutzpp-katalog.json: 'stand_iso' fehlt oder ist nicht dasselbe Datum wie 'stand'")
    schema_quelle = Path(__file__).resolve().parent / KATALOG_SCHEMA_NAME
    if not (EXPORT_OUT_DIR / KATALOG_SCHEMA_NAME).exists() or (EXPORT_OUT_DIR / KATALOG_SCHEMA_NAME).read_bytes() != schema_quelle.read_bytes():
        problems.append(f"{KATALOG_SCHEMA_NAME} fehlt in den Downloads oder weicht von scripts/{KATALOG_SCHEMA_NAME} ab")
    # parameter_uuid auf dem eigenen Weg (roh_param): jede genau einmal, jede die eines Parameters genau dieser
    # Anforderung mit genau diesem Platzhalter, und alle Parameter kommen vor.
    p_uuids = [f.get("parameter_uuid") for f in (katalog.get("festlegungen") or [])]
    if roh_unbenutzt != {u: k for u, (k, _, _) in PARAMETER_UNBENUTZT_BEKANNT.items()}:
        problems.append(
            "Unbenutzte Parameter weichen von PARAMETER_UNBENUTZT_BEKANNT ab: gefunden "
            f"{sorted(roh_unbenutzt.items())}, bekannt {sorted((u, k) for u, (k, _, _) in PARAMETER_UNBENUTZT_BEKANNT.items())}"
        )
    if len(set(p_uuids)) != len(p_uuids) or set(p_uuids) != set(roh_param) - set(roh_unbenutzt):
        problems.append("grundschutzpp-katalog.json: parameter_uuid fehlt, kommt doppelt vor oder deckt nicht alle Parameter ab")
    if any(len(v) != 1 for v in roh_param.values()):
        problems.append("Katalog: eine Parameter-UUID steht an mehr als einem Parameter")
    for f in (katalog.get("festlegungen") or []):
        if roh_param.get(f.get("parameter_uuid"), [None])[0] != (f["id"], f["platzhalter"]):
            problems.append(f"grundschutzpp-katalog.json: parameter_uuid von {f['id']} Nr. {f['nr']} gehoert nicht zu diesem Platzhalter")
            break
    # erlaeuterung und ergebnis_zusatz auf dem eigenen Weg: Platzhalter ueber roh_label ersetzt, Leerraum zusammengefasst.
    def beide_formen(text):
        # insert-Form ueber roh_label, Label-Form ("{{Label}}") als [Label]: auf eigenem Weg, ohne LABEL_PH_RE.
        teile = re.split(r"\{\{\s*insert:\s*param,\s*([^\s}]+)\s*\}\}", text or "")
        for i in range(1, len(teile), 2):
            teile[i] = "[" + str(roh_label.get(teile[i], teile[i])) + "]"
        stuecke = re.split(r"\{\{([^{}]*)\}\}", "".join(teile))
        for i in range(1, len(stuecke), 2):
            stuecke[i] = "[" + stuecke[i].strip() + "]"
        return "".join(stuecke)
    def klartext(text):
        return re.sub(r"\s+", " ", beide_formen(text)).strip()
    def platz(text):  # nur die Platzhalter, ohne Leerraum anzufassen (wie mit_platzhaltern, auf eigenem Weg)
        return beide_formen(text)
    # Kein Platzhalter darf roh in einer Exportdatei stehen, in keiner der beiden Formen: geprueft wird jedes "{{"
    # (bis 2026-12-19 nur "insert: param"; die Label-Form stand deshalb unbemerkt in CSV und JSON).
    for datei in sorted(EXPORT_OUT_DIR.glob("grundschutzpp-*")):
        if datei.suffix in (".json", ".csv", ".jsonl") and "{{" in datei.read_text(encoding="utf-8-sig"):
            problems.append(f"{datei.name}: ein Platzhalter steht roh im Text ({{{{ ... }}}})")
    for a in katalog["anforderungen"]:
        hinweis, zusatz = roh_text.get(a["id"], (None, None))
        if a.get("erlaeuterung") != klartext(hinweis) or a.get("ergebnis_zusatz") != platz(zusatz or ""):
            problems.append(f"grundschutzpp-katalog.json: erlaeuterung oder ergebnis_zusatz von {a['id']} weicht vom Katalog ab")
            break
    if sum(1 for a in katalog["anforderungen"] if a.get("erlaeuterung")) < 900:
        problems.append("grundschutzpp-katalog.json: weniger als 900 Anforderungen mit erlaeuterung, der Katalog hat sonst fast immer eine")
    uuid_ist = {a["id"]: a.get("uuid") for a in katalog["anforderungen"]}
    if uuid_ist != {i: w[0] for i, w in roh_uuid.items() if len(w) == 1}:
        problems.append("Katalogdatei: 'uuid' weicht von den alt-identifier-Eigenschaften des Katalogs ab")
    if not all(isinstance(u, str) and UUID_RE.fullmatch(u) for u in uuid_ist.values()):
        problems.append("Katalogdatei: eine 'uuid' fehlt oder hat nicht die Form einer UUID")
    if len(set(uuid_ist.values())) != len(uuid_ist):
        problems.append("Katalogdatei: zwei Anforderungen tragen dieselbe 'uuid'")
    if not roh_param_uuid:
        problems.append("UUID-Pruefung: keine Parameter-UUID gelesen, der Katalog hat sie sonst")
    if set(uuid_ist.values()) & roh_param_uuid:
        problems.append("Katalogdatei: eine 'uuid' ist die alt-identifier eines Parameters, nicht die der Anforderung")

    # Gruppen und Tags der Katalogdatei, auf einem eigenen Weg aus dem Rohbaum gelesen (nicht ueber katalog_gruppen(),
    # gruppe_je_control() oder control_tags()): Die Gruppen der zweiten Ebene mit Titel und UUID, die Gruppe jeder
    # Anforderung (auch der Unteranforderungen), ihre Tags, und die Tag-Liste gegen tags.csv.
    roh_wurzel = json.loads(raw)["catalog"]
    roh_gruppen, roh_gruppe_von, roh_tags = [], {}, {}

    def sammle_anforderungen(knoten, gruppe_id):
        for c in knoten.get("controls", []):
            roh_gruppe_von[c["id"]] = gruppe_id
            wert = next((q["value"] for q in c.get("props", []) if q.get("name") == "tags"), "")
            roh_tags[c["id"]] = [t.strip() for t in wert.split(",") if t.strip()]
            sammle_anforderungen(c, gruppe_id)
        for g in knoten.get("groups", []):
            sammle_anforderungen(g, gruppe_id)

    for praktik in roh_wurzel["groups"]:
        # Anforderungen direkt an der Praktik (seit 2026-12-18): ohne Gruppe, in der Katalogdatei ohne gruppe_id.
        sammle_anforderungen({"controls": praktik.get("controls", [])}, None)
        for g in praktik.get("groups", []):
            werte = [q["value"] for q in g.get("props", []) if q.get("name") == "alt-identifier"]
            roh_gruppen.append(
                {"id": g["id"], "uuid": werte[0] if len(werte) == 1 else None, "titel": g["title"], "praktik_id": praktik["id"]}
            )
            sammle_anforderungen(g, g["id"])
    if not roh_gruppen or not any(roh_tags.values()):
        problems.append("Gruppen/Tags: der zweite Lesepfad hat keine Gruppen oder keine Tags gelesen")
    if katalog.get("gruppen") != roh_gruppen:
        problems.append("Katalogdatei: 'gruppen' weicht vom Rohkatalog ab")
    if any(g["uuid"] is None or not UUID_RE.fullmatch(g["uuid"]) for g in roh_gruppen):
        problems.append("Katalog: eine Gruppe traegt nicht genau eine alt-identifier-UUID")
    # Die ID einer Gruppe ist eindeutig, ihre UUID nicht: Gruppen mit demselben Titel in verschiedenen Praktiken
    # ("Grundlagen" in 15, "Compliance-Management" in 4, "Risiko" in 3, "Freigabe" in 2) tragen dieselbe UUID. Die UUID
    # benennt das Thema, nicht die einzelne Gruppe. Zu pruefen ist deshalb: eine UUID hat immer denselben Titel.
    if len({g["id"] for g in roh_gruppen}) != len(roh_gruppen):
        problems.append("Katalog: zwei Gruppen tragen dieselbe ID")
    titel_je_uuid = {}
    for g in roh_gruppen:
        titel_je_uuid.setdefault(g["uuid"], set()).add(g["titel"])
    if any(len(t) != 1 for t in titel_je_uuid.values()):
        problems.append("Katalog: dieselbe Gruppen-UUID mit verschiedenen Titeln")
    if {g["uuid"] for g in roh_gruppen} & set(uuid_ist.values()):
        problems.append("Katalog: die UUID einer Gruppe ist zugleich die einer Anforderung")
    if set(roh_gruppe_von.values()) - {None} != {g["id"] for g in roh_gruppen}:
        problems.append("Katalog: eine Gruppe ohne Anforderung, oder eine Anforderung in einer unbekannten Gruppe")
    if {a["id"]: a.get("gruppe_id") for a in katalog["anforderungen"]} != roh_gruppe_von:
        problems.append("Katalogdatei: 'gruppe_id' weicht vom Rohkatalog ab")
    if {a["id"]: a.get("tags") for a in katalog["anforderungen"]} != roh_tags:
        problems.append("Katalogdatei: 'tags' einer Anforderung weicht vom Rohkatalog ab")
    with TAGS_FILE.open(newline="", encoding="utf-8") as f:
        tags_csv = [{"tag": r["Tag"], "bedeutung": r["Bedeutung"]} for r in csv.DictReader(f)]
    if katalog.get("tag_verzeichnis") != tags_csv:
        problems.append("Katalogdatei: 'tag_verzeichnis' weicht von tags.csv ab")
    if not {t for ts in roh_tags.values() for t in ts} <= {r["tag"] for r in tags_csv}:
        problems.append("Ein Tag einer Anforderung steht nicht in tags.csv")

    # Festlegungen gegen den Rohtext des Katalogs: jede Parameter-Definition ("<id>-prmN") ergibt genau
    # eine Zeile; die Zeilen verteilen sich auf die Anforderungen, deren Text die Parameter einsetzt, und
    # der Platzhalter-Text stimmt, in dieser Reihenfolge, mit den eckigen Klammern im Anforderungstext der
    # JSON-Datei ueberein (so steht er auch in der Excel-Datei).
    festlegungen = daten.get("festlegungen")
    # Parameter-Definitionen auf dem eigenen Weg (lies_uuid ueber den Rohbaum, nicht build_params_index). Bis 2026-12-17
    # zaehlte hier ein Muster ueber den Rohtext ("<id>-prmN"); seit 2026-12-18 ist die id "_<uuid>" wie bei einem Teil,
    # und die Reihenfolge der Schluessel eines Parameters wechselt (label vor oder nach props).
    raw_params = sum(len(v) for v in roh_param.values())
    if festlegungen is None or len(festlegungen) != raw_params - len(roh_unbenutzt):
        problems.append(f"JSON: {len(festlegungen or [])} Festlegungen, der Katalogtext hat {raw_params} Parameter")
    else:
        klammern = {a["id"]: re.findall(r"\[([^\]]+)\]", a["anforderung"]) for a in daten["anforderungen"]}
        je_id = {}
        for f in festlegungen:
            je_id.setdefault(f["id"], []).append(f)
        if {i: [f["platzhalter"] for f in fs] for i, fs in je_id.items()} != {i: k for i, k in klammern.items() if k}:
            problems.append("JSON: Festlegungen weichen von den Platzhaltern im Anforderungstext ab")
        if any([f["nr"] for f in fs] != list(range(1, len(fs) + 1)) for fs in je_id.values()):
            problems.append("JSON: Festlegungen sind nicht von 1 an durchnummeriert")
    if not (EXPORT_OUT_DIR / "LIZENZ.txt").exists():
        problems.append("LIZENZ.txt fehlt")
    else:
        text = (EXPORT_OUT_DIR / "LIZENZ.txt").read_text(encoding="utf-8")
        lizenz = daten.get("lizenz") or {}
        for feld in ("stand", "urheber", "original", "lizenz", "lizenz_url", "aenderungen", "weitergabe", "nicht_enthalten"):
            if not lizenz.get(feld):
                problems.append(f"JSON: lizenz.{feld} fehlt oder ist leer")
            elif feld in ("stand", "urheber", "original", "lizenz_url") and lizenz[feld] not in text:
                problems.append(f"LIZENZ.txt nennt lizenz.{feld} nicht")
        # Der Quellenhinweis je Zeile (Spalte "Quelle") muss dieselben Angaben tragen.
        for feld in ("stand", "original", "lizenz_url"):
            if lizenz.get(feld) and lizenz[feld] not in daten["quelle"]:
                problems.append(f"Quelle-Spalte nennt lizenz.{feld} nicht")

    # Jede Praktik-Seite verweist auf ihre Export-Datei: die Datei muss es geben und der
    # Link auf der Seite muss zu ihr und zur vorgewaehlten Exportseite passen.
    for p in daten["praktiken"]:
        pid, slug = p["id"], p["id"].lower()
        datei = EXPORT_OUT_DIR / f"grundschutzpp-anforderungen-{slug}.csv"
        seite = OUT_DIR / f"{slug}.mdx"
        text = seite.read_text() if seite.exists() else ""
        if not datei.exists():
            problems.append(f"{pid}: {datei.name} fehlt")
        if f'/downloads/{datei.name}" download>' not in text:
            problems.append(f"{pid}: die Praktik-Seite verlinkt {datei.name} nicht als Download")
        if f'/export/?praktik={pid}"' not in text:
            problems.append(f"{pid}: die Praktik-Seite verlinkt die Exportseite nicht mit praktik={pid}")

    # Dokumentenuebersicht: ihre Summe muss die 961 Anforderungen mit Dokument
    # ergeben (Rohtext), und jede Zeile muss sich aus der CSV nachzaehlen lassen,
    # nicht aus den Daten, mit denen sie gebaut wurde.
    dokumente = daten["dokumente"]
    if sum(d["anzahl"] for d in dokumente) != raw_documented:
        problems.append(
            f"Dokumentenuebersicht ergibt {sum(d['anzahl'] for d in dokumente)} Anforderungen, "
            f"der Katalogtext {raw_documented}"
        )
    nachgezaehlt = {}
    for r in body:
        name = r[col["Dokumentiert in"]]
        if name:
            z = nachgezaehlt.setdefault(name, [0, 0])
            z[0] += 1
            z[1] += r[col["Pflichtgrad"]] == "MUSS"
    if {d["dokument"]: [d["anzahl"], d["muss"]] for d in dokumente} != nachgezaehlt:
        problems.append("Dokumentenuebersicht passt nicht zu den Zeilen der CSV (Anzahl oder MUSS je Dokument)")
    if len({d["dokument"] for d in dokumente}) != len(dokumente):
        problems.append("Dokumentenuebersicht: ein Dokumenttyp kommt doppelt vor")

    # Zuordnung der Beschreibungen: die Regel wird hier mit einer anderen Umsetzung
    # (regulaerer Ausdruck, CSV neu gelesen) nachgerechnet, nicht mit export_name_key().
    def key(name):
        return re.sub(r"[ \-]", "", name.casefold())

    with DOCUMENTATION_FILE.open(newline="", encoding="utf-8") as f:
        csv_rows = {r["Begriff"].strip(): r for r in csv.DictReader(f)}
    katalog_namen = {d["dokument"] for d in dokumente}
    for d in dokumente:
        name, z, bsi = d["dokument"], d["zuordnung"], d["bsi_name"]
        if z not in {"exakt", "schreibweise", ""}:
            problems.append(f"{name}: unbekannte Zuordnung {z!r}")
            continue
        if z == "exakt" and (name != bsi or name not in csv_rows):
            problems.append(f"{name}: als exakt markiert, steht aber nicht exakt in der Tabelle")
        if z == "schreibweise":
            if bsi not in csv_rows or bsi == name:
                problems.append(f"{name}: Schreibweise-Zuordnung auf {bsi!r}, das nicht (anders) in der Tabelle steht")
            elif key(name) != key(bsi):
                problems.append(f"{name}: Zuordnung zu {bsi!r}, obwohl sich die Namen nicht nur in Schreibweise unterscheiden")
            elif bsi in katalog_namen:
                problems.append(f"{name}: {bsi!r} wird im Katalog selbst verwendet, doppelte Zuordnung")
        if z == "":
            frei = [b for b in csv_rows if key(b) == key(name) and b not in katalog_namen]
            if name in csv_rows or frei:
                problems.append(f"{name}: ohne Zuordnung, obwohl die Tabelle {name if name in csv_rows else frei} kennt")
            if d["beschreibung"] or d["kategorie"] or d["zielgruppe"]:
                problems.append(f"{name}: Beschreibung ohne Zuordnung")
        if z:
            erwartet = {
                "beschreibung": (csv_rows[bsi]["Definition"] or "").strip(),
                "kategorie": (csv_rows[bsi]["Kategorie"] or "").strip(),
                "zielgruppe": (csv_rows[bsi]["Zielgruppe"] or "").strip(),
            }
            for feld, wert in erwartet.items():
                wert = "" if wert == "???" else wert
                if d[feld] != wert:
                    problems.append(f"{name}: {feld} weicht von der Tabelle ab")
    zuordnungen = [d["bsi_name"] for d in dokumente if d["zuordnung"]]
    if len(set(zuordnungen)) != len(zuordnungen):
        problems.append("Dokumentenuebersicht: ein Begriff der BSI-Tabelle ist mehreren Dokumenttypen zugeordnet")
    stats = {z: sum(1 for d in dokumente if d["zuordnung"] == z) for z in ("exakt", "schreibweise", "")}

    if problems:
        raise SystemExit("Export passt nicht zum Katalog:\n  - " + "\n  - ".join(problems))
    print(
        f"Export ok: {len(body)} Zeilen ({muss} MUSS, {with_target} mit Zielobjekt), {len(ids)} eindeutige IDs; "
        f"{len(dokumente)} Dokumenttypen ({stats['exakt']} exakt, {stats['schreibweise']} per Schreibweise, "
        f"{stats['']} ohne Beschreibung)"
    )



def check_invariants(catalog, control_index, muss_controls, by_baustein):
    """Bricht den Lauf ab, wenn eine Zahl auf der Seite nicht zur Quelle passt.

    Entstanden aus einem realen Fehler (2026-09-30): die Geschaeftsfuehrungs-
    Seite behauptete "123 von 874 Anforderungen sind MUSS", tatsaechlich sind
    es 149 von 1000 — 26 MUSS-Anforderungen fehlten in der Tabelle. Build und
    Link-Pruefung waren dabei durchgehend gruen.

    Warum es niemand merkte: Ueberschrift und Tabelle stammten aus **derselben**
    Funktion. Sie waren untereinander konsistent, also sah die Uebereinstimmung
    nach Bestaetigung aus — sie war aber nur der gemeinsame Fehler.

    Deshalb die Regel fuer alles hier drin: **jede Zahl auf zwei unabhaengigen
    Wegen ermitteln.** Die Pruefungen unten lesen die *fertig geschriebenen*
    Dateien zurueck und vergleichen sie mit den Katalogdaten. Eine Pruefung,
    die denselben Codepfad nimmt wie der Renderer, ist wertlos.
    """
    problems = []

    def count_in(path, needle):
        return path.read_text().count(needle) if path.exists() else -1

    all_controls = list(collect_controls(catalog))

    # 1. Gibt es Knoten ohne eigene Anforderung? Die Blatt-Logik von frueher
    #    beruhte auf der Annahme, Eltern-Knoten seien reine Container. Falls
    #    das BSI je echte Container einfuehrt, muss das eine Entscheidung
    #    ausloesen und nicht still die Zahlen verschieben.
    ohne_statement = [c["id"] for c in all_controls if not part_text(c, "statement")]
    if ohne_statement:
        problems.append(
            f"{len(ohne_statement)} Controls ohne eigenes statement "
            f"(z. B. {ohne_statement[:5]}). Bisher hatte jeder Knoten eine eigene "
            "Anforderung — wenn sich das aendert, muss entschieden werden, ob sie "
            "weiter mitgezaehlt werden."
        )

    # 2. Jede Anforderung hat genau ein Modalverb — sonst stimmt die
    #    MUSS/SOLLTE/KANN-Aufteilung nicht mehr mit der Gesamtzahl ueberein.
    modals = [part_prop_value(c, "statement", "modal_verb") for c in all_controls]
    ohne_modal = [c["id"] for c, m in zip(all_controls, modals) if not m]
    if ohne_modal:
        problems.append(f"{len(ohne_modal)} Controls ohne modal_verb (z. B. {ohne_modal[:5]})")

    # 3. Summe ueber die Gruppen == Gesamtzahl (unabhaengiger Zaehlweg).
    per_group = sum(
        len(list(collect_controls(g))) for g in catalog.get("groups", []) or []
    )
    if per_group != len(all_controls):
        problems.append(
            f"Summe je Gruppe ({per_group}) != Gesamtzahl Controls ({len(all_controls)})"
        )

    if len(control_index) != len(all_controls):
        problems.append(
            f"control_index ({len(control_index)}) != Controls im Katalog ({len(all_controls)})"
        )

    # 4. Aus den geschriebenen Katalogseiten zurueckgelesen: eine {#id}-Anker-
    #    Markierung je Control (Satteris headingAttributes-Feature macht
    #    daraus die tatsaechliche Element-ID). Pro ID geprueft statt nur als Gesamtzahl --
    #    sonst wuerden sich ein fehlender und ein doppelter Anker im
    #    Gesamtcount gegenseitig verstecken, wie im Vorfall oben beschrieben.
    catalog_text = "\n".join(p.read_text() for p in OUT_DIR.glob("*.mdx"))
    missing_anchors = [c["id"] for c in all_controls if heading_anchor(c["id"]) not in catalog_text]
    if missing_anchors:
        problems.append(
            f"{len(missing_anchors)} Controls ohne {{#id}}-Anker in den Katalogseiten "
            f"(z. B. {missing_anchors[:5]})"
        )

    # 4b. Zielobjektkategorien. Zwei Wege, die sich gegenseitig pruefen:
    #     (1) Jede im Katalog genannte Kategorie steht in der CSV des BSI --
    #         sonst haette die Pille keinen Tooltip und der Filterwert waere
    #         ein Name ohne Definition. Umgekehrt ist eine ungenutzte
    #         CSV-Zeile kein Fehler.
    #     (2) Aus den geschriebenen Seiten zurueckgelesen: je Anforderung genau
    #         eine ControlMeta-Angabe, entweder targets={[ oder noTarget. Pro
    #         Anforderung gezaehlt, nicht nur als Summe (siehe Pruefung 4).
    unbekannt = sorted({t for c in all_controls for t in control_targets(c)} - set(TARGETS))
    if unbekannt:
        problems.append(
            f"Zielobjektkategorien im Katalog, aber nicht in target_object_categories.csv: {unbekannt}"
        )
    mit_ziel = sum(1 for c in all_controls if control_targets(c))
    ohne_ziel = len(all_controls) - mit_ziel
    gelesen_mit = catalog_text.count(" targets={[")
    gelesen_ohne = catalog_text.count(" noTarget")
    if (gelesen_mit, gelesen_ohne) != (mit_ziel, ohne_ziel):
        problems.append(
            f"Zielobjekt-Angaben auf den Katalogseiten ({gelesen_mit} mit, {gelesen_ohne} ohne) "
            f"!= Katalog ({mit_ziel} mit, {ohne_ziel} ohne)"
        )

    # 5. Aus der geschriebenen GF-Seite zurueckgelesen: eine Zeile je MUSS.
    gf = ROLLEN_OUT_DIR / "geschaeftsfuehrung.mdx"
    gf_rows = count_in(gf, "<tr data-sec=")
    if gf_rows != len(muss_controls):
        problems.append(
            f"{gf_rows} MUSS-Zeilen auf der Geschaeftsfuehrungs-Seite, "
            f"aber {len(muss_controls)} MUSS-Anforderungen im Katalog"
        )
    if gf.exists() and f"{len(muss_controls)} von {len(all_controls)} " not in gf.read_text():
        problems.append(
            f"Die Ueberschrift der GF-Seite nennt nicht "
            f"'{len(muss_controls)} von {len(all_controls)}'"
        )

    # 6. Aus den geschriebenen Baustein-Seiten zurueckgelesen: eine Zeile je Zuordnung.
    expected_rows = sum(len(e) for e in by_baustein.values())
    actual_rows = sum(
        count_in(p, "<tr><td>")
        for p in VERGLEICH_OUT_DIR.glob("*.mdx")
        if p.name != "index.mdx"
    )
    if actual_rows != expected_rows:
        problems.append(
            f"{actual_rows} Zuordnungszeilen auf den Baustein-Seiten, "
            f"aber {expected_rows} Zuordnungen in der Mapping-Datei"
        )

    # 7. Die Startseiten-Zahlen gegen dieselben Quellen.
    landing = json.loads((DATA_OUT_DIR / "landing.json").read_text())["stats"]
    if landing["controls"] != len(all_controls):
        problems.append(
            f"landing.json nennt {landing['controls']} Anforderungen, "
            f"der Katalog hat {len(all_controls)}"
        )
    if landing["mappings"] != expected_rows:
        problems.append(
            f"landing.json nennt {landing['mappings']} Zuordnungen, "
            f"auf den Seiten stehen {expected_rows}"
        )

    # 9. bausteine.json (Direktsprung der Suche) gegen die geschriebenen
    # Vergleichsseiten: jede Seite hat genau einen Eintrag, jeder Eintrag eine
    # Seite, und der Titel steht so auch auf der Seite. Sonst fuehrt der
    # Direktsprung ins Leere oder nennt einen anderen Titel als die Seite.
    bausteine = json.loads((DATA_OUT_DIR / "bausteine.json").read_text())
    seiten = {p.stem: p for p in VERGLEICH_OUT_DIR.glob("*.mdx") if p.name != "index.mdx"}
    mit_seite = [b for b in bausteine if b["slug"]]
    ohne_seite = [b for b in bausteine if not b["slug"]]
    if {b["slug"] for b in mit_seite} != set(seiten):
        problems.append("bausteine.json und die Vergleichsseiten nennen verschiedene Bausteine")
    for b in mit_seite:
        seite = seiten.get(b["slug"])
        if seite and f'title: "{b["id"]} {b["title"]}"' not in seite.read_text():
            problems.append(f"bausteine.json: Titel von {b['id']} weicht von der Seite ab")
    # Bausteine ohne Seite: die Liste auf /vergleich/ muss genau sie enthalten,
    # und die Gesamtzahl muss zur Startseiten-Zahl "von 111" passen.
    index_text = (VERGLEICH_OUT_DIR / "index.mdx").read_text()
    liste = index_text.split("{#ohne-zuordnung}", 1)[-1]
    in_liste = set(re.findall(r'<span class="old-id">([A-Z0-9.]+)</span>', liste))
    if in_liste != {b["id"] for b in ohne_seite}:
        problems.append(
            f"/vergleich/: Liste ohne Zuordnung ({len(in_liste)}) und bausteine.json "
            f"({len(ohne_seite)}) stimmen nicht überein"
        )
    gesamt = json.loads((DATA_OUT_DIR / "landing.json").read_text())["stats"]["bausteine_gesamt"]
    if len(bausteine) != gesamt:
        problems.append(f"bausteine.json hat {len(bausteine)} Einträge, landing.json nennt {gesamt} Bausteine")

    # 11. Entwurfshinweis der Mapping-Datei: die Sternchen auf den geschriebenen
    # Baustein-Seiten muessen genau die markierten Zuordnungen sein, und die Zahl
    # im Hinweis auf /vergleich/ muss dazu passen. Fehlt der Hinweis bei einer
    # Entwurfsdatei, brechen wir ab: dann steht die Seite wieder ohne Offenlegung da.
    if "/befunde/vergleich-falsche-ziele-nach-neuvergabe/" not in index_text:
        problems.append("/vergleich/: Hinweis auf die frueher falschen Ziele fehlt")
    if MAPPING_INFO["draft"]:
        sterne = sum(p.read_text().count('data-defaulted="true"') for p in VERGLEICH_OUT_DIR.glob("*.mdx") if p.name != "index.mdx")
        if sterne != len(MAPPING_INFO["defaulted"]):
            problems.append(
                f"{sterne} Sternchen auf den Baustein-Seiten, aber "
                f"{len(MAPPING_INFO['defaulted'])} als Standardwert markierte Zuordnungen"
            )
        n_default = len(MAPPING_INFO["defaulted"])
        if f'id="{MAPPING_NOTE_ANCHOR}"' not in index_text:
            problems.append("/vergleich/: Hinweis zur Mapping-Datei fehlt")
        if n_default and f"bei {n_default} der {expected_rows} Zuordnungen" not in index_text:
            problems.append("/vergleich/: Hinweis zur Mapping-Datei nennt falsche Zahlen")
        if not n_default and ("Standardwert" in index_text or "nicht einzeln bewertet" in index_text):
            problems.append("/vergleich/: Hinweis spricht von Standardwerten, die Datei markiert keine")
        ohne_note = sum(1 for p in VERGLEICH_OUT_DIR.glob("*.mdx") if p.name != "index.mdx" and 'class="mapping-note"' not in p.read_text())
        if ohne_note:
            problems.append(f"{ohne_note} Baustein-Seiten ohne Hinweis auf den Entwurfsstatus")

    # 8. Aus den geschriebenen Rollenseiten zurueckgelesen: die expliziten
    # Anker sind da. Pruefung 4 deckt nur die Katalogseiten ab -- genau
    # deshalb fiel am 2026-10-01 nicht auf, dass ein Generatorlauf die Anker
    # der Rollenseiten entfernte: sie waren in 30a968b direkt in die
    # *erzeugten* Dateien geschrieben worden, nicht in den Generator. Build
    # und Link-Pruefung blieben gruen, weil nichts intern darauf zeigt --
    # kaputt gewesen waeren nur Lesezeichen und fremde Links.
    for datei, anker in ROLLEN_ANKER.items():
        pfad = ROLLEN_OUT_DIR / datei
        if not pfad.exists():
            problems.append(f"{datei} fehlt")
            continue
        text = pfad.read_text()
        fehlend = [a for a in anker if f"{{#{a}}}" not in text]
        if fehlend:
            problems.append(
                f"{datei}: Anker {', '.join(fehlend)} fehlt — "
                "Ueberschriften mit Umlauten bekaemen sonst prozentcodierte IDs"
            )

    if problems:
        raise SystemExit(
            "Zahlen auf der Seite passen nicht zum Katalog:\n  - "
            + "\n  - ".join(problems)
        )

    print(
        f"Plausibilitaet ok: {len(all_controls)} Anforderungen "
        f"({len(muss_controls)} MUSS), {len(all_controls)} Anker, {actual_rows} Zuordnungen"
    )


def collect_controls(node):
    """Alle Anforderungen unter einem Control- oder Gruppen-Knoten, rekursiv.
    Funktioniert fuer beide Knotentypen, weil beide optionale
    "controls"/"groups"-Listen haben (OSCAL-Struktur).

    Zaehlt bewusst **jeden** Control-Knoten, nicht nur Blaetter. Frueher
    wurden hier nur Blaetter gesammelt, in der Annahme, Eltern-Knoten seien
    reine Struktur-Container. Das ist in diesem Katalog falsch: gegen den
    Katalogstand geprueft haben **alle 1000** Knoten ein eigenes `statement`
    mit eigenem Modalverb, auch die 126 mit Unter-Anforderungen (z. B. GC.3.1
    "... MUSS ein Verfahren zur systematischen Erfassung ... festlegen").
    Die Blatt-Logik hat dadurch 26 der 149 MUSS-Anforderungen unterschlagen —
    ausgerechnet auf der Geschaeftsfuehrungs-Seite, die von Pflichten handelt.
    """
    for c in node.get("controls", []):
        yield c
        yield from collect_controls(c)
    for g in node.get("groups", []):
        yield from collect_controls(g)


def is_muss(control):
    return part_prop_value(control, "statement", "modal_verb") == "MUSS"


# Quelle: Grundschutz-PlusPlus/documentation/namespaces/security_level.csv --
# nur diese zwei Werte existieren im Katalog (kein Basis/Standard/Kern wie im
# alten Kompendium), siehe ADR-0007.
SEC_LEVEL_LABELS = {"normal-SdT": "Standard-Sicherheitsstufe", "erhöht": "Erhöhte Sicherheitsstufe"}
# Kurzform fuer schmale Bildschirme (CSS blendet zwischen "stufe-lang" und "stufe-kurz" um).
SEC_LEVEL_KURZ = {"normal-SdT": "Standard", "erhöht": "Erhöht"}


def render_muss_table(group_id, group_title, slug, muss_controls):
    lines = [f'<div class="rollen-section" data-group="{group_id}">\n']
    lines.append(f"### {group_id} {group_title} {heading_anchor(group_id)}\n")
    lines.append('<table class="vergleich-table rollen-muss-table">\n')
    lines.append("<thead><tr><th>Anforderung</th><th>Stufe</th></tr></thead>\n<tbody>\n")
    for control in muss_controls:
        sec_level = prop_value(control, "sec_level") or ""
        sec_label = SEC_LEVEL_LABELS.get(sec_level, sec_level)
        lines.append(
            f'<tr data-sec="{attr_escape(sec_level)}">'
            # Mit Anker: ohne ihn landet man oben auf einer bis zu 150 KB langen
            # Gruppenseite und sucht die Anforderung selbst. Die Anker setzt
            # render_control().
            f'<td><a class="new-id" href="/grundschutzpp/{slug}/#{control["id"]}">'
            f'{control["id"]} – {control["title"]}</a></td>'
            f'<td><span class="stufe-lang">{sec_label}</span><span class="stufe-kurz">{SEC_LEVEL_KURZ.get(sec_level, sec_level)}</span></td></tr>\n'
        )
    lines.append("</tbody>\n</table>\n</div>\n\n")
    return "".join(lines)


def render_aufwand_section(aufwand):
    """Was der Katalog ueber Aufwand sagt -- und was nicht.

    Die naheliegende Frage einer Geschaeftsfuehrung nach "bin ich betroffen"
    ist "was kostet mich das". Der Katalog traegt dafuer ein Feld
    (effort_level, Skala 0-5), aber es beantwortet die Frage nicht so, wie man
    erwartet: MUSS-Anforderungen sind praktisch durchgehend mit 0 = "wird
    nicht bewertet" versehen. Das ist kein Datenfehler, sondern Absicht -- was
    ohnehin zwingend ist, wird nicht nach Aufwand gewichtet.

    Daraus folgt die eigentlich nuetzliche Aussage, und die steht nirgends im
    Katalog: Budgetspielraum gibt es nur unterhalb der Pflicht, und dort
    steigt der Aufwand mit der Freiwilligkeit.

    Bewusst keine Umrechnung in Euro oder Personentage. effort_level ist eine
    BSI-Skala, keine Kalkulation; sobald daraus "ca. 180 Personentage" wird,
    erfindet die Seite etwas.
    """
    def zeile(verb):
        c = aufwand[verb]
        gesamt = sum(c.values())
        nicht_bewertet = c.get("0", 0)
        bewertet = {k: v for k, v in c.items() if k != "0"}
        teile = []
        if nicht_bewertet:
            teile.append(f"{nicht_bewertet}× nicht bewertet")
        if bewertet:
            stufen = sorted(bewertet, key=int)
            # Ein einzelner Ausreisser (aktuell GC.5.1.1: MUSS mit Aufwand 3)
            # soll als solcher dastehen, nicht als "Stufe 3-3".
            if len(bewertet) == 1:
                stufe = stufen[0]
                teile.append(f"{bewertet[stufe]}× Stufe {stufe}")
            else:
                teile.append(f"Stufe {stufen[0]}–{stufen[-1]}")
                schwer = sum(v for k, v in bewertet.items() if k in ("4", "5"))
                if schwer:
                    teile.append(f"{schwer} davon auf 4–5")
        return (
            f"<tr><td><strong>{verb}</strong></td><td>{gesamt}</td>"
            f"<td>{', '.join(teile)}</td></tr>"
        )

    muss_gesamt = sum(aufwand["MUSS"].values())
    muss_unbewertet = aufwand["MUSS"].get("0", 0)
    kann = aufwand["KANN"]
    kann_gesamt = sum(kann.values())
    kann_teuer = kann.get("5", 0)

    return (
        "## Was kostet mich das?\n\n"
        f"Der Katalog gewichtet Anforderungen nach Aufwand (Skala 0–5), aber "
        f"nicht dort, wo man es zuerst vermutet: **{muss_unbewertet} der "
        f"{muss_gesamt} MUSS-Anforderungen tragen die Stufe 0 — „wird nicht "
        f"bewertet\".** Was ohnehin zwingend ist, wird nicht nach Aufwand "
        f"gewichtet. Eine Kostenschätzung für den Pflichtteil lässt sich aus "
        f"dem Katalog also nicht ableiten.\n\n"
        '<div class="table-scroll" tabindex="0">\n<table class="bsig-table">\n'
        "<thead><tr><th>Pflichtgrad</th><th>Anforderungen</th>"
        "<th>Aufwand</th></tr></thead>\n<tbody>\n"
        + zeile("MUSS") + "\n" + zeile("SOLLTE") + "\n" + zeile("KANN") + "\n"
        "</tbody>\n</table>\n</div>\n\n"
        f"Budgetspielraum liegt damit unterhalb der Pflicht — und dort steigt "
        f"der Aufwand mit der Freiwilligkeit: **{kann_teuer} der "
        f"{kann_gesamt} KANN-Anforderungen liegen auf der höchsten "
        f"Aufwandsstufe.** Das Teure ist überwiegend das Optionale.\n\n"
        "Die Stufen sind eine BSI-Einschätzung des Umsetzungs- und "
        "Pflegeaufwands, keine Kalkulation. Diese Seite rechnet sie bewusst "
        "nicht in Personentage oder Euro um — das hinge an eurer Größe, "
        "Ausgangslage und Eigenleistung.\n\n"
    )


def render_geschaeftsfuehrung_page(management, themenfelder, groups_by_id):
    all_groups = management + themenfelder
    total = 0
    total_muss = 0
    muss_normal_sdt = 0
    sections = []
    aufwand = {"MUSS": Counter(), "SOLLTE": Counter(), "KANN": Counter()}
    for gid, title, slug, _ in all_groups:
        controls = list(collect_controls(groups_by_id[gid]))
        muss = [c for c in controls if is_muss(c)]
        total += len(controls)
        total_muss += len(muss)
        for c in controls:
            verb = part_prop_value(c, "statement", "modal_verb")
            if verb in aufwand:
                aufwand[verb][prop_value(c, "effort_level")] += 1
        muss_normal_sdt += sum(1 for c in muss if prop_value(c, "sec_level") == "normal-SdT")
        if muss:
            sections.append(render_muss_table(gid, title, slug, muss))

    lines = [
        "---\n",
        f"title: {yaml_quote('Für Geschäftsführung')}\n",
        f"description: {yaml_quote('Pflicht-Anforderungen, Einstufungskriterien und Haftungsrahmen auf einen Blick.')}\n",
        "---\n\n",
        "\n",
        pagefind_section("Rolle"),
        "> Diese Seite ersetzt keine Rechts- oder Haftungsberatung. Sie ordnet "
        "öffentliche Quellen ein (den BSI-Katalog und geltendes Gesetzesrecht) "
        "— eine Bewertung des Einzelfalls kann nur eine Rechtsanwältin, ein "
        "Rechtsanwalt oder eine Wirtschaftsprüfung vornehmen.\n\n",
        # Die drei Fragen, mit denen eine Geschaeftsleitung kommt (betroffen? Pflicht? Haftung?),
        # standen nur als Ueberschriften weiter unten; oben stand eine Katalogstatistik. Jetzt
        # beantworten drei Punkte sie knapp und verlinken auf die Abschnitte. Jeder Punkt gibt nur
        # wieder, was weiter unten mit Quelle steht: nichts Neues, keine eigene Rechtsauslegung.
        # "N von M" bleibt woertlich stehen (check_invariants prueft es auf der geschriebenen Seite).
        "## Auf einen Blick\n\n"
        "- **Betroffen?** Das hängt von Größe und Sektor ab "
        "([Tabelle unten](#bin-ich-ueberhaupt-betroffen)). Betreiber kritischer "
        "Anlagen und einige weitere Einrichtungen gelten unabhängig von der "
        "Größe als besonders wichtig.\n"
        "- **Pflicht der Geschäftsleitung:** Die Geschäftsleitung besonders "
        "wichtiger und wichtiger Einrichtungen muss die "
        "Risikomanagementmaßnahmen nach § 30 BSIG umsetzen, ihre Umsetzung "
        "überwachen und regelmäßig an Schulungen teilnehmen "
        "([§ 38 BSIG](#was-schreibt-das-gesetz-vor)).\n"
        # § 38 Abs. 2 BSIG haengt an Absatz 1 (umsetzen, ueberwachen), nicht an der
        # Schulungspflicht (Abs. 3). Die Beweislast steht in § 93 Abs. 2 Satz 2 AktG
        # (Vorstand der AG), nicht im GmbHG: deshalb kein allgemeiner Satz zur Dokumentation
        # in der Kurzfassung, nur der Verweis auf den Abschnitt.
        "- **Haftung:** Verletzt die Geschäftsleitung die Pflicht, die "
        "Maßnahmen umzusetzen und zu überwachen, haftet sie nach § 38 Abs. 2 "
        "BSIG ihrer Einrichtung für einen schuldhaft verursachten Schaden, "
        "und zwar nach den Regeln des Gesellschaftsrechts; nicht automatisch "
        "gegenüber Dritten (Beweislast und Dokumentation: "
        "[Details](#haftung)).\n"
        f"- **Im Katalog:** **{total_muss} von {total} Anforderungen im gesamten "
        f"Katalog sind MUSS** — uneingeschränkt zu erfüllen, unabhängig von der "
        f"individuellen Risikobereitschaft (RFC2119 / DIN 820-2:2022, Anhang H). "
        f"Das ist die Teilmenge, die aus Governance-Sicht zuerst zählt.\n\n",
        # Umlaute im Titel wuerden vom Auto-Slugger prozentcodiert ("%C3%BC"),
        # deshalb explizite, transliterierte ID -- gleicher Grund wie bei
        # heading_anchor() fuer Controls und Gruppen. Muss hier im Generator
        # stehen: die Rollenseiten werden erzeugt, ein Anker direkt in der
        # .mdx waere beim naechsten Lauf wieder weg.
        "## Bin ich überhaupt betroffen? {#bin-ich-ueberhaupt-betroffen}\n\n"
        "Das BSI-Gesetz (BSIG, in Kraft seit 6.12.2025) unterscheidet zwei "
        "Kategorien nach § 28 BSIG.\n\n"
        "**Unabhängig von der Größe besonders wichtig** sind Betreiber:innen "
        "kritischer Anlagen (KRITIS), qualifizierte Vertrauensdiensteanbieter, "
        "Top-Level-Domain-Registries und DNS-Diensteanbieter.\n\n"
        "Für alle anderen entscheiden Größe und Sektor. Wie die Kriterien "
        "verknüpft sind, steht in den Spaltenköpfen: es zählt die Beschäftigtenzahl **oder** beide "
        "Finanzkennzahlen zusammen.\n\n"
        # Vorher als Fließtext mit verschachtelter Und/Oder-Bedingung. Eine
        # Geschaeftsfuehrung liest das einmal quer und will dann wissen "bin
        # ich drin" -- dafuer muss man die Logik im Kopf rueckwaerts aufloesen.
        # In der Tabelle liest man nur die eigene Zeile ab. Bewusst keine
        # Rechenhilfe mit Eingabefeld: die Seite stuft nicht ein (ADR-0007,
        # siehe rollen/geschaeftsfuehrung), sie legt die Kriterien nur so hin, dass man
        # sie selbst anwenden kann.
        '<div class="table-scroll" tabindex="0">\n'
        '<table class="bsig-table">\n'
        "<thead><tr><th>Kategorie</th><th>Beschäftigte</th>"
        "<th>oder Jahresumsatz</th><th>und Jahresbilanzsumme</th>"
        "<th>Sektor</th></tr></thead>\n<tbody>\n"
        "<tr><td><strong>Besonders wichtige Einrichtung</strong></td>"
        "<td>ab 250</td><td>über 50 Mio. €</td><td>über 43 Mio. €</td>"
        "<td>Anlage 1 BSIG</td></tr>\n"
        "<tr><td><strong>Wichtige Einrichtung</strong></td>"
        "<td>ab 50</td><td>über 10 Mio. €</td><td>über 10 Mio. €</td>"
        "<td>Anlage 1 oder 2 BSIG</td></tr>\n"
        "</tbody>\n</table>\n</div>\n\n"
        "Kleinere Einrichtungen außerhalb kritischer Sektoren fallen in der "
        "Regel nicht darunter. Diese Kriterien ersetzen keine "
        "Schutzbedarfsfeststellung — sie helfen nur bei der ersten "
        "Einordnung mit den eigenen Zahlen deiner Einrichtung.\n\n"
        # Ergaenzt 2026-10-14 nach Abgleich mit dem BSIG-Wortlaut und der
        # BSI-FAQ (siehe die englische Seite operating-in-germany.mdx, dort
        # dieselben Fundstellen). Vorher fehlten Konzernzaehlung,
        # Zustaendigkeit und die Ausnahmen aus § 28 Abs. 5-7 -- letztere
        # betreffen § 38 direkt, also genau die Pflicht, um die es auf dieser
        # Seite geht.
        "**Zuständigkeit.** Das BSI ist zuständig für besonders wichtige und "
        "wichtige Einrichtungen, die in Deutschland niedergelassen sind "
        "(§ 59 BSIG). Was „niedergelassen“ bedeutet, definiert das Gesetz "
        "nicht.\n\n"
        "**Zählweise im Konzern.** Beschäftigte, Umsatz und Bilanzsumme "
        "richten sich nach der EU-Empfehlung 2003/361/EG; Daten von Partner- "
        "und verbundenen Unternehmen werden hinzugerechnet, nach Auskunft des "
        "BSI auch von solchen außerhalb Deutschlands und der EU.\n\n"
        "Ausgenommen sind Einrichtungen, die bei Betrieb und Beschaffenheit "
        "ihrer IT-Systeme, -Komponenten und -Prozesse unabhängig sind "
        "(§ 28 Abs. 4 BSIG).\n\n"
        "Erfüllen Mutter und Tochter mit gemeinsamer IT gemeinsam die "
        "Schwellen, gelten nach der BSI-FAQ beide als betroffen, vorbehaltlich "
        "dieser Ausnahme.\n\n"
        "**Ausnahmen.** Die §§ 30, 31, 32, 35, 36, 38 und 39 BSIG gelten nicht "
        "für Finanzunternehmen im Sinne von Art. 2 Abs. 2 DORA und bestimmte "
        "weitere Einrichtungen (§ 28 Abs. 5–7 BSIG). Prüfe das für deine "
        "Branche.\n\n"
        "Ob deine Einrichtung betroffen ist, bewertest du selbst; das BSI "
        "teilt es nicht mit (BSI-FAQ).\n\n"
        "*Primärquellen: [§§ 28, 59 BSIG](https://www.gesetze-im-internet.de/bsig_2025/BJNR12D0B0025.html), "
        "[BSI NIS-2-FAQ](https://www.bsi.bund.de/DE/Themen/Regulierte-Wirtschaft/NIS-2-regulierte-Unternehmen/NIS-2-FAQ/NIS-2-FAQ-allgemein/FAQ-zu-NIS-2.html).*\n\n",
        "## Was schreibt das Gesetz meiner Geschäftsleitung vor? {#was-schreibt-das-gesetz-vor}\n\n"
        "Nach § 38 BSIG muss die Geschäftsleitung besonders wichtiger und "
        "wichtiger Einrichtungen die Risikomanagementmaßnahmen (§ 30 BSIG) "
        "**umsetzen und ihre Umsetzung überwachen** — und **regelmäßig an "
        "Schulungen** zu IT-Sicherheits-Risikomanagement teilnehmen. Diese "
        "Schulungspflicht ist konkret und wenig bekannt.\n\n"
        "*Primärquelle: [§ 38 BSIG](https://www.gesetze-im-internet.de/bsig_2025/BJNR12D0B0025.html).*\n\n",
        "## Wie sieht die Haftung konkret aus? {#haftung}\n\n"
        "§ 38 Abs. 2 BSIG verweist auf das jeweils geltende Gesellschaftsrecht: "
        "Haftung bei Pflichtverletzung ist zunächst **Innenhaftung gegenüber "
        "der eigenen Einrichtung**, nicht automatisch gegenüber Dritten. Für "
        "die GmbH gilt § 43 GmbHG (\"Sorgfalt eines ordentlichen "
        "Geschäftsmannes\", gesamtschuldnerische Haftung, Verjährung 5 "
        "Jahre), für die AG § 93 AktG.\n\n"
        "Nach § 93 AktG liegt keine Pflichtverletzung vor, "
        "wenn das Vorstandsmitglied \"bei einer unternehmerischen Entscheidung "
        "vernünftigerweise annehmen durfte, auf der Grundlage angemessener "
        "Information zum Wohle der Gesellschaft zu handeln\" (Business "
        "Judgment Rule, Abs. 1 Satz 2).\n\n"
        "Bei Streit über die Sorgfalt trifft die Vorstandsmitglieder die "
        "Beweislast (§ 93 Abs. 2 Satz 2 AktG), eine nachvollziehbare "
        "Dokumentation ist deshalb praktisch wichtig.\n\n"
        "Ob die Business Judgment Rule auch ein Absehen von einer gesetzlichen "
        "Pflicht wie § 38 BSIG deckt, sagt der Gesetzestext nicht; das ist eine "
        "Auslegungsfrage für die Rechtsberatung.\n\n"
        "Ein anerkannter, öffentlich nachvollziehbarer "
        "Katalog wie Grundschutz++ kann helfen, die Auswahl und Umsetzung von "
        "Maßnahmen zu begründen, ist aber keine Garantie gegen Haftung.\n\n"
        "*Primärquellen: [§ 43 GmbHG](https://www.gesetze-im-internet.de/gmbhg/__43.html), "
        "[§ 93 AktG](https://www.gesetze-im-internet.de/aktg/__93.html).*\n\n",
        render_aufwand_section(aufwand),
        "## Sinnvolle Kennzahlen\n\n"
        "Diese Seite berechnet keinen Umsetzungsstatus für deine Organisation "
        "— dafür bräuchte es eine tatsächliche Bestandsaufnahme, keine "
        "statische Katalogseite. Als Rahmen für die eigene Berichterstattung "
        "eignen sich üblicherweise:\n\n"
        "- Anteil umgesetzter MUSS-Anforderungen (Zähler/Nenner wie oben, "
        "aber mit dem tatsächlichen Stand deiner Organisation)\n"
        "- Anzahl offener SOLLTE-Empfehlungen mit dokumentierter Begründung, "
        "falls nicht umgesetzt\n"
        "- Alter der letzten Schutzbedarfsfeststellung bzw. Risikobewertung\n"
        "- Datum der letzten Schulungsteilnahme der Geschäftsleitung (§ 38 "
        "Abs. 3 BSIG)\n\n",
        # Ein Filter nach Sicherheitsstufe stand hier, solange es MUSS in beiden
        # Stufen geben konnte. Im Katalog ist jede MUSS-Anforderung normal-SdT:
        # "Standard" filterte nichts, "erhoeht" blendete die ganze Seite aus.
        f"**Standard-Sicherheitsstufe** (Stand der Technik) — der Basisschutz, der "
        f"unabhängig vom individuellen Schutzbedarf für praktisch jede Einrichtung gilt. "
        f"{muss_normal_sdt} von {total_muss} MUSS-Anforderungen im Katalog haben diese Stufe.\n\n",
        "## Die MUSS-Anforderungen nach Bereich\n\n",
        *sections,
    ]
    ROLLEN_OUT_DIR.mkdir(parents=True, exist_ok=True)
    (ROLLEN_OUT_DIR / "geschaeftsfuehrung.mdx").write_text("".join(lines))


# Reihenfolge des tatsächlichen PDCA-Ablaufs -- weicht von der Katalog-Reihenfolge ab (dort
# steht VRB vor PERF), siehe PdcaCycle.astro. Grafik und Liste auf rollen/isb.mdx nehmen
# dieselbe, damit "dieselben sechs Praktiken als Liste" auch dieselbe Reihenfolge heißt.
PDCA_SEQUENCE = ["GC", "STM", "UMS", "PERF", "VRB"]


def render_pdca_cycle_prop(management, groups_by_id):
    by_id = {gid: (title, slug) for gid, title, slug, _ in management}

    def node(gid):
        title, slug = by_id[gid]
        count = len(list(collect_controls(groups_by_id[gid])))
        return f"{{ id: {jsx_string(gid)}, title: {jsx_string(title)}, slug: {jsx_string(slug)}, count: {count} }}"

    nodes = "[" + ", ".join(node(gid) for gid in PDCA_SEQUENCE) + "]"
    # In der Mitte das Risikomanagement: bis 2026-12-17 die eine Praktik RISK, seitdem die Praktiken mit Schwerpunkt
    # "Risiko" (praktiken_einordnung stellt sicher, dass es eins von beiden gibt). Eine Praktik bleibt ein Objekt,
    # wie bisher; mehrere werden eine Liste.
    mitte = [gid for gid, _, _, _ in management if gid not in PDCA_SEQUENCE]
    risk = node(mitte[0]) if len(mitte) == 1 else "[" + ", ".join(node(gid) for gid in mitte) + "]"
    return nodes, risk


def render_isb_page(management, groups_by_id):
    entries = []
    # Erst der PDCA-Zyklus in seiner Reihenfolge, dann das Risikomanagement in der Reihenfolge des BSI.
    reihenfolge = PDCA_SEQUENCE + [gid for gid, _, _, _ in management if gid not in PDCA_SEQUENCE]
    for gid, title, slug, summary in sorted(management, key=lambda m: reihenfolge.index(m[0])):
        count = len(list(collect_controls(groups_by_id[gid])))
        entries.append((gid, title, slug, f"{summary} ({count} Anforderungen)"))

    nodes_prop, risk_prop = render_pdca_cycle_prop(management, groups_by_id)

    lines = [
        "---\n"
        + "title: "
        + yaml_quote("Für ISB")
        + "\n"
        + "description: "
        + yaml_quote(
            "Der BSI-OSCAL-Katalog als PDCA-Zyklus für den ISB-Alltag: Vorgänger-Mapping zum alten Kompendium, Basisgefährdungen direkt am Text, Status und Zeitplan."
        )
        + "\n---\n\n",
        PDCA_CYCLE_IMPORT,
        "\n",
        pagefind_section("Rolle"),
        "Der BSI-OSCAL-Katalog (`Grundschutz++-resolved_catalog.json`, CC "
        "BY-SA 4.0, BSI-Bund) ist für Maschinen geschrieben – SSP-Generierung, "
        "Tooling, Validierung. OSCAL selbst stammt von NIST, nicht vom BSI: "
        "ein bereits etablierter, international genutzter Standard, den das "
        "BSI bewusst übernommen hat, statt eine eigene Lösung zu bauen.\n\n"
        "Diese Seite übersetzt denselben Katalog in etwas, das man als ISB im "
        "Tagesgeschäft tatsächlich liest — das Managementsystem als "
        "PDCA-Zyklus, mit Risikomanagement als durchgehendem Begleiter statt "
        "eigener Phase.\n\n",
        "## Der PDCA-Zyklus\n\n",
        f"<PdcaCycle nodes={{{nodes_prop}}} risk={{{risk_prop}}} />\n\n",
        render_index_section(
            f"Die {zahlwort(len(management))} Praktiken im Detail",
            f"Dieselben {zahlwort(len(management))} Praktiken als Liste, falls dir das lieber ist als der Kreis oben.",
            entries,
        ),
        "## Werkzeuge für den Alltag {#werkzeuge-fuer-den-alltag}\n\n"
        "- **[Export für Excel](/export/)** — alle Anforderungen oder deine "
        "Auswahl als Excel-Datei, mit Spalten für Status, Verantwortliche und "
        "Frist und einer Übersicht der Dokumente, die der Katalog nennt.\n"
        "- **[Dokumente im Katalog](/dokumente/)** — welche Dokumenttypen der "
        "Katalog nennt, mit der Beschreibung des BSI und den Anforderungen dahinter.\n"
        "- **[Anforderungen nach Zielobjektkategorie](/zielobjekte/)** — je "
        "Kategorie, was gilt: direkt und von übergeordneten Kategorien geerbt, "
        "dazu die Dokumente, die diese Anforderungen nennen.\n"
        "- **[Vergleich: Altes Kompendium ↔ Grundschutz++](/vergleich/)** — "
        "jede Zuordnung zwischen alter und neuer Anforderung, mit "
        f"Beziehungstyp ({'/'.join(RELATIONSHIP_LABELS.values())}) und "
        "echten Links zu den Baustein-PDFs des BSI.\n"
        "- **Basisgefährdungen direkt am Control** — jede Anforderung zeigt "
        f"die zugeordneten elementaren Gefährdungen (BSI, {len(load_basethreat_definitions())} Stück) als "
        "hoverbare Pille, ohne extra Nachschlagen in `basethreats.csv`.\n"
        "- **[Status & Zeitplan](/grundschutzpp/zeitplan/)** — Meilensteinplan "
        "des BSI, Übergangszeit, Zertifizierung.\n"
        f"- **[Schulungskonzept des BSI]({BSI_SCHULUNG_URL})** — Schulungskonzept, "
        "Curriculum und Prüfungsbedingungen für den GS++-Praktiker und den "
        "GS++-Berater, beim BSI (nicht auf dieser Seite).\n"
        "- **[Änderungen am Katalog](/aenderungen/)** — was das BSI zwischen "
        "zwei veröffentlichten Ständen an den Anforderungen geändert hat, mit "
        "altem und neuem Wortlaut.\n\n"
        "Diese Seite ist kein offizielles BSI-Angebot.\n",
    ]
    ROLLEN_OUT_DIR.mkdir(parents=True, exist_ok=True)
    (ROLLEN_OUT_DIR / "isb.mdx").write_text("".join(lines))


# Schwerpunkt "Technisch" und "Organisatorisch" in practices.csv des BSI, in dessen Reihenfolge ("Nummerierung").
# main() fuellt beide Listen (praktiken_einordnung). Bis 2026-12-18 standen sie hier von Hand und wichen ab: ASST,
# TEST und NOT standen unter technisch, das BSI fuehrt sie als organisatorisch.
DEV_TECHNICAL_GROUPS = []
DEV_ORG_GROUPS = []
# Schwerpunkt "Risiko" (seit 2026-12-18), in der Reihenfolge des BSI. main() fuellt die Liste.
RISIKO_GROUPS = []

# Schwerpunkte, fuer die die Seiten einen Platz haben. Ein neuer Schwerpunkt des BSI braucht eine redaktionelle
# Entscheidung (Rollenseiten, ISB-Seite, Sidebar), deshalb bricht der Lauf ab, statt ihn still irgendwo einzusortieren.
SCHWERPUNKT_PLATZ = {
    "Methodik": "management",
    # Seit 2026-12-18: das Risikomanagement (vorher RISK unter Methodik) in eigenen Praktiken (RRM, RBU, RBT, RUDK).
    # Eigener Abschnitt neben dem Managementsystem; auf der ISB-Seite in der Mitte des PDCA-Zyklus.
    "Risiko": "risiko",
    "Technisch": "technisch",
    "Organisatorisch": "organisatorisch",
}


PRAKTIKEN_SPALTEN = ("Kürzel", "Schwerpunkt", "Nummerierung")


def load_practices():
    """[(Kuerzel, Schwerpunkt, Nummerierung)] aus practices.csv des BSI, in der Reihenfolge der Datei. Fehlt eine
    Spalte oder ein Feld, bricht der Lauf mit einer Meldung ab statt mit einem KeyError."""
    with PRACTICES_FILE.open(newline="", encoding="utf-8-sig") as f:
        leser = csv.DictReader(f)
        spalten = [str(x).strip() for x in (leser.fieldnames or [])]
        fehlen = [x for x in PRAKTIKEN_SPALTEN if x not in spalten]
        if fehlen:
            raise SystemExit(f"{PRACTICES_FILE.name}: Spalten fehlen: {fehlen} (vorhanden: {spalten})")
        leser.fieldnames = spalten
        zeilen = []
        for nr, r in enumerate(leser, start=2):
            werte = [r.get(x) for x in PRAKTIKEN_SPALTEN]
            if any(w is None for w in werte):
                raise SystemExit(f"{PRACTICES_FILE.name}, Zeile {nr}: zu wenige Felder")
            zeilen.append(tuple(w.strip() for w in werte))
        return zeilen


def praktiken_einordnung(zeilen, katalog_ids):
    """Ordnet die Praktiken des Katalogs nach dem Schwerpunkt, den das BSI ihnen in practices.csv gibt.

    zeilen: [(Kuerzel, Schwerpunkt, Nummerierung)], katalog_ids: die Praktiken des Katalogs.
    Rueckgabe: (methodik, risiko, technisch, organisatorisch, probleme); die Listen in der Reihenfolge der Nummerierung,
    nur Praktiken, die im Katalog stehen (die Tabelle nennt auch angekuendigte). Probleme statt Raten: eine Praktik
    ohne Zeile, eine doppelte Zeile, eine Nummer, die keine Zahl ist, ein Schwerpunkt ohne Platz auf den Seiten."""
    probleme, je = [], {}
    for kuerzel, schwerpunkt, nummer in zeilen:
        if kuerzel in je:
            probleme.append(f"practices.csv nennt {kuerzel} zweimal")
        if not nummer.isdigit():
            probleme.append(f"practices.csv: Nummerierung von {kuerzel} ist keine Zahl ({nummer!r})")
            nummer = "0"
        je[kuerzel] = (schwerpunkt, int(nummer))
    nummern = [je[k][1] for k in katalog_ids if k in je]
    doppelte_nummern = sorted({n for n in nummern if nummern.count(n) > 1})
    if doppelte_nummern:
        # Die Seite nennt die Reihenfolge die des BSI; bei gleicher Nummer gaebe es keine.
        probleme.append(f"practices.csv: Nummerierung mehrfach vergeben: {doppelte_nummern}")
    fehlt = sorted(set(katalog_ids) - set(je))
    if fehlt:
        probleme.append(f"im Katalog, aber nicht in practices.csv: {fehlt}")
    ohne_platz = sorted(f"{k} ({je[k][0]})" for k in katalog_ids if k in je and je[k][0] not in SCHWERPUNKT_PLATZ)
    if ohne_platz:
        probleme.append(
            f"Schwerpunkt ohne Platz auf den Seiten: {ohne_platz}. Entscheiden, wo er auf den Rollenseiten, der "
            "ISB-Seite und in der Sidebar (astro.config.mjs, mit englischer Uebersetzung) steht, dann SCHWERPUNKT_PLATZ "
            "erweitern"
        )
    im_katalog = sorted((je[k][1], k) for k in katalog_ids if k in je)
    nach = {platz: [k for _, k in im_katalog if SCHWERPUNKT_PLATZ.get(je[k][0]) == platz] for platz in set(SCHWERPUNKT_PLATZ.values())}
    methodik = set(nach["management"])
    # Die ISB-Seite zeigt den PDCA-Zyklus und in seiner Mitte das Risikomanagement: bis 2026-12-17 die Methodik-
    # Praktik RISK, seitdem die Praktiken mit Schwerpunkt "Risiko". Jede andere Methodik-Praktik haette keinen Platz.
    if not ohne_platz and not fehlt:
        if not set(PDCA_SEQUENCE) <= methodik or not methodik - set(PDCA_SEQUENCE) <= {"RISK"}:
            probleme.append(f"Methodik laut BSI {sorted(methodik)}, die ISB-Seite erwartet PDCA_SEQUENCE (+ RISK)")
        elif not (methodik - set(PDCA_SEQUENCE)) and not nach["risiko"]:
            probleme.append("kein Risikomanagement: weder RISK unter Methodik noch eine Praktik mit Schwerpunkt Risiko")
    return methodik, nach["risiko"], nach["technisch"], nach["organisatorisch"], probleme


def check_gruppenlisten(catalog):
    """Fuellt MANAGEMENT_CYCLE_IDS, RISIKO_GROUPS, DEV_TECHNICAL_GROUPS und DEV_ORG_GROUPS aus practices.csv des BSI
    oder bricht ab."""
    methodik, risiko, technisch, organisatorisch, probleme = praktiken_einordnung(
        load_practices(), [g["id"] for g in catalog["groups"]]
    )
    if probleme:
        raise SystemExit("Praktiken im Katalog passen nicht zur Tabelle der Praktiken des BSI:\n  - " + "\n  - ".join(probleme))
    MANAGEMENT_CYCLE_IDS.clear()
    MANAGEMENT_CYCLE_IDS.update(methodik)
    DEV_TECHNICAL_GROUPS[:] = technisch
    DEV_ORG_GROUPS[:] = organisatorisch
    RISIKO_GROUPS[:] = risiko


ASTRO_CONFIG = Path(__file__).resolve().parent.parent / "astro.config.mjs"
# Label und Slug desselben Eintrags: kein weiteres "label:" dazwischen, sonst paarte das Muster bei zwei
# Eintraegen in einer Zeile das erste Label mit dem zweiten Slug.
SIDEBAR_EINTRAG = re.compile(r"label: '([^']*)'(?:(?!label: )[^\n])*?slug: 'grundschutzpp/([a-z]+)'")


def sidebar_probleme(config_text, gruppen):
    """Abweichungen zwischen der Sidebar in astro.config.mjs und den Praktiken im Katalog.

    Die Sidebar ist von Hand gepflegt (mit englischen Uebersetzungen), die Praktik-Seiten erzeugt der
    Generator. Eine neue Praktik bekaeme eine Seite, stuende aber nicht in der Sidebar; ein geaenderter
    Titel bliebe dort alt stehen. gruppen: [(id, titel)] aus dem Katalog.
    """
    abschnitte = {}
    # "Risikomanagement" gibt es seit dem BSI-Stand vom 2026-12-18 (Schwerpunkt "Risiko"); vorher stand RISK im
    # Managementsystem. Der Abschnitt ist Pflicht, wenn der Katalog Praktiken mit diesem Schwerpunkt hat, und
    # verboten, wenn nicht.
    for name in ("Managementsystem", "Risikomanagement", "Themenfelder"):
        start = config_text.find(f"label: '{name}'")
        if start < 0:
            if name == "Risikomanagement" and not RISIKO_GROUPS:
                abschnitte[name] = []
                continue
            return [f"Abschnitt '{name}' nicht gefunden; Pruefung an den neuen Aufbau der Sidebar anpassen"]
        ende = config_text.find("],", start)
        abschnitte[name] = SIDEBAR_EINTRAG.findall(config_text[start:ende])
    probleme = []
    titel = dict(gruppen)
    for name, soll in (
        ("Managementsystem", {i for i in titel if i in MANAGEMENT_CYCLE_IDS}),
        ("Risikomanagement", {i for i in titel if i in RISIKO_GROUPS}),
        ("Themenfelder", {i for i in titel if i not in MANAGEMENT_CYCLE_IDS and i not in RISIKO_GROUPS}),
    ):
        ist = {slug.upper(): label for label, slug in abschnitte[name]}
        if sorted(soll - set(ist)):
            probleme.append(f"Sidebar '{name}': fehlt {sorted(soll - set(ist))}")
        if sorted(set(ist) - soll):
            probleme.append(f"Sidebar '{name}': gehoert nicht hierher {sorted(set(ist) - soll)}")
        for gid in sorted(soll & set(ist)):
            if ist[gid] != f"{gid} {titel[gid]}":
                probleme.append(f"Sidebar: '{ist[gid]}' statt '{gid} {titel[gid]}' (englische Uebersetzung mit anpassen)")
    return probleme


def check_sidebar(catalog):
    probleme = sidebar_probleme(ASTRO_CONFIG.read_text(encoding="utf-8"), [(g["id"], g["title"]) for g in catalog["groups"]])
    if probleme:
        raise SystemExit("Sidebar in astro.config.mjs passt nicht zum Katalog:\n  - " + "\n  - ".join(probleme))


# Kategorien, die Entwickelnde in Institutionen am haeufigsten betreiben, in vier Gruppen. Die Auswahl ist
# redaktionell; alle 39 Kategorien stehen auf /zielobjekte/. Die Namen muessen im Katalog vorkommen (Pruefung unten).
DEV_ZIELGRUPPEN = [
    ("Anwendungen und Dienste", ["Webanwendungen", "Webserver", "Anwendungen", "Dateiserver", "Verzeichnisdienste", "E-Mail", "Cloud-Dienste"]),
    ("Systeme und Geräte", ["IT-Systeme", "Hostsysteme", "Virtualisierungslösungen", "Mobile Endgeräte"]),
    ("Netze", ["Netze", "Interne Netzsegmente", "WLANs", "Externe Netzanschlüsse"]),
    ("Räume", ["Serverräume"]),
]


def devs_zieltabellen(catalog):
    """Je Gruppe eine Markdown-Tabelle: Kategorie mit ihrer Bedeutung darunter, Zahl der Anforderungen (direkt und geerbt, jede einmal),
    davon Standardstufe und erhoehte Stufe. Alle Zahlen aus dem Katalog; "ohne Kategorie" steht im Text darueber."""
    model, ohne, controls = zielobjekt_model(catalog)
    fehlend = [n for _, namen in DEV_ZIELGRUPPEN for n in namen if n not in model]
    if fehlend:
        raise SystemExit(f"Devs-Seite: Zielobjektkategorien nicht im Katalog: {fehlend}")
    teile = []
    for gruppe, namen in DEV_ZIELGRUPPEN:
        zeilen = [f"### {gruppe}\n\n", "| Kategorie | Anforderungen | Standardstufe | Erhöhte Stufe |\n|---|---:|---:|---:|\n"]
        for name in namen:
            ids = set(model[name]["direkt"]) | {cid for _, liste in model[name]["geerbt"] for cid in liste}
            erhoeht = sum(1 for cid in ids if prop_value(controls[cid], "sec_level") == "erhöht")
            gemeint = mdx_safe(first_sentence(TARGETS[name]["definition"])).replace("|", "\\|")
            zeilen.append(
                f'| [{name}](/zielobjekte/{tag_slug(name)}/)<br /><span class="zeile-zusatz">{gemeint}</span> | {len(ids)} | {len(ids) - erhoeht} | {erhoeht} |\n'
            )
        teile.append("".join(zeilen) + "\n")
    return "".join(teile), len(ohne)


def render_devs_page(themenfelder, groups_by_id, catalog):
    by_id = {gid: (title, slug, summary) for gid, title, slug, summary in themenfelder}

    def entries_for(group_ids):
        out = []
        for gid in group_ids:
            title, slug, summary = by_id[gid]
            count = len(list(collect_controls(groups_by_id[gid])))
            out.append((gid, title, slug, f"{summary} ({count} Anforderungen)"))
        return out

    tabellen, ohne_anzahl = devs_zieltabellen(catalog)
    lines = [
        "---\n"
        + "title: "
        + yaml_quote("Für Devs")
        + "\n"
        + "description: "
        + yaml_quote(
            "Für Entwickelnde in Institutionen, die Grundschutz++ erfüllen müssen: welche Anforderungen für dein System gelten, die Themenfelder und Werkzeuge zum Festhalten."
        )
        + "\n---\n\n",
        pagefind_section("Rolle"),
        "Diese Seite ist für dich, wenn du Systeme entwickelst oder betreibst und deine Institution Grundschutz++ erfüllen muss. "
        "Sie zeigt, welche Anforderungen dein System betreffen, welche Themenfelder du kennen solltest und wie du festhältst, "
        "was du umgesetzt hast. Wie das Anforderungspaket einer Institution entsteht, erklärt die [Methodik](/methodik/).\n\n"
        "Jede Anforderung zeigt Pflichtgrad, Sicherheitsstufe, Aufwandsschätzung und zugeordnete Basisgefährdungen direkt am Text, "
        "als Kennzeichen mit Erklärung beim Darüberfahren.\n\n"
        "## Welche Anforderungen gelten für mein System?\n\n"
        "Der Katalog ordnet die meisten Anforderungen einer Zielobjektkategorie zu, etwa Webanwendungen oder Serverräume. "
        "Such die Kategorie, die zu deinem System passt. Eine Kategorie bringt auch die Anforderungen der Kategorien über ihr mit, "
        "die Zahlen unten enthalten sie schon. Jede Anforderung zählt dabei einmal. "
        f"Dazu kommen {ohne_anzahl} Anforderungen ohne Zielobjektkategorie, die in jedes Anforderungspaket gehören, vor allem "
        "Organisation und Management. Alle 39 Kategorien stehen unter [Zielobjekte](/zielobjekte/).\n\n"
        "Die Stufe steht an jeder Anforderung. Welche Stufe für ein System gilt, hängt vom Schutzbedarf des Geschäftsprozesses ab, "
        "dem es dient; das erklärt die [Methodik](/methodik/).\n\n",
        tabellen,
        render_index_section(
            "Technische Themenfelder",
            "Das betrifft dich direkt: Architektur, Konfiguration, Code, Zugriffe, Betrieb.",
            entries_for(DEV_TECHNICAL_GROUPS),
        ),
        render_index_section(
            "Organisatorische Themenfelder",
            "Abläufe und Zuständigkeiten. Manches davon betrifft dich direkt, anderes eher indirekt "
            "(z. B. wenn ein Dienstleister Zugriff auf dein System bekommt).",
            entries_for(DEV_ORG_GROUPS),
        ),
        "Die Einteilung in technisch und organisatorisch ist die des BSI: die Spalte „Schwerpunkt“ in der "
        f"[Tabelle der Praktiken]({praktiken_quelle_url()}). Die Reihenfolge ist die des BSI.\n\n"
        "## Festhalten, was du umgesetzt hast\n\n"
        "Der Katalog nennt zu vielen Anforderungen [Dokumente](/dokumente/), in denen die Ergebnisse stehen sollen, zum Beispiel ein Betriebskonzept "
        "oder eine Konfigurationshistorie. Für den Umsetzungsstand selbst legt der Standard 300-1 in Kapitel 4.3 fest, was je Maßnahme mindestens festzuhalten ist: "
        "die Anforderung, das Datum der Umsetzung oder Überprüfung und die dokumentierende oder prüfende Person. "
        "Erfolgt die Überprüfung automatisiert, sind das eingesetzte Werkzeug, der Zeitpunkt und das Ergebnis zu dokumentieren.\n\n"
        "Eine Vorlage dafür ist der [Export](/export/): Du wählst die Anforderungen, die für dich gelten, und lädst sie als Excel-Tabelle oder CSV, "
        "mit Spalten für Umsetzungsstatus, Verantwortliche und Frist.\n\n"
        "## Werkzeuge\n\n"
        "Alles, was dir hilft, die Anforderungen zu finden, zu verfolgen und in eigene Programme zu holen:\n\n"
        "- **[Suche im Katalog](/suche/):** jede Anforderung einzeln, mit Filtern nach Pflichtgrad, Praktik, Zielobjekt und Dokument.\n"
        "- **[Export](/export/):** Anforderungen als Excel, CSV oder Checkliste für Tickets und Wikis.\n"
        "- **Kurzlinks:** `grundschutz-docs.de/` plus ID führt direkt zur Anforderung, gedacht für Tickets und Wikis. Schreib Titel und Katalogstand dazu: "
        "Das BSI hat IDs schon neu vergeben.\n"
        "- **[Änderungsprotokoll](/aenderungen/) und [ID-Check](/id-check/):** was das BSI zwischen zwei Ständen geändert hat, auch als Feed. Im ID-Check fügst du die IDs ein, "
        "die du verfolgst, und siehst, welche sich seit einem Datum geändert haben.\n"
        "- **[Geprüfte Daten (catalog)](/daten/catalog/) und [Daten für Sprachmodelle](/daten/rag/):** der Katalog für eigene Programme. "
        "Verknüpfe Anforderungen über die UUID, nicht über die ID: IDs hat das BSI schon neu vergeben "
        "([Befund](/befunde/vergleich-falsche-ziele-nach-neuvergabe/)).\n\n"
        "Ein Beispiel mit der Tabellen-Datei zum aktuellen Stand und `jq`: alle Anforderungen der Standardstufe für Webanwendungen, "
        "direkt zugeordnet oder geerbt.\n\n"
        "```sh\n"
        "jq -r '.anforderungen[]\n"
        "  | select(.stufe == \"Standard-Sicherheitsstufe\" and ((.zielobjekte + .unterkategorien) | index(\"Webanwendungen\")))\n"
        "  | \"\\(.id)\\t\\(.pflichtgrad)\\t\\(.titel)\"' grundschutzpp-katalog.json\n"
        "```\n\n"
        "Die Datei und ihre Felder beschreibt die Seite [Daten](/daten/).\n",
    ]
    ROLLEN_OUT_DIR.mkdir(parents=True, exist_ok=True)
    (ROLLEN_OUT_DIR / "devs.mdx").write_text("".join(lines))


# Angaben der BSI-Mapping-Datei zu sich selbst, von main() gefuellt
# (read_mapping_info). Die Vergleichsseiten legen offen, dass das BSI die Datei
# als Entwurf kennzeichnet -- der Hinweis entfaellt von selbst, sobald dort
# kein "draft" mehr steht.
MAPPING_INFO = {"draft": False, "merkmal": "", "stand": "", "teil": False, "defaulted": set(), "defaulted_types": set()}


def de_date(iso):
    """"2026-07-21" -> "21.07.2026"; unveraendert, wenn es kein ISO-Datum ist."""
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", iso or "")
    return f"{m.group(3)}.{m.group(2)}.{m.group(1)}" if m else (iso or "")


def read_mapping_info(mapping_data):
    """Status, Stand und als Standardwert markierte Zuordnungen der Mapping-Datei.

    Quelle: provenance.status bzw. status je Gruppe ("draft") oder die
    Metadaten-Eigenschaft review-status (seit gsmap-oscal-export-v2), metadata.
    last-modified, und die Eigenschaft relationship_defaulted je Zuordnung (in
    v1 vorhanden, in v2 nicht mehr).
    Wie das BSI die Eigenschaft meint, steht im Repo nirgends; die Seiten
    sagen das und nennen nur, was in der Datei steht.
    """
    coll = mapping_data["mapping-collection"]
    status = {g.get("status") for g in coll.get("mappings", [])}
    status.add((coll.get("provenance") or {}).get("status"))
    review = any(
        p.get("name") == "review-status" and p.get("value") == "draft"
        for p in (coll.get("metadata") or {}).get("props", [])
    )
    defaulted, types = set(), set()
    for group in coll.get("mappings", []):
        for m in group.get("maps", []):
            if any(p.get("name") == "relationship_defaulted" and p.get("value") == "true" for p in m.get("props", [])):
                src = m["sources"][0]["id-ref"]
                tgt = m["targets"][0]["id-ref"]
                defaulted.add((src, tgt))
                types.add(m.get("relationship"))
    MAPPING_INFO.update(
        draft="draft" in status or review,
        # Was auf /vergleich/ als Beleg zitiert wird.
        merkmal="status: draft" if "draft" in status else "review-status: draft",
        teil=((coll.get("metadata") or {}).get("title") or "").startswith("Teilmapping"),
        stand=de_date(((coll.get("metadata") or {}).get("last-modified") or "")[:10]),
        defaulted=defaulted,
        defaulted_types=types,
    )


def build_all_mappings(mapping_data):
    mappings = []
    for group in mapping_data["mapping-collection"]["mappings"]:
        for m in group.get("maps", []):
            rel = m.get("relationship")
            sources = m.get("sources", [])
            targets = m.get("targets", [])
            if not sources or not targets or not rel:
                continue
            old_id = sources[0].get("id-ref")
            new_id = targets[0].get("id-ref")
            if not old_id or not new_id:
                continue
            mappings.append((old_id, rel, new_id))
    return mappings


def group_mappings_by_baustein(all_mappings):
    """Zuordnungen nach altem Baustein buendeln — die Einheit, in der Leute suchen.

    Wer migriert, fragt "was wird aus OPS.1.1.5", nicht "was gehoert alles
    zu DET". Deshalb ist der alte Baustein die Seiteneinheit, nicht die
    neue Praktik.
    """
    by_baustein = {}
    for old_id, rel, new_id in all_mappings:
        baustein_id = baustein_id_from_itgs_id(old_id)
        if not baustein_id:
            continue
        by_baustein.setdefault(baustein_id, []).append((old_id, rel, new_id))
    return by_baustein


# IT-Grundschutz-Kompendium Edition 2023: gueltige (nicht entfallene) Anforderungen und ihre
# Teilanforderungen. Am 2026-12-10 gegen die XML-Datei des BSI gezaehlt: je Anforderung stimmte die Zahl
# der "-UA"-IDs mit der Zahl der Modalverben ueberein (nicht der Saetze; ein Satz kann zwei enthalten).
# OPS.2.3.A22 steht dort mit Tippfehler als "OPS.2.3A22". Die Edition ist abgeschlossen; weicht die
# Mapping-Datei ab, ist etwas passiert, das jemand ansehen muss.
KOMPENDIUM_ANFORDERUNGEN = 1835
KOMPENDIUM_TEILANFORDERUNGEN = 6642
TEILANFORDERUNG_RE = re.compile(r"([A-Z]+(?:\.\d+)+\.A\d+)-(UA\.\d+)")
# Woertlich aus metadata.remarks der Mapping-Datei. Die Seiten zitieren den Satz.
MAPPING_SCHWERPUNKT = (
    "legt diese erste Version einen gezielten Schwerpunkt auf fünf zentrale Praktiken: "
    "Architektur, Detektion, Konfiguration, sowie Änderungen und Tests"
)
# Von main() gefuellt (read_mapping_luecken): alle und die nicht zugeordneten Teilanforderungen je Baustein.
LUECKEN = {"alle": {}, "ohne": {}, "schwerpunkt": False}


def read_mapping_luecken(mapping_data):
    """Teilanforderungen ohne Ziel, aus den source-gap-summary-Listen der Mapping-Datei.

    Die Datei hat je Zielkatalog eine Zuordnungsgruppe mit eigener Lueckenliste. Ohne Ziel ist nur,
    was in keiner Gruppe zugeordnet ist, also in jeder Lueckenliste steht. Bricht ab, wenn die Listen
    den Zuordnungen widersprechen.
    """
    coll = mapping_data["mapping-collection"]
    universen, luecken, zugeordnet = [], [], set()
    for group in coll["mappings"]:
        quellen = {s["id-ref"] for m in group.get("maps", []) for s in m.get("sources", [])}
        gap = {
            i
            for block in group["source-gap-summary"]["unmapped-controls"]
            for i in block["with-ids"]
        }
        if quellen & gap:
            raise SystemExit(
                f"Mapping: zugeordnet und zugleich als Luecke genannt: {sorted(quellen & gap)[:5]}"
            )
        universen.append(quellen | gap)
        luecken.append(gap)
        zugeordnet |= quellen
    ohne = set.intersection(*luecken)
    alle = ohne | zugeordnet
    # Kann bei richtigem Code nicht eintreten; faengt eine falsche Verknuepfung der Listen oben ab.
    if ohne & zugeordnet:
        raise SystemExit(f"Mapping: als ohne Ziel gezaehlt, aber zugeordnet: {sorted(ohne & zugeordnet)[:5]}")
    if any(u != alle for u in universen):
        raise SystemExit("Mapping: die Gruppen beschreiben verschiedene Mengen von Teilanforderungen")
    treffer = {i: TEILANFORDERUNG_RE.fullmatch(i) for i in alle}
    if not all(treffer.values()):
        raise SystemExit(f"Mapping: unerwartete IDs: {sorted(i for i, t in treffer.items() if not t)[:5]}")
    anforderungen = {t.group(1) for t in treffer.values()}
    if (len(anforderungen), len(alle)) != (KOMPENDIUM_ANFORDERUNGEN, KOMPENDIUM_TEILANFORDERUNGEN):
        raise SystemExit(
            f"Mapping: {len(anforderungen)} Anforderungen / {len(alle)} Teilanforderungen, im Kompendium "
            f"2023 sind es {KOMPENDIUM_ANFORDERUNGEN} / {KOMPENDIUM_TEILANFORDERUNGEN}"
        )
    je_baustein = {"alle": {}, "ohne": {}}
    for key, menge in (("alle", alle), ("ohne", ohne)):
        for i in menge:
            je_baustein[key].setdefault(baustein_id_from_itgs_id(i), set()).add(i)
    remarks = " ".join(((coll.get("metadata") or {}).get("remarks") or "").split())
    LUECKEN.update(je_baustein, schwerpunkt=MAPPING_SCHWERPUNKT in remarks)


def anforderung_von(teil_id):
    return TEILANFORDERUNG_RE.fullmatch(teil_id).group(1)


def schwerpunkt_satz():
    """Nur solange der Satz noch in der Datei steht."""
    if not LUECKEN["schwerpunkt"]:
        return ""
    return f" In der Datei schreibt das BSI dazu: „… {MAPPING_SCHWERPUNKT}“."


def render_ohne_ziel(baustein_id):
    """Abschnitt unter der Tabelle: die Teilanforderungen, fuer die die Datei kein Ziel nennt."""
    alle = LUECKEN["alle"].get(baustein_id, set())
    ohne = LUECKEN["ohne"].get(baustein_id, set())
    if not ohne:
        return ""
    je_anforderung = {}
    for i in alle:
        je_anforderung.setdefault(anforderung_von(i), [0, []])[0] += 1
    for i in sorted(ohne, key=natural_id_key):
        je_anforderung[anforderung_von(i)][1].append(i.rsplit("-", 1)[1])
    lines = [
        f"## Im BSI-Mapping ohne Ziel {heading_anchor('ohne-ziel')}\n",
        "\n",
        f"Für {len(ohne)} der {len(alle)} Teilanforderungen dieses Bausteins nennt die Mapping-Datei "
        "kein Ziel. Das heißt nicht, dass sie entfallen oder im neuen Katalog keine Entsprechung haben, "
        f"sondern nur, dass die Datei keine nennt.{schwerpunkt_satz()}\n",
        "\n",
        '<div class="vergleich-section not-content">\n',
        '<div class="table-scroll" tabindex="0">\n',
        '<table class="vergleich-table">\n',
        "<thead><tr><th>Alte Anforderung</th><th>Ohne Ziel</th><th>Teilanforderungen</th></tr></thead>\n",
        "<tbody>\n",
    ]
    for anforderung in sorted(je_anforderung, key=natural_id_key):
        gesamt, teile = je_anforderung[anforderung]
        if not teile:
            continue
        anteil = f"alle {gesamt}" if len(teile) == gesamt and gesamt > 1 else f"{len(teile)} von {gesamt}"
        # <th> statt <td> am Zeilenanfang: check_invariants zaehlt "<tr><td>" als Zuordnungszeile.
        lines.append(
            f'<tr><th scope="row"><span class="old-id">{anforderung}</span></th>'
            f"<td>{anteil}</td><td>{', '.join(teile)}</td></tr>\n"
        )
    lines += ["</tbody>\n", "</table>\n", "</div>\n", "</div>\n", "\n"]
    return "".join(lines)


def render_baustein_summary(entries, group_titles):
    """Zusammenfassung aus den Mapping-Daten -- Zahlen, kein Fremdtext.

    Die Baustein-Seiten bestanden vorher nur aus Einleitung + Tabelle und
    waren bei 95 Seiten nach identischem Muster dünn. Die Zusammenfassung
    beantwortet in Klartext, was die Tabelle zeigt: wie viel des alten
    Bausteins direkt weiterlebt und in welchen Themenfeldern es landet.
    Nur Zahlen und Titel aus dem neuen Katalog (ADR-0005: kein alter Volltext).
    """
    def pl(n, sing, plur):
        return f"{n} {sing if n == 1 else plur}"

    rel_counts = {}
    for _, rel, _ in entries:
        rel_counts[rel] = rel_counts.get(rel, 0) + 1
    # Die Zaehlung ist je Zuordnung (eine alte Anforderung kann mehrere neue
    # haben und umgekehrt) -- die Saetze duerfen deshalb nicht so tun, als
    # waeren es Anforderungen.
    rel_phrases = {
        "equal-to": "identisch",
        "equivalent-to": "inhaltlich gleichwertig",
        "subset-of": "alte Teilanforderung ist Teilbereich der neuen",
        "superset-of": "alte Teilanforderung umfasst mehr als die neue",
        "intersects-with": "teilweise Überschneidung",
    }
    parts = [f"{rel_phrases[rel]}: {rel_counts[rel]}" for rel in RELATIONSHIP_LABELS if rel in rel_counts]
    new_ids = {new_id for _, _, new_id in entries}
    per_field = {}
    for new_id in new_ids:
        field = praktik_von(new_id)
        per_field[field] = per_field.get(field, 0) + 1
    fields = ", ".join(
        f"[{fid} {group_titles[fid]}](/grundschutzpp/{fid.lower()}/) ({n})"
        if fid in group_titles
        else f"{fid} ({n})"
        for fid, n in sorted(per_field.items(), key=lambda kv: (-kv[1], kv[0]))
    )
    return (
        f"Das Mapping enthält {pl(len(entries), 'Zuordnung', 'Zuordnungen')} "
        "(eine alte Teilanforderung kann mehreren neuen Anforderungen entsprechen und umgekehrt). "
        f"Nach Beziehungstyp: {'; '.join(parts)}. "
        f"Die neuen Anforderungen liegen in diesen Themenfeldern (Anzahl in Klammern): {fields}.\n"
    )


def render_baustein_siblings(baustein_id, by_baustein, baustein_links):
    """Weitere Bausteine derselben Kompendium-Schicht -- interne Verlinkung."""
    layer_id = baustein_id.split(".")[0]
    siblings = sorted(b for b in by_baustein if b.split(".")[0] == layer_id and b != baustein_id)
    if not siblings:
        return ""
    layer_name = KOMPENDIUM_LAYERS.get(layer_id, layer_id)
    items = [
        f"- [{b} {baustein_title(b, baustein_links.get(b))}](/vergleich/{baustein_slug(b)}/)\n"
        for b in siblings
    ]
    return f"## Weitere Bausteine der Schicht {layer_id} {layer_name}\n\n" + "".join(items)


def baustein_search_title(full_name):
    return f"{full_name}: Nachfolge in Grundschutz++"


def baustein_wo(entries, group_titles, links):
    """Wohin ein Baustein im neuen Katalog gegangen ist, als Satzteil. Gleiche Worte im ersten
    Absatz der Seite (mit Links) und in der Beschreibung fuer die Suche (ohne)."""
    new_ids = {new for _, _, new in entries}
    per_field = {}
    for new_id in new_ids:
        field = praktik_von(new_id)
        per_field[field] = per_field.get(field, 0) + 1
    ranked = sorted(per_field.items(), key=lambda kv: (-kv[1], kv[0]))

    def field_name(fid):
        if fid in group_titles:
            return f"[{fid} {group_titles[fid]}](/grundschutzpp/{fid.lower()}/)" if links else f"{fid} {group_titles[fid]}"
        return fid

    top_id, top_n = ranked[0]
    if len(ranked) == 1:
        return f"im Themenfeld {field_name(top_id)}"
    if top_n * 2 > len(new_ids):
        return f"die meisten davon in {field_name(top_id)} ({top_n})"
    return f"verteilt auf {len(ranked)} Themenfelder, am häufigsten {field_name(top_id)} ({top_n})"


DESCRIPTION_MAX = 160  # Google schneidet Snippets darueber ab; die Antwort steht vorn, der Rest ist Zugabe


def baustein_description(full_name, entries, group_titles):
    """Beschreibung fuer die Suche. Wer "ops.1.1.5" eintippt, sucht den alten Baustein und will wissen,
    was an seine Stelle getreten ist: "Nachfolger von ...". Gezaehlt werden eindeutige neue IDs, wie im
    ersten Absatz der Seite (baustein_lead), nicht die Zuordnungspaare.

    Passt der Satz nicht in DESCRIPTION_MAX, wird in dieser Reihenfolge gekuerzt: erst der Schlusssatz,
    dann der Name (nur die ID bleibt; sie wird gesucht, der Name steht im Titel). Der Name geht zuletzt,
    weil er ein Suchwort ist ("Protokollierung")."""
    n = len({new for _, _, new in entries})
    noun = "Grundschutz++-Anforderung" if n == 1 else "Grundschutz++-Anforderungen"
    wo = baustein_wo(entries, group_titles, links=False)
    baustein_id = full_name.split(" ", 1)[0]

    def satz(name, schluss):
        return f"Nachfolger von {name}: {n} {noun}, {wo}. {schluss}"

    lang, kurz = "Nach dem BSI-Mapping, mit Beziehungstyp.", "Nach dem BSI-Mapping."
    kandidaten = [satz(name, schluss) for name in (full_name, baustein_id) for schluss in (lang, kurz)]
    return next((k for k in kandidaten if len(k) <= DESCRIPTION_MAX), kandidaten[-1])


def baustein_lead(full_name, baustein_id, layer, entries, group_titles):
    """Erster Absatz einer Baustein-Seite: die Antwort auf "wo steht das jetzt?".

    Wer ueber eine Suche nach der alten ID kommt, will zuerst das Ergebnis
    (wohin ist der Baustein gegangen), nicht die Herleitung. Die Zahlen sind
    dieselben wie in baustein_description() und der Tabelle darunter.
    """
    def pl(n, sing, plur):
        return f"{n} {sing if n == 1 else plur}"

    old_ids = {old for old, _, _ in entries}
    new_ids = {new for _, _, new in entries}
    alle = LUECKEN["alle"][baustein_id]
    anforderungen = {anforderung_von(i) for i in alle}
    mit_ziel = {anforderung_von(i) for i in old_ids}
    ohne = len(LUECKEN["ohne"].get(baustein_id, ()))
    where = baustein_wo(entries, group_titles, links=True)
    return (
        f"**{full_name}**"
        + (f" (Schicht {layer}, Edition 2023)" if layer else " (Edition 2023)")
        + f": Das BSI-Mapping verbindet {len(old_ids)} von {len(alle)} Teilanforderungen dieses Bausteins "
        f"(aus {len(mit_ziel)} von {len(anforderungen)} Anforderungen) mit "
        f"{pl(len(new_ids), 'Grundschutz++-Anforderung', 'Grundschutz++-Anforderungen')}, {where}."
        + (f" Für {pl(ohne, 'Teilanforderung', 'Teilanforderungen')} [nennt es kein Ziel](#ohne-ziel)." if ohne else "")
        + "\n"
    )


MAPPING_NOTE_ANCHOR = "stand-der-mapping-datei"


def render_mapping_note(entries):
    """Kurzer Hinweis unter dem Seitenkopf: Entwurfsstatus und markierte Zeilen.

    Leer, wenn das BSI die Datei nicht mehr als Entwurf fuehrt.
    """
    if not MAPPING_INFO["draft"]:
        return ""
    stand = MAPPING_INFO["stand"]
    text = (
        "Die Mapping-Datei des BSI ist in ihren Metadaten als Entwurf gekennzeichnet"
        + (f" (Stand {stand})" if stand else "")
        + f'. <a href="/vergleich/#{MAPPING_NOTE_ANCHOR}">Mehr dazu</a>.'
    )
    n_default = sum(1 for old, _rel, new in entries if (old, new) in MAPPING_INFO["defaulted"])
    if n_default:
        text += (
            f" Bei {n_default} von {len(entries)} Zuordnungen dieses Bausteins ist der "
            "Beziehungstyp in der Datei als Standardwert markiert (in der Tabelle mit * gekennzeichnet)."
        )
    return f'<p class="mapping-note">{text}</p>\n\n'


def render_korrektur_note(entries):
    """Hinweis auf Seiten mit Zielen, deren ID sich seit der Mapping-Datei geaendert hat."""
    if not any((old, new) in MAPPING_ZIELE["umnummeriert"] for old, _rel, new in entries):
        return ""
    return (
        f'<p class="mapping-note"><strong>Korrektur vom {MAPPING_KORREKTUR_DATUM}:</strong> Das BSI hat nach '
        "Erstellung der Mapping-Datei Anforderungs-IDs neu vergeben. Die Ziele werden jetzt über die in der "
        "Datei genannte UUID zugeordnet; wo sich dadurch die ID ändert, steht die ID aus dem Mapping dabei. "
        "Bis dahin zeigte diese Seite in solchen Fällen auf eine falsche Anforderung oder ohne Link auf "
        "eine alte ID. <a href=\"/befunde/vergleich-falsche-ziele-nach-neuvergabe/\">Mehr dazu</a>.</p>\n\n"
    )


def render_frueher_note():
    """Dauerhafter Hinweis auf /vergleich/ zu den falschen Zielen bis zum MAPPING_KORREKTUR_DATUM.

    Er bleibt, auch wenn die Mapping-Datei inzwischen die heutigen IDs nennt und kein Ziel mehr abweicht.
    """
    return (
        f'<p class="mapping-note"><strong>Zu früheren Ständen:</strong> Bis zum {MAPPING_KORREKTUR_DATUM} '
        "verwiesen die Vergleichsseiten in Teilen auf falsche Anforderungen. Wenn du vorher damit "
        "gearbeitet hast, prüfe diese Zuordnungen bitte erneut. "
        '<a href="/befunde/vergleich-falsche-ziele-nach-neuvergabe/">Mehr dazu</a>.</p>\n\n'
    )


def render_mapping_notice(by_baustein, baustein_links, total):
    """Ausfuehrlicher Hinweis auf /vergleich/: was die Datei ueber sich selbst sagt."""
    if not MAPPING_INFO["draft"]:
        return ""
    stand = MAPPING_INFO["stand"]
    n_default = len(MAPPING_INFO["defaulted"])
    ohne = len(baustein_links) - len(by_baustein)
    parts = [
        "Das BSI kennzeichnet die Mapping-Datei in ihren Metadaten als Entwurf "
        f"(<code>{MAPPING_INFO['merkmal']}</code>"
        + (f", Stand {stand}" if stand else "")
        + f"). Für {ohne} der {len(baustein_links)} Bausteine enthält sie keine Zuordnung"
    ]
    if n_default:
        typen = MAPPING_INFO["defaulted_types"]
        parts.append(
            f", und bei {n_default} der {total} Zuordnungen ist der Beziehungstyp in der "
            "Datei als Standardwert markiert (<code>relationship_defaulted</code>"
            + (
                f"; alle haben den Typ „{relationship_label(next(iter(typen)))}“"
                if len(typen) == 1
                else ""
            )
            + "). Auf den Baustein-Seiten sind diese Zeilen mit * gekennzeichnet"
        )
    parts.append(".")
    if MAPPING_INFO["teil"]:
        parts.append(
            " Das BSI nennt sie ein „Teilmapping“, das nach eigener Angabe „noch keinen Anspruch auf "
            "Vollständigkeit“ erhebt. Auch bei Bausteinen mit Zuordnungen nennt die Datei nicht für jede alte Teilanforderung ein Ziel."
        )
    if n_default:
        parts.append(
            " Wir lesen das so, dass der Typ dort nicht einzeln bewertet wurde; eine "
            "Beschreibung der Eigenschaft haben wir beim BSI nicht gefunden."
        )
    parts.append(" Wir geben die Datei so wieder, wie das BSI sie veröffentlicht hat, und haben sie nicht korrigiert.")
    return (
        f'<aside class="mapping-notice" id="{MAPPING_NOTE_ANCHOR}" aria-label="Stand der Mapping-Datei">\n'
        "<strong>Stand der Mapping-Datei</strong>\n"
        f"<p>{''.join(parts)}</p>\n"
        "</aside>\n\n"
    )


def render_baustein_page(baustein_id, entries, baustein_links, control_index, group_titles, by_baustein):
    pdf = baustein_links.get(baustein_id)
    title = baustein_title(baustein_id, pdf)
    full_name = f"{baustein_id} {title}".strip()
    layer = KOMPENDIUM_LAYERS.get(baustein_id.split(".")[0], "")

    pdf_sentence = (
        f' Den alten Baustein gibt es beim BSI als <a href="{pdf}" target="_blank" '
        f'rel="noopener noreferrer">PDF</a>.'
        if pdf
        else ""
    )

    lines = [
        "---\n",
        f"title: {yaml_quote(full_name)}\n",
        f"description: {yaml_quote(baustein_description(full_name, entries, group_titles))}\n",
        # <title> für die Suchergebnisse; Überschrift und Seitenleiste behalten
        # den kurzen Titel. Suchende tippen die alte Baustein-ID.
        "head:\n",
        "  - tag: title\n",
        f"    content: {yaml_quote(baustein_search_title(full_name))}\n",
        "---\n",
        "\n",
        pagefind_section("Vergleich"),
        baustein_lead(full_name, baustein_id, layer, entries, group_titles),
        "\n",
        # Quelle: BSI, Seite "IT-Grundschutz" (Stand 2026-10-18), wörtlich
        # "bleibt in der mehrjährigen Übergangszeit anwendbar". Kein Enddatum
        # nennen, das BSI nennt keins (siehe TIMELINE).
        "Der bisherige IT-Grundschutz bleibt laut BSI in einer „mehrjährigen "
        "Übergangszeit“ anwendbar; die Termine des BSI stehen im "
        "[Status & Zeitplan](/grundschutzpp/zeitplan/)." + pdf_sentence + "\n",
        "\n",
        render_mapping_note(entries),
        render_korrektur_note(entries),
        render_baustein_summary(entries, group_titles),
        "\n",
        '<div class="vergleich-section not-content">\n',
        '<div class="table-scroll" tabindex="0">\n',
        '<table class="vergleich-table">\n',
        "<thead><tr><th>Alte Teilanforderung</th><th>Beziehung</th><th>Neue Anforderung</th></tr></thead>\n",
        "<tbody>\n",
    ]
    for old_id, rel, new_id in sorted(entries, key=lambda e: (e[0], e[2])):
        old_cell = (
            f'<a class="old-id" href="{pdf}" target="_blank" rel="noopener noreferrer">{old_id}</a>'
            if pdf
            else f'<span class="old-id">{old_id}</span>'
        )
        # Als Standardwert markierte Zuordnungen: Marker am Badge selbst
        # (data-defaulted, der Stern kommt per CSS). Ein "*" im Text liest MDX
        # als Markdown-Hervorhebung und zerreisst die Tabelle ueber mehrere
        # Zeilen; ein eigenes Element neben dem Badge rutscht in eine zweite
        # Zeile und macht diese Zeilen hoeher.
        if (old_id, new_id) in MAPPING_INFO["defaulted"]:
            badge = (
                f'<span class="rel-badge" data-rel="{rel}" data-defaulted="true" '
                'title="In der BSI-Datei als Standardwert markiert (relationship_defaulted)" '
                f'aria-label="{relationship_label(rel)}, in der BSI-Datei als Standardwert markiert">'
                f"{relationship_label(rel)}</span>"
            )
        else:
            badge = f'<span class="rel-badge" data-rel="{rel}">{relationship_label(rel)}</span>'
        lines.append(
            f"<tr><td>{old_cell}</td>"
            f"<td>{badge}</td>"
            f"<td>{control_link(new_id, control_index, old_id)}</td></tr>\n"
        )
    lines += [
        "</tbody>\n",
        "</table>\n",
        "</div>\n",
        "</div>\n",
        "\n",
        render_ohne_ziel(baustein_id),
        render_baustein_siblings(baustein_id, by_baustein, baustein_links),
        "\n",
        "[Alle Bausteine im Überblick](/vergleich/)\n",
        "\n",
        "Der alte Anforderungstext steht hier bewusst nicht, nur die Zuordnung "
        "nach der Mapping-Datei des BSI "
        "(siehe [ADR-0005](https://github.com/grundschutz-docs/docs/blob/main/adr/0005-vorgaenger-anforderung-alt-neu.md)).\n",
    ]
    return "".join(lines)


RELATIONSHIP_HINTS = {
    "equal-to": "Derselbe Inhalt wie die alte Teilanforderung – höchstens in Schreibweise oder Grammatik verschieden.",
    "equivalent-to": "Inhaltlich deckungsgleich mit der alten Teilanforderung.",
    "subset-of": "Die alte Teilanforderung ist in der neuen Anforderung vollständig enthalten – die neue deckt zusätzlich mehr ab.",
    "superset-of": "Die alte Teilanforderung deckte mehr ab als die neue Anforderung – die neue erfasst nur einen Teilaspekt davon.",
    "intersects-with": "Alte Teilanforderung und neue Anforderung überschneiden sich nur teilweise.",
}


# Kein Thema im engeren Sinn: laut tags.csv markiert der Tag Anforderungen, die
# in eine Produktbeschreibung gehoeren. Er steht auf der Themen-Seite trotzdem
# (die Pille auf den Katalogseiten verlinkt dorthin), aber getrennt am Ende.
KEIN_THEMA_TAGS = {"Produktbeschreibung"}


def collect_tag_index(catalog):
    """Tag -> [(id, titel, modalverb)] sowie Zahlen je Praktik.

    Zweiter, eigener Zaehlweg gegenueber render_tags_prop(): check_invariants()
    vergleicht die geschriebene Seite mit genau dieser Auswertung.
    """
    by_tag = {}
    tagged = set()
    total_by_practice = {}
    tagged_by_practice = {}
    praktik_von_id = praktik_je_anforderung(catalog)
    for control in collect_controls(catalog):
        practice = praktik_von_id[control["id"]]
        total_by_practice[practice] = total_by_practice.get(practice, 0) + 1
        value = prop_value(control, "tags")
        names = [t.strip() for t in value.split(",") if t.strip()] if value else []
        if not names:
            continue
        tagged.add(control["id"])
        tagged_by_practice[practice] = tagged_by_practice.get(practice, 0) + 1
        for name in names:
            by_tag.setdefault(name, []).append(
                (control["id"], control.get("title", ""), part_prop_value(control, "statement", "modal_verb") or "")
            )
    return by_tag, tagged, total_by_practice, tagged_by_practice


def render_themen_page(catalog, control_index, tags_by_id):
    by_tag, tagged, total_by_practice, tagged_by_practice = collect_tag_index(catalog)
    total = sum(total_by_practice.values())

    slugs = {}
    for name in by_tag:
        slugs.setdefault(tag_slug(name), []).append(name)
    kollision = {k: v for k, v in slugs.items() if len(v) > 1}
    if kollision:
        raise SystemExit(f"Themen-Tags mit gleichem Anker: {kollision}")

    def sort_key(name):
        return name.casefold()

    themen = sorted((n for n in by_tag if n not in KEIN_THEMA_TAGS), key=sort_key)
    kein_thema = sorted((n for n in by_tag if n in KEIN_THEMA_TAGS), key=sort_key)

    anteile = {
        pid: round(100 * tagged_by_practice.get(pid, 0) / total_by_practice[pid])
        for pid in total_by_practice
    }
    low_value, high_value = min(anteile.values()), max(anteile.values())
    low = ", ".join(sorted(k for k, v in anteile.items() if v == low_value))
    high = ", ".join(sorted(k for k, v in anteile.items() if v == high_value))

    def section(name):
        rows = sorted(by_tag[name])
        lines = [f"## {name} {heading_anchor(tag_slug(name))}\n"]
        meta = [f"{len(rows)} Anforderungen" if len(rows) != 1 else "1 Anforderung"]
        syn = TAG_SYNONYMS.get(name)
        if syn:
            meta.append(f"verwandte Begriffe: {mdx_safe(syn)}")
        lines.append(f'<p class="themen-meta">{" · ".join(meta)}</p>\n')
        hint = tags_by_id.get(name)
        if hint:
            lines.append(f"{mdx_safe(hint)}\n")
        lines.append('<div data-pagefind-ignore>')
        lines.append('<table class="vergleich-table themen-table">')
        lines.append("<thead><tr><th>Anforderung</th><th>Pflicht</th></tr></thead>\n<tbody>")
        for cid, _title, verb in rows:
            lines.append(
                f"<tr><td>{control_link(cid, control_index)}</td><td>{verb}</td></tr>"
            )
        lines.append("</tbody>\n</table>\n</div>\n")
        return "\n".join(lines)

    def chip(name):
        return (
            f'<li><a href="#{tag_slug(name)}">{name}'
            f'<span class="themen-count">{len(by_tag[name])}</span></a></li>'
        )

    lines = [
        "---\n",
        f"title: {yaml_quote('Themen im Katalog')}\n",
        f"description: {yaml_quote(f'Die {len(by_tag)} Themen-Tags des BSI-Katalogs mit den zugeordneten Anforderungen, von Lieferketten bis Passwortrichtlinie. Die Tags erfassen {len(tagged)} von {total} Anforderungen.')}\n",
        "---\n\n",
        pagefind_section("Themen"),
        "Das BSI versieht einen Teil der Anforderungen mit Themen-Tags. Diese Seite "
        "sammelt sie: je Thema die zugeordneten Anforderungen mit Pflichtgrad. "
        "Dieselben Tags stehen als Pillen an den Anforderungen und als Filter in "
        "der Suche.\n",
        f"**Vollständig ist das nicht.** Nur {len(tagged)} von {total} Anforderungen "
        f"tragen überhaupt einen Tag, und sehr ungleich verteilt: der Anteil je "
        f"Praktik reicht von {low_value} % ({low}) bis {high_value} % ({high}). "
        "Dass eine Anforderung bei einem Thema fehlt, heißt deshalb nicht, dass "
        "sie es nicht betrifft. Für eine vollständige Suche nach einem Begriff "
        "ist die Suche oben besser.\n",
        '<ul class="themen-index" data-pagefind-ignore>',
        *[chip(n) for n in themen],
        "</ul>\n",
        *[section(n) for n in themen],
    ]
    if kein_thema:
        lines.append("## Kein Thema im engeren Sinn {#kein-thema}\n")
        lines.append(
            "Dieser Tag beschreibt keinen Sachverhalt, sondern markiert, welche "
            "Anforderungen in eine Produktbeschreibung gehören. Er steht hier, "
            "weil die Pillen an den Anforderungen auf diese Seite verlinken.\n"
        )
        lines += [section(n) for n in kein_thema]
    (OUT_DIR / "themen.mdx").write_text("\n".join(lines))
    return len(by_tag), len(tagged)


# --- Zielobjekt-Seiten (ADR-0011) ---------------------------------------------
# Eine Seite je Zielobjektkategorie: direkt zugeordnete Anforderungen, dazu die
# von den uebergeordneten Kategorien geerbten (STM.2.1.4.1), gruppiert nach der
# Elternkategorie. Anforderungen ohne Kategorie (immer im Paket, Standard 300-1
# 3.4.1) werden nur gezaehlt. check_zielobjekte() liest die Seiten zurueck und
# rechnet auf zwei anderen Wegen nach.
PFLICHT_REIHENFOLGE = {"MUSS": 0, "SOLLTE": 1, "KANN": 2}


def natural_id_key(control_id):
    """ARCH.2.1.10 nach ARCH.2.1.9: die Zahlen als Zahlen vergleichen."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", control_id)]


def zielobjekt_model(catalog):
    """Je Kategorie: direkt zugeordnete Anforderungen und geerbte, nach Elternkategorie.

    Rueckgabe: (model, ohne_kategorie, controls). model[name] = {"direkt": [ids],
    "geerbt": [(elternname, [ids]), ...] (naechste Elternkategorie zuerst), "kinder": [namen]}.
    """
    controls = {}
    for control in collect_controls(catalog):
        controls[control["id"]] = control
    direkt_von = {cid: control_targets(c) for cid, c in controls.items()}
    ohne = sorted((cid for cid, ks in direkt_von.items() if not ks), key=natural_id_key)

    model = {}
    for name, info in TARGETS.items():
        direkt = [cid for cid, ks in direkt_von.items() if name in ks]
        geerbt, parent, gesehen = [], info["parent"], set()
        while parent and parent not in gesehen:
            gesehen.add(parent)
            ids = [cid for cid, ks in direkt_von.items() if parent in ks and cid not in direkt]
            geerbt.append((parent, ids))
            parent = TARGETS[parent]["parent"]
        model[name] = {
            "direkt": sorted(direkt, key=natural_id_key),
            "geerbt": [(p, sorted(ids, key=natural_id_key)) for p, ids in geerbt],
            "kinder": sorted(n for n, i in TARGETS.items() if i["parent"] == name),
        }
    return model, ohne, controls


def zielobjekt_zahlen(model, name, ohne_anzahl):
    direkt = len(model[name]["direkt"])
    geerbt = sum(len(ids) for _, ids in model[name]["geerbt"])
    return direkt, direkt + geerbt, direkt + geerbt + ohne_anzahl


def render_anforderungs_tabelle(teil, ids, controls, control_index, zusatz):
    """Tabelle der Anforderungen (ID und Titel, Pflicht, Stufe), MUSS zuerst, dann nach ID.
    zusatz(cid) liefert eine kleine Zeile unter dem Titel (oder ""): so bleibt die Tabelle auch
    auf dem Handy bei drei Spalten, statt eine vierte breite Spalte aufzumachen."""
    ids = sorted(
        ids,
        key=lambda cid: (
            PFLICHT_REIHENFOLGE.get(part_prop_value(controls[cid], "statement", "modal_verb"), 9),
            natural_id_key(cid),
        ),
    )
    lines = [
        f'<div class="zielobjekt-teil" data-teil="{attr_escape(teil)}" data-pagefind-ignore>\n',
        '<table class="vergleich-table themen-table anforderungs-tabelle">\n',
        "<thead><tr><th>Anforderung</th><th>Pflicht</th><th>Stufe</th></tr></thead>\n<tbody>\n",
    ]
    for cid in ids:
        control = controls[cid]
        sec_level = prop_value(control, "sec_level") or ""
        zeile = zusatz(cid)
        lines.append(
            f'<tr data-sec="{attr_escape(sec_level)}" data-id="{cid}">'
            f"<td>{control_link(cid, control_index)}"
            + (f' <span class="zeile-zusatz">{zeile}</span>' if zeile else "")
            + "</td>"
            f'<td>{part_prop_value(control, "statement", "modal_verb") or ""}</td>'
            # Auf dem Handy steht nur "Standard"/"Erhöht" (CSS), am Desktop das volle Wort des BSI.
            f'<td><span class="stufe-lang">{SEC_LEVEL_LABELS.get(sec_level, sec_level)}</span>'
            f'<span class="stufe-kurz">{SEC_LEVEL_KURZ.get(sec_level, sec_level)}</span></td></tr>\n'
        )
    lines.append("</tbody>\n</table>\n</div>\n")
    return "".join(lines)


def render_zielobjekt_table(teil, ids, controls, control_index, direkt_von, bezug):
    # bezug: die Kategorie, derentwegen die Anforderung in dieser Tabelle steht (die Seite selbst
    # oder die Elternkategorie); "auch fuer" nennt die jeweils andere. Bei zwei Kategorien (39
    # Anforderungen) sagt der Katalog nicht, ob "oder" oder "und" gemeint ist; die Seite nennt
    # die zweite Kategorie, damit das sichtbar bleibt.
    def zusatz(cid):
        auch = [k for k in direkt_von[cid] if k != bezug]
        if len(direkt_von[cid]) <= 1:
            return ""
        # Als HTML-Link: die Zeile steht in einer HTML-Tabelle, dort wird Markdown nicht gelesen.
        links = ", ".join(f'<a href="/zielobjekte/{tag_slug(k)}/">{mdx_safe(k)}</a>' for k in auch)
        return f"(auch für {links})"

    return render_anforderungs_tabelle(teil, ids, controls, control_index, zusatz)


def render_zielobjekt_pages(catalog, control_index):
    slugs = {}
    for name in TARGETS:
        slugs.setdefault(tag_slug(name), []).append(name)
    kollision = {k: v for k, v in slugs.items() if len(v) > 1}
    if kollision:
        raise SystemExit(f"Zielobjektkategorien mit gleicher Adresse: {kollision}")

    model, ohne, controls = zielobjekt_model(catalog)
    direkt_von = {cid: control_targets(c) for cid, c in controls.items()}
    ZIELOBJEKTE_OUT_DIR.mkdir(parents=True, exist_ok=True)
    for alt in ZIELOBJEKTE_OUT_DIR.glob("*.mdx"):
        alt.unlink()

    def plural(n):
        return "1 Anforderung" if n == 1 else f"{n} Anforderungen"

    for name, info in TARGETS.items():
        m = model[name]
        direkt, mit_vererbung, gesamt = zielobjekt_zahlen(model, name, len(ohne))
        definition = first_sentence(info["definition"])
        lines = [
            "---\n",
            f"title: {yaml_quote(f'Anforderungen für {name}')}\n",
            f"description: {yaml_quote(f'Alle Grundschutz++-Anforderungen für die Zielobjektkategorie {name}: {direkt} direkt zugeordnet, {mit_vererbung} mit den geerbten der übergeordneten Kategorien.')}\n",
            "---\n\n",
            pagefind_section("Zielobjekt"),
        ]
        if definition:
            lines.append(f"{mdx_safe(definition)}\n")
        if info["synonyms"]:
            lines.append(f"Auch genannt: {mdx_safe(info['synonyms'])}.\n")
        if info["example"]:
            lines.append(f"Beispiele: {mdx_safe(info['example'])}.\n")
        if info["parent"]:
            lines.append(f"Teil von [{info['parent']}](/zielobjekte/{tag_slug(info['parent'])}/).\n")
        lines.append(
            f"**{plural(mit_vererbung)}** gelten für ein Asset dieser Kategorie: "
            f"{direkt} direkt zugeordnet"
            + (f", {mit_vererbung - direkt} geerbt" if info["parent"] else "")
            + f". Dazu kommen die {len(ohne)} Anforderungen ohne Zielobjektkategorie, "
            f"die in jedes Anforderungspaket gehören: **zusammen {gesamt}**. "
            "Nach [STM.2.1.4.1](/grundschutzpp/stm/#STM.2.1.4.1) erhält ein Asset auch die "
            "Kategorien über seiner eigenen, [so rechnet die Übersicht](/zielobjekte/).\n"
        )
        lines.append(
            f"**Dieses Paket weitergeben:** [Im Export öffnen](/export/?ziel={urllib.parse.quote(name, safe='')}) "
            "als Excel, CSV oder Checkliste für Tickets und Wikis. Dort lassen sich weitere Kategorien dazunehmen.\n"
        )
        if m["kinder"]:
            kinder = ", ".join(f"[{k}](/zielobjekte/{tag_slug(k)}/)" for k in m["kinder"])
            lines.append(
                f"Unterkategorien: {kinder}. Deren eigene Anforderungen stehen nicht hier, "
                "sie gelten nur für die jeweilige Unterkategorie.\n"
            )
        # ADR-0011: der Katalog laesst offen, ob bei zwei Kategorien "oder" oder "und" gemeint
        # ist; jede Seite mit solchen Zeilen sagt, dass das unsere Lesart ist.
        if any(len(direkt_von[cid]) > 1 for cid in list(m["direkt"]) + [c for _, ids in m["geerbt"] for c in ids]):
            lines.append(
                "Anforderungen mit zwei Kategorien stehen bei beiden. Der Katalog sagt nicht, ob „oder“ oder "
                "„und“ gemeint ist; wir lesen es als „oder“. Das ist unsere Lesart, keine Aussage des BSI.\n"
            )
        lines.append(f"## Direkt zugeordnet ({direkt}) {heading_anchor('direkt')}\n")
        if m["direkt"]:
            lines.append(render_zielobjekt_table("direkt", m["direkt"], controls, control_index, direkt_von, name))
        else:
            lines.append("Keine Anforderung nennt diese Kategorie direkt.\n")
        for parent, ids in m["geerbt"]:
            lines.append(
                f"## Geerbt von {parent} ({len(ids)}) {heading_anchor('geerbt-' + tag_slug(parent))}\n"
            )
            lines.append(
                f"Gilt für ein Asset dieser Kategorie, weil {name} unter "
                f"[{parent}](/zielobjekte/{tag_slug(parent)}/) steht.\n"
            )
            lines.append(render_zielobjekt_table(f"geerbt:{parent}", ids, controls, control_index, direkt_von, parent))
        # Dokumente, die die Anforderungen dieser Kategorie (direkt und geerbt) nennen (ADR-0012).
        alle_ids = list(m["direkt"]) + [cid for _, ids in m["geerbt"] for cid in ids]
        dokus = {}
        for cid in alle_ids:
            d = part_prop_value(controls[cid], "statement", "documentation")
            if d:
                z = dokus.setdefault(d, [0, 0])
                z[0] += 1
                z[1] += part_prop_value(controls[cid], "statement", "modal_verb") == "MUSS"
        if dokus:
            lines.append(f"## Dokumente zu diesen Anforderungen ({len(dokus)}) {heading_anchor('dokumente')}\n")
            lines.append(
                f"Diese Anforderungen nennen {len(dokus)} Dokumenttypen, in denen das Ergebnis festzuhalten ist. "
                "Die Anforderungen ohne Zielobjektkategorie und die der Methodik-Praktiken nennen weitere, "
                "alle stehen unter [Dokumente im Katalog](/dokumente/).\n"
            )
            lines.append('<div data-pagefind-ignore>\n<table class="vergleich-table zahlen-tabelle" data-dokumente="zielobjekt">\n')
            lines.append("<thead><tr><th>Dokument</th><th>Anforderungen</th><th>davon MUSS</th></tr></thead>\n<tbody>\n")
            for dname, (anz, mus) in sorted(dokus.items(), key=lambda kv: (-kv[1][1], -kv[1][0], kv[0].casefold())):
                lines.append(
                    f'<tr data-slug="{tag_slug(dname)}"><td><a href="/dokumente/{tag_slug(dname)}/">{mdx_safe(dname)}</a></td>'
                    f"<td>{anz}</td><td>{mus}</td></tr>\n"
                )
            lines.append("</tbody>\n</table>\n</div>\n")
        lines.append(f"## Ohne Zielobjektkategorie ({len(ohne)}) {heading_anchor('ohne-kategorie')}\n")
        lines.append(
            f"{len(ohne)} Anforderungen nennen keine Kategorie. Nach dem BSI-Standard 300-1 (3.4.1) "
            "gehören sie in jedes Anforderungspaket. Sie stehen hier nicht einzeln, die Liste gibt es im "
            "[Export](/export/) (Auswahl: „ohne Zielobjektkategorie“).\n"
        )
        (ZIELOBJEKTE_OUT_DIR / f"{tag_slug(name)}.mdx").write_text("\n".join(lines))

    def begriffe(name):
        """Synonyme und Beispiele aus der BSI-Tabelle: so findet, wer "Firewall" oder "NAS" sagt,
        seine Kategorie. Leer, wenn das BSI nichts eintraegt (11 bzw. 13 von 39)."""
        info, teile = TARGETS[name], []
        if info["synonyms"]:
            teile.append(f"auch: {mdx_safe(info['synonyms'])}")
        if info["example"]:
            teile.append(f"z. B. {mdx_safe(info['example'])}")
        return f'<span class="zeile-zusatz">{" · ".join(teile)}</span>' if teile else ""

    def zeilen(name, tiefe):
        direkt, mit_vererbung, _ = zielobjekt_zahlen(model, name, len(ohne))
        zeile = (
            f'<tr data-tiefe="{tiefe}" data-slug="{tag_slug(name)}">'
            f'<td><a href="/zielobjekte/{tag_slug(name)}/">{name}</a>{begriffe(name)}</td>'
            f"<td>{direkt}</td><td>{mit_vererbung}</td></tr>\n"
        )
        return zeile + "".join(zeilen(k, tiefe + 1) for k in model[name]["kinder"])

    wurzeln = sorted(n for n, i in TARGETS.items() if not i["parent"])
    zwei = sum(1 for c in controls.values() if len(control_targets(c)) > 1)
    bsp = "Webserver"
    b_direkt, b_mit, b_gesamt = zielobjekt_zahlen(model, bsp, len(ohne))
    index = [
        "---\n",
        f"title: {yaml_quote('Anforderungen nach Zielobjektkategorie')}\n",
        f"description: {yaml_quote(f'Die {len(TARGETS)} Zielobjektkategorien des BSI mit den Anforderungen, die für ein Asset der Kategorie gelten, direkt und geerbt, von Webserver bis Cloud-Dienste.')}\n",
        "---\n\n",
        pagefind_section("Zielobjekt"),
        f"Wer ein System betreibt, fragt nicht nach einer Praktik, sondern: Was gilt für meinen "
        f"{bsp}? Diese Seiten beantworten das je Zielobjektkategorie, in der Hierarchie des BSI.\n",
        f"**Die Regel:** Ein Asset erhält auch die Kategorien über seiner eigenen "
        f"([STM.2.1.4.1](/grundschutzpp/stm/#STM.2.1.4.1), Schritt 2 der [Methodik](/methodik/)). "
        f"{bsp} steht unter {TARGETS[bsp]['parent']}. Für {bsp} nennt der Katalog {b_direkt} Anforderungen direkt, "
        f"mit den geerbten gelten {b_mit}. Dazu kommen die {len(ohne)} Anforderungen ohne Kategorie, die in jedes "
        f"Anforderungspaket gehören, zusammen {b_gesamt}. Nur auf die direkte Angabe zu schauen, würde "
        f"{b_mit - b_direkt} Anforderungen übersehen.\n",
        f"Anforderungen mit zwei Kategorien ({zwei}) stehen bei beiden. Der Katalog sagt nicht, ob „oder“ oder "
        "„und“ gemeint ist; wir lesen es als „oder“. Das ist unsere Lesart, keine Aussage des BSI.\n",
        f"Zu jeder Zahl kommen immer die {len(ohne)} Anforderungen ohne Zielobjektkategorie dazu. "
        "Welche [Dokumente](/dokumente/) die Anforderungen einer Kategorie nennen, steht auf ihrer Seite.\n",
        '<table class="vergleich-table zahlen-tabelle">\n'
        "<thead><tr><th>Kategorie</th><th>direkt</th><th>mit Vererbung</th></tr></thead>\n<tbody>\n"
        + "".join(zeilen(w, 0) for w in wurzeln)
        + "</tbody>\n</table>\n",
    ]
    (ZIELOBJEKTE_OUT_DIR / "index.mdx").write_text("\n".join(index))
    return len(TARGETS)


# --- Dokumenten-Landkarte (ADR-0012) -------------------------------------------
# Eine Seite je Dokumenttyp, den der Katalog im Feld "documentation" nennt, und eine
# Uebersicht nach BSI-Kategorie. "Dokumentiert in" heisst nur: In diesem Dokumenttyp ist das
# Ergebnis festzuhalten. Es ist weder ein Nachweis noch eine Pruefvorgabe, und `result` wird
# nicht als Nachweis ausgegeben (ADR-0012). Beschreibung, Kategorie und Zielgruppe stehen nur
# da, wo export_documents() sie der BSI-Tabelle zuordnen konnte.
def praktiken_quelle_url():
    """Die Tabelle der Praktiken im BSI-Stand dieser Seiten (src/data/upstream.json), nicht in main: dort steht
    schon eine neuere Fassung, die der Seite widersprechen kann (2026-12-18: neuer Schwerpunkt "Risiko")."""
    try:
        stand = json.loads((DATA_OUT_DIR / "upstream.json").read_text())
    except OSError:
        return "https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek/blob/main/documentation/namespaces/practices.csv"
    # Kein stiller Rueckfall auf main bei einem fehlenden Feld: so blieb beim Umstellen von upstream.json auf die
    # Freigabe (Etappe 4) unbemerkt der Link auf main stehen, bis der Vergleich der erzeugten Seiten ihn zeigte.
    commit = stand["bsi_commit"]
    return f"https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek/blob/{commit}/documentation/namespaces/practices.csv"
DOKUMENT_QUELLE_URL = (
    "https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek/blob/main/"
    "documentation/namespaces/documentation_guidelines.csv"
)
# Auffaelligkeiten in documentation_guidelines.csv, die wir nicht aendern koennen. Jeder Eintrag
# gilt nur, solange die Tabelle noch genau diesen Text hat (Verfallsdatum): aendert das BSI ihn
# oder die Zeile faellt weg, bricht der Generator ab, statt einen Hinweis zu zeigen, der nicht mehr
# stimmt. Den Eintrag dann entfernen und den Befund anpassen.
# Eintrag: BSI-Name der Zeile -> {"beginnt_mit": Anfang des Textes der Tabelle, "hinweis": Satz auf der Seite}.
# Zurzeit leer: das BSI hat den Text der Zeile "Outsourcing-Strategie" am 23.11.2026 geaendert (Commit 14dfc44),
# der Hinweis dazu ist entfallen. Der Mechanismus bleibt, getestet in test_dokument_hinweise.py.
BSI_CSV_HINWEISE = {}
# Parameter, die das BSI definiert, aber nicht im Anforderungstext (Statement) einsetzt (erstmals im Stand vom
# 2026-12-18). Eine Festlegung ist ein Platzhalter im Anforderungstext, diese also nicht; sie stehen nicht in
# "festlegungen". Jeder Eintrag gilt nur, solange genau dieser Parameter nicht im Text steht: setzt das BSI ihn ein oder
# faellt er weg, bricht der Generator ab; ein weiterer ebenso. UUID des Parameters -> (Anforderung, Label, wo er steht).
PARAMETER_UNBENUTZT_BEKANNT = {
    "44be6582-52ce-4345-95c2-ab3298cfe20c": ("DET.5.8.1", "regelmäßig", "nirgends"),
    "6f240f09-3070-4674-8d1a-fae43e6f02ec": ("REA.2.7", "vordefinierter Kriterien", "nur im Ergebnis"),
}
DOKUMENT_OHNE_KATEGORIE = "Ohne Kategorie im BSI"
DOKUMENT_OHNE_BESCHREIBUNG = "Ohne Beschreibung des BSI"


def dokument_gruppe(d):
    if not d["zuordnung"]:
        return DOKUMENT_OHNE_BESCHREIBUNG
    if d["kategorie"] in ("", "???"):
        return DOKUMENT_OHNE_KATEGORIE
    return d["kategorie"]


def dokument_beschreibung(d, name, anzahl, beschr):
    """Beschreibung der Dokumentseite fuer die Suche. Mit Beschreibung des BSI deren erster Satz (nicht
    bei Texten mit Hinweis in BSI_CSV_HINWEISE: den Text des BSI dort nicht als Snippet zeigen). Ohne:
    die Zahlen und der Hinweis, dass das BSI keine liefert (wie auf der Seite)."""
    zahlen = f"Der Dokumenttyp {name} im Grundschutz++-Katalog: {anzahl}, davon {d['muss']} MUSS."
    if not d["beschreibung"]:
        return zahlen + " Das BSI liefert dazu keine Beschreibung."
    if d.get("bsi_name") in BSI_CSV_HINWEISE:
        return zahlen
    # Der erste Satz des BSI nennt oft nicht, um welches Dokument es geht ("Die Integration von externen
    # Dienstleistungen ... birgt spezifische Risiken"): der Name steht davor.
    return f"{name}: {beschr}"


def render_dokument_pages(catalog, control_index, params_by_id, basethreats_by_id, predecessor_index, guidelines):
    rows = export_rows(catalog, params_by_id, basethreats_by_id, predecessor_index)
    dokumente = export_documents(rows, guidelines, [g["id"] for g in catalog["groups"]])
    slugs = {}
    for d in dokumente:
        slugs.setdefault(tag_slug(d["dokument"]), []).append(d["dokument"])
    kollision = {k: v for k, v in slugs.items() if len(v) > 1}
    if kollision:
        raise SystemExit(f"Dokumenttypen mit gleicher Adresse: {kollision}")

    for bsi_name, eintrag in BSI_CSV_HINWEISE.items():
        betroffen = [d for d in dokumente if d.get("bsi_name") == bsi_name]
        if not betroffen or not betroffen[0]["beschreibung"].startswith(eintrag["beginnt_mit"]):
            raise SystemExit(
                f"Hinweis zu {bsi_name!r} in BSI_CSV_HINWEISE ist veraltet: die Tabelle des BSI hat diesen Text "
                "nicht mehr (oder die Zeile). Eintrag entfernen und den zugehoerigen Befund unter "
                "src/content/docs/befunde/ anpassen."
            )

    _, _, controls = zielobjekt_model(catalog)
    direkt_von = {cid: control_targets(c) for cid, c in controls.items()}
    DOKUMENTE_OUT_DIR.mkdir(parents=True, exist_ok=True)
    for alt in DOKUMENTE_OUT_DIR.glob("*.mdx"):
        alt.unlink()

    def plural(n):
        return "1 Anforderung" if n == 1 else f"{n} Anforderungen"

    for d in dokumente:
        name = d["dokument"]
        ids = [cid for cid, c in controls.items() if part_prop_value(c, "statement", "documentation") == name]
        beschr = first_sentence(d["beschreibung"]) if d["beschreibung"] else ""
        lines = [
            "---\n",
            f"title: {yaml_quote(name)}\n",
            "description: " + yaml_quote(dokument_beschreibung(d, name, plural(d["anzahl"]), beschr)) + "\n",
            "---\n\n",
            pagefind_section("Dokument"),
        ]
        angaben = []
        if d["kategorie"] not in ("", "???"):
            angaben.append(f"BSI-Kategorie: {mdx_safe(d['kategorie'])}")
        if d["zielgruppe"] not in ("", "???"):
            angaben.append(f"Zielgruppe: {mdx_safe(d['zielgruppe'])}")
        if angaben:
            lines.append(" · ".join(angaben) + "\n")
        if d["beschreibung"]:
            lines.append("**Beschreibung des BSI**\n")
            lines.append("\n".join(f"> {mdx_safe(p)}" for p in d["beschreibung"].split("\n") if p.strip()) + "\n")
            hinweis = f"Quelle: [BSI, documentation_guidelines.csv]({DOKUMENT_QUELLE_URL}), CC BY-SA 4.0."
            if d["zuordnung"] == "schreibweise":
                hinweis += f" Der Katalog nennt das Dokument „{name}“, die Tabelle „{d['bsi_name']}“; sie unterscheiden sich nur in der Schreibweise."
            lines.append(hinweis + "\n")
            if d.get("bsi_name") in BSI_CSV_HINWEISE:
                lines.append(f"**Hinweis:** {BSI_CSV_HINWEISE[d['bsi_name']]['hinweis']}\n")
        else:
            lines.append(
                "Zu diesem Dokumenttyp liefert das BSI keine Beschreibung: Der Katalog nennt ihn, "
                "die Dokumentationstabelle des BSI führt ihn unter diesem Namen nicht.\n"
            )
        lines.append(
            f"**{plural(d['anzahl'])}**, davon {d['muss']} MUSS, nennen {name} als Ort, an dem das Ergebnis "
            f"festzuhalten ist. Praktik{'en' if len(d['praktiken']) > 1 else ''}: {', '.join(d['praktiken'])}. "
            "Das ist kein Nachweis und keine Prüfvorgabe. "
            "Aus dem Katalog allein geht nicht hervor, ob daraus ein eigenes Dokument oder ein Abschnitt in einem "
            "anderen wird.\n"
        )

        def zusatz(cid):
            ziele = direkt_von[cid]
            return f"Zielobjekt: {mdx_safe(', '.join(ziele))}" if ziele else "ohne Zielobjektkategorie"

        # Nach Zielobjekt: aus welchen direkt zugeordneten Kategorien die Anforderungen kommen (ADR-0012).
        je_ziel, ohne_ziel = {}, 0
        for cid in ids:
            if direkt_von[cid]:
                for k in direkt_von[cid]:
                    je_ziel[k] = je_ziel.get(k, 0) + 1
            else:
                ohne_ziel += 1
        teile = [f"[{k}](/zielobjekte/{tag_slug(k)}/) ({n})" for k, n in sorted(je_ziel.items())]
        if ohne_ziel:
            teile.append(f"ohne Zielobjektkategorie ({ohne_ziel})")
        lines.append("Nach Zielobjekt: " + ", ".join(teile) + ".\n")
        lines.append(f"## Anforderungen ({d['anzahl']}) {heading_anchor('anforderungen')}\n")
        lines.append(render_anforderungs_tabelle("anforderungen", ids, controls, control_index, zusatz))
        lines.append("Alle Dokumenttypen: [Dokumente im Katalog](/dokumente/).\n")
        (DOKUMENTE_OUT_DIR / f"{tag_slug(name)}.mdx").write_text("\n".join(lines))

    gruppen = {}
    for d in dokumente:
        gruppen.setdefault(dokument_gruppe(d), []).append(d)
    ende = [DOKUMENT_OHNE_KATEGORIE, DOKUMENT_OHNE_BESCHREIBUNG]
    reihenfolge = sorted(
        (g for g in gruppen if g not in ende), key=lambda g: (-sum(d["muss"] for d in gruppen[g]), g)
    ) + [g for g in ende if g in gruppen]
    mit_dokument = sum(d["anzahl"] for d in dokumente)
    index = [
        "---\n",
        f"title: {yaml_quote('Dokumente im Katalog')}\n",
        f"description: {yaml_quote(f'Die {len(dokumente)} Dokumenttypen, die der Grundschutz++-Katalog nennt, mit der Beschreibung des BSI und den Anforderungen dahinter.')}\n",
        "---\n\n",
        pagefind_section("Dokument"),
        f"Bei {mit_dokument} von {len(controls)} Anforderungen nennt der Katalog einen Dokumenttyp, in dem das "
        f"Ergebnis festzuhalten ist, insgesamt {len(dokumente)} verschiedene. Diese Seiten ordnen sie: je Typ die "
        "Beschreibung des BSI und die Anforderungen, die ihn nennen.\n",
        "**Was „Dokumentiert in“ bedeutet:** der Dokumenttyp, in dem das Ergebnis festgehalten wird. Es ist kein "
        "Nachweis und keine Prüfvorgabe, und der Katalog sagt nicht, ob jeder Typ ein eigenes Dokument sein muss.\n",
        "**Für ein bestimmtes System:** Die Seite einer [Zielobjektkategorie](/zielobjekte/) nennt die Dokumente, "
        "die ihre Anforderungen verlangen, zum Beispiel für den [Webserver](/zielobjekte/webserver/).\n",
    ]
    for gruppe in reihenfolge:
        eintraege = sorted(gruppen[gruppe], key=lambda d: (-d["muss"], -d["anzahl"], d["dokument"].casefold()))
        index.append(f"## {gruppe} ({len(eintraege)}) {heading_anchor(tag_slug(gruppe))}\n")
        if gruppe == DOKUMENT_OHNE_BESCHREIBUNG:
            index.append("Der Katalog nennt diese Dokumenttypen, die Tabelle des BSI beschreibt sie unter diesem Namen nicht.\n")
        index.append('<table class="vergleich-table zahlen-tabelle">\n')
        index.append("<thead><tr><th>Dokument</th><th>Anforderungen</th><th>davon MUSS</th></tr></thead>\n<tbody>\n")
        for d in eintraege:
            zg = f'<span class="zeile-zusatz">{mdx_safe(d["zielgruppe"])}</span>' if d["zielgruppe"] not in ("", "???") else ""
            index.append(
                f'<tr data-slug="{tag_slug(d["dokument"])}"><td><a href="/dokumente/{tag_slug(d["dokument"])}/">{mdx_safe(d["dokument"])}</a>{zg}</td>'
                f'<td>{d["anzahl"]}</td><td>{d["muss"]}</td></tr>\n'
            )
        index.append("</tbody>\n</table>\n")
    (DOKUMENTE_OUT_DIR / "index.mdx").write_text("\n".join(index))
    return len(dokumente)


# Quelle der Gefaehrdungen: Begriff und Definition stammen aus basethreats.csv des BSI (CC BY-SA 4.0).
GEFAEHRDUNG_QUELLE_URL = (
    "https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek/blob/main/"
    "documentation/namespaces/basethreats.csv"
)


def gefaehrdung_slug(tid):
    """"G 0.18" -> "g-0-18" (Adresse der Seite unter /gefaehrdungen/). Dieselbe Regel steht in ControlMeta.astro."""
    return tag_slug(tid)


def controls_je_gefaehrdung(controls):
    """Gefaehrdungs-ID -> IDs der Anforderungen, denen der Katalog sie zuordnet (Eigenschaft "threats")."""
    je = {}
    for cid, c in controls.items():
        for t in (prop_value(c, "threats") or "").split(","):
            if t.strip():
                je.setdefault(t.strip(), []).append(cid)
    return je


def render_gefaehrdung_pages(catalog, control_index):
    """Eine Seite je elementarer Gefaehrdung (G 0.x) mit den Anforderungen, die der Katalog ihr zuordnet,
    plus eine Uebersicht (ADR-0014). Zeigt nur die Zuordnung des Katalogs: keine Bewertung und keine
    Aussage, ob eine Gefaehrdung fuer jemanden gilt."""
    definitionen = load_basethreat_definitions()
    _, _, controls = zielobjekt_model(catalog)
    je = controls_je_gefaehrdung(controls)
    unbekannt = sorted(set(je) - set(definitionen))
    if unbekannt:
        raise SystemExit(f"Der Katalog nennt Gefaehrdungen, die basethreats.csv nicht kennt: {unbekannt}")
    slugs = {}
    for tid in definitionen:
        slugs.setdefault(gefaehrdung_slug(tid), []).append(tid)
    kollision = {k: v for k, v in slugs.items() if len(v) > 1}
    if kollision:
        raise SystemExit(f"Gefaehrdungen mit gleicher Adresse: {kollision}")
    praktik_titel = {g["id"]: g["title"] for g in catalog["groups"]}

    GEFAEHRDUNGEN_OUT_DIR.mkdir(parents=True, exist_ok=True)
    for alt in GEFAEHRDUNGEN_OUT_DIR.glob("*.mdx"):
        alt.unlink()

    def plural(n):
        return "1 Anforderung" if n == 1 else f"{n} Anforderungen"

    def zaehlen(ids):
        z = {"MUSS": 0, "SOLLTE": 0, "KANN": 0}
        for cid in ids:
            z[part_prop_value(controls[cid], "statement", "modal_verb")] += 1
        return z

    eintraege = []
    for tid in sorted(definitionen, key=natural_id_key):
        begriff, definition = definitionen[tid]
        ids = sorted(je.get(tid, []), key=natural_id_key)
        if not ids:
            continue  # eine Gefaehrdung ohne Anforderung bekommt keine Seite (aktuell trifft das keine)
        z = zaehlen(ids)
        eintraege.append((tid, begriff, ids, z))
        je_praktik = {}
        for cid in ids:
            je_praktik[praktik_von(cid)] = je_praktik.get(praktik_von(cid), 0) + 1
        beschr = (
            f"Die {plural(len(ids))}, die der Grundschutz++-Katalog der elementaren Gefährdung {tid} ({begriff}) "
            f"zuordnet, davon {z['MUSS']} MUSS. Zuordnung laut Katalog, keine Risikobewertung."
        )
        lines = [
            "---\n",
            f"title: {yaml_quote(f'{tid} – {begriff}')}\n",
            "description: " + yaml_quote(beschr) + "\n",
            "---\n\n",
            pagefind_section("Gefährdung"),
            f"**{plural(len(ids))}** ordnet der Katalog der elementaren Gefährdung {tid} zu: "
            f"{z['MUSS']} MUSS, {z['SOLLTE']} SOLLTE, {z['KANN']} KANN.\n",
            "**Was die Zuordnung ist:** die Angabe des BSI im Katalog, welche Gefährdungen eine Anforderung abdeckt. "
            "Sie ist keine Risikobewertung und sagt nicht, ob die Gefährdung für eine Institution gilt oder wie hoch "
            "das Risiko ist. Das entscheidet die Risikoanalyse der Institution.\n",
            "**Definition des BSI**\n",
            # Zeile fuer Zeile als Zitat, Leerzeilen bleiben Absatzgrenzen (">" allein), sonst verschmelzen
            # Absaetze und Listen der Definition zu einem Block.
            "\n".join(f"> {mdx_safe(zeile)}" if zeile.strip() else ">" for zeile in definition.split("\n")) + "\n",
            f"Quelle: [BSI, basethreats.csv]({GEFAEHRDUNG_QUELLE_URL}), CC BY-SA 4.0.\n",
            "Nach Praktik: "
            + ", ".join(
                f"[{pid} {mdx_safe(praktik_titel.get(pid, ''))}](/grundschutzpp/{pid.lower()}/) ({n})"
                for pid, n in sorted(je_praktik.items(), key=lambda kv: natural_id_key(kv[0]))
            ).replace("  ", " ")
            + ".\n",
            f"## Anforderungen ({len(ids)}) {heading_anchor('anforderungen')}\n",
            render_anforderungs_tabelle("anforderungen", ids, controls, control_index, lambda cid: f"Praktik {praktik_von(cid)}"),
            "Alle Gefährdungen: [Gefährdungen im Katalog](/gefaehrdungen/).\n",
        ]
        (GEFAEHRDUNGEN_OUT_DIR / f"{gefaehrdung_slug(tid)}.mdx").write_text("\n".join(lines))

    insgesamt = sum(len(ids) for _, _, ids, _ in eintraege)
    # "Des BSI" heisst: alle in basethreats.csv definierten, nicht nur die mit eigener Seite. Den Bereich aus den
    # echten IDs nehmen, nicht "G 0.1 bis G 0.<Anzahl>": das setzte lueckenlos vergebene Nummern voraus.
    reihenfolge = sorted(definitionen, key=natural_id_key)
    bereich = f"{reihenfolge[0]} bis {reihenfolge[-1]}"
    unbenutzt = [tid for tid in reihenfolge if not je.get(tid)]
    unbenutzt_satz = (
        f" {', '.join(unbenutzt)} ordnet der Katalog keiner Anforderung zu; "
        f"{'sie hat' if len(unbenutzt) == 1 else 'sie haben'} deshalb keine eigene Seite."
        if unbenutzt else ""
    )
    index = [
        "---\n",
        f"title: {yaml_quote('Gefährdungen im Katalog')}\n",
        "description: "
        + yaml_quote(
            f"Die {len(definitionen)} elementaren Gefährdungen des BSI und die Anforderungen, die der Grundschutz++-Katalog "
            "jeder zuordnet. Zuordnung laut Katalog, keine Risikobewertung."
        )
        + "\n",
        "---\n\n",
        pagefind_section("Gefährdung"),
        f"Der Katalog ordnet jeder Anforderung null bis mehrere der {len(definitionen)} elementaren Gefährdungen ({bereich}) "
        f"zu, insgesamt {insgesamt} Zuordnungen bei {len(controls)} Anforderungen. Diese Seiten "
        "drehen das um: je Gefährdung die Definition des BSI und die Anforderungen, die der Katalog ihr zuordnet."
        + unbenutzt_satz
        + "\n",
        "**Was die Zuordnung ist:** die Angabe des BSI im Katalog. Sie ist keine Risikobewertung. Ob eine Gefährdung "
        "für eine Institution gilt und wie hoch das Risiko ist, entscheidet die Risikoanalyse der Institution. Eine "
        "Gefährdung mit vielen Anforderungen ist deshalb nicht automatisch die wichtigere.\n",
        '<table class="vergleich-table zahlen-tabelle">\n',
        "<thead><tr><th>Gefährdung</th><th>Anforderungen</th><th>davon MUSS</th></tr></thead>\n<tbody>\n",
    ]
    for tid, begriff, ids, z in eintraege:
        index.append(
            f'<tr data-slug="{gefaehrdung_slug(tid)}"><td><a href="/gefaehrdungen/{gefaehrdung_slug(tid)}/">{tid} – {mdx_safe(begriff)}</a></td>'
            f"<td>{len(ids)}</td><td>{z['MUSS']}</td></tr>\n"
        )
    index.append("</tbody>\n</table>\n")
    (GEFAEHRDUNGEN_OUT_DIR / "index.mdx").write_text("\n".join(index))
    return len(eintraege)


def render_vergleich_index(by_baustein, baustein_links):
    by_layer = {}
    for baustein_id, entries in by_baustein.items():
        by_layer.setdefault(baustein_id.split(".")[0], []).append((baustein_id, entries))

    total = sum(len(entries) for entries in by_baustein.values())
    rel_counts = {}
    for entries in by_baustein.values():
        for _, rel, _ in entries:
            rel_counts[rel] = rel_counts.get(rel, 0) + 1
    legend = [
        f"   - **{relationship_label(rel)}** ({rel_counts[rel]}): {RELATIONSHIP_HINTS[rel]}\n"
        for rel in RELATIONSHIP_LABELS
        if rel in rel_counts
    ]

    lines = [
        "---\n",
        f"title: {yaml_quote('Vergleich: Altes Kompendium ↔ Grundschutz++')}\n",
        f"description: {yaml_quote(f'Für {len(by_baustein)} Bausteine des IT-Grundschutz-Kompendiums (Edition 2023) die Nachfolge-Anforderungen im Grundschutz++-Katalog – {total} Zuordnungen aus der Mapping-Datei des BSI (Entwurf).')}\n",
        "---\n",
        "\n",
        VERGLEICH_FILTER_IMPORT,
        "\n",
        pagefind_section("Vergleich"),
        "Grundschutz++ löst das bisherige IT-Grundschutz-Kompendium schrittweise "
        "ab (siehe [Status & Zeitplan](/grundschutzpp/zeitplan/)). Wer heute nach "
        "dem Kompendium arbeitet, will wissen: Was wird aus meiner Anforderung? "
        "Das BSI hat dafür eine Mapping-Datei veröffentlicht "
        "(`ITGS-to-GS++-mapping_collection.json`). Diese Seite macht sie lesbar: "
        f"{total} Zuordnungen von alten Teilanforderungen zu Grundschutz++-Anforderungen, "
        f"sortiert nach den {len(by_baustein)} Bausteinen, für die das BSI "
        f"Zuordnungen angibt (von {len(baustein_links)} Bausteinen im Kompendium; "
        f"für die übrigen {len(baustein_links) - len(by_baustein)} gibt es keine, "
        "siehe [unten](#ohne-zuordnung)).\n",
        "\n",
        "Das Mapping ordnet nicht ganze Anforderungen zu, sondern Teilanforderungen: die einzelnen Vorgaben "
        "mit Modalverb (MUSS, SOLLTE …), in der Datei als `-UA.1`, `-UA.2` gezählt. Ein Satz kann mehrere "
        "davon enthalten. Ein Ziel nennt es für "
        f"{sum(map(len, LUECKEN['alle'].values())) - sum(map(len, LUECKEN['ohne'].values()))} der "
        f"{sum(map(len, LUECKEN['alle'].values()))} Teilanforderungen des Kompendiums.{schwerpunkt_satz()}\n",
        "\n",
        render_mapping_notice(by_baustein, baustein_links, total),
        render_korrektur_note([e for entries in by_baustein.values() for e in entries]) or render_frueher_note(),
        "## So gehst du vor\n",
        "\n",
        "1. Suche unten deinen Baustein, z. B. `OPS.1.1.5`, oder tippe die ID ins Filterfeld unten.\n",
        "2. Auf der Baustein-Seite siehst du die Zuordnungen, die das BSI nennt: alte Teilanforderung und "
        "neue Anforderung, mit Link in den Katalog. Darunter steht, für welche Teilanforderungen es kein "
        "Ziel nennt.\n",
        "3. Der Beziehungstyp sagt, wie genau die beiden zusammenpassen:\n",
        "\n",
        *legend,
        "\n",
        "Der alte Anforderungstext steht hier bewusst nicht (siehe "
        "[ADR-0005](https://github.com/grundschutz-docs/docs/blob/main/adr/0005-vorgaenger-anforderung-alt-neu.md)), "
        "nur Struktur und Links. Den Baustein selbst gibt es beim BSI als PDF, "
        "verlinkt in der Spalte „Original\".\n",
        "\n",
        "<VergleichFilter />\n",
        "\n",
    ]
    for layer_id in sorted(by_layer, key=lambda lid: list(KOMPENDIUM_LAYERS).index(lid) if lid in KOMPENDIUM_LAYERS else 99):
        layer_name = KOMPENDIUM_LAYERS.get(layer_id, layer_id)
        lines += [
            '<div class="vergleich-section not-content">\n',
            f"## {layer_id} {layer_name}\n",
            "\n",
            '<div class="table-scroll" tabindex="0">\n',
            '<table class="vergleich-table">\n',
            "<thead><tr><th>Baustein</th><th>Zuordnungen</th><th>Original</th></tr></thead>\n",
            "<tbody>\n",
        ]
        for baustein_id, entries in sorted(by_layer[layer_id]):
            pdf = baustein_links.get(baustein_id)
            title = baustein_title(baustein_id, pdf)
            pdf_cell = (
                f'<a href="{pdf}" target="_blank" rel="noopener noreferrer">PDF beim BSI</a>'
                if pdf
                else "—"
            )
            lines.append(
                f'<tr><td><a class="old-id" href="/vergleich/{baustein_slug(baustein_id)}/">{baustein_id}</a>'
                f' <span class="new-title">{title}</span></td>'
                f"<td>{len(entries)}</td><td>{pdf_cell}</td></tr>\n"
            )
        lines += ["</tbody>\n", "</table>\n", "</div>\n", "</div>\n", "\n"]

    ohne = sorted(set(baustein_links) - set(by_baustein))
    if ohne:
        lines += [
            '<div class="vergleich-section not-content">\n',
            f"## Bausteine ohne Zuordnung {heading_anchor('ohne-zuordnung')}\n",
            "\n",
            f"<p>Für diese {len(ohne)} Bausteine enthält die Mapping-Datei des BSI keine "
            "Zuordnung. Das heißt nicht, dass ihre Themen im neuen Katalog fehlen, "
            "sondern nur, dass das BSI sie nicht ausdrücklich zugeordnet hat. Ob "
            "und wo die Inhalte aufgehen, haben wir nicht Anforderung für "
            "Anforderung geprüft.</p>\n",
            "\n",
            '<div class="table-scroll" tabindex="0">\n',
            '<table class="vergleich-table">\n',
            "<thead><tr><th>Baustein</th><th>Original</th></tr></thead>\n",
            "<tbody>\n",
        ]
        for baustein_id in ohne:
            pdf = baustein_links.get(baustein_id)
            pdf_cell = (
                f'<a href="{pdf}" target="_blank" rel="noopener noreferrer">PDF beim BSI</a>'
                if pdf
                else "—"
            )
            lines.append(
                f'<tr><td><span class="old-id">{baustein_id}</span>'
                f' <span class="new-title">{baustein_title(baustein_id, pdf)}</span></td>'
                f"<td>{pdf_cell}</td></tr>\n"
            )
        lines += ["</tbody>\n", "</table>\n", "</div>\n", "</div>\n", "\n"]
    return "".join(lines)


def catalog_source(catalog):
    """Zitierfaehige Angaben zum Katalogstand aus den OSCAL-Metadaten."""
    meta = catalog.get("metadata") or {}
    version = (meta.get("version") or "")[:10]
    doc_ids = meta.get("document-ids") or []
    return {
        "titel": meta.get("title") or "Anwenderkatalog Grundschutz++",
        "version": version,
        "dokument_id": doc_ids[0].get("identifier") if doc_ids else None,
    }


def render_source_block(src, praktik_id=None):
    """Katalogstand und Zitierhinweis am Kopf jeder Katalogseite.

    Zwei verschiedene Fragen, die beide vor dem Inhalt kommen:

    "Ist das aktuell?" -- der Katalogstand stand bisher nirgends auf der
    Seite. Wer pruefen will, ob hier der heutige Katalog steht, musste ins
    Repo schauen.

    "Wie zitiere ich das?" -- ein ISB liest hier und belegt im Auditnachweis
    das BSI-Original, so wie es sein soll. Diese Seite zitierfaehig machen zu
    wollen waere falsch; das Zitieren des Originals leicht zu machen ist die
    richtige Antwort darauf. Die Anforderungs-ID ist der stabile Schluessel,
    die Katalogversion der Stand -- beides steht jetzt da, zusammengesetzt
    muss es niemand mehr selbst.

    Im <details>, weil es Referenzapparat ist: wichtig fuer den, der es
    braucht, unsichtbar fuer alle anderen.
    """
    zeile = f"Katalogstand: {format_iso_date(src['version'])}" if src["version"] else "Katalogstand unbekannt"
    doc = f"Dokument-ID {src['dokument_id']} (RFC 9562), " if src["dokument_id"] else ""
    # Wer ueber Suche oder ein Sprachmodell mitten in einer Praktik einsteigt, sieht die
    # ISB-Seite nie. Der Excel-Link fuehrt auf die Exportseite mit dieser Praktik
    # vorgewaehlt, die CSV laedt direkt (eine fertige xlsx je Praktik gibt es nicht, ihre
    # Bytes aenderten sich bei jedem Sync-Lauf).
    export_line = ""
    if praktik_id:
        export_line = (
            f'<p>Diese Praktik als Tabelle: <a href="/export/?praktik={praktik_id}">Excel exportieren</a> · '
            f'<a href="/downloads/grundschutzpp-anforderungen-{praktik_id.lower()}.csv" download>CSV</a></p>\n'
        )
    return (
        '<div class="source-note">\n'
        f"<p>{zeile} — Quelle: "
        '<a href="https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek" '
        'target="_blank" rel="noopener noreferrer">BSI Stand-der-Technik-Bibliothek</a>.</p>\n'
        + (export_line if praktik_id else "")
        + "<details>\n<summary>Eine Anforderung von dieser Seite zitieren</summary>\n"
        "<p>Maßgeblich ist immer das Original, nicht diese Aufbereitung. "
        f"Zitierfähig ist: BSI, <em>{src['titel']}</em>, Version "
        f"{src['version'] or '—'}, {doc}"
        "Anforderung <em>&lt;ID&gt;</em> — wobei die ID die Kennung neben "
        "der jeweiligen Überschrift ist, etwa <code>GC.5.1.1</code>. "
        "Das BSI hat IDs schon neu vergeben. Zum Zitat gehören deshalb Titel und Katalogstand.</p>\n"
        "<p><strong>Kurzlink:</strong> "
        f"<code>{EXPORT_SITE_URL.split('://', 1)[-1]}/GC.5.1.1</code> führt direkt zur Anforderung, "
        "für Tickets, Wikis und Audit-Dokumente. Der Knopf „Kurzlink“ bei den Kennzeichen jeder Anforderung "
        "kopiert ihn mit Titel und Katalogstand.</p>\n"
        "</details>\n"
        + ("<KennzeichenLegende />\n" if praktik_id else "")
        + "</div>\n\n"
    )


def format_iso_date(iso):
    """2026-09-10 -> 10. September 2026."""
    monate = (
        "Januar", "Februar", "März", "April", "Mai", "Juni",
        "Juli", "August", "September", "Oktober", "November", "Dezember",
    )
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{d.day}. {monate[d.month - 1]} {d.year}"


def write_mdx(path, frontmatter, body, section=None):
    needs_control_meta = "<ControlMeta" in body
    prefix = CONTROL_META_IMPORT if needs_control_meta else ""
    if "<KennzeichenLegende" in body:
        prefix += KENNZEICHEN_LEGENDE_IMPORT
    if prefix:
        prefix += "\n"
    marker = pagefind_section(section) if section else ""
    path.write_text(frontmatter + prefix + marker + body)


# --- Aenderungsprotokoll ------------------------------------------------------
# Vergleicht die veroeffentlichten Staende des BSI-Katalogs aus der Git-Historie des
# BSI-Repos und schreibt src/data/changelog.json. Die Seite /aenderungen/ liest nur
# diese Datei. Der Vergleich nennt Fakten ("hier stand vorher X, jetzt Y") und
# bewertet nichts.
#
# Inkrementell: je BSI-Commit, der den Katalog aendert, entsteht genau ein Eintrag,
# Schluessel ist der Commit. Ein Lauf berechnet nur Commits, die noch nicht in der
# Datei stehen, und laedt dafuer je zwei Staende des Katalogs (je ~5 MB). Fehlt die
# Historie (flacher Klon wie im Sync-Workflow bisher), bleibt die Datei unveraendert
# und der Lauf sagt es.
CHANGELOG_FILE = DATA_OUT_DIR / "changelog.json"
# Format 2 (2026-12-18): Anforderungen werden ueber ihre UUID (alt-identifier) verglichen, nicht ueber die ID. Das
# BSI vergibt IDs neu (am 2026-11-23 zeigten danach 13 IDs auf eine andere Anforderung). Format 1 hatte ueber die ID
# verglichen und daraus 12 neue, 11 entfernte und 13 faelschlich "geaenderte" Anforderungen gemacht. Eine Datei in
# einem anderen Format wird beim naechsten Lauf mit Historie vollstaendig neu berechnet.
# 3 (2026-12-19): Platzhalter der Label-Form ("{{Label}}") in den Feldern als [Label] wie die insert-Form; die
# Eintraege werden dafuer einmal neu berechnet (vorher standen 9 roh im Protokoll).
CHANGELOG_FORMAT = 3
CHANGELOG_COMMIT_URL = "https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek/commit"

# (Schluessel, Bezeichnung auf der Seite). Reihenfolge = Reihenfolge auf der Seite.
CHANGELOG_FIELDS = [
    ("titel", "Titel"),
    ("anforderung", "Anforderung"),
    ("erlaeuterung", "Erläuterung"),
    ("pflichtgrad", "Pflichtgrad"),
    ("stufe", "Sicherheitsstufe"),
    ("aufwand", "Aufwand"),
    ("ergebnis", "Ergebnis"),
    ("ergebnis_zusatz", "Ergebnis, Zusatz"),
    ("dokument", "Dokumentiert in"),
    ("zielobjekte", "Zielobjektkategorien"),
    ("gefaehrdungen", "Gefährdungen"),
    ("tags", "Tags"),
]
CHANGELOG_TEXT_FIELDS = {"titel", "anforderung", "erlaeuterung", "ergebnis", "ergebnis_zusatz"}


def _git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()[:200]}")
    return r.stdout


_CHANGELOG_STAENDE = {}


def changelog_history(catalog_file):
    """[(commit, ISO-Datum)] aller freigegebenen Staende, in denen sich der Katalog geaendert hat, aelteste zuerst.

    Seit Etappe 4 (catalog ADR 0005) aus der Geschichte der Freigaben in catalog, nicht mehr aus der des BSI: jeder
    Stand wird dort per git archive geholt und vom Leser geprueft (freigabe.geschichte). commit und Datum sind
    bsi_commit und bsi_datum der Freigabe, also dieselben Werte wie frueher aus dem BSI-Repository. Gegenprobe am
    2026-12-20: changelog.json aus den 20 Freigaben neu berechnet ist Byte fuer Byte gleich dem bisherigen.
    Ein flacher Checkout von catalog haelt an (freigabe.geschichte), statt still Staende zu verlieren."""
    rel = freigabe.read_freigabe.CATALOG_PATH
    staende = freigabe.geschichte(FREIGABE_REPO, rel)
    _CHANGELOG_STAENDE.clear()
    _CHANGELOG_STAENDE.update({c: daten for c, _, daten in staende})
    return "freigabe", rel, [(c, datum) for c, datum, _ in staende]


def changelog_load(top, rel, commit):
    # Die Historie mischt beide Formate: vor 2026-12-18 lesbare ids, danach "_<uuid>".
    return normalisiere_bsi_format(json.loads(_CHANGELOG_STAENDE[commit])["catalog"])


def strip_internal(node):
    # Die "alt-identifier" sind die Identitaet, kein Inhalt: Verglichen wird ueber sie (changelog_normalize), im
    # Inhaltsvergleich stehen sie deshalb nicht. Stabil sind sie bei Anforderungen und Parametern; die UUID des
    # Katalogs selbst und die des Back-Matter wechseln mit jedem Stand, stehen aber nicht in den Knoten.
    if isinstance(node, dict):
        # "practice" (seit 2026-12-18 an jeder Anforderung) nennt den Titel der Praktik. Kein eigener Inhalt der
        # Anforderung, sondern eine zweite Angabe des BSI zu ihrer Stelle; im Vergleich saehe sonst jede Anforderung des
        # ersten Stands damit geaendert aus. Dass sie zum Baum passt, prueft check_practice_prop() (vier bekannte
        # Ausnahmen: RISK.1.x sagen "Risikomanagement", der Baum RRM bzw. RBT).
        # Die Reihenfolge der props ist kein Inhalt: am 2026-12-18 hat das BSI sie bei 905 Anforderungen umgestellt,
        # sonst unveraendert. Sortiert wird stabil nach dem Namen.
        return {
            k: strip_internal(
                sorted((p for p in v if p.get("name") not in ("alt-identifier", "practice")), key=lambda p: str(p.get("name")))
                if k == "props" else v
            )
            for k, v in node.items()
        }
    if isinstance(node, list):
        return [strip_internal(x) for x in node]
    return node


def changelog_ids(catalog):
    """(ID der Anforderung -> UUID, ID des Parameters -> Label) eines Stands."""
    anf, par = {}, {}
    for g in catalog["groups"]:
        for c in collect_controls(g):
            anf[c["id"]] = control_uuid(c)
            for p in c.get("params", []) or []:
                par[p["id"]] = "[" + p.get("label", p["id"]) + "]"
    return anf, par


def changelog_param_uuids(catalog):
    """UUID der Anforderung -> UUIDs ihrer Parameter in der Reihenfolge von "params"."""
    return {control_uuid(c): [param_uuid(p) for p in c.get("params", []) or []] for g in catalog["groups"] for c in collect_controls(g)}


CHANGELOG_PARAM_RE = re.compile(r"(\{\{\s*insert:\s*param,\s*)([A-Za-z0-9._-]+)(\s*\}\})")


def changelog_ohne_kennungen(node, anf, par):
    """Der Knoten ohne alles, was nur der lesbaren ID folgt: die Schluessel "id" (Teile wie "DET.3.1.5_stm" und
    Parameter wie "det.3.4-prm1" tragen die ID der Anforderung im Namen) fallen weg, Verweise "#<ID>" werden zur
    UUID der Anforderung und Platzhalter in Texten zum Label ihres Parameters (par: Parameter-ID -> Label). Sonst saehe
    eine Umnummerierung wie eine inhaltliche Aenderung aus. Die UUIDs der Parameter vergleicht changelog_entry()
    eigens: Das BSI hat sie am 2026-08-13 einmal alle neu vergeben."""
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k == "id":
                continue
            if k == "href" and isinstance(v, str) and v.startswith("#") and v[1:] in anf:
                out[k] = "#" + anf[v[1:]]
            else:
                out[k] = changelog_ohne_kennungen(v, anf, par)
        return out
    if isinstance(node, list):
        return [changelog_ohne_kennungen(x, anf, par) for x in node]
    if isinstance(node, str) and "insert:" in node:
        return CHANGELOG_PARAM_RE.sub(lambda m: m.group(1) + par.get(m.group(2), m.group(2)) + m.group(3), node)
    return node


def changelog_nodes(catalog):
    """UUID -> Knoten ohne Unteranforderungen, ohne die internen UUIDs und ohne alles, was nur der ID folgt."""
    anf, par = changelog_ids(catalog)
    return {
        control_uuid(c): changelog_ohne_kennungen(strip_internal({k: v for k, v in c.items() if k != "controls"}), anf, par)
        for g in catalog["groups"]
        for c in collect_controls(g)
    }


def changelog_normalize(catalog):
    """UUID -> {"id", "praktik", "felder": angezeigte Felder, "signatur": der ganze Knoten ohne Kennungen}."""
    params = build_params_index(catalog)
    nodes = changelog_nodes(catalog)
    out = {}

    def lst(value, sort=True):
        items = [x.strip() for x in (value or "").split(",") if x.strip()]
        return ", ".join(sorted(items) if sort else items)

    for group in catalog["groups"]:
        for c in collect_controls(group):
            u = control_uuid(c)
            out[u] = {
                "id": c["id"],
                "praktik": group["id"],
                "felder": {
                    "titel": c.get("title", ""),
                    "anforderung": export_plain_text(part_text(c, "statement"), params),
                    "erlaeuterung": export_plain_text(part_text(c, "guidance"), params),
                    "pflichtgrad": part_prop_value(c, "statement", "modal_verb") or "",
                    "stufe": prop_value(c, "sec_level") or "",
                    "aufwand": prop_value(c, "effort_level") or "",
                    "ergebnis": mit_platzhaltern(part_prop_value(c, "statement", "result"), params) or "",
                    "ergebnis_zusatz": mit_platzhaltern(part_prop_value(c, "statement", "result_specification"), params) or "",
                    "dokument": part_prop_value(c, "statement", "documentation") or "",
                    "zielobjekte": lst(part_prop_value(c, "statement", "target_object_categories")),
                    "gefaehrdungen": lst(prop_value(c, "threats")),
                    "tags": lst(prop_value(c, "tags")),
                },
                "signatur": json.dumps(nodes[u], sort_keys=True, ensure_ascii=False),
            }
    return out


def changelog_word_diff(alt, neu):
    """Wortweiser Vergleich als Liste von [Zeichen, Text]: "=" gleich, "-" entfernt, "+" neu.

    Ein gleicher Abschnitt, der nur aus Leerraum besteht und zwischen zwei Aenderungen
    liegt, gehoert zur Aenderung: sonst waere "Ausgabe, Registrierung und Zuordnung"
    drei einzelne Treffer statt einer zusammenhaengenden Aenderung."""
    a = re.findall(r"\s+|\S+", alt)
    b = re.findall(r"\s+|\S+", neu)
    blocks = []  # [Art "e" gleich / "c" geaendert, Text alt, Text neu]
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        blocks.append(["e" if op == "equal" else "c", "".join(a[i1:i2]), "".join(b[j1:j2])])
    for k in range(1, len(blocks) - 1):
        if blocks[k][0] == "e" and not blocks[k][1].strip() and blocks[k - 1][0] == "c" and blocks[k + 1][0] == "c":
            blocks[k][0] = "c"
    merged = []
    for art, at, bt in blocks:
        if merged and merged[-1][0] == art == "c":
            merged[-1][1] += at
            merged[-1][2] += bt
        else:
            merged.append([art, at, bt])
    segs = []
    for art, at, bt in merged:
        if art == "e":
            segs.append(["=", at])
        else:
            if at:
                segs.append(["-", at])
            if bt:
                segs.append(["+", bt])
    return segs


def changelog_paths(a, b, pre=""):
    """Pfade (JSON-artig, z. B. "class" oder "parts[1]/prose"), an denen zwei Knoten verschieden sind."""
    if type(a) is not type(b):
        yield pre
    elif isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            sub = f"{pre}/{k}" if pre else k
            if k not in a or k not in b:
                yield sub
            else:
                yield from changelog_paths(a[k], b[k], sub)
    elif isinstance(a, list):
        if len(a) != len(b):
            yield pre
            return
        for i, (x, y) in enumerate(zip(a, b)):
            yield from changelog_paths(x, y, f"{pre}[{i}]")
    elif a != b:
        yield pre


def changelog_value_at(node, path):
    """Der Wert am Pfad, oder None, wenn es ihn in diesem Knoten nicht gibt: changelog_paths() meldet auch Schluessel,
    die nur in einem der beiden Staende stehen (am 2026-12-18 bekamen 12 Anforderungen erstmals "links")."""
    for tok in re.findall(r"/?([^/\[\]]+)|\[(\d+)\]", path):
        if tok[0]:
            if not isinstance(node, dict) or tok[0] not in node:
                return None
            node = node[tok[0]]
        else:
            if not isinstance(node, list) or int(tok[1]) >= len(node):
                return None
            node = node[int(tok[1])]
    return node


def changelog_entry(old_cat, new_cat, new_commit, new_date, old_commit, threat_labels):
    """Ein Eintrag des Aenderungsprotokolls. Identitaet ist die UUID der Anforderung (alt-identifier), nie die ID.

    - neu / entfernt: UUIDs, die es nur im neuen / nur im alten Stand gibt (genannt mit ihrer ID dort).
    - umnummeriert: dieselbe Anforderung traegt eine andere ID.
    - neu_vergeben: eine ID, die es vorher und nachher gibt, bezeichnet jetzt eine andere Anforderung. Fuer wen die
      ID in einer Tabelle steht, ist das der gefaehrlichste Fall.
    - aenderungen: inhaltliche Aenderungen derselben Anforderung, unter ihrer neuen ID ("alte_id", wenn umnummeriert)."""
    old, new = changelog_normalize(old_cat), changelog_normalize(new_cat)
    old_nodes, new_nodes = changelog_nodes(old_cat), changelog_nodes(new_cat)
    old_par, new_par = changelog_param_uuids(old_cat), changelog_param_uuids(new_cat)
    changes, technisch, umnummeriert = [], {}, []
    for u in sorted(set(old) & set(new), key=lambda x: new[x]["id"]):
        o, n = old[u], new[u]
        if o["id"] != n["id"]:
            umnummeriert.append({"alt": o["id"], "neu": n["id"], "titel": n["felder"]["titel"], "uuid": u})
        felder = []
        for key, label in CHANGELOG_FIELDS:
            if o["felder"][key] != n["felder"][key]:
                f = {"feld": key, "name": label, "alt": o["felder"][key], "neu": n["felder"][key]}
                if key in CHANGELOG_TEXT_FIELDS and f["alt"] and f["neu"]:
                    f["diff"] = changelog_word_diff(f["alt"], f["neu"])
                if key == "gefaehrdungen":
                    ids = [x.strip() for x in (f["alt"] + "," + f["neu"]).split(",") if x.strip()]
                    f["bezeichnungen"] = {x: threat_labels[x] for x in dict.fromkeys(ids) if x in threat_labels}
                felder.append(f)
        if felder:
            eintrag = {"id": n["id"], "uuid": u, "titel": n["felder"]["titel"], "praktik": n["praktik"], "felder": felder}
            if o["id"] != n["id"]:
                eintrag["alte_id"] = o["id"]
            changes.append(eintrag)
        elif o["signatur"] != n["signatur"] or old_par[u] != new_par[u]:
            # Der Knoten ist anders, aber nichts davon steht auf der Seite (z. B. ein
            # interner Klassenname). Nach Feldpfad zusammengefasst, mit einem Beispiel.
            if old_par[u] != new_par[u]:
                t = technisch.setdefault("params[]/alt-identifier", {"pfad": "params[]/alt-identifier", "ids": [], "beispiel": None})
                t["ids"].append(n["id"])
                if t["beispiel"] is None:
                    t["beispiel"] = {"id": n["id"], "alt": json.dumps(old_par[u]), "neu": json.dumps(new_par[u])}
            for pfad in changelog_paths(old_nodes[u], new_nodes[u]):
                allg = re.sub(r"\[\d+\]", "[]", pfad)
                t = technisch.setdefault(allg, {"pfad": allg, "ids": [], "beispiel": None})
                t["ids"].append(n["id"])
                if t["beispiel"] is None:
                    t["beispiel"] = {
                        "id": n["id"],
                        "alt": json.dumps(changelog_value_at(old_nodes[u], pfad), ensure_ascii=False)[:160],
                        "neu": json.dumps(changelog_value_at(new_nodes[u], pfad), ensure_ascii=False)[:160],
                    }
    # Dieselbe Anforderung unter neuer UUID? Gleicher Titel und Text bei einer entfallenen und einer neuen UUID heisst
    # fast sicher, dass das BSI die UUID gewechselt hat. Dann waeren "entfernt" und "neu" falsch, und alles, was an der
    # alten UUID haengt (Vergleichsseiten, Stand von Nutzern), verloere still seine Verbindung. Nicht raten: anhalten.
    inhalt = lambda v: (v["felder"]["titel"], v["felder"]["anforderung"])
    weg = {inhalt(old[u]): u for u in set(old) - set(new)}
    gewechselt = [(old[weg[inhalt(new[u])]]["id"], new[u]["id"]) for u in set(new) - set(old) if inhalt(new[u]) in weg]
    if gewechselt:
        raise SystemExit(
            f"Aenderungsprotokoll {new_commit[:7]}: {len(gewechselt)} Anforderungen haben bei gleichem Titel und Text eine neue "
            f"UUID bekommen (alte ID -> neue ID): {sorted(gewechselt)[:5]}\n"
            "Die UUID galt als dauerhafte Kennung. Erst klaeren, ob das BSI die UUIDs bewusst neu vergeben hat, und was das "
            "fuer Vergleichsseiten, Katalogdatei und gespeicherte Staende bedeutet. Nicht still als entfernt und neu fuehren."
        )
    alt_je_id = {v["id"]: u for u, v in old.items()}
    neu_je_id = {v["id"]: u for u, v in new.items()}
    neu_vergeben = [
        {
            "id": i,
            "vorher": old[alt_je_id[i]]["felder"]["titel"],
            "vorher_jetzt": new[alt_je_id[i]]["id"] if alt_je_id[i] in new else None,
            "jetzt": new[neu_je_id[i]]["felder"]["titel"],
        }
        for i in sorted(set(alt_je_id) & set(neu_je_id))
        if alt_je_id[i] != neu_je_id[i]
    ]
    return {
        "commit": new_commit,
        "veroeffentlicht": new_date,
        "vorgaenger": old_commit,
        "katalog_version": new_cat["metadata"].get("version"),
        "neu": sorted(new[u]["id"] for u in set(new) - set(old)),
        "entfernt": sorted(old[u]["id"] for u in set(old) - set(new)),
        "umnummeriert": umnummeriert,
        "neu_vergeben": neu_vergeben,
        "aenderungen": changes,
        "technische_aenderungen": [
            {**t, "anzahl": len(t["ids"])} for t in sorted(technisch.values(), key=lambda t: (-len(t["ids"]), t["pfad"]))
        ],
    }


def update_changelog(catalog_file, threat_labels=None):
    """Haengt Eintraege fuer Katalog-Commits an, die noch nicht in changelog.json stehen."""
    threat_labels = load_basethreats() if threat_labels is None else threat_labels
    top, rel, history = changelog_history(catalog_file)
    data = json.loads(CHANGELOG_FILE.read_text()) if CHANGELOG_FILE.exists() else {"eintraege": []}
    if data.get("format") != CHANGELOG_FORMAT and len(history) >= 2:
        # Anderes Format: alles neu berechnen. Nur, wenn jeder bisherige Stand in der Historie liegt: Ein flacher
        # Klon des BSI-Repos (so war der lokale Checkout bis 2026-12-18) wuerde die aelteren Eintraege still verwerfen.
        vorhanden = {c for c, _ in history}
        fehlt = [e["commit"][:7] for e in data["eintraege"] if e["commit"] not in vorhanden]
        if data.get("basis") and data["basis"]["commit"] not in vorhanden:
            fehlt.append(data["basis"]["commit"][:7])
        if fehlt:
            raise SystemExit(
                f"changelog.json hat Format {data.get('format')} und muss neu berechnet werden, aber {len(fehlt)} Staende "
                f"fehlen in der Historie des BSI-Repos ({', '.join(fehlt[:5])}). Flacher Klon? `git fetch --unshallow`."
            )
        data = {"format": CHANGELOG_FORMAT, "basis": data.get("basis"), "eintraege": []}
    known = {e["commit"] for e in data["eintraege"]} | ({data["basis"]["commit"]} if data.get("basis") else set())
    if len(history) < 2:
        print(
            "HINWEIS: Aenderungsprotokoll nicht aktualisiert: im Git-Verlauf des Katalogs gibt es "
            f"{len(history)} Commit(s) (flacher Klon?). changelog.json bleibt unveraendert.",
            file=sys.stderr,
        )
        return {"neu": 0, "gesamt": len(data["eintraege"])}
    if not data.get("basis"):
        data["basis"] = {"commit": history[0][0], "veroeffentlicht": history[0][1]}
        known.add(history[0][0])
    added_commits = []
    cache = {}

    def load(c):
        if c not in cache:
            cache[c] = changelog_load(top, rel, c)
        return cache[c]

    for (prev_c, _), (c, date_iso) in zip(history, history[1:]):
        if c in known:
            continue
        data["eintraege"].append(changelog_entry(load(prev_c), load(c), c, date_iso, prev_c, threat_labels))
        known.add(c)
        added_commits.append(c)
    data["eintraege"].sort(key=lambda e: e["veroeffentlicht"], reverse=True)
    data["format"] = CHANGELOG_FORMAT
    data["stand"] = {"commit": history[-1][0], "veroeffentlicht": history[-1][1]}
    CHANGELOG_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {"neu": len(added_commits), "gesamt": len(data["eintraege"]), "commits": added_commits}


def check_zielobjekte(catalog):
    """Liest die Zielobjekt-Seiten zurueck und rechnet auf zwei anderen Wegen nach als
    render_zielobjekt_pages() (ADR-0011). Gleiche Regel wie bei check_export(): kein
    Test auf demselben Codepfad wie der Renderer.

    Weg 1: Anforderungen und direkte Kategorien aus dem *Rohbaum* des Katalogs, die
    Hierarchie ueber UUID/ChildOfUUID aus der frisch gelesenen BSI-Tabelle. Verglichen
    wird je Seite und Teil die Menge der IDs, nicht nur die Anzahl.
    Weg 2: die Zahlen auf der Uebersicht gegen die fertige Export-CSV, die Nutzende
    herunterladen (Spalten "Zielobjektkategorien" und "Gilt auch fuer Unterkategorien")."""
    problems = []
    with TARGETS_FILE.open(newline="", encoding="utf-8") as fh:
        zeilen = list(csv.DictReader(fh))
    name_von = {z["UUID"]: z["Zielobjekt"] for z in zeilen}
    eltern_von = {z["Zielobjekt"]: name_von.get(z["ChildOfUUID"]) for z in zeilen}

    def ueber(name):
        out, k = [], eltern_von.get(name)
        while k and k not in out:
            out.append(k)
            k = eltern_von.get(k)
        return out

    direkt_von = {}

    def sammle(knoten):
        for c in knoten.get("controls", []):
            st = next(p for p in c["parts"] if p["name"] == "statement")
            v = next((x["value"] for x in st["props"] if x["name"] == "target_object_categories"), "")
            direkt_von[c["id"]] = {x.strip() for x in v.split(",") if x.strip()}
            sammle(c)
        for g in knoten.get("groups", []):
            sammle(g)

    sammle(json.loads(katalog_text())["catalog"])
    ohne = {cid for cid, ks in direkt_von.items() if not ks}

    erwartet = {}
    for name in eltern_von:
        direkt = {cid for cid, ks in direkt_von.items() if name in ks}
        teile = {"direkt": direkt}
        for a in ueber(name):
            teile[f"geerbt:{a}"] = {cid for cid, ks in direkt_von.items() if a in ks} - direkt
        erwartet[tag_slug(name)] = teile

    # Seiten zurueckgelesen: je Teil die IDs der Tabellenzeilen.
    seiten = {}
    for datei in ZIELOBJEKTE_OUT_DIR.glob("*.mdx"):
        if datei.name == "index.mdx":
            continue
        teile, aktuell = {}, None
        for zeile in datei.read_text().splitlines():
            m = re.search(r'<div class="zielobjekt-teil" data-teil="([^"]*)"', zeile)
            if m:
                aktuell = m.group(1)
                teile[aktuell] = set()
            m = re.search(r'<tr data-sec="[^"]*" data-id="([^"]+)"', zeile)
            if m and aktuell is not None:
                teile[aktuell].add(m.group(1))
        seiten[datei.stem] = teile
    if set(seiten) != set(erwartet):
        problems.append(f"Zielobjekt-Seiten weichen von den Kategorien ab (nur Seite: {sorted(set(seiten) - set(erwartet))[:3]}, nur Tabelle: {sorted(set(erwartet) - set(seiten))[:3]})")
    for slug, teile in erwartet.items():
        ist = seiten.get(slug, {})
        for teil, ids in teile.items():
            # Ein leerer Teil bekommt keine Tabelle, das ist kein Fehler.
            if ist.get(teil, set()) != ids:
                problems.append(f"{slug}, Teil {teil}: {len(ist.get(teil, set()))} Zeilen auf der Seite, Nachrechnung {len(ids)}")
        for teil in set(ist) - set(teile):
            problems.append(f"{slug}: unerwarteter Teil {teil}")

    # Weg 2: Uebersicht gegen die Export-CSV.
    with (EXPORT_OUT_DIR / "grundschutzpp-anforderungen.csv").open(newline="", encoding="utf-8-sig") as f:
        tabelle = list(csv.reader(f, delimiter=";"))
    kopf, rumpf = tabelle[0], tabelle[1:]
    col = {n: i for i, n in enumerate(kopf)}
    csv_ohne = sum(1 for r in rumpf if r[col["Zielobjektkategorien"]] == EXPORT_NO_TARGET)
    if csv_ohne != len(ohne):
        problems.append(f"Export-CSV hat {csv_ohne} Anforderungen ohne Kategorie, der Katalog {len(ohne)}")
    uebersicht = {}
    for m in re.finditer(
        r'<tr data-tiefe="(\d+)" data-slug="([a-z0-9-]+)">.*?</a>.*?</td><td>(\d+)</td><td>(\d+)</td></tr>',
        (ZIELOBJEKTE_OUT_DIR / "index.mdx").read_text(),
    ):
        uebersicht[m.group(2)] = (int(m.group(1)), int(m.group(3)), int(m.group(4)))
    if set(uebersicht) != set(erwartet):
        problems.append("Zielobjekt-Uebersicht nennt nicht genau die Kategorien der Tabelle")
    for name in eltern_von:
        eigen = lambda r: {x for x in r[col["Zielobjektkategorien"]].split("; ") if x}
        unter = lambda r: {x for x in r[col["Gilt auch für Unterkategorien"]].split("; ") if x}
        gilt = sum(1 for r in rumpf if name in eigen(r) or name in unter(r))
        direkt = sum(1 for r in rumpf if name in eigen(r))
        # (Einrueckungstiefe = Zahl der Elternkategorien, direkt, mit Vererbung)
        soll = (len(ueber(name)), direkt, gilt)
        if uebersicht.get(tag_slug(name)) != soll:
            problems.append(f"{name}: Uebersicht {uebersicht.get(tag_slug(name))}, Export-CSV {soll}")
        # Die Saetze auf der Kategorieseite nennen dieselben Zahlen, "zusammen" inklusive der ohne Kategorie.
        seitentext = (ZIELOBJEKTE_OUT_DIR / f"{tag_slug(name)}.mdx").read_text()
        genannt = "**1 Anforderung**" if gilt == 1 else f"**{gilt} Anforderungen**"
        if f"{genannt} gelten" not in seitentext:
            problems.append(f"{name}: Seitentext nennt nicht {gilt} Anforderungen")
        if f"**zusammen {gilt + csv_ohne}**" not in seitentext:
            problems.append(f"{name}: Seitentext nennt nicht zusammen {gilt + csv_ohne}")

    # Der Export-Link auf jeder Kategorieseite: genau einer, und entschluesselt der Name der Kategorie.
    for name in eltern_von:
        text = (ZIELOBJEKTE_OUT_DIR / f"{tag_slug(name)}.mdx").read_text()
        ziele = re.findall(r"\]\(/export/\?ziel=([^)&]+)\)", text)
        if [urllib.parse.unquote(z) for z in ziele] != [name]:
            problems.append(f"{name}: Export-Link auf der Kategorieseite fehlt oder zeigt auf eine andere Kategorie ({ziele})")

    # Die Zahl der Anforderungen mit zwei Kategorien im Text der Uebersicht.
    m = re.search(r"Anforderungen mit zwei Kategorien \((\d+)\)", (ZIELOBJEKTE_OUT_DIR / "index.mdx").read_text())
    zwei = sum(1 for ks in direkt_von.values() if len(ks) > 1)
    if not m or int(m.group(1)) != zwei:
        problems.append(f"Uebersicht nennt {m.group(1) if m else 'keine'} Anforderungen mit zwei Kategorien, der Katalog {zwei}")

    # Jede Pille verlinkt auf eine vorhandene Seite.
    katalogtext = "\n".join(p.read_text() for p in OUT_DIR.glob("*.mdx"))
    verlinkt = {
        slug
        for attr in re.findall(r" targets=\{\[(.*?)\]\} ", katalogtext)
        for slug in re.findall(r'\{ name: "[^"]+", slug: "([^"]+)"', attr)
    }
    if not verlinkt:
        problems.append("Keine Pille mit Zielobjekt-Link auf den Katalogseiten gefunden")
    if not verlinkt <= set(seiten):
        problems.append(f"Pillen verlinken auf Zielobjekt-Seiten, die es nicht gibt: {sorted(verlinkt - set(seiten))[:3]}")

    if problems:
        raise SystemExit("Zielobjekt-Seiten passen nicht zum Katalog:\n  - " + "\n  - ".join(problems))
    print(f"Zielobjekt-Seiten ok: {len(seiten)} Seiten, je Teil gegen den Rohkatalog und die Export-CSV nachgerechnet")


def check_zusammenhang(catalog):
    """Liest die Praktikseiten zurueck und rechnet die Verweise (Voraussetzung, verwandt) gegen den Rohtext des
    Katalogs nach -- mit eigenem Code, nicht mit build_zusammenhang(), das die Seiten erzeugt hat."""
    problems = []
    roh = json.loads(katalog_text())["catalog"]
    vor, vor_von, verw = {}, {}, {}

    def walk(node):
        for c in node.get("controls", []) or []:
            for l in c.get("links", []) or []:
                ziel = l["href"].lstrip("#")
                if l["rel"] == "required":
                    vor.setdefault(c["id"], set()).add(ziel)
                    vor_von.setdefault(ziel, set()).add(c["id"])
                elif l["rel"] == "related":
                    verw.setdefault(c["id"], set()).add(ziel)
                    verw.setdefault(ziel, set()).add(c["id"])
            walk(c)
        for g in node.get("groups", []) or []:
            walk(g)

    walk(roh)
    gefunden = {"voraussetzung": {}, "voraussetzung_von": {}, "verwandt": {}}
    ueberschrift = re.compile(r"^#{3,6} ([A-Z]+(?:\.[0-9]+)+) – .*\{#\1\}\s*$", re.M)
    for datei in sorted(OUT_DIR.glob("*.mdx")):
        text = datei.read_text()
        treffer = list(ueberschrift.finditer(text))
        for i, m in enumerate(treffer):
            ende = treffer[i + 1].start() if i + 1 < len(treffer) else len(text)
            block = text[m.end():ende]
            for art, inhalt in re.findall(r'<p class="zusammenhang[^"]*" data-art="([a-z_]+)"[^>]*>(.*?)</p>', block):
                gefunden[art][m.group(1)] = set(re.findall(r'href="/grundschutzpp/[a-z]+/#([A-Z0-9.]+)"', inhalt))
    # Export: Spalte "Voraussetzungen" der CSV gegen die Voraussetzungen im Rohkatalog
    with (EXPORT_OUT_DIR / "grundschutzpp-anforderungen.csv").open(newline="", encoding="utf-8-sig") as f:
        tabelle = list(csv.reader(f, delimiter=";"))
    kopf = tabelle[0]
    if "Voraussetzungen" not in kopf:
        problems.append("CSV: Spalte 'Voraussetzungen' fehlt")
    else:
        spalte, id_spalte = kopf.index("Voraussetzungen"), kopf.index("ID")
        csv_vor = {r[id_spalte]: {x for x in r[spalte].split("; ") if x} for r in tabelle[1:]}
        if csv_vor != {i: vor.get(i, set()) for i in csv_vor}:
            problems.append("CSV: Spalte 'Voraussetzungen' weicht vom Katalogtext ab")
    for art, erwartet in (("voraussetzung", vor), ("voraussetzung_von", vor_von), ("verwandt", verw)):
        if gefunden[art] != {k: v for k, v in erwartet.items() if v}:
            problems.append(f"{art}: die Seiten weichen vom Katalogtext ab ({len(gefunden[art])} Anforderungen statt {len(erwartet)})")
    if problems:
        raise SystemExit("Verweise zwischen Anforderungen weichen vom Katalog ab:\n  " + "\n  ".join(problems))
    paare = len({tuple(sorted((a, b))) for a, v in verw.items() for b in v})
    print(
        f"Verweise ok: {sum(len(v) for v in vor.values())} Voraussetzungen, {paare} verwandte Paare, "
        "je Anforderung gegen den Rohkatalog nachgerechnet"
    )


def check_gefaehrdungen(catalog):
    """Liest die erzeugten Gefaehrdungs-Seiten zurueck und rechnet gegen den Rohtext des Katalogs
    (nicht gegen collect_controls(), das die Seiten selbst nutzen): Welche Anforderungen nennt der Katalog
    je Gefaehrdung, wie viele davon MUSS. Gleiche Regel wie bei check_dokumente()."""
    problems = []
    roh = json.loads(katalog_text())["catalog"]
    erwartet, muss = {}, {}

    def walk(node):
        for c in node.get("controls", []) or []:
            if "class" in c:
                werte = [p["value"] for p in c.get("props", []) if p.get("name") == "threats"]
                verb = None
                for part in c.get("parts", []):
                    if part.get("name") == "statement":
                        verb = next((p["value"] for p in part.get("props", []) if p.get("name") == "modal_verb"), None)
                for t in (x.strip() for w in werte for x in w.split(",")):
                    if t:
                        erwartet.setdefault(t, set()).add(c["id"])
                        muss[t] = muss.get(t, 0) + (verb == "MUSS")
            walk(c)
        for g in node.get("groups", []) or []:
            walk(g)

    walk(roh)
    dateien = {d.stem: d for d in GEFAEHRDUNGEN_OUT_DIR.glob("*.mdx") if d.stem != "index"}
    if set(dateien) != {gefaehrdung_slug(t) for t in erwartet}:
        problems.append(f"Gefaehrdungs-Seiten: {len(dateien)} Dateien, der Katalogtext nennt {len(erwartet)} Gefaehrdungen")
    gesamt = 0
    for tid, ids in erwartet.items():
        datei = dateien.get(gefaehrdung_slug(tid))
        if not datei:
            continue
        text = datei.read_text()
        seite = re.findall(r'data-id="([^"]+)"', text)
        if len(seite) != len(set(seite)) or set(seite) != ids:
            problems.append(f"{tid}: die Tabelle nennt andere Anforderungen als der Katalogtext ({len(seite)} statt {len(ids)})")
        if f"## Anforderungen ({len(ids)})" not in text:
            problems.append(f"{tid}: Ueberschrift nennt nicht {len(ids)} Anforderungen")
        if f"{muss[tid]} MUSS" not in text:
            problems.append(f"{tid}: MUSS-Zahl weicht ab (Katalogtext: {muss[tid]})")
        gesamt += len(ids)
    index = (GEFAEHRDUNGEN_OUT_DIR / "index.mdx").read_text()
    zeilen = re.findall(r'<tr data-slug="([^"]+)">.*?<td>(\d+)</td><td>(\d+)</td></tr>', index)
    if {(sl, int(n), int(m)) for sl, n, m in zeilen} != {(gefaehrdung_slug(t), len(i), muss[t]) for t, i in erwartet.items()}:
        problems.append("Uebersicht: Zeilen, Anzahl oder MUSS weichen vom Katalogtext ab")
    if f"insgesamt {gesamt} Zuordnungen" not in index:
        problems.append(f"Uebersicht nennt nicht {gesamt} Zuordnungen")
    # "Des BSI" = alle Zeilen von basethreats.csv, hier mit csv.reader gelesen statt ueber
    # load_basethreat_definitions(). Jede definierte Gefaehrdung hat eine Seite oder wird als unbenutzt genannt.
    with BASETHREATS_FILE.open(newline="", encoding="utf-8") as f:
        zeilen_csv = list(csv.reader(f))
    csv_ids = [z[zeilen_csv[0].index("ID")] for z in zeilen_csv[1:] if z]
    if f"Die {len(csv_ids)} elementaren Gefährdungen des BSI" not in index:
        problems.append(f"Uebersicht: Beschreibung nennt nicht die {len(csv_ids)} Gefaehrdungen aus basethreats.csv")
    if f"der {len(csv_ids)} elementaren Gefährdungen (" not in index:
        problems.append(f"Uebersicht: Einleitung nennt nicht die {len(csv_ids)} Gefaehrdungen aus basethreats.csv")
    mit_seite = {sl for sl, _, _ in zeilen}
    m = re.search(r"die der Katalog ihr zuordnet\.(.*?) ordnet der Katalog keiner Anforderung zu", index)
    als_unbenutzt = set(re.findall(r"G \d+\.\d+", m.group(1))) if m else set()
    stumm = [t for t in csv_ids if gefaehrdung_slug(t) not in mit_seite and t not in als_unbenutzt]
    if stumm:
        problems.append(f"Uebersicht: {stumm} weder mit Seite noch als unbenutzt genannt")
    falsch_unbenutzt = sorted(t for t in als_unbenutzt if gefaehrdung_slug(t) in mit_seite)
    if falsch_unbenutzt:
        problems.append(f"Uebersicht: {falsch_unbenutzt} als unbenutzt genannt, haben aber eine Seite")
    isb = ROLLEN_OUT_DIR / "isb.mdx"
    if isb.exists() and f"(BSI, {len(csv_ids)} Stück)" not in isb.read_text():
        problems.append(f"rollen/isb.mdx nennt nicht {len(csv_ids)} Gefaehrdungen (basethreats.csv)")
    if problems:
        raise SystemExit("Gefaehrdungs-Seiten weichen vom Katalog ab:\n  " + "\n  ".join(problems))
    print(f"Gefaehrdungs-Seiten ok: {len(dateien)} Seiten, {gesamt} Zuordnungen, je Seite gegen den Rohkatalog nachgerechnet")


def check_dokumente(catalog):
    """Liest die Dokument-Seiten zurueck und rechnet auf zwei anderen Wegen nach als
    render_dokument_pages() (ADR-0012), nach derselben Regel wie check_zielobjekte().

    Weg 1: je Dokumenttyp die Anforderungen und das Modalverb aus dem *Rohbaum* des Katalogs
    (nicht aus collect_controls() oder export_rows()). Verglichen wird je Seite die Menge der
    IDs, nicht nur die Anzahl, dazu die Saetze "N Anforderungen, davon M MUSS".
    Weg 2: die Zahlen der Uebersicht und die Zahl der Typen gegen die fertige Export-CSV, die
    Nutzende herunterladen (Spalten "Dokumentiert in" und "Pflichtgrad")."""
    problems = []
    erwartet = {}
    roh = {}  # id -> (Dokumenttyp, Modalverb, direkte Zielobjektkategorien)

    def sammle(knoten):
        for c in knoten.get("controls", []):
            st = next(p for p in c["parts"] if p["name"] == "statement")
            doku = next((x["value"] for x in st["props"] if x["name"] == "documentation"), "")
            verb = next(x["value"] for x in st["props"] if x["name"] == "modal_verb")
            ziele = next((x["value"] for x in st["props"] if x["name"] == "target_object_categories"), "")
            roh[c["id"]] = (doku, verb, {z.strip() for z in ziele.split(",") if z.strip()})
            if doku:
                e = erwartet.setdefault(tag_slug(doku), {"name": doku, "ids": set(), "muss": 0})
                e["ids"].add(c["id"])
                e["muss"] += verb == "MUSS"
            sammle(c)
        for g in knoten.get("groups", []):
            sammle(g)

    sammle(json.loads(katalog_text())["catalog"])

    seiten = {}
    for datei in DOKUMENTE_OUT_DIR.glob("*.mdx"):
        if datei.name == "index.mdx":
            continue
        text = datei.read_text()
        ids = set(re.findall(r'<tr data-sec="[^"]*" data-id="([^"]+)"', text))
        m = re.search(r"\*\*(\d+) Anforderung(?:en)?\*\*, davon (\d+) MUSS, nennen", text)
        seiten[datei.stem] = (ids, (int(m.group(1)), int(m.group(2))) if m else None)
    if set(seiten) != set(erwartet):
        problems.append(
            f"Dokument-Seiten weichen von den Dokumenttypen ab (nur Seite: {sorted(set(seiten) - set(erwartet))[:3]}, "
            f"nur Katalog: {sorted(set(erwartet) - set(seiten))[:3]})"
        )
    for slug, e in erwartet.items():
        ids, zahlen = seiten.get(slug, (set(), None))
        if ids != e["ids"]:
            problems.append(f"{e['name']}: {len(ids)} Zeilen auf der Seite, Nachrechnung {len(e['ids'])}")
        if zahlen != (len(e["ids"]), e["muss"]):
            problems.append(f"{e['name']}: Satz nennt {zahlen}, Nachrechnung {(len(e['ids']), e['muss'])}")

    # Weg 2: Uebersicht gegen die Export-CSV.
    with (EXPORT_OUT_DIR / "grundschutzpp-anforderungen.csv").open(newline="", encoding="utf-8-sig") as f:
        tabelle = list(csv.reader(f, delimiter=";"))
    kopf, rumpf = tabelle[0], tabelle[1:]
    col = {n: i for i, n in enumerate(kopf)}
    aus_csv = {}
    for r in rumpf:
        name = r[col["Dokumentiert in"]]
        if name:
            z = aus_csv.setdefault(tag_slug(name), [0, 0])
            z[0] += 1
            z[1] += r[col["Pflichtgrad"]] == "MUSS"
    uebersicht = {}
    text = (DOKUMENTE_OUT_DIR / "index.mdx").read_text()
    for m in re.finditer(r'<tr data-slug="([a-z0-9-]+)">.*?</td><td>(\d+)</td><td>(\d+)</td></tr>', text):
        uebersicht[m.group(1)] = [int(m.group(2)), int(m.group(3))]
    if uebersicht != aus_csv:
        falsch = sorted(k for k in set(uebersicht) | set(aus_csv) if uebersicht.get(k) != aus_csv.get(k))[:3]
        problems.append(f"Dokument-Uebersicht weicht von der Export-CSV ab (z. B. {falsch})")
    if {k: v for k, v in uebersicht.items()} != {k: [len(e["ids"]), e["muss"]] for k, e in erwartet.items()}:
        problems.append("Dokument-Uebersicht weicht vom Rohkatalog ab")
    gesamt = sum(e[0] for e in uebersicht.values())
    m = re.search(r"Bei (\d+) von (\d+) Anforderungen nennt der Katalog einen Dokumenttyp, .*?insgesamt (\d+) verschiedene", text, re.S)
    if not m or (int(m.group(1)), int(m.group(2)), int(m.group(3))) != (gesamt, len(rumpf), len(erwartet)):
        problems.append(f"Einleitung der Dokument-Uebersicht nennt {m.groups() if m else 'nichts'}, erwartet {(gesamt, len(rumpf), len(erwartet))}")

    # --- Zusammenspiel mit den Zielobjekten (ADR-0012) -----------------------------------------
    # (a) Pillen "Dokumentiert in": eine je Anforderung mit Dokument, auf eine vorhandene Seite.
    katalogtext = "\n".join(p.read_text() for p in OUT_DIR.glob("*.mdx"))
    pillen = re.findall(r'document=\{\{ name: "[^"]+", slug: "([^"]+)" \}\}', katalogtext)
    soll_pillen = sum(1 for d, _, _ in roh.values() if d)
    if len(pillen) != soll_pillen:
        problems.append(f"{len(pillen)} Pillen 'Dokumentiert in' auf den Katalogseiten, laut Katalog {soll_pillen}")
    if not set(pillen) <= set(seiten):
        problems.append(f"Pillen verlinken auf Dokument-Seiten, die es nicht gibt: {sorted(set(pillen) - set(seiten))[:3]}")
    je_pille = {}
    for slug in pillen:
        je_pille[slug] = je_pille.get(slug, 0) + 1
    if je_pille != {k: len(e["ids"]) for k, e in erwartet.items()}:
        problems.append("Pillen je Dokumenttyp weichen vom Rohkatalog ab")

    # (b) "Nach Zielobjekt" auf den Dokument-Seiten: je direkt zugeordneter Kategorie und ohne Kategorie.
    for slug, e in erwartet.items():
        soll = {}
        soll_ohne = 0
        for cid in e["ids"]:
            ks = roh[cid][2]
            if ks:
                for k in ks:
                    soll[k] = soll.get(k, 0) + 1
            else:
                soll_ohne += 1
        zeile = re.search(r"^Nach Zielobjekt: (.*)\.$", (DOKUMENTE_OUT_DIR / f"{slug}.mdx").read_text(), re.M)
        ist = {m.group(1): int(m.group(2)) for m in re.finditer(r"\[([^\]]+)\]\(/zielobjekte/[a-z0-9-]+/\) \((\d+)\)", zeile.group(1))} if zeile else None
        ist_ohne = re.search(r"ohne Zielobjektkategorie \((\d+)\)", zeile.group(1)) if zeile else None
        if ist != soll or (int(ist_ohne.group(1)) if ist_ohne else 0) != soll_ohne:
            problems.append(f"{e['name']}: 'Nach Zielobjekt' weicht von der Nachrechnung ab")

    # (c) Tabelle "Dokumente zu diesen Anforderungen" auf den Kategorieseiten: Weg 1 aus dem Rohkatalog
    # und der BSI-Hierarchie (UUID), Weg 2 aus der Export-CSV (Spalten "Zielobjektkategorien",
    # "Gilt auch fuer Unterkategorien", "Dokumentiert in").
    with TARGETS_FILE.open(newline="", encoding="utf-8") as fh:
        zeilen = list(csv.DictReader(fh))
    name_von = {z["UUID"]: z["Zielobjekt"] for z in zeilen}
    eltern_von = {z["Zielobjekt"]: name_von.get(z["ChildOfUUID"]) for z in zeilen}

    def mit_eltern(name):
        out, k = {name}, eltern_von.get(name)
        while k and k not in out:
            out.add(k)
            k = eltern_von.get(k)
        return out

    def parse_tabelle(text):
        m = re.search(r'<table[^>]*data-dokumente="zielobjekt">(.*?)</table>', text, re.S)
        if not m:
            return {}
        return {
            g.group(1): [int(g.group(2)), int(g.group(3))]
            for g in re.finditer(r'<tr data-slug="([a-z0-9-]+)">.*?</td><td>(\d+)</td><td>(\d+)</td></tr>', m.group(1))
        }

    for name in eltern_von:
        kette = mit_eltern(name)
        soll = {}
        for _cid, (doku, verb, ks) in roh.items():
            if doku and ks & kette:
                z = soll.setdefault(tag_slug(doku), [0, 0])
                z[0] += 1
                z[1] += verb == "MUSS"
        csv_soll = {}
        for r in rumpf:
            eigen = {x for x in r[col["Zielobjektkategorien"]].split("; ") if x}
            unter = {x for x in r[col["Gilt auch für Unterkategorien"]].split("; ") if x}
            if r[col["Dokumentiert in"]] and (name in eigen or name in unter):
                z = csv_soll.setdefault(tag_slug(r[col["Dokumentiert in"]]), [0, 0])
                z[0] += 1
                z[1] += r[col["Pflichtgrad"]] == "MUSS"
        text = (ZIELOBJEKTE_OUT_DIR / f"{tag_slug(name)}.mdx").read_text()
        ist = parse_tabelle(text)
        if ist != soll:
            problems.append(f"{name}: Dokument-Tabelle weicht vom Rohkatalog ab (Seite {len(ist)} Typen, Nachrechnung {len(soll)})")
        if ist != csv_soll:
            problems.append(f"{name}: Dokument-Tabelle weicht von der Export-CSV ab")
        kopf = re.search(r"## Dokumente zu diesen Anforderungen \((\d+)\)", text)
        if (int(kopf.group(1)) if kopf else 0) != len(soll):
            problems.append(f"{name}: Ueberschrift der Dokument-Tabelle nennt nicht {len(soll)}")

    if problems:
        raise SystemExit("Dokument-Seiten passen nicht zum Katalog:\n  - " + "\n  - ".join(problems))
    print(f"Dokument-Seiten ok: {len(seiten)} Seiten, je Typ gegen den Rohkatalog und die Export-CSV nachgerechnet")


def check_sync_paths():
    """Jeder Ausgabeordner des Generators muss im add-paths des Sync-PRs stehen.

    Sonst nimmt der taegliche Sync-PR die neu erzeugten Seiten nicht mit: Der Generator laeuft im
    Workflow durch (er schreibt ja), aber der PR enthaelt nur einen Teil davon. Das ist schon einmal
    passiert (rollen/, vergleich/, src/data, public/downloads) und am 2026-10-29 wieder
    (zielobjekte/, dokumente/). Hier statt im Workflow, damit es lokal beim ersten Lauf auffaellt."""
    # Wurzel dieses Repos, nicht REPO_ROOT (das ist das Verzeichnis darueber, mit dem BSI-Klon).
    docs_root = Path(__file__).resolve().parent.parent
    workflow = docs_root / ".github" / "workflows" / "sync-catalog.yml"
    if not workflow.exists():  # z. B. in einem Export ohne .github; dann laut, nicht still
        print("Sync-Pfade: .github/workflows/sync-catalog.yml nicht gefunden, nicht geprueft", file=sys.stderr)
        return
    zeilen = workflow.read_text().splitlines()
    try:
        start = next(i for i, z in enumerate(zeilen) if z.strip().startswith("add-paths:"))
    except StopIteration:
        raise SystemExit("sync-catalog.yml hat kein add-paths: der Sync-PR wuerde alles mitnehmen oder nichts") from None
    eingetragen = []
    for z in zeilen[start + 1:]:
        if not z.startswith(" " * 12) and z.strip():
            break
        if z.strip():
            eingetragen.append(z.strip())
    ordner = [OUT_DIR, EN_OUT_DIR, ROLLEN_OUT_DIR, VERGLEICH_OUT_DIR, ZIELOBJEKTE_OUT_DIR, DOKUMENTE_OUT_DIR, GEFAEHRDUNGEN_OUT_DIR, EXPORT_OUT_DIR]
    fehlen = []
    for d in ordner:
        rel = d.relative_to(docs_root).as_posix()
        if f"{rel}/**" not in eingetragen:
            fehlen.append(rel)
    if "src/data/*.json" not in eingetragen:
        fehlen.append("src/data")
    if fehlen:
        raise SystemExit(
            "Der Generator schreibt in Ordner, die im add-paths von .github/workflows/sync-catalog.yml fehlen: "
            + ", ".join(fehlen)
            + "\n  (der Sync-PR wuerde sie nicht mitnehmen; dort eintragen)"
        )
    print(f"Sync-Pfade ok: {len(ordner) + 1} Ausgabeordner stehen im add-paths des Sync-PRs")


def eingaben_pruefen():
    """Jede Eingabedatei dieses Laufs (GRUNDSCHUTZPP_*) muss Byte fuer Byte die Datei des freigegebenen Stands in
    FREIGABE_REPO sein: Seiten aus einem Stand und eine upstream.json aus einem anderen waeren schlimmer als ein Abbruch.
    Laeuft am Anfang von main(), bevor irgendetwas geschrieben wird. Gibt (upstream-Daten, Stand) zurueck."""
    daten, st = freigabe.herkunft(FREIGABE_REPO)
    gelesen = {
        "control_layer/Grundschutz++/Grundschutz++-resolved_catalog.json": CATALOG_FILE,
        "documentation/namespaces/basethreats.csv": BASETHREATS_FILE,
        "control_layer/Mappings/IT-GS2023-zu-GSpp/ITGS-to-GS++-mapping_collection.json": MAPPING_FILE,
        "documentation/namespaces/tags.csv": TAGS_FILE,
        "documentation/namespaces/target_object_categories.csv": TARGETS_FILE,
        "documentation/namespaces/documentation_guidelines.csv": DOCUMENTATION_FILE,
        "documentation/namespaces/practices.csv": PRACTICES_FILE,
    }
    if set(gelesen) != set(st.dateien):
        raise SystemExit(f"freigabe-bedarf.json und die Eingaben des Generators passen nicht zusammen: "
                         f"{sorted(set(gelesen) ^ set(st.dateien))}")
    anders = [p for p, datei in gelesen.items() if Path(datei).read_bytes() != st.dateien[p]]
    if anders:
        raise SystemExit(f"Diese Eingaben sind nicht die des freigegebenen Stands {st.kennung} in {FREIGABE_REPO}: "
                         f"{anders}. Nichts geschrieben.")
    return daten, st


def update_upstream_stand(daten):
    """Schreibt src/data/upstream.json: der freigegebene Stand von catalog, aus dem diese Seiten erzeugt wurden.

    Der CI-Job "Erzeugte Dateien == Generator" (.github/workflows/generated.yml) holt catalog an genau diesem
    catalog_commit, laesst den Generator laufen und vergleicht mit dem, was im Repo steht. Festgehalten werden die
    Kennung der Freigabe (fg1, catalog ADR 0006), BSI-Commit, Datum und fb1 (die jeder ohne catalog nachrechnen kann)
    und der Commit von catalog, der den Stand freigegeben hat (er aendert sich nur mit einem neuen Stand). Dass die
    Eingaben zu diesem Stand gehoeren, hat eingaben_pruefen() am Anfang des Laufs geprueft."""
    DATA_OUT_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_OUT_DIR / "upstream.json").write_text(json.dumps(daten, indent="\t", ensure_ascii=False) + "\n")
    return daten["freigabe"]


# --- Katalogzahlen in handgeschriebenen Seiten --------------------------------
# check_invariants() & Co. pruefen, was der Generator selbst schreibt. Diese
# Seiten schreibt niemand mit dem Generator, sie nennen aber Zahlen aus dem Katalog
# ("265", "149 MUSS", "11 Anforderungen"). Der taegliche Sync aendert den Katalog
# ohne sie anzufassen: dann steht die Zahl still falsch da, genau wie bei der
# Geschaeftsfuehrungs-Seite ("123 von 874"). Jede Aussage wird deshalb im Text
# gesucht und gegen eine eigene Rechnung aus dem Rohkatalog gehalten. Findet sich
# die Aussage nicht mehr (Satz umformuliert), ist das ebenfalls ein Fehler: dann
# muss das Muster hier nachgezogen werden, statt dass die Pruefung still ausfaellt.
# Nicht erfasst: Zahlen anderer BSI-Kataloge (WLAN, Lieferkette; kein Eingang des
# Generators) und Zahlen, die einen alten Stand beschreiben (befunde/muss-zahlen-gf-seite).
HANDWRITTEN_DOCS_DIR = Path(__file__).resolve().parent.parent / "src" / "content" / "docs"

_ZAHLWORT = {
    "de": {1: "ein", 2: "zwei", 3: "drei", 4: "vier", 5: "fünf", 6: "sechs", 7: "sieben", 8: "acht",
           9: "neun", 10: "zehn", 11: "elf", 12: "zwölf"},
    "en": {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight",
           9: "nine", 10: "ten", 11: "eleven", 12: "twelve"},
}


def zahlwort(n):
    """Zahl als deutsches Wort bis zwoelf, darueber in Ziffern (wie im Seitentext ueblich)."""
    return _ZAHLWORT["de"].get(n, str(n))
_MONATE_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
              "October", "November", "December"]


def _tausender(n, sep):
    return f"{n:,}".replace(",", sep)


class _DatumBis:
    """Vergleicht gleich mit einem gefundenen Datumstext, wenn der nicht nach dem Stichtag liegt.

    Die Seiten nennen das Datum, fuer das sie gezaehlt haben ("Stand 22.10.2026"). Ein aelteres als
    der Katalog ist in Ordnung, solange die Zahlen noch stimmen: veroeffentlicht das BSI den Katalog
    neu, ohne dass sich eine Zahl aendert, soll der Sync nicht abbrechen. Ein neueres Datum kann
    nicht stimmen. __eq__, weil die Pruefung die gefundenen Gruppen mit == vergleicht."""

    def __init__(self, stichtag_iso, lesen):
        self.stichtag, self.lesen = stichtag_iso, lesen

    def __eq__(self, gefunden):
        try:
            return self.lesen(gefunden) <= self.stichtag
        except (ValueError, KeyError):
            return False

    def __ne__(self, gefunden):
        return not self == gefunden

    __hash__ = None

    def __repr__(self):
        return f"ein Datum bis {self.stichtag}"


def _iso_aus_de(text):  # 22.10.2026
    tag, monat, jahr = text.split(".")
    return f"{int(jahr):04d}-{int(monat):02d}-{int(tag):02d}"


def _iso_aus_en(text):  # 22 October 2026
    tag, monat, jahr = text.split()
    return f"{int(jahr):04d}-{_MONATE_EN.index(monat) + 1:02d}-{int(tag):02d}"


def handwritten_catalog_facts(catalog, mapping_data, stats):
    """Die Zahlen, die handgeschriebene Seiten nennen, frisch aus dem Rohkatalog gerechnet."""
    controls = list(collect_controls(catalog))
    praktik_von_id = praktik_je_anforderung(catalog)
    praktik = lambda c: praktik_von_id[c["id"]]
    kategorie = lambda c: part_prop_value(c, "statement", "target_object_categories")
    verb = lambda c: part_prop_value(c, "statement", "modal_verb")

    zaehler = Counter((verb(c), prop_value(c, "sec_level")) for c in controls)
    muss_gesamt = sum(n for (v, _), n in zaehler.items() if v == "MUSS")
    kann_gesamt = sum(n for (v, _), n in zaehler.items() if v == "KANN")

    gefaehrdungen = [prop_value(c, "threats") for c in controls if prop_value(c, "threats")]
    genutzt = {k.strip() for c in controls if kategorie(c) for k in kategorie(c).split(",")}

    def prosa(teil):
        return [teil.get("prose", "")] + [s for sub in teil.get("parts", []) for s in prosa(sub)]

    def eintrag(c):
        # Titel plus der ganze Fliesstext der Anforderung (Aussage und Erlaeuterung).
        return " ".join([c["title"]] + [s for teil in c.get("parts", []) for s in prosa(teil)]).casefold()

    pentest = [c for c in controls if "penetrationstest" in eintrag(c)]

    # Anforderungen, auf die das Mapping des BSI zeigt UND die es im Katalog gibt (ueber die UUID).
    id_je_uuid = {p["value"]: c["id"] for c in controls for p in c.get("props", []) if p.get("name") == "alt-identifier"}
    mit_vorgaenger = set()
    for gruppe in mapping_data["mapping-collection"]["mappings"]:
        for m in gruppe.get("maps", []):
            quelle, ziel = m.get("sources") or [{}], m.get("targets") or [{}]
            uuid = ziel_uuid(ziel[0])
            if m.get("relationship") and quelle[0].get("id-ref") and uuid in id_je_uuid:
                mit_vorgaenger.add(id_je_uuid[uuid])

    def tiefe(name):
        n = 1
        while TARGETS[name]["parent"]:
            name, n = TARGETS[name]["parent"], n + 1
        return n

    stand = catalog["metadata"]["last-modified"][:10]  # 2026-10-22
    jahr, monat, tag = (int(x) for x in stand.split("-"))
    ohne_kategorie = [c for c in controls if not kategorie(c)]
    dokument_begriffe = set(load_documentation_guidelines())
    return {
        "gesamt": len(controls),
        "praktiken": len({praktik(c) for c in controls}),
        "managementpraktiken": len({praktik(c) for c in controls} & MANAGEMENT_CYCLE_IDS),
        "themenfelder": len({praktik(c) for c in controls} - MANAGEMENT_CYCLE_IDS - set(RISIKO_GROUPS)),
        "methodik": sum(1 for c in controls if praktik(c) in MANAGEMENT_CYCLE_IDS),
        # Anforderungen ohne Zielobjektkategorie aus den technischen und organisatorischen Praktiken (300-1, 3.4): nicht
        # aus der Methodik und, seit 2026-12-18, nicht aus den Praktiken mit Schwerpunkt Risiko.
        "ohne_kategorie_praktiken": sum(
            1 for c in ohne_kategorie if praktik(c) not in MANAGEMENT_CYCLE_IDS and praktik(c) not in RISIKO_GROUPS
        ),
        "risiko": sum(1 for c in controls if praktik(c) in RISIKO_GROUPS),
        "mit_dokument": sum(1 for c in controls if part_prop_value(c, "statement", "documentation")),
        # Anforderungen mit mindestens einem Dokumentnamen, den documentation_guidelines.csv nicht kennt (Befund
        # "dokumenttypen"; am 2026-12-19 bei einer unabhaengigen Auswertung der BSI-Daten gefunden: die Beschreibung der
        # Seite stand noch auf 2, seit 6f7bfa3 ist es 1).
        "dokument_unbekannt": sum(
            1 for c in controls
            if any(n.strip() and n.strip() not in dokument_begriffe
                   for n in (part_prop_value(c, "statement", "documentation") or "").split(","))
        ),
        # Die Praktiken je Schwerpunkt in der Reihenfolge des BSI, wie die Methodik-Seite sie aufzaehlt.
        "methodik_liste": ", ".join(k for k, _, _ in sorted(load_practices(), key=lambda z: int(z[2]) if z[2].isdigit() else 0) if k in MANAGEMENT_CYCLE_IDS),
        "risiko_ohne_kategorie": sum(1 for c in ohne_kategorie if praktik(c) in RISIKO_GROUPS),
        "mit_kategorie": len(controls) - len(ohne_kategorie),
        "muss_normal": zaehler[("MUSS", "normal-SdT")],
        "sollte_normal": zaehler[("SOLLTE", "normal-SdT")],
        "sollte_erhoeht": zaehler[("SOLLTE", "erhöht")],
        "kann_erhoeht": zaehler[("KANN", "erhöht")],
        "sollte_gesamt": zaehler[("SOLLTE", "normal-SdT")] + zaehler[("SOLLTE", "erhöht")],
        # "Alle N MUSS gehoeren zu normal-SdT": die Aussage gilt nur, solange das stimmt.
        "muss_alle_normal": str(muss_gesamt) if muss_gesamt == zaehler[("MUSS", "normal-SdT")] else "nicht alle normal-SdT",
        "kann_alle_erhoeht": str(kann_gesamt) if kann_gesamt == zaehler[("KANN", "erhöht")] else "nicht alle erhöht",
        "mit_gefaehrdungen": len(gefaehrdungen),
        "gefaehrdungen_verschieden": len({t.strip() for g in gefaehrdungen for t in g.split(",")}),
        "kategorien": len(TARGETS),
        "kategorien_alle_genutzt": str(len(TARGETS)) if genutzt == set(TARGETS) else f"nur {len(genutzt)} von {len(TARGETS)}",
        "wurzelknoten": sum(1 for info in TARGETS.values() if not info["parent"]),
        "ebenen": max(tiefe(n) for n in TARGETS),
        "pentest_anforderungen": len(pentest),
        "pentest_praktiken": len({praktik(c) for c in pentest}),
        "mit_vorgaenger": len(mit_vorgaenger),
        "bausteine_ohne_zuordnung": stats["bausteine_gesamt"] - stats["bausteine"],
        "stand_iso": stand,
        "stand_de": f"{tag:02d}.{monat:02d}.{jahr}",
        "stand_en": f"{tag} {_MONATE_EN[monat - 1]} {jahr}",
        **changelog_facts(),
    }


def methodik_beispiel_zahlen(mit, ohne, kategorien_je_anforderung, vorfahren):
    """Zahlen zum erfundenen Beispiel "Tannenhof" (Seite Beispiel): je Asset die Anforderungen seiner Kategorie, getrennt
    nach Sicherheitsstufe, dazu die Vereinigung ueber alle Assets (jede Anforderung nur einmal) und die Anforderungen
    ohne Kategorie. Welche Assets es gibt, steht von Hand in src/lib/methodik-fakten.json (Feld "beispiel"); der Generator
    zaehlt nur. Er sagt nicht, welche Stufe fuer welches Asset gilt (300-1, 3.4.2): beide Stufen stehen getrennt.
    """
    fakten = json.loads((Path(__file__).resolve().parent.parent / "src" / "lib" / "methodik-fakten.json").read_text(encoding="utf-8"))
    stufe = lambda c: "erhoeht" if prop_value(c, "sec_level") == "erhöht" else "standard"  # noqa: E731
    stufen_mit = [stufe(c) for c in mit]
    zeilen, vereinigung = [], set()
    for asset in fakten["beispiel"]["assets"]:
        name = asset["kategorie"]
        if name not in TARGETS:
            raise SystemExit(f"methodik-zahlen: Beispiel nennt unbekannte Kategorie {name!r}")
        ahnen = {name, *vorfahren(name)}
        treffer = {i for i, ks in enumerate(kategorien_je_anforderung) if ks & ahnen}
        vereinigung |= treffer
        zeilen.append({"kategorie": name,
                       "standard": sum(1 for i in treffer if stufen_mit[i] == "standard"),
                       "erhoeht": sum(1 for i in treffer if stufen_mit[i] == "erhoeht")})
    ohne_stufen = [stufe(c) for c in ohne]
    ergebnis = {
        "assets": zeilen,
        "summe": {"standard": sum(z["standard"] for z in zeilen), "erhoeht": sum(z["erhoeht"] for z in zeilen)},
        "vereinigung": {"standard": sum(1 for i in vereinigung if stufen_mit[i] == "standard"),
                        "erhoeht": sum(1 for i in vereinigung if stufen_mit[i] == "erhoeht")},
        "ohne_kategorie": {"standard": ohne_stufen.count("standard"), "erhoeht": ohne_stufen.count("erhoeht")},
    }
    if sum(ergebnis["vereinigung"].values()) != len(vereinigung):
        raise SystemExit("methodik-zahlen: Beispiel, Vereinigung nicht nachvollziehbar")
    return ergebnis


def write_methodik_zahlen(catalog):
    """Zahlen und Struktur fuer die Grafiken des Methodik-Bereichs: src/data/methodik-zahlen.json.

    "paket": die Anforderungen in vier Gruppen (300-1, 3.4): Methodik-Anforderungen und Anforderungen ohne
    Zielobjektkategorie gelten fuer jeden Informationsverbund, die mit Kategorie haengen an den Assets. Die
    Gruppen muessen sich zur Gesamtzahl addieren, sonst bricht der Lauf ab (eine Zahl, die der Generator nicht
    nachrechnen kann, wird nicht geschrieben).
    "kategorien": je Zielobjektkategorie die direkt zugeordneten Anforderungen und die von den uebergeordneten
    Kategorien geerbten (STM.2.1.4.1: ein Asset bekommt auch die Kategorien ueber seiner eigenen). "anwendbar" ist
    die Summe, also was fuer ein Asset dieser Kategorie gilt.
    """
    controls = list(collect_controls(catalog))
    praktik_von_id = praktik_je_anforderung(catalog)
    mit = [c for c in controls if control_targets(c)]
    ohne = [c for c in controls if not control_targets(c)]
    gruppen = {
        "methodik": sum(1 for c in ohne if praktik_von_id[c["id"]] in MANAGEMENT_CYCLE_IDS),
        "risiko": sum(1 for c in ohne if praktik_von_id[c["id"]] in RISIKO_GROUPS),
    }
    gruppen["ohne_kategorie"] = len(ohne) - gruppen["methodik"] - gruppen["risiko"]
    gruppen["mit_kategorie"] = len(mit)
    if sum(gruppen.values()) != len(controls):
        raise SystemExit(f"methodik-zahlen: die Gruppen ergeben {sum(gruppen.values())}, der Katalog hat {len(controls)}")

    direkt = Counter(t for c in mit for t in set(control_targets(c)))
    unbekannt = set(direkt) - set(TARGETS)
    if unbekannt:
        raise SystemExit(f"methodik-zahlen: Kategorien ohne Eintrag in der CSV des BSI: {sorted(unbekannt)}")

    def vorfahren(name):
        kette = []
        while TARGETS[name]["parent"]:
            name = TARGETS[name]["parent"]
            kette.append(name)
        return kette

    # Je Anforderung die Menge ihrer Kategorien. Eine Anforderung gilt fuer eine Kategorie, wenn eine davon auf der
    # Kategorie oder darueber liegt; mit Mengen statt Summen zaehlt sie nur einmal, auch wenn sie einer Kategorie
    # und ihrer Elternkategorie zugleich zugeordnet ist (300-1, 3.4: jede Anforderung nur einmal im Paket).
    kategorien_je_anforderung = [set(control_targets(c)) for c in mit]
    kategorien = []
    for name, info in TARGETS.items():
        ahnen = {name, *vorfahren(name)}
        anwendbar = sum(1 for ks in kategorien_je_anforderung if ks & ahnen)
        kategorien.append({
            "name": name,
            "eltern": info["parent"],
            "ebene": len(vorfahren(name)) + 1,
            "direkt": direkt[name],
            "geerbt": anwendbar - direkt[name],
            "anwendbar": anwendbar,
        })
    beispiel = methodik_beispiel_zahlen(mit, ohne, kategorien_je_anforderung, vorfahren)
    verben = Counter(part_prop_value(c, "statement", "modal_verb") for c in controls)
    if set(verben) != {"MUSS", "SOLLTE", "KANN"} or sum(verben.values()) != len(controls):
        raise SystemExit(f"methodik-zahlen: Modalverben unerwartet: {dict(verben)}")
    # Modalverb je Sicherheitsniveau (300-1, 3.4.2: "erhoeht" traegt KANN). Zweiter Weg: die Summe ueber alle Paare
    # muss die Gesamtzahl ergeben, und je Modalverb muss sie zur obigen Zaehlung passen.
    niveau = Counter((part_prop_value(c, "statement", "modal_verb"), prop_value(c, "sec_level")) for c in controls)
    if sum(niveau.values()) != len(controls) or any(
        sum(n for (v, _), n in niveau.items() if v == verb) != verben[verb] for verb in verben
    ):
        raise SystemExit(f"methodik-zahlen: Modalverb und Sicherheitsniveau ergeben nicht die Gesamtzahl: {dict(niveau)}")
    niveaus = {}
    for (verb, stufe), n in sorted(niveau.items()):
        niveaus.setdefault(verb, {})[stufe] = n
    sollte_erhoeht = sorted(
        c["id"] for c in controls
        if part_prop_value(c, "statement", "modal_verb") == "SOLLTE" and prop_value(c, "sec_level") == "erhöht"
    )
    if len(sollte_erhoeht) != niveau[("SOLLTE", "erhöht")]:
        raise SystemExit("methodik-zahlen: Liste der SOLLTE mit Niveau erhoeht passt nicht zur Zaehlung")
    wurzeln = [n for n, info in TARGETS.items() if not info["parent"]]
    daten = {
        "stand": catalog["metadata"]["last-modified"][:10],
        "gesamt": len(controls),
        "modalverben": {"MUSS": verben["MUSS"], "SOLLTE": verben["SOLLTE"], "KANN": verben["KANN"]},
        "niveaus": niveaus,
        "sollte_erhoeht": sollte_erhoeht,
        "zielobjektkategorien": {
            "anzahl": len(TARGETS),
            "wurzelknoten": len(wurzeln),
            "ebenen": max(len(vorfahren(n)) + 1 for n in TARGETS),
        },
        "paket": gruppen,
        "kategorien": kategorien,
        "beispiel": beispiel,
    }
    (DATA_OUT_DIR / "methodik-zahlen.json").write_text(json.dumps(daten, indent="\t", ensure_ascii=False) + "\n")
    return daten


def changelog_facts():
    """Zahlen zum Stand vom 2026-11-23 (93fbe83) aus changelog.json, fuer den Befund zum Aenderungsprotokoll. Der
    Eintrag aendert sich nicht mehr; die Pruefung haelt den Befund an der Datei fest, falls sie neu berechnet wird.
    "ueber_id_neu"/"ueber_id_entfernt": was ein Vergleich ueber die ID gemeldet haette, aus denselben Listen gerechnet."""
    if not CHANGELOG_FILE.exists():
        return {}
    data = json.loads(CHANGELOG_FILE.read_text(encoding="utf-8"))
    e = next((x for x in data["eintraege"] if x["commit"].startswith("93fbe83")), None)
    if e is None:
        return {}
    vergeben = {v["id"] for v in e.get("neu_vergeben", [])}
    um = e.get("umnummeriert", [])
    zugang = set(e["neu"]) | {u["neu"] for u in um}
    abgang = set(e["entfernt"]) | {u["alt"] for u in um}
    return {
        "cl_neu": len(e["neu"]),
        "cl_entfernt": len(e["entfernt"]),
        "cl_umnummeriert": len(um),
        "cl_neu_vergeben": len(vergeben),
        "cl_ueber_id_neu": len(zugang - vergeben),
        "cl_ueber_id_entfernt": len(abgang - vergeben),
        "cl_staende": len(data["eintraege"]) + (1 if data.get("basis") else 0),
        "cl_param_uuid_anforderungen": sum(
            t["anzahl"] for x in data["eintraege"] for t in x["technische_aenderungen"] if t["pfad"] == "params[]/alt-identifier"
        ),
    }


def handwritten_claims(f):
    """(Datei, Muster, erwartete Gruppen): was die Seiten ueber den Katalog behaupten."""
    de = lambda n: _tausender(n, ".")
    en = lambda n: _tausender(n, ",")
    wd = lambda n: _ZAHLWORT["de"][n]
    we = lambda n: _ZAHLWORT["en"][n]
    s = str
    return [
        # methodik.mdx
        ("methodik.mdx", r"Anhang 1 des Standards definiert (\d+) davon", [s(f["kategorien"])]),
        ("methodik.mdx", r"Hierarchie aus (\w+) Wurzelknoten und (\w+) Ebenen", [wd(f["wurzelknoten"]), wd(f["ebenen"])]),
        ("methodik.mdx", r"Im Katalog sind das \*\*(\d+)\*\* Anforderungen", [s(f["methodik"])]),
        ("methodik.mdx", r"Im Katalog sind das \*\*(\d+)\*\*\.", [s(f["ohne_kategorie_praktiken"])]),
        ("methodik.mdx", r"Sie stehen in den Methodik-Praktiken \(([A-Z, ]+)\)", [f["methodik_liste"]]),
        # Bis 2026-12-18 ohne Eintrag, deshalb stand dort noch "962 von 1.001" (Fund beim Update auf den 18.12.).
        ("befunde/dokumenttypen-katalog-und-csv.mdx", r"bei (\d+) von ([\d.]+) auch, in welchem Dokument",
         [s(f["mit_dokument"]), de(f["gesamt"])]),
        # Die Beschreibung (Suchergebnis) nannte bis 2026-12-19 ungeprueft "962" und "2".
        ("befunde/dokumenttypen-katalog-und-csv.mdx", r"description: Der Anwenderkatalog nennt bei ([\d.]+) Anforderungen ein Dokument\. Bei (\d+) davon",
         [de(f["mit_dokument"]), s(f["dokument_unbekannt"])]),
        # Die Aussage gilt nur, wenn wirklich alle Anforderungen des Risikomanagements keine Kategorie tragen.
        ("methodik.mdx", r"Alle \*\*(\d+)\*\* haben keine Zielobjektkategorie",
         [s(f["risiko"]) if f["risiko"] == f["risiko_ohne_kategorie"] else "nicht alle"]),
        ("methodik.mdx", r"tragen \*\*(\d+)\*\* Anforderungen die Kategorie", [s(f["mit_kategorie"])]),
        ("methodik.mdx", r"ergibt das die ([\d.]+) Anforderungen", [de(f["gesamt"])]),
        ("methodik.mdx", r"\(Stand (\d\d\.\d\d\.\d{4}), ([\d.]+) Anforderungen\)", [_DatumBis(f["stand_iso"], _iso_aus_de), de(f["gesamt"])]),
        ("methodik.mdx", r"\| MUSS \| (\d+) \| normal-SdT \|", [s(f["muss_normal"])]),
        ("methodik.mdx", r"\| SOLLTE \| (\d+) \| normal-SdT \|", [s(f["sollte_normal"])]),
        ("methodik.mdx", r"\| SOLLTE \| (\d+) \| erhöht \|", [s(f["sollte_erhoeht"])]),
        ("methodik.mdx", r"\| KANN \| (\d+) \| erhöht \|", [s(f["kann_erhoeht"])]),
        ("methodik.mdx", r"tragen (\d+) von ([\d.]+) Anforderungen solche Angaben, insgesamt (\d+) verschiedene",
         [s(f["mit_gefaehrdungen"]), de(f["gesamt"]), s(f["gefaehrdungen_verschieden"])]),
        ("methodik.mdx", r"alle (\d+) Kategorien kommen vor", [f["kategorien_alle_genutzt"]]),
        # en/methodik.mdx
        ("en/methodik.mdx", r"Annex 1 of the standard defines (\d+) of them", [s(f["kategorien"])]),
        ("en/methodik.mdx", r"hierarchy of (\w+) root nodes and (\w+) levels", [we(f["wurzelknoten"]), we(f["ebenen"])]),
        ("en/methodik.mdx", r"In the catalog that is \*\*(\d+)\*\* requirements", [s(f["methodik"])]),
        ("en/methodik.mdx", r"In the catalog that is \*\*(\d+)\*\*\.", [s(f["ohne_kategorie_praktiken"])]),
        ("en/methodik.mdx", r"They sit in the methodology practices \(([A-Z, ]+)\)", [f["methodik_liste"]]),
        ("en/methodik.mdx", r"All \*\*(\d+)\*\* have no target object category",
         [s(f["risiko"]) if f["risiko"] == f["risiko_ohne_kategorie"] else "not all"]),
        ("en/methodik.mdx", r"In the catalog, \*\*(\d+)\*\* requirements carry", [s(f["mit_kategorie"])]),
        ("en/methodik.mdx", r"that makes the ([\d,]+) requirements", [en(f["gesamt"])]),
        ("en/methodik.mdx", r"\(version (\d+ \w+ \d{4}), ([\d,]+) requirements\)", [_DatumBis(f["stand_iso"], _iso_aus_en), en(f["gesamt"])]),
        ("en/methodik.mdx", r"\| MUSS \(must\) \| (\d+) \| normal-SdT \|", [s(f["muss_normal"])]),
        ("en/methodik.mdx", r"\| SOLLTE \(should\) \| (\d+) \| normal-SdT \|", [s(f["sollte_normal"])]),
        ("en/methodik.mdx", r"\| SOLLTE \(should\) \| (\d+) \| erhöht", [s(f["sollte_erhoeht"])]),
        ("en/methodik.mdx", r"\| KANN \(may\) \| (\d+) \| erhöht", [s(f["kann_erhoeht"])]),
        ("en/methodik.mdx", r"In the catalog, (\d+) of ([\d,]+) requirements carry such data, covering (\d+) distinct",
         [s(f["mit_gefaehrdungen"]), en(f["gesamt"]), s(f["gefaehrdungen_verschieden"])]),
        ("en/methodik.mdx", r"all (\d+) categories occur", [f["kategorien_alle_genutzt"]]),
        # daten/rag.mdx
        ("daten/rag.mdx", r"mit allen (\d+) Anforderungen", [s(f["gesamt"])]),
        ("daten/rag.mdx", r"Bei (\d+) Anforderungen in (\d+) Praktiken", [s(f["gesamt"]), s(f["praktiken"])]),
        ("daten/rag.mdx", r"kommt in (\w+) Anforderungen vor, verteilt auf (\w+) Praktiken",
         [wd(f["pentest_anforderungen"]), wd(f["pentest_praktiken"])]),
        ("daten/rag.mdx", r"Bei (\d+) Anforderungen steht die ID der alten", [s(f["mit_vorgaenger"])]),
        ("daten/rag.mdx", r"In der Datei stehen (\d+) MUSS-, (\d+) SOLLTE- und (\d+) KANN-Anforderungen",
         [s(f["muss_normal"]), s(f["sollte_gesamt"]), s(f["kann_erhoeht"])]),
        ("daten/rag.mdx", r"Alle (\d+) MUSS-Anforderungen gehören zur Stufe \*normal-SdT\*, alle (\d+) KANN",
         [f["muss_alle_normal"], f["kann_alle_erhoeht"]]),
        ("daten/rag.mdx", r"und (\d+) Bausteine haben noch keine", [s(f["bausteine_ohne_zuordnung"])]),
        # en/daten/rag.mdx
        ("en/daten/rag.mdx", r"with all (\d+) requirements", [s(f["gesamt"])]),
        ("en/daten/rag.mdx", r"With (\d+) requirements in (\d+) practices", [s(f["gesamt"]), s(f["praktiken"])]),
        ("en/daten/rag.mdx", r"appears in (\w+) requirements, spread over (\w+) practices",
         [we(f["pentest_anforderungen"]), we(f["pentest_praktiken"])]),
        ("en/daten/rag.mdx", r"For (\d+) requirements, the ID of the old", [s(f["mit_vorgaenger"])]),
        ("en/daten/rag.mdx", r"The file contains (\d+) MUSS, (\d+) SOLLTE and (\d+) KANN requirements",
         [s(f["muss_normal"]), s(f["sollte_gesamt"]), s(f["kann_erhoeht"])]),
        ("en/daten/rag.mdx", r"All (\d+) MUSS requirements are at level \*normal-SdT\*, and all (\d+) KANN",
         [f["muss_alle_normal"], f["kann_alle_erhoeht"]]),
        ("en/daten/rag.mdx", r"and (\d+) Bausteine have no mapping", [s(f["bausteine_ohne_zuordnung"])]),
        # befunde/drei-sollte-mit-stufe-erhoeht.mdx
        # befunde/aenderungsprotokoll-ueber-id-statt-uuid.mdx (Stand vom 23.11.2026, aus changelog.json)
        ("befunde/aenderungsprotokoll-ueber-id-statt-uuid.mdx", r"\n(\d+) Anforderungen bekamen eine neue ID, und \*\*(\d+) IDs bezeichnen",
         [s(f["cl_umnummeriert"]), s(f["cl_neu_vergeben"])]),
        ("befunde/aenderungsprotokoll-ueber-id-statt-uuid.mdx", r"- \*\*(\d+) neue Anforderungen\.\*\* Neu war (\w+)\. Die übrigen (\d+)",
         [s(f["cl_ueber_id_neu"]), {1: "eine"}.get(f["cl_neu"], s(f["cl_neu"])), s(f["cl_ueber_id_neu"] - f["cl_neu"])]),
        ("befunde/aenderungsprotokoll-ueber-id-statt-uuid.mdx", r"- \*\*(\d+) entfernte Anforderungen\.\*\* Entfernt wurde (\w+)\. Alle (\d+)",
         [s(f["cl_ueber_id_entfernt"]), {0: "keine"}.get(f["cl_entfernt"], s(f["cl_entfernt"])), s(f["cl_ueber_id_entfernt"])]),
        ("befunde/aenderungsprotokoll-ueber-id-statt-uuid.mdx", r"- \*\*(\d+) Änderungen, die zu einer anderen Anforderung gehören", [s(f["cl_neu_vergeben"])]),
        ("befunde/aenderungsprotokoll-ueber-id-statt-uuid.mdx", r"Die\s+anderen\s+(\d+)\s+Stände\s+seit\s+Juli\s+2026", [s(f["cl_staende"] - 2)]),
        ("befunde/aenderungsprotokoll-ueber-id-statt-uuid.mdx", r"Über\s+alle\s+(\d+)\s+Stände\s+seit\s+Juli\s+2026", [s(f["cl_staende"])]),
        ("befunde/aenderungsprotokoll-ueber-id-statt-uuid.mdx", r"keine\s+entfallen,\s+(\d+)\s+mit\s+anderer\s+ID,\s+(\d+)\s+IDs\s+mit\s+anderer\s+UUID",
         [s(f["cl_umnummeriert"]), s(f["cl_neu_vergeben"])]),
        ("befunde/aenderungsprotokoll-ueber-id-statt-uuid.mdx", r"Parameter\s+neu\s+vergeben\s+\(bei\s+(\d+)\s+Anforderungen\)", [s(f["cl_param_uuid_anforderungen"])]),
        ("befunde/drei-sollte-mit-stufe-erhoeht.mdx", r"\(Version (\d{4}-\d\d-\d\d), ([\d.]+) Anforderungen\)",
         [_DatumBis(f["stand_iso"], str), de(f["gesamt"])]),
        ("befunde/drei-sollte-mit-stufe-erhoeht.mdx", r"\| MUSS \| normal-SdT \| (\d+) \|", [s(f["muss_normal"])]),
        ("befunde/drei-sollte-mit-stufe-erhoeht.mdx", r"\| SOLLTE \| normal-SdT \| (\d+) \|", [s(f["sollte_normal"])]),
        ("befunde/drei-sollte-mit-stufe-erhoeht.mdx", r"\| KANN \| erhöht \| (\d+) \|", [s(f["kann_erhoeht"])]),
        ("befunde/drei-sollte-mit-stufe-erhoeht.mdx", r"Alle (\d+) anderen Anforderungen dieser Stufe sind KANN", [s(f["kann_erhoeht"])]),
    ]


def handwritten_number_problems(catalog, mapping_data, stats, docs_dir=None):
    """Liste der Abweichungen zwischen Seitentext und Katalog (leer = alles stimmt)."""
    docs_dir = Path(docs_dir) if docs_dir else HANDWRITTEN_DOCS_DIR
    facts = handwritten_catalog_facts(catalog, mapping_data, stats)
    problems = []
    texts = {}
    for datei, muster, erwartet in handwritten_claims(facts):
        if datei not in texts:
            texts[datei] = (docs_dir / datei).read_text(encoding="utf-8")
        treffer = re.search(muster, texts[datei])
        if not treffer:
            problems.append(f"{datei}: Aussage nicht mehr gefunden ({muster}); Muster in handwritten_claims() nachziehen")
        elif list(treffer.groups()) != erwartet:
            problems.append(f"{datei}: steht {list(treffer.groups())}, der Katalog ergibt {erwartet} ({muster})")
    return problems


def check_handwritten_numbers(catalog, mapping_data, stats):
    problems = handwritten_number_problems(catalog, mapping_data, stats)
    if problems:
        raise SystemExit(
            "Zahlen in handgeschriebenen Seiten passen nicht zum Katalog:\n  - "
            + "\n  - ".join(problems)
            + "\nSeite anpassen (oder, wenn nur der Satz umformuliert wurde, das Muster in handwritten_claims())."
        )


def check_changelog(catalog, nur=None):
    """Rechnet changelog.json auf einem anderen Weg nach als update_changelog().

    nur: Menge von Commits, deren Eintraege vollstaendig nachgerechnet werden (dazu immer
    der neueste); None = alle. Im Normalbetrieb sind das nur die in diesem Lauf neu
    berechneten: ein aelterer Eintrag aendert sich nie und wurde beim Anlegen geprueft,
    und jede Nachrechnung laedt zwei Staende des Katalogs (je ~5 MB). Jeden Lauf alle zu
    pruefen wuerde den Sync-Workflow mit jedem neuen Stand teurer machen. Die Reihenfolge
    aller Eintraege wird immer geprueft. CHANGELOG_CHECK_ALL=1 in main() erzwingt alles.

    update_changelog() waehlt Felder gezielt aus (changelog_normalize). Hier wird jeder
    Stand stattdessen als flache Pfad->Wert-Tabelle des GANZEN Baums gelesen, ohne die
    Feldauswahl. Daran muessen sich ablesen lassen:
      A. Die Menge aller Anforderungen, die sich zwischen zwei Staenden irgendwie
         unterscheiden, ist genau "sichtbar geaendert" plus "technisch geaendert".
      B. Jedes gemeldete alt/neu steht so im jeweiligen Stand (bei Listenfeldern
         ohne Rolle der Reihenfolge); Texte bei eingesetzten Parametern.
      C. Die Wortvergleiche setzen sich zu alt und neu wieder zusammen.
      D. Der neueste Eintrag passt zum aktuell eingelesenen Katalog (wenn es derselbe
         Stand ist).
      E. Identitaet ist die UUID (alt-identifier), auf eigenem Weg gelesen: neu, entfernt, umnummeriert und neu
         vergebene IDs ergeben sich aus den beiden Staenden. Kennungen werden hier anders neutralisiert als im
         Generator: jedes Wort im Knoten, das eine ID dieses Stands ist, wird zur UUID (der Generator ersetzt
         gezielt Verweise und Platzhalter). Bis 2026-12-18 verglich auch diese Pruefung ueber die ID und teilte
         damit den Fehler des Generators (Befund zum Aenderungsprotokoll).
    """
    problems = []
    if not CHANGELOG_FILE.exists():
        raise SystemExit("Aenderungsprotokoll passt nicht zum Katalog:\n  - changelog.json fehlt")
    data = json.loads(CHANGELOG_FILE.read_text())
    top, rel, history = changelog_history(CATALOG_FILE)

    def flat(node, pre=""):
        out = {}
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "controls":
                    continue
                out.update(flat(v, f"{pre}/{k}"))
        elif isinstance(node, list):
            for i, v in enumerate(node):
                # "practice" (seit 2026-12-18) ist kein Inhalt der Anforderung, wie im ersten Weg (strip_internal);
                # dass es zum Baum passt, prueft check_practice_prop().
                # Das ist eine gemeinsame Festlegung beider Wege, keine unabhaengige Pruefung dieser einen Frage.
                if isinstance(v, dict) and v.get("name") in ("alt-identifier", "practice"):
                    continue
                # Elemente mit "name" (props, parts) heissen nach ihrem Namen, auch wenn sie
                # zusaetzlich eine id tragen (z. B. "GC.3.1.1_stm" fuer parts[statement]). Parameter
                # heissen nach ihrer UUID: ihre id folgt der ID der Anforderung.
                if isinstance(v, dict) and not v.get("name") and v.get("id"):
                    u = [p.get("value") for p in v.get("props", []) if p.get("name") == "alt-identifier"]
                    key = u[0] if u else v["id"]
                else:
                    key = (v.get("name") or v.get("id") or i) if isinstance(v, dict) else i
                out.update(flat(v, f"{pre}[{key}]"))
        else:
            out[pre] = node
        return out

    def tree(cat):
        """(UUID -> flache Tabelle, Parameter-ID -> Label, UUID -> ID, Tabelle ohne Kennungen je UUID)."""
        out, labels, ids, kennung = {}, {}, {}, {}
        def walk(n):
            for p in n.get("params", []):
                labels[p["id"]] = p.get("label", p["id"])
                kennung[p["id"]] = next(x["value"] for x in p.get("props", []) if x.get("name") == "alt-identifier")
            for c in n.get("controls", []):
                u = next(x["value"] for x in c.get("props", []) if x.get("name") == "alt-identifier")
                out[u] = flat(c)
                ids[u] = c["id"]
                kennung[c["id"]] = u
                walk(c)
            for g in n.get("groups", []):
                walk(g)
        walk(cat)
        wort = re.compile(r"[A-Za-z0-9._-]+")
        def neutral(fl):
            res = {}
            for pfad, wert in fl.items():
                if pfad == "/id" or pfad.endswith("/id"):
                    continue
                if isinstance(wert, str):
                    wert = wort.sub(lambda m: kennung.get(m.group(0), m.group(0)), wert)
                res[pfad] = wert
            return res
        return out, labels, ids, {u: neutral(fl) for u, fl in out.items()}

    def subst(text, labels):
        if not text:
            return ""
        def one(m):
            return "[" + labels.get(m.group(1), m.group(1)) + "]"
        return " ".join(label_form(re.sub(r"\{\{\s*insert:\s*param,\s*([A-Za-z0-9._-]+)\s*\}\}", one, text)).split())

    def label_form(text):
        # Label-Form "{{Label}}" als [Label], auf eigenem Weg (eigenes Muster, nicht LABEL_PH_RE).
        return re.sub(r"\{\{(?!\s*insert:)([^{}]*)\}\}", lambda m: "[" + m.group(1).strip() + "]", text)

    def platz(text, labels):
        # Platzhalter als [Label], ohne Leerraum anzufassen (Ergebnis und Ergebnis-Zusatz, seit 2026-12-18).
        return label_form(re.sub(r"\{\{\s*insert:\s*param,\s*([A-Za-z0-9._-]+)\s*\}\}", lambda m: "[" + labels.get(m.group(1), m.group(1)) + "]", text))

    def pick(fl, labels, key):
        g = lambda path: fl.get(path) or ""
        s = "/parts[statement]"
        def lst(v):
            return ", ".join(sorted(x.strip() for x in v.split(",") if x.strip()))
        if key == "titel": return g("/title")
        if key == "anforderung": return subst(g(f"{s}/prose"), labels)
        if key == "erlaeuterung": return subst(g("/parts[guidance]/prose"), labels)
        if key == "pflichtgrad": return g(f"{s}/props[modal_verb]/value")
        if key == "stufe": return g("/props[sec_level]/value")
        if key == "aufwand": return g("/props[effort_level]/value")
        if key == "ergebnis": return platz(g(f"{s}/props[result]/value"), labels)
        if key == "ergebnis_zusatz": return platz(g(f"{s}/props[result_specification]/value"), labels)
        if key == "dokument": return g(f"{s}/props[documentation]/value")
        if key == "zielobjekte": return lst(g(f"{s}/props[target_object_categories]/value"))
        if key == "gefaehrdungen": return lst(g("/props[threats]/value"))
        if key == "tags": return lst(g("/props[tags]/value"))
        raise KeyError(key)

    with BASETHREATS_FILE.open(newline="", encoding="utf-8") as fh:
        threat_table = {r["ID"]: r["Begriff"] for r in csv.DictReader(fh)}
    by_commit = {c: d for c, d in history}
    prev_commit = data["basis"]["commit"] if data.get("basis") else None
    stand = None
    for e in sorted(data["eintraege"], key=lambda e: e["veroeffentlicht"]):
        if e["vorgaenger"] != prev_commit:
            problems.append(f"{e['commit'][:7]}: Vorgaenger {e['vorgaenger'][:7]} passt nicht zur Reihenfolge ({str(prev_commit)[:7]})")
        prev_commit = e["commit"]
        if nur is not None and e["commit"] not in nur and e["commit"] != data["stand"]["commit"]:
            continue  # alter Eintrag, beim Anlegen geprueft (siehe Docstring)
        if e["commit"] not in by_commit or e["vorgaenger"] not in by_commit:
            continue  # Historie nicht (mehr) lokal da; nur Pruefungen, die ohne sie gehen
        (o_tree, o_lab, o_ids, o_neutral), (n_tree, n_lab, n_ids, n_neutral) = (
            tree(changelog_load(top, rel, e["vorgaenger"])),
            tree(changelog_load(top, rel, e["commit"])),
        )
        uuid_von = {i: u for u, i in n_ids.items()}
        # A: alle Unterschiede, generisch gefunden, ueber die UUID
        verschieden = {u for u in set(o_neutral) & set(n_neutral) if o_neutral[u] != n_neutral[u]}
        sichtbar = {uuid_von.get(a["id"]) for a in e["aenderungen"]}
        technisch = {uuid_von.get(i) for t in e["technische_aenderungen"] for i in t["ids"]}
        if verschieden != sichtbar | technisch:
            fehlt = sorted(n_ids[u] for u in verschieden - sichtbar - technisch)[:3]
            zuviel = sorted(str(n_ids.get(u)) for u in (sichtbar | technisch) - verschieden)[:3]
            problems.append(f"{e['commit'][:7]}: Menge der geaenderten Anforderungen weicht ab (fehlt im Protokoll: {fehlt}, zuviel: {zuviel})")
        if {n_ids[u] for u in set(n_tree) - set(o_tree)} != set(e["neu"]) or {o_ids[u] for u in set(o_tree) - set(n_tree)} != set(e["entfernt"]):
            problems.append(f"{e['commit'][:7]}: neue/entfernte Anforderungen stimmen nicht")
        um = {(o_ids[u], n_ids[u]) for u in set(o_ids) & set(n_ids) if o_ids[u] != n_ids[u]}
        if um != {(x["alt"], x["neu"]) for x in e.get("umnummeriert", [])}:
            problems.append(f"{e['commit'][:7]}: umnummerierte Anforderungen stimmen nicht")
        o_von = {i: u for u, i in o_ids.items()}
        vergeben = {i for i in set(o_von) & set(uuid_von) if o_von[i] != uuid_von[i]}
        if vergeben != {x["id"] for x in e.get("neu_vergeben", [])}:
            problems.append(f"{e['commit'][:7]}: neu vergebene IDs stimmen nicht")
        for x in e.get("neu_vergeben", []):
            if x["id"] in vergeben and (x["vorher_jetzt"] != n_ids.get(o_von[x["id"]])):
                problems.append(f"{e['commit'][:7]} {x['id']}: 'vorher_jetzt' stimmt nicht")
        if len(sichtbar) != len(e["aenderungen"]):
            problems.append(f"{e['commit'][:7]}: eine Anforderung kommt doppelt vor")
        # B und C: jede gemeldete Aenderung, ueber die UUID derselben Anforderung im alten Stand
        for a in e["aenderungen"]:
            u = uuid_von.get(a["id"])
            if u not in o_tree:
                problems.append(f"{e['commit'][:7]} {a['id']}: als geaendert gefuehrt, aber im alten Stand nicht vorhanden")
                continue
            if a.get("alte_id", a["id"]) != o_ids[u]:
                problems.append(f"{e['commit'][:7]} {a['id']}: 'alte_id' stimmt nicht")
            for f in a["felder"]:
                alt, neu = pick(o_tree[u], o_lab, f["feld"]), pick(n_tree[u], n_lab, f["feld"])
                if f["alt"] != alt or f["neu"] != neu:
                    problems.append(f"{e['commit'][:7]} {a['id']} {f['name']}: alt/neu stimmen nicht mit dem Stand ueberein")
                if alt == neu:
                    problems.append(f"{e['commit'][:7]} {a['id']} {f['name']}: gemeldet, aber nicht verschieden")
                if "diff" in f:
                    if "".join(t for op, t in f["diff"] if op in "=-") != alt or "".join(t for op, t in f["diff"] if op in "=+") != neu:
                        problems.append(f"{e['commit'][:7]} {a['id']} {f['name']}: Wortvergleich setzt sich nicht zu alt/neu zusammen")
            if not a["felder"]:
                problems.append(f"{e['commit'][:7]} {a['id']}: Eintrag ohne Felder")
        for a in e["aenderungen"]:
            for f in a["felder"]:
                if f["feld"] == "gefaehrdungen":
                    ids = {x.strip() for x in (f["alt"] + "," + f["neu"]).split(",") if x.strip()}
                    if f.get("bezeichnungen") != {x: threat_table[x] for x in ids if x in threat_table}:
                        problems.append(f"{e['commit'][:7]} {a['id']}: Bezeichnungen der Gefaehrdungen stimmen nicht mit der BSI-Tabelle")
        for t in e["technische_aenderungen"]:
            if t["anzahl"] != len(t["ids"]) or len(set(t["ids"])) != len(t["ids"]):
                problems.append(f"{e['commit'][:7]} technische Aenderung {t['pfad']}: Anzahl/IDs widerspruechlich")
        stand = (e, n_tree, n_lab)

    # D: neuester Eintrag gegen den aktuellen Katalog
    if stand:
        e, n_tree, n_lab = stand
        cur_tree, cur_lab, cur_ids, _ = tree(json.loads(katalog_text())["catalog"])
        cur_von = {i: u for u, i in cur_ids.items()}
        if e["commit"] == data["stand"]["commit"] and e["commit"] == history[-1][0] and cur_tree == n_tree:
            for a in e["aenderungen"]:
                for f in a["felder"]:
                    if pick(cur_tree[cur_von[a["id"]]], cur_lab, f["feld"]) != f["neu"]:
                        problems.append(f"{a['id']} {f['name']}: neuer Wert im Protokoll weicht vom aktuellen Katalog ab")
        # Aeltere Eintraege nennen die ID von damals: die UUID dahinter muss es heute noch geben.
        for en in data["eintraege"]:
            for a in en["aenderungen"]:
                if a.get("uuid") not in cur_ids:
                    problems.append(f"{a['id']} ({en['commit'][:7]}): steht im Protokoll, aber die Anforderung nicht im aktuellen Katalog")
    if data.get("format") != CHANGELOG_FORMAT:
        problems.append(f"changelog.json hat Format {data.get('format')}, erwartet {CHANGELOG_FORMAT}")
    if problems:
        raise SystemExit("Aenderungsprotokoll passt nicht zum Katalog:\n  - " + "\n  - ".join(problems[:12]))
    n_ch = sum(len(e["aenderungen"]) for e in data["eintraege"])
    print(f"Aenderungsprotokoll ok: {len(data['eintraege'])} Staende, {n_ch} Aenderungen an Anforderungen")


def main():
    upstream_daten, _ = eingaben_pruefen()
    data = json.loads(CATALOG_FILE.read_text())
    catalog = normalisiere_bsi_format(data["catalog"])
    # Vor dem Schreiben: diese Pruefungen brauchen keine erzeugten Seiten, und ihre Meldung ist klarer als
    # der Folgefehler spaeter (KeyError, MDX-Fehler im Build, eine Praktik ohne Sidebar-Eintrag).
    check_gruppenlisten(catalog)
    check_sidebar(catalog)
    check_titel(catalog)
    check_kennungen(catalog)
    check_practice_prop(catalog)
    src = catalog_source(catalog)
    params_by_id = build_params_index(catalog)
    control_index = build_control_index(catalog)
    CONTROL_INDEX.update(control_index)
    ZUSAMMENHANG.update(build_zusammenhang(catalog))
    basethreats_by_id = load_basethreats()
    tags_by_id = load_tags()
    TARGETS.update(load_targets())
    mapping_data = normalisiere_mapping(json.loads(MAPPING_FILE.read_text()), catalog)
    resolve_mapping_targets(mapping_data, catalog)
    check_mapping_uuids(mapping_data, catalog, DATA_OUT_DIR / "mapping-uuids.json")
    read_mapping_info(mapping_data)
    predecessor_index = build_predecessor_index(mapping_data)
    bausteine_data = json.loads(BAUSTEINE_LINKS_FILE.read_text())
    baustein_links = bausteine_data["bausteine"]
    BAUSTEIN_TITLES.update(bausteine_data.get("titel", {}))
    ohne_titel = sorted(set(baustein_links) - set(BAUSTEIN_TITLES))
    if ohne_titel:
        raise SystemExit(
            f"{len(ohne_titel)} Bausteine ohne offiziellen Titel in {BAUSTEINE_LINKS_FILE.name} "
            f"(\"titel\"): {ohne_titel[:5]}. Titel von der BSI-Seite (_source) nachtragen, "
            "nicht aus dem Dateinamen ableiten (siehe BAUSTEIN_TITLES)."
        )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*.mdx"):
        old.unlink()
    ROLLEN_OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in ROLLEN_OUT_DIR.glob("*.mdx"):
        old.unlink()

    management, risiko, themenfelder = [], [], []
    group_titles = {}
    groups_by_id = {group["id"]: group for group in catalog["groups"]}
    # Eine Kuerzung fuer eine Praktik, die es nicht mehr gibt, waere toter Text (RISK bis 2026-12-17).
    veraltet = sorted(set(DESCRIPTION_OVERRIDES) - {g["id"] for g in catalog["groups"]})
    if veraltet:
        raise SystemExit(f"DESCRIPTION_OVERRIDES nennt Praktiken, die es nicht mehr gibt: {veraltet}. Eintraege entfernen.")
    for group in catalog["groups"]:
        slug = group["id"].lower()
        group_titles[group["id"]] = group["title"]
        # include_heading=False: Starlight rendert die Seiten-Überschrift bereits
        # automatisch aus der Frontmatter — sonst stünde sie doppelt auf der Seite.
        body = render_group(
            group,
            level=1,
            params_by_id=params_by_id,
            basethreats_by_id=basethreats_by_id,
            tags_by_id=tags_by_id,
            predecessor_index=predecessor_index,
            baustein_links=baustein_links,
            include_heading=False,
        )
        summary = first_sentence(group_description(group))
        meta_description = summary
        override = DESCRIPTION_OVERRIDES.get(group["id"])
        if override:
            if override["original"] == summary:
                meta_description = override["text"]
            else:
                # Bewusst kein Abbruch: es geht nur um die Meta-Beschreibung, der Sync soll daran nicht
                # haengen. Im Sync-PR sieht man die lange Beschreibung im Diff; in GitHub Actions steht
                # die Warnung zusaetzlich als Hinweis am Lauf ("::warning::", auf stdout).
                meldung = (
                    f"Katalogtext von {group['id']} weicht von dem ab, den DESCRIPTION_OVERRIDES "
                    "ersetzt. Override wird nicht angewendet; neue Fassung pruefen und Override anpassen."
                )
                if os.environ.get("GITHUB_ACTIONS") == "true":
                    print(f"::warning title=DESCRIPTION_OVERRIDES::{meldung}")
                else:
                    print(f"WARNUNG: {meldung}", file=sys.stderr)
        page_title = f"{group['id']} – {group['title']}"
        frontmatter = (
            "---\n"
            f"title: {yaml_quote(page_title)}\n"
            f"description: {yaml_quote(meta_description)}\n"
            "---\n\n"
        )
        write_mdx(OUT_DIR / f"{slug}.mdx", frontmatter, render_source_block(src, group["id"]) + body, section="Anforderung")

        entry = (group["id"], group["title"], slug, summary)
        if group["id"] in MANAGEMENT_CYCLE_IDS:
            management.append(entry)
        elif group["id"] in RISIKO_GROUPS:
            risiko.append(entry)
        else:
            themenfelder.append(entry)

    # Hieß vorher "Start" -- ein Navigationswort, das über den Inhalt der
    # Seite nichts aussagt und ohne jedes Keyword im Suchergebnis landete
    # (siehe Kommentar zu title in src/content/docs/index.mdx). Zahlen in
    # der description kommen aus denselben Listen, die ohnehin schon fuer
    # die Index-Abschnitte gebaut werden -- keine neue Datenquelle.
    index_summary = (
        f"Alle {len(management)} Praktiken des Managementsystems (PDCA-Zyklus)"
        + (f", {len(risiko)} des Risikomanagements " if risiko else " ")
        + f"und {len(themenfelder)} operativen Themenfelder von Grundschutz++ im "
        "Überblick, mit direktem Zugriff auf jede Anforderung."
    )
    index_lines = [
        "---\n"
        f"title: {yaml_quote('Grundschutz++ im Überblick')}\n"
        f"description: {yaml_quote(index_summary)}\n"
        "---\n\n",
        "Automatisch generiert aus dem OSCAL-Katalog. "
        "Nicht Teil des offiziellen BSI-Materials — eigene lesbare Aufbereitung.\n\n"
        "Alle Anforderungen als Tabelle: [als Excel-Datei exportieren](/export/). "
        "Nach System statt nach Praktik: [Anforderungen nach Zielobjektkategorie](/zielobjekte/). "
        "Nach Dokument: [Dokumente im Katalog](/dokumente/).\n\n",
        render_index_section(
            "Managementsystem",
            f"Diese {zahlwort(len(management))} Praktiken bilden den PDCA-Zyklus des ISMS — von der "
            "strategischen Vorgabe bis zur kontinuierlichen Verbesserung.",
            management,
        ),
    ]
    if risiko:
        index_lines.append(
            render_index_section(
                "Risikomanagement",
                f"Seit dem Stand vom 18.12.2026 führt das BSI das Risikomanagement in {zahlwort(len(risiko))} eigenen "
                "Praktiken mit dem Schwerpunkt „Risiko“ (vorher eine Praktik RISK im Managementsystem).",
                risiko,
            )
        )
    index_lines.append(
        render_index_section(
            "Themenfelder",
            "Operative Sicherheitspraktiken, die im Rahmen des Managementsystems umgesetzt werden.",
            themenfelder,
        )
    )
    (OUT_DIR / "index.mdx").write_text("\n".join(index_lines))

    zeitplan_lines = [
        "---\n"
        f"title: {yaml_quote('Status & Zeitplan')}\n"
        f"description: {yaml_quote('Der Meilensteinplan des BSI für Grundschutz++: Pilotphase, Veröffentlichung auf der it-sa, Zertifizierbarkeit ab 2027 und Übergangszeit.')}\n"
        "---\n\n",
        "Grundschutz++ ersetzt das bisherige IT-Grundschutz-Kompendium nicht von "
        "heute auf morgen. Die Termine folgen dem "
        f"[Meilensteinplan des BSI]({BSI_MEILENSTEINE_URL}) (Stand Dezember 2026, "
        f"von uns am {BSI_MEILENSTEINE_STAND} abgerufen); das BSI passt ihn laufend an. "
        "Der bisherige IT-Grundschutz bleibt laut BSI in einer „mehrjährigen "
        "Übergangszeit“ anwendbar. Ein Enddatum dafür und ein Datum für die "
        "vollständige Ablösung des Kompendiums nennt das BSI nicht. Fest steht "
        "nur das Ende der Zertifizierbarkeit nach bisherigem IT-Grundschutz am "
        "30.11.2031.\n\n"
        "**Geänderter Termin:** Das BSI hat das Anwendungsbeispiel mit der fiktiven "
        "Beispielbehörde „BDIT“ verschoben. Bei unserem Abruf am 10.12.2026 stand es "
        "für Dezember 2026 im Plan, seit dem Stand Dezember 2026 für Ende Januar 2027. "
        "Die übrigen Termine sind unverändert.\n\n"
        "Zwischen den Meilensteinen ändert sich der Katalog laufend. Die "
        "Unterschiede zwischen den veröffentlichten Ständen stehen im "
        "[Änderungsprotokoll](/aenderungen/).\n",
        render_timeline(),
    ]
    (OUT_DIR / "zeitplan.mdx").write_text("\n".join(zeitplan_lines))

    stand_en = datum_en(BSI_MEILENSTEINE_STAND)
    zeitplan_en = [
        "---\n"
        f"title: {yaml_quote('Status & timeline')}\n"
        f"description: {yaml_quote('The BSI milestone plan for Grundschutz++: pilot phase, publication at it-sa, certifiability from 2027 and transition period. Our translation of the German page.')}\n"
        "---\n\n",
        "Grundschutz++ does not replace the previous IT-Grundschutz Compendium overnight. The dates follow the "
        f"[BSI milestone plan]({BSI_MEILENSTEINE_URL}) (state December 2026, retrieved by us on {stand_en}); "
        "the BSI keeps adjusting it. According to the BSI, the previous IT-Grundschutz remains applicable "
        "during a “multi-year transition period”. The BSI names neither an end date for it nor a date for the "
        "full replacement of the Compendium. The only fixed date is the end of certifiability under the "
        "previous IT-Grundschutz on 30 November 2031.\n\n"
        "**This page is our translation.** We found no English version of the plan on the BSI's site. "
        "The BSI's German plan is authoritative, as is our German page "
        "[Status & Zeitplan](/grundschutzpp/zeitplan/). Terms such as “GS++ practitioner” and "
        "“GS++ consultant” are our rendering of the BSI's “Praktiker” and “Berater”, not BSI wording.\n\n"
        "**Changed date:** The BSI has postponed the worked example with the fictitious example agency “BDIT”. "
        "When we retrieved the plan on 10 December 2026 it was scheduled for December 2026; since the state of "
        "December 2026 it says the end of January 2027. The other dates are unchanged.\n\n"
        "Between milestones the catalog changes continuously. The differences between published states are in the "
        "[change log](/aenderungen/) (German).\n",
        render_timeline("en"),
        "## Terms used on this page\n\n"
        "The BSI uses only the German terms. The English terms are ours, so that you can match this page to the "
        "BSI's German documents.\n\n" + glossar_tabelle_en() + "\n",
    ]
    EN_OUT_DIR.mkdir(parents=True, exist_ok=True)
    (EN_OUT_DIR / "zeitplan.mdx").write_text("\n".join(zeitplan_en))

    themen_count, themen_tagged = render_themen_page(catalog, control_index, tags_by_id)
    zielobjekt_count = render_zielobjekt_pages(catalog, control_index)
    dokument_count = render_dokument_pages(
        catalog, control_index, params_by_id, basethreats_by_id, predecessor_index, load_documentation_guidelines()
    )

    gefaehrdung_count = render_gefaehrdung_pages(catalog, control_index)

    # Vergleichsseiten: eine Uebersicht plus eine Seite je altem Baustein.
    # Frueher war das eine einzige Seite mit ~1200 Zeilen -- unbrauchbar
    # sowohl zum Lesen als auch zum Gefundenwerden, weil jede Suche nach
    # einer Baustein-ID gegen alle anderen auf derselben Seite konkurriert.
    all_mappings = build_all_mappings(mapping_data)
    by_baustein = group_mappings_by_baustein(all_mappings)
    read_mapping_luecken(mapping_data)

    legacy_vergleich = OUT_DIR.parent / "vergleich.mdx"
    if legacy_vergleich.exists():
        legacy_vergleich.unlink()
    VERGLEICH_OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in VERGLEICH_OUT_DIR.glob("*.mdx"):
        old.unlink()

    (VERGLEICH_OUT_DIR / "index.mdx").write_text(
        render_vergleich_index(by_baustein, baustein_links)
    )
    for baustein_id, entries in by_baustein.items():
        (VERGLEICH_OUT_DIR / f"{baustein_slug(baustein_id)}.mdx").write_text(
            render_baustein_page(baustein_id, entries, baustein_links, control_index, group_titles, by_baustein)
        )

    stats = write_landing_data(
        catalog, control_index, by_baustein, all_mappings, params_by_id, baustein_links
    )
    write_status_data()
    write_methodik_zahlen(catalog)
    write_bausteine_data(by_baustein, baustein_links)
    write_alte_anforderungen(all_mappings)
    changelog_stats = update_changelog(CATALOG_FILE, basethreats_by_id)
    upstream_commit = update_upstream_stand(upstream_daten)
    export_stats = write_export_data(
        catalog, params_by_id, basethreats_by_id, predecessor_index, load_documentation_guidelines()
    )

    # Rollenbasierte Einstiegsseiten (ADR-0007) -- aus denselben Gruppen-
    # Listen wie oben, keine eigene Zielgruppen-Einstufung im Katalog nötig.
    render_geschaeftsfuehrung_page(management + risiko, themenfelder, groups_by_id)
    render_isb_page(management + risiko, groups_by_id)
    render_devs_page(themenfelder, groups_by_id, catalog)

    # Ganz zum Schluss: die Pruefungen lesen die *fertig geschriebenen* Dateien
    # zurueck, also muessen alle Seiten vorher auf der Platte liegen.
    check_invariants(
        catalog,
        control_index,
        [c for c in collect_controls(catalog) if is_muss(c)],
        by_baustein,
    )
    check_export(catalog)
    check_zeichen()
    check_zielobjekte(catalog)
    check_dokumente(catalog)
    check_gefaehrdungen(catalog)
    check_zusammenhang(catalog)
    check_sync_paths()
    check_handwritten_numbers(catalog, mapping_data, stats)
    check_changelog(
        catalog,
        None if os.environ.get("CHANGELOG_CHECK_ALL") else set(changelog_stats.get("commits", [])),
    )

    total = len(management) + len(risiko) + len(themenfelder)
    print(f"{total} Gruppen-Seiten (.mdx) erzeugt in {OUT_DIR}")
    print(f"3 Rollen-Seiten (.mdx) erzeugt in {ROLLEN_OUT_DIR}")
    print(f"{len(by_baustein)} Baustein-Seiten + Übersicht erzeugt in {VERGLEICH_OUT_DIR}")
    print(f"{zielobjekt_count} Zielobjekt-Seiten + Übersicht erzeugt in {ZIELOBJEKTE_OUT_DIR}")
    print(f"{dokument_count} Dokument-Seiten + Übersicht erzeugt in {DOKUMENTE_OUT_DIR}")
    print(f"{gefaehrdung_count} Gefährdungs-Seiten + Übersicht erzeugt in {GEFAEHRDUNGEN_OUT_DIR}")
    print(f"Startseiten-Daten: {stats}")
    print(f"Upstream-Stand: {upstream_commit[:20] if upstream_commit else 'nicht festgehalten'}… (src/data/upstream.json)")
    print(f"Aenderungsprotokoll: {changelog_stats['neu']} neu, {changelog_stats['gesamt']} Staende in changelog.json")
    print(f"Export-Dateien in {EXPORT_OUT_DIR}: {export_stats}")

    def sidebar_group(label, entries):
        items = ",\n\t\t\t\t\t\t".join(
            f'{{ label: "{gid} {title}", slug: "grundschutzpp/{slug}" }}' for gid, title, slug, _ in entries
        )
        return f'{{\n\t\t\t\t\tlabel: "{label}",\n\t\t\t\t\titems: [\n\t\t\t\t\t\t{items},\n\t\t\t\t\t],\n\t\t\t\t}}'

    print("\nastro.config.mjs Sidebar-Snippet (manuell einfügen falls gewünscht):\n")
    print(",\n".join(
        [sidebar_group("Managementsystem", management)]
        + ([sidebar_group("Risikomanagement", risiko)] if risiko else [])
        + [sidebar_group("Themenfelder", themenfelder)]
    ))


if __name__ == "__main__":
    main()

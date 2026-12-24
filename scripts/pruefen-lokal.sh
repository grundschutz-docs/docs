#!/usr/bin/env bash
# Prüft lokal, was die CI prüft: Lint, Generator gegen den festgelegten freigegebenen Stand, Build, alle Tests.
#
# Warum: Viele Tests brauchen den BSI-Katalog des Stands in src/data/upstream.json, der Generator dazu die ganze
# Historie der Freigaben (das Änderungsprotokoll entsteht aus ihr). Die Daten des BSI kommen nur aus einem Stand, den
# grundschutz-docs/catalog freigegeben hat (dessen ADR 0005 und 0006), geprüft durch scripts/freigabe.py.
#
# Aufruf:  scripts/pruefen-lokal.sh <catalog-Klon> [--ohne-browser] [--ohne-generator]
#   <catalog-Klon>    ein vollständiger Klon von grundschutz-docs/catalog (nicht flach). Er wird nur gelesen: Das Skript
#                     klont ihn mit --shared in einen temporären Ordner und checkt dort den Commit aus, der den Stand
#                     freigegeben hat (catalog_commit in upstream.json). Am Original ändert sich nichts.
#   --ohne-browser    Browsertests auslassen (dauern einige Minuten)
#   --ohne-generator  Generator nicht neu laufen lassen (sonst überschreibt er die erzeugten Dateien im Arbeitsordner)
#
# Optional: BUILD_CMD (Standard "pnpm run build"), NODE_PATH mit playwright und axe-core (siehe DEVELOPMENT.md, "Browser tests"), XLSX_ORACLE_DIR mit
# exceljs, nginx im PATH, CHROMIUM_PATH. Fehlt etwas, wird der Test als übersprungen gemeldet, mit Grund.
# Ergebnis am Ende als Liste (ok, wackelig, übersprungen, FEHLER); Exit-Code 1, wenn etwas fehlschlug, 2 bei falschem Aufruf.
set -uo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
cd "$repo" || exit 2

katalog="" ; browser=1 ; generator=1
for a in "$@"; do
	case "$a" in
		--ohne-browser) browser=0 ;;
		--ohne-generator) generator=0 ;;
		-*) echo "Unbekannte Option: $a" >&2; exit 2 ;;
		*) katalog=$a ;;
	esac
done
[ -n "$katalog" ] || { echo "Aufruf: scripts/pruefen-lokal.sh <catalog-Klon> [--ohne-browser] [--ohne-generator]" >&2; exit 2; }
katalog=$(cd "$katalog" 2>/dev/null && pwd) || { echo "Kein Ordner: $1" >&2; exit 2; }

commit=$(python3 -c 'import json,sys; print(json.load(open("src/data/upstream.json"))["catalog_commit"])')
[[ "$commit" =~ ^[0-9a-f]{40}$ ]] || { echo "src/data/upstream.json nennt keinen gültigen catalog_commit: '$commit'" >&2; exit 2; }
if [ "$(git -C "$katalog" rev-parse --is-shallow-repository 2>/dev/null)" != false ]; then
	echo "$katalog ist kein Git-Klon oder ein flacher Klon. Das Änderungsprotokoll braucht die ganze Historie." >&2; exit 2
fi
if ! git -C "$katalog" cat-file -e "$commit^{commit}" 2>/dev/null; then
	echo "Der catalog-Klon kennt den Commit $commit nicht. Er ist älter als der Stand der Seite." >&2
	echo "Den Klon aktualisieren (git -C $katalog fetch) und neu starten." >&2; exit 2
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
echo "Freigabe aus catalog $commit: lokaler Klon in $tmp/catalog (das Original bleibt unberührt)"
git clone --quiet --shared --no-checkout "$katalog" "$tmp/catalog"
git -C "$tmp/catalog" -c advice.detachedHead=false checkout --quiet "$commit"
python3 -I scripts/freigabe.py "$tmp/catalog" "$tmp/upstream" > /dev/null || { echo "Der freigegebene Stand wurde abgelehnt" >&2; exit 2; }
export GRUNDSCHUTZPP_FREIGABE_REPO="$tmp/catalog"

# Die Variablen des Generators genau wie in der CI: aus .github/workflows/generated.yml, nicht abgeschrieben.
vars=0
while IFS= read -r zeile; do
	name=${zeile%%=*}; pfad=${zeile#*=}
	export "$name=$tmp/upstream/$pfad"
	[ -e "$tmp/upstream/$pfad" ] || { echo "Datei fehlt im freigegebenen Stand: $pfad ($name)" >&2; exit 2; }
	vars=$((vars + 1))
done < <(sed -nE 's/^[[:space:]]+(GRUNDSCHUTZPP_[A-Z_]+): upstream\/(.*)$/\1=\2/p' .github/workflows/generated.yml)
[ "$vars" -gt 0 ] || { echo "Keine GRUNDSCHUTZPP_-Variablen in generated.yml gefunden" >&2; exit 2; }

ergebnisse=()
fehler=0
merke() { # Status Name Hinweis
	ergebnisse+=("$(printf '%-12s %-44s %s' "$1" "$2" "${3:-}")")
	[ "$1" = FEHLER ] && fehler=$((fehler + 1))
	return 0
}
lauf() { # Name Befehl...: Ausgabe nur bei Fehler zeigen
	local name=$1; shift
	local log="$tmp/log-${name//[^A-Za-z0-9_.-]/_}"
	if "$@" >"$log" 2>&1; then merke ok "$name"; else merke FEHLER "$name"; echo "--- $name ---"; tail -25 "$log"; fi
}

# 0. Lint wie in .github/workflows/lint.yml. shellcheck, ruff und actionlint installiert das Skript nicht: fehlt eins, wird es übersprungen.
if command -v shellcheck >/dev/null; then
	sh_dateien=() # ohne mapfile: das bash von macOS (3.2) kennt es nicht
	while IFS= read -r f; do sh_dateien+=("$f"); done < <(git ls-files '*.sh' '.githooks/*')
	lauf "shellcheck" shellcheck "${sh_dateien[@]}"
else
	merke übersprungen "shellcheck" "nicht installiert (brew install shellcheck)"
fi
if command -v ruff >/dev/null; then
	lauf "ruff" ruff check .
else
	merke übersprungen "ruff" "nicht installiert (die CI nutzt ruff 0.17.7)"
fi
if command -v actionlint >/dev/null; then
	lauf "actionlint" actionlint
else
	merke übersprungen "actionlint" "nicht installiert (brew install actionlint)"
fi

# 1. Generator: erzeugt er dieselben Dateien, die eingecheckt sind?
erzeugt=(src/content/docs/grundschutzpp src/content/docs/en/grundschutzpp src/content/docs/rollen src/content/docs/vergleich src/content/docs/zielobjekte
	src/content/docs/dokumente src/content/docs/gefaehrdungen src/data public/downloads)
if [ "$generator" = 1 ]; then
	if [ -n "$(git status --porcelain -- "${erzeugt[@]}")" ]; then
		merke FEHLER "Generator" "erzeugte Dateien haben ungespeicherte Änderungen; erst committen oder verwerfen"
	elif python3 -B scripts/generate_docs.py >"$tmp/log-generator" 2>&1; then
		anders=$(git status --porcelain -- "${erzeugt[@]}")
		if [ -n "$anders" ]; then
			merke FEHLER "Generator" "Ausgabe weicht ab ($(echo "$anders" | wc -l | tr -d ' ') Dateien): git status zeigt sie, git checkout -- . && git clean -fd -- ${erzeugt[*]} setzt zurück"
		else
			merke ok "Generator" "gleich den eingecheckten Dateien"
		fi
	else
		merke FEHLER "Generator"; tail -25 "$tmp/log-generator"
	fi
else
	merke übersprungen "Generator" "--ohne-generator"
fi

# 2. Build, mit Prüfung der internen Links (der Fehler steht nach den "Completed"-Zeilen).
rm -rf dist
if bash -c "${BUILD_CMD:-pnpm run build}" >"$tmp/log-build" 2>&1 && grep -q "All internal links are valid" "$tmp/log-build"; then
	merke ok "Build" "Links geprüft"
else
	merke FEHLER "Build"; tail -25 "$tmp/log-build"
fi

# 3. Python-Tests, jeder einzeln.
nginx_mime=""
if command -v nginx >/dev/null; then
	conf=$(nginx -V 2>&1 | sed -nE 's/.*--conf-path=([^ ]+).*/\1/p')
	[ -n "$conf" ] && [ -e "$(dirname "$conf")/mime.types" ] && nginx_mime="$(dirname "$conf")/mime.types"
fi
for t in scripts/tests/test_*.py; do
	n=$(basename "$t")
	case "$n" in
		test_xlsx_filter.py)
			[ -n "${XLSX_ORACLE_DIR:-}" ] || { merke übersprungen "$n" "XLSX_ORACLE_DIR fehlt (exceljs, siehe ci.yml)"; continue; } ;;
		test_nginx.py)
			command -v nginx >/dev/null || { merke übersprungen "$n" "kein nginx im PATH"; continue; }
			[ -e /etc/nginx/mime.types ] || [ -n "$nginx_mime" ] || { merke übersprungen "$n" "mime.types nicht gefunden"; continue; }
			lauf "$n" env ${nginx_mime:+NGINX_MIME_TYPES="$nginx_mime"} python3 -B "$t"; continue ;;
	esac
	lauf "$n" python3 -B "$t"
done

# 4. Node-Tests der Bibliotheken.
lauf "Node-Tests (*.test.mjs)" node --experimental-strip-types --test scripts/tests/*.test.mjs

# 5. Browsertests gegen dist/.
if [ "$browser" = 0 ]; then
	merke übersprungen "Browsertests" "--ohne-browser"
elif ! node -e "require('playwright')" >/dev/null 2>&1; then
	merke übersprungen "Browsertests" "playwright nicht über NODE_PATH erreichbar (DEVELOPMENT.md)"
else
	# Ein fehlgeschlagener Browsertest läuft ein zweites Mal. Gelingt er dann, heißt das Ergebnis "wackelig", nicht "ok".
	# Offene Frage (2026-12-19): a11y.test.cjs lief nach allen Python-Tests dreimal von fünf in einen Timeout von 30 s,
	# einmal geortet auf /neu/ (dunkel, 1280 px), allein nie. Kein Test verändert dist/ (geprüft), in den letzten 40
	# CI-Läufen nie aufgetreten. Ursache unbekannt; nachgehen, wenn es in der CI oder ohne andere lokale Server auftritt.
	for t in scripts/tests/*.test.cjs; do
		n=$(basename "$t")
		if node "$t" dist >"$tmp/log-$n" 2>&1; then
			merke ok "$n"
		elif node "$t" dist >"$tmp/log-$n-2" 2>&1; then
			merke wackelig "$n" "erst im zweiten Lauf: $(grep -m1 -oE 'Timeout[^.]*|FEHLER.*' "$tmp/log-$n" | head -c 80)"
		else
			merke FEHLER "$n"; echo "--- $n ---"; tail -25 "$tmp/log-$n-2"
		fi
	done
fi

echo
echo "Ergebnis (Freigabe aus catalog ${commit:0:12}):"
printf '%s\n' "${ergebnisse[@]}"
[ "$fehler" = 0 ] && { echo "Alles in Ordnung."; exit 0; }
echo "$fehler fehlgeschlagen."
exit 1

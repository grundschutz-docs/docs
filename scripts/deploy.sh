#!/usr/bin/env bash
# Deploy der eigenen Instanz: genau ein Commit von origin/main, nicht das Arbeitsverzeichnis.
#
#   scripts/deploy.sh             deployt origin/main
#   scripts/deploy.sh <commit>    deployt einen aelteren Commit von main (Rueckfall)
#   scripts/deploy.sh --dry-run   zeigt nur, was sich auf dem Server aendern wuerde
#
# Ziel (Host, Verzeichnis) steht in scripts/deploy.local, nicht im Repo; Vorlage:
# scripts/deploy.local.example. Fuer Self-Hoster ist das kein Werkzeug, sondern ein Beispiel.
#
# Warum aus einem Commit: frueher lud rsync das ganze Arbeitsverzeichnis hoch. Was live war, entsprach
# dann nicht sicher einem Commit, und private Dateien (Notizen, Exporte) hielt nur eine von Hand
# gepflegte Ausschlussliste vom Server fern. git archive nimmt nur, was committet ist, und nur von
# main, wo es durch die Pflicht-Checks gegangen ist.
#
# Auf dem Server bleiben die Dateien, die dort hingehoeren und nicht ins Repo: .env (Betreiberangaben,
# zur Build-Zeit gelesen) und die eigene docker-compose.yml (Reverse-Proxy statt Port-Mapping; die
# Vorlage aus dem Repo darueber zu kopieren hat die Seite schon einmal offline genommen).

set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

CONF=scripts/deploy.local
[ -f "$CONF" ] || { echo "Fehlt: $CONF (Vorlage: scripts/deploy.local.example)" >&2; exit 1; }
# shellcheck source=/dev/null
. "$CONF"
: "${DEPLOY_HOST:?in $CONF setzen}" "${DEPLOY_DIR:?in $CONF setzen}" "${DEPLOY_URL:?in $CONF setzen}"

DRY_RUN=0
REF=origin/main
for arg in "$@"; do
	case "$arg" in
		--dry-run) DRY_RUN=1 ;;
		-*) echo "Unbekannte Option: $arg" >&2; exit 1 ;;
		*) REF="$arg" ;;
	esac
done

git fetch -q origin main
COMMIT=$(git rev-parse --verify "$REF^{commit}")
git merge-base --is-ancestor "$COMMIT" origin/main \
	|| { echo "$COMMIT liegt nicht auf origin/main. Deployt wird nur, was durch einen PR auf main kam." >&2; exit 1; }
echo "==> Commit $(git log -1 --format='%h %s' "$COMMIT")"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
git archive "$COMMIT" | tar -x -C "$TMP"
# Zum Nachsehen auf dem Server, welcher Stand laeuft. Landet nicht in dist/, ist also nicht oeffentlich.
echo "$COMMIT" > "$TMP/DEPLOYED_COMMIT"

# --delete raeumt alles weg, was nicht im Commit steht, ausser den Dateien des Servers (siehe oben).
RSYNC=(rsync -az --checksum --delete
	--exclude=/.env --exclude=/.env.production --exclude=/docker-compose.yml
	"$TMP/" "$DEPLOY_HOST:$DEPLOY_DIR")

# Befehl im Deploy-Verzeichnis auf dem Server. Die Shell dort liest die Zeile ein zweites Mal: den Pfad mit
# printf %q maskieren, damit ein Leerzeichen oder ";" darin nicht zu einem anderen Befehl wird.
remote() {
	# shellcheck disable=SC2029 # gewollt: Pfad und Befehl werden hier eingesetzt, nicht auf dem Server
	ssh "$DEPLOY_HOST" "cd $(printf '%q' "$DEPLOY_DIR") && $1"
}

# Rueckfall: das Image des laufenden Containers, nicht ":latest", denn das kann nach einem abgebrochenen Deploy schon
# ein anderes sein. Aus demselben Grund nennt der Name den Commit, der das Image abloest, und nicht den, den es
# enthalten soll: DEPLOYED_COMMIT auf dem Server ist dann schon der neue.
# Ein Fehler hier (Server nicht erreichbar) bricht ab, bevor sich etwas aendert; nur "es laeuft nichts" ist erlaubt.
CONTAINER=$(remote "docker compose ps -q grundschutz-docs")
RUECKFALL=""
if [ -n "$CONTAINER" ]; then
	[[ "$CONTAINER" =~ ^[0-9a-f]+$ ]] || { echo "Unerwartete Container-ID: $CONTAINER" >&2; exit 1; }
	ALTES_IMAGE=$(remote "docker inspect -f '{{.Image}}' $CONTAINER")
	IMAGE_NAME=$(remote "docker inspect -f '{{.Config.Image}}' $CONTAINER")
	RUECKFALL="grundschutz-docs-rueckfall:$(date +%Y-%m-%d-%H%M)-vor-$(git rev-parse --short=7 "$COMMIT")"
fi

if [ "$DRY_RUN" = 1 ]; then
	echo "==> Rueckfall-Image waere: ${RUECKFALL:-keins, es laeuft kein Container}"
	echo "==> Probelauf: was sich auf dem Server aendern wuerde (nichts wird geschrieben)"
	"${RSYNC[@]}" --dry-run --itemize-changes
	exit 0
fi

# Alte Rueckfall-Images loescht das Skript nicht: das bleibt eine bewusste Entscheidung.
if [ -n "$RUECKFALL" ]; then
	echo "==> Keeping the running image as $RUECKFALL"
	remote "docker tag $ALTES_IMAGE $RUECKFALL"
else
	echo "==> No running container, so there is no image to keep"
fi

# Zurueck ohne neuen Build. Gezeigt, wenn die Seite nach dem Umschalten nicht stabil antwortet, und am Ende.
rueckweg() {
	[ -n "$RUECKFALL" ] || return 0
	echo "    Zurueck zum vorigen Stand, auf $DEPLOY_HOST in $DEPLOY_DIR:"
	echo "    docker tag $RUECKFALL $IMAGE_NAME && docker compose up -d --no-build"
}

echo "==> Syncing to $DEPLOY_HOST:$DEPLOY_DIR"
"${RSYNC[@]}"

echo "==> Building image (old container keeps serving until this succeeds)"
remote "docker compose build"

echo "==> Checking the nginx config of the new image (the old container keeps serving if this fails)"
# Eine ungueltige Konfiguration wuerde den neuen Container beim Start sofort beenden und die Seite
# offline nehmen. nginx -t im frisch gebauten Image faengt das ab, bevor umgeschaltet wird.
remote "docker compose run --rm --no-deps --entrypoint nginx grundschutz-docs -t"

echo "==> Switching over"
remote "docker compose up -d"

echo "==> Verifying"
# Beim Austausch des Containers liefert der Proxy kurz Fehlerseiten; ein einzelnes 200 beweist
# deshalb nichts (2026-10-29: Live-Tests direkt danach lieferten Fehlalarme). Fertig ist der Deploy
# erst, wenn ALLE Adressen dreimal hintereinander mit 200 antworten, geprueft alle 2 Sekunden,
# hoechstens 60 Sekunden lang.
PATHS_TO_CHECK="/ /en/ /export/ /zielobjekte/ /dokumente/ /daten/ /en/daten/ /sitemap-index.xml /downloads/grundschutzpp-anforderungen.csv /pagefind/pagefind-entry.json"
stable=0
failed=""
for _ in $(seq 1 30); do
	failed=""
	for path in $PATHS_TO_CHECK; do
		code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$DEPLOY_URL$path" || true)
		[ "$code" = "200" ] || failed="$failed $path($code)"
	done
	if [ -z "$failed" ]; then
		stable=$((stable + 1))
	else
		stable=0
	fi
	[ "$stable" -ge 3 ] && break
	sleep 2
done
if [ "$stable" -lt 3 ]; then
	echo "    !! nicht stabil erreichbar:${failed:- (zuletzt alle 200, aber nicht dreimal hintereinander)}"
	echo "    !! Container pruefen (docker ps / docker logs grundschutz-docs auf $DEPLOY_HOST)"
	rueckweg
	exit 1
fi
for path in $PATHS_TO_CHECK; do
	echo "    $DEPLOY_URL$path -> 200"
done
echo "    ($stable Pruefrunden hintereinander ohne Fehler)"
echo "==> Done: $(git log -1 --format='%h' "$COMMIT") ist live"
rueckweg

#!/usr/bin/env bash
#
# Issue 02 — chaîne d'audit de bout en bout.
#
# Écrit puis relit un objet témoin sur le cluster principal et sur
# minio-backup, vérifie que les événements d'audit correspondants arrivent
# dans le journal du récepteur, redémarre le récepteur et vérifie que ces
# mêmes événements subsistent. Affiche RESULT: PASS ou RESULT: FAIL.
#
# Le récepteur n'expose aucun port sur l'hôte (issue 02) : la sonde de santé
# est interrogée sur localhost:9102 si ce port est publié, sinon sur l'adresse
# du conteneur dans le réseau Compose. minio-backup n'est pas joignable depuis
# l'hôte : ses opérations passent par un conteneur jetable, comme dans
# scripts/lib-backup-mc.sh.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

TIMESTAMP="$(date +%s)"
PRIMARY_OBJ="test-primary-${TIMESTAMP}.txt"
BACKUP_OBJ="test-backup-${TIMESTAMP}.txt"
PRIMARY_CONTENT="MinVault audit test primary ${TIMESTAMP}"
BACKUP_CONTENT="MinVault audit test backup ${TIMESTAMP}"

MINIO_ENDPOINT="${MINIO_ENDPOINT:-https://s3.localhost}"
MC_INSECURE="${MC_INSECURE:-1}"
MINIO_BACKUP_ENDPOINT="${MINIO_BACKUP_ENDPOINT:-http://minio-backup:9000}"
BACKUP_MC_IMAGE="${BACKUP_MC_IMAGE:-alpine:3.21@sha256:bc21487101ae47172509130ee1092cc273a831968d64b617776d1f69c81e42ab}"
BACKUP_MC_NETWORK="${BACKUP_MC_NETWORK:-minvault_network}"
JOURNAL="/var/log/audit/events.ndjson"

export MINIO_BACKUP_ENDPOINT BACKUP_MINIO_ROOT_USER BACKUP_MINIO_ROOT_PASSWORD

TMP_DIR="$(mktemp -d)"
REASON=""

fail() {
  REASON="$*"
  exit 1
}

on_error() {
  REASON="commande en échec : ${BASH_COMMAND}"
}

finish() {
  local status=$?
  trap - EXIT
  rm -rf "$TMP_DIR"
  if (( status == 0 )); then
    printf 'RESULT: PASS\n'
  else
    printf 'RAISON : %s\n' "${REASON:-échec inattendu}" >&2
    printf 'RESULT: FAIL\n'
  fi
  exit "$status"
}

trap on_error ERR
trap finish EXIT

for variable in \
  APP_DOCS_SECRET BACKUP_MINIO_ROOT_USER BACKUP_MINIO_ROOT_PASSWORD; do
  [[ -n "${!variable:-}" ]] || fail "la variable $variable est requise"
done
for tool in mc curl docker; do
  command -v "$tool" >/dev/null 2>&1 || fail "la commande $tool est requise"
done

MC=(mc)
if [[ "$MC_INSECURE" == "1" ]]; then
  MC+=(--insecure)
fi

# Alias « backup » créé à l'intérieur d'un conteneur attaché au réseau Compose :
# minio-backup ne publie aucun port et les secrets ne passent jamais en
# arguments de commande. L'accès utilise le compte root de minio-backup, comme
# le service de sauvegarde lui-même.
backup_mc() {
  local binary
  binary="$(command -v mc)"
  if readlink -f "$binary" >/dev/null 2>&1; then
    binary="$(readlink -f "$binary")"
  fi
  docker run --rm --interactive \
    --network "$BACKUP_MC_NETWORK" \
    --env MINIO_BACKUP_ENDPOINT \
    --env BACKUP_MINIO_ROOT_USER \
    --env BACKUP_MINIO_ROOT_PASSWORD \
    --volume "${binary}:/usr/local/bin/mc:ro" \
    "$BACKUP_MC_IMAGE" sh -c '
      printf "%s\n%s\n" "$BACKUP_MINIO_ROOT_USER" "$BACKUP_MINIO_ROOT_PASSWORD" | mc alias set backup "$MINIO_BACKUP_ENDPOINT" >/dev/null &&
      exec mc "$@"
    ' -- "$@"
}

# Identifiant réel du conteneur : le service Compose ne déclare pas de
# container_name, le nom dépend donc du projet.
audit_container() {
  local id
  id="$(docker compose ps -q audit-receiver 2>/dev/null || true)"
  [[ -n "$id" ]] || fail "le conteneur du service audit-receiver est introuvable"
  AUDIT_CONTAINER="$id"
}

journal_lines() {
  local object="$1"
  docker exec "$AUDIT_CONTAINER" grep -F -- "$object" "$JOURNAL" 2>/dev/null || true
}

count_events() {
  local object="$1" source="$2" count
  count="$(journal_lines "$object" | grep -cF -- "\"source\": \"$source\"" || true)"
  printf '%s' "${count:-0}"
}

wait_for_events() {
  local deadline=$((SECONDS + 10))
  local primary=0 backup=0
  while (( SECONDS < deadline )); do
    primary="$(count_events "$PRIMARY_OBJ" primary)"
    backup="$(count_events "$BACKUP_OBJ" backup)"
    if (( primary >= 2 && backup >= 2 )); then
      printf 'Événements reçus : %s de source primary, %s de source backup\n' \
        "$primary" "$backup"
      return 0
    fi
    sleep 1
  done
  fail "les événements d'audit ne sont pas tous arrivés en 10 s (primary: $primary, backup: $backup)"
}

audit_health_url() {
  local url="http://localhost:9102/health" address
  if curl -sf --max-time 2 "$url" >/dev/null 2>&1; then
    printf '%s' "$url"
    return 0
  fi
  address="$(docker inspect \
    --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' \
    "$AUDIT_CONTAINER" 2>/dev/null || true)"
  [[ -n "$address" ]] || return 1
  printf 'http://%s:9102/health' "$address"
}

wait_for_health() {
  local deadline=$((SECONDS + 15)) url
  while (( SECONDS < deadline )); do
    if url="$(audit_health_url)" && curl -sf --max-time 2 "$url" >/dev/null 2>&1; then
      printf 'Sonde de santé rétablie : %s\n' "$url"
      return 0
    fi
    sleep 1
  done
  fail "la sonde /health ne répond pas 15 s après le redémarrage du récepteur"
}

snapshot_events() {
  local object="$1" source="$2" destination="$3"
  journal_lines "$object" \
    | grep -F -- "\"source\": \"$source\"" >"$destination" || true
  [[ -s "$destination" ]] || fail "aucun événement $source pour $object dans le journal"
}

assert_events_persisted() {
  local object="$1" source="$2" snapshot="$3" line journal_output
  while IFS= read -r line; do
    [[ -n "$line" ]] || continue
    journal_output="$(journal_lines "$object")"
    grep -Fqx -- "$line" <<<"$journal_output" ||
      fail "un événement $source pour $object a disparu après le redémarrage du récepteur"
  done <"$snapshot"
}

# 1. Écriture de l'objet témoin sur le cluster principal (app-docs).
printf "%s\n%s\n" app-docs "$APP_DOCS_SECRET" | "${MC[@]}" alias set primary "$MINIO_ENDPOINT" >/dev/null
printf '%s\n' "$PRIMARY_CONTENT" >"$TMP_DIR/primary.txt"
"${MC[@]}" cp "$TMP_DIR/primary.txt" "primary/documents/$PRIMARY_OBJ" >/dev/null

# 2. Relecture et vérification du contenu.
if [[ "$("${MC[@]}" cat "primary/documents/$PRIMARY_OBJ")" != "$PRIMARY_CONTENT" ]]; then
  fail "le contenu relu de $PRIMARY_OBJ ne correspond pas à celui écrit"
fi
printf 'Objet écrit et relu sur le cluster principal : %s\n' "$PRIMARY_OBJ"

# 3. Écriture de l'objet témoin sur minio-backup (compte root).
printf '%s\n' "$BACKUP_CONTENT" | backup_mc pipe "backup/minvault-logs/$BACKUP_OBJ" >/dev/null

# 4. Relecture et vérification du contenu.
if [[ "$(backup_mc cat "backup/minvault-logs/$BACKUP_OBJ")" != "$BACKUP_CONTENT" ]]; then
  fail "le contenu relu de $BACKUP_OBJ ne correspond pas à celui écrit"
fi
printf 'Objet écrit et relu sur minio-backup : %s\n' "$BACKUP_OBJ"

# 5. Attente des événements d'audit des deux sources.
audit_container
wait_for_events
snapshot_events "$PRIMARY_OBJ" primary "$TMP_DIR/primary.ndjson"
snapshot_events "$BACKUP_OBJ" backup "$TMP_DIR/backup.ndjson"

# 6. Redémarrage du récepteur : le journal doit survivre (volume persistant).
docker restart "$AUDIT_CONTAINER" >/dev/null

# 7. Attente du rétablissement de la sonde de santé.
wait_for_health

# 8. Les mêmes événements doivent toujours être présents.
assert_events_persisted "$PRIMARY_OBJ" primary "$TMP_DIR/primary.ndjson"
assert_events_persisted "$BACKUP_OBJ" backup "$TMP_DIR/backup.ndjson"
printf 'Les événements ont survécu au redémarrage du récepteur.\n'

# 9. finish() affiche RESULT: PASS et sort avec le statut 0.

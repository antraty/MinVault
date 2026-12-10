#!/usr/bin/env bash
set -euo pipefail

TEST_ROOT="${TEST_ROOT:-/tmp/minvault-restore-test}"
PREFIX=".minvault-restore-test"
PREFIX="${PREFIX}/$(date +%s)-$$"
WITNESS_DIR="$TEST_ROOT/witness"
RESTORE_DIR="$TEST_ROOT/restored"
STATUS_DIR="${STATUS_DIR:-/status}"
TEST_RCLONE_CONFIG="$TEST_ROOT/rclone-test.conf"
TEST_ENDPOINT="${TEST_ENDPOINT:-http://minio1:9000}"
RESULT="FAIL"
RTO_SECONDS="unknown"
BACKUP_RPO_SECONDS="${BACKUP_RPO_SECONDS:-86400}"
RPO_SECONDS="$BACKUP_RPO_SECONDS"

if [[ ! "$BACKUP_RPO_SECONDS" =~ ^[0-9]+$ ]]; then
  printf 'Erreur: BACKUP_RPO_SECONDS doit être un nombre de secondes.\n' >&2
  exit 1
fi

write_status() {
  local finished_at last_success
  finished_at="$(date +%s)"
  last_success=0
  if [[ -f "$STATUS_DIR/restore-test.status" ]]; then
    last_success="$(awk '{for (i=1;i<=NF;i++) if ($i ~ /^last_success_timestamp_seconds=/) {sub(/^last_success_timestamp_seconds=/, "", $i); print $i; exit}}' \
      "$STATUS_DIR/restore-test.status")"
    last_success="${last_success:-0}"
  fi
  if [[ "$RESULT" == "PASS" ]]; then
    last_success="$finished_at"
  fi
  mkdir -p "$STATUS_DIR"
  printf '%s result=%s rto_seconds=%s rpo_seconds=%s last_success_timestamp_seconds=%s\n' \
    "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$RESULT" "$RTO_SECONDS" "$RPO_SECONDS" "$last_success" \
    > "$STATUS_DIR/restore-test.status"
  if [[ "$RESULT" != "PASS" ]]; then
    printf 'RESULT: FAIL\n' >&2
  fi
}

cleanup() {
  local exit_status=$? cleanup_status=0
  trap - EXIT
  if [[ -f "$TEST_RCLONE_CONFIG" ]] && \
     ! rclone --config "$TEST_RCLONE_CONFIG" delete "test:documents/$PREFIX"; then
    printf 'Erreur: impossible de nettoyer les témoins sur Site A.\n' >&2
    cleanup_status=1
  fi
  if (( cleanup_status != 0 )); then
    RESULT="FAIL"
    exit_status=1
  fi
  write_status
  rm -rf "$TEST_ROOT"
  exit "$exit_status"
}
trap cleanup EXIT

: "${RESTIC_REPOSITORY:?RESTIC_REPOSITORY est requis}"
: "${RESTIC_PASSWORD:?RESTIC_PASSWORD est requis}"
: "${BACKUP_AGENT_SECRET:?BACKUP_AGENT_SECRET est requis}"
: "${APP_DOCS_SECRET:?APP_DOCS_SECRET est requis pour créer les témoins}"

mkdir -p "$WITNESS_DIR" "$RESTORE_DIR" "$STATUS_DIR"
# Le fichier contient APP_DOCS_SECRET : umask 077 garantit qu'il n'est jamais
# lisible par les autres processus du conteneur (0600 dès la création).
(
  umask 077
  cat > "$TEST_RCLONE_CONFIG" <<EOF
[test]
type = s3
provider = Minio
env_auth = false
access_key_id = app-docs
secret_access_key = ${APP_DOCS_SECRET}
endpoint = ${TEST_ENDPOINT}
region = us-east-1
EOF
)
chmod 600 "$TEST_RCLONE_CONFIG"

printf 'Création des données témoins\n'
printf 'MinVault restore test\n' > "$WITNESS_DIR/hello.txt"
printf 'checksum test\n' > "$WITNESS_DIR/checksum.txt"
printf 'unicode: sauvegarde vérifiée\n' > "$WITNESS_DIR/unicode.txt"
( cd "$WITNESS_DIR" && sha256sum ./* | sort ) > "$TEST_ROOT/checksums.before"

printf 'Upload des témoins dans le bucket documents\n'
rclone --config "$TEST_RCLONE_CONFIG" copy "$WITNESS_DIR" "test:documents/$PREFIX" --checksum

printf "Exécution d'une sauvegarde complète\n"
/usr/local/bin/backup.sh

printf 'Destruction contrôlée des données témoins sur la source\n'
rclone --config "$TEST_RCLONE_CONFIG" delete "test:documents/$PREFIX"
remaining_objects="$(rclone --config "$TEST_RCLONE_CONFIG" lsf "test:documents/$PREFIX")"
if grep -q . <<<"$remaining_objects"; then
  printf "Erreur: les témoins n'ont pas été supprimés de la source.\n" >&2
  exit 1
fi

printf 'Restauration du dernier snapshot\n'
RESTORE_STARTED_AT="$(date +%s)"
restic restore latest --target "$RESTORE_DIR" \
  --include "staging/documents/$PREFIX/**"
RESTORE_FINISHED_AT="$(date +%s)"
RTO_SECONDS=$((RESTORE_FINISHED_AT - RESTORE_STARTED_AT))
RESTORED_WITNESS_DIR="$RESTORE_DIR/staging/documents/$PREFIX"
if [[ ! -d "$RESTORED_WITNESS_DIR" ]]; then
  printf 'Erreur: répertoire restauré absent: %s\n' "$RESTORED_WITNESS_DIR" >&2
  exit 1
fi
( cd "$RESTORED_WITNESS_DIR" && sha256sum ./* | sort ) > "$TEST_ROOT/checksums.after"

printf 'Comparaison des checksums\n'
if ! diff -u "$TEST_ROOT/checksums.before" "$TEST_ROOT/checksums.after"; then
  printf 'Erreur: checksums différents après restauration.\n' >&2
  exit 1
fi

RESULT="PASS"

if rclone --config "$TEST_RCLONE_CONFIG" lsf \
  "remote:${MIRROR_BUCKET_PREFIX:-minvault}-documents" --recursive |
  grep -F "$PREFIX/" >/dev/null; then
  printf 'Erreur: les témoins du test sont présents dans le miroir.\n' >&2
  RESULT="FAIL"
  exit 1
fi

printf 'RTO_SECONDS: %s\n' "$RTO_SECONDS"
printf 'RPO_SECONDS: %s\n' "$RPO_SECONDS"
printf 'RESULT: PASS\n'

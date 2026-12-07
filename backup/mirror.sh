#!/usr/bin/env bash
set -euo pipefail

STATUS_DIR="${STATUS_DIR:-/status}"
LOCK_DIR="${MIRROR_LOCK_DIR:-/run/minvault/mirror.lock}"
LOG_FILE="${MIRROR_LOG_FILE:-/var/log/minvault/mirror.log}"
MIRROR_ENDPOINT="${MIRROR_ENDPOINT-}"
MIRROR_PROVIDER="${MIRROR_PROVIDER:-Minio}"
MIRROR_REGION="${MIRROR_REGION:-us-east-1}"
MIRROR_BUCKET_PREFIX="${MIRROR_BUCKET_PREFIX:-minvault}"
MIRROR_BUCKETS="${MIRROR_BUCKETS:-documents media logs}"
STARTED_AT="$(date +%s)"

now() {
  date -u '+%Y-%m-%dT%H:%M:%SZ'
}

if [[ -z "$MIRROR_ENDPOINT" ]]; then
  printf '[%s] MIRROR_ENDPOINT vide : réplication miroir ignorée.\n' "$(now)"
  exit 0
fi

export RCLONE_CONFIG_REMOTE_TYPE="${RCLONE_CONFIG_REMOTE_TYPE:-s3}"
export RCLONE_CONFIG_REMOTE_PROVIDER="${RCLONE_CONFIG_REMOTE_PROVIDER:-$MIRROR_PROVIDER}"
export RCLONE_CONFIG_REMOTE_ENV_AUTH="${RCLONE_CONFIG_REMOTE_ENV_AUTH:-false}"
export RCLONE_CONFIG_REMOTE_ENDPOINT="${RCLONE_CONFIG_REMOTE_ENDPOINT:-$MIRROR_ENDPOINT}"
export RCLONE_CONFIG_REMOTE_REGION="${RCLONE_CONFIG_REMOTE_REGION:-$MIRROR_REGION}"
export RCLONE_CONFIG_REMOTE_ACCESS_KEY_ID="${RCLONE_CONFIG_REMOTE_ACCESS_KEY_ID:-${MIRROR_ACCESS_KEY:-}}"
export RCLONE_CONFIG_REMOTE_SECRET_ACCESS_KEY="${RCLONE_CONFIG_REMOTE_SECRET_ACCESS_KEY:-${MIRROR_SECRET_KEY:-}}"

# La lecture sur Site A utilise le Credential de service backup-agent.
if [[ -z "${RCLONE_CONFIG_VAULT_SECRET_ACCESS_KEY:-}" ]]; then
  export RCLONE_CONFIG_VAULT_SECRET_ACCESS_KEY="${BACKUP_AGENT_SECRET:?BACKUP_AGENT_SECRET est requis}"
fi

mkdir -p "$(dirname "$LOCK_DIR")" "$STATUS_DIR" "$(dirname "$LOG_FILE")"
mkdir "$LOCK_DIR" 2>/dev/null || {
  printf '%s miroir déjà en cours\n' "$(now)" >&2
  exit 75
}
cleanup() { rmdir "$LOCK_DIR" 2>/dev/null || true; }
trap cleanup EXIT

exec >> >(tee -a "$LOG_FILE") 2>&1

prev_last_success=""
if [[ -f "$STATUS_DIR/last_mirror.prom" ]]; then
  prev_last_success="$(awk '/^minvault_mirror_last_success_timestamp_seconds / { print $2; exit }' "$STATUS_DIR/last_mirror.prom")"
fi

write_mirror_status() {
  local success="$1"
  local failed_buckets="$2"
  local finished duration last_success tmp_prom
  finished="$(date +%s)"
  duration=$((finished - STARTED_AT))
  if [[ "$success" == "1" ]]; then
    last_success="$finished"
  else
    last_success="$prev_last_success"
  fi

  tmp_prom="$STATUS_DIR/.last_mirror.prom.$$"
  {
    printf '# HELP minvault_mirror_success Whether the last mirror completed successfully.\n'
    printf '# TYPE minvault_mirror_success gauge\n'
    printf 'minvault_mirror_success %s\n' "$success"
    printf '# HELP minvault_mirror_duration_seconds Duration of the last mirror attempt.\n'
    printf '# TYPE minvault_mirror_duration_seconds gauge\n'
    printf 'minvault_mirror_duration_seconds %s\n' "$duration"
    if [[ -n "$last_success" ]]; then
      printf '# HELP minvault_mirror_last_success_timestamp_seconds Unix timestamp of the last successful mirror.\n'
      printf '# TYPE minvault_mirror_last_success_timestamp_seconds gauge\n'
      printf 'minvault_mirror_last_success_timestamp_seconds %s\n' "$last_success"
    fi
  } >"$tmp_prom"
  mv -f "$tmp_prom" "$STATUS_DIR/last_mirror.prom"

  printf '%s success=%s failed_buckets=%s duration_seconds=%s\n' \
    "$(now)" "$success" "$failed_buckets" "$duration" >"$STATUS_DIR/last_mirror.status"
}

printf '\n[%s] Début de la réplication miroir MinVault (%s)\n' "$(now)" "$MIRROR_ENDPOINT"

read -r -a mirror_buckets <<< "$MIRROR_BUCKETS"
failures=0
for bucket in "${mirror_buckets[@]}"; do
  mirror_bucket="${MIRROR_BUCKET_PREFIX}-${bucket}"
  printf 'Copie rclone du bucket %s vers le miroir %s\n' "$bucket" "$mirror_bucket"
  if rclone mkdir "remote:$mirror_bucket" && \
     rclone copy "vault:$bucket" "remote:$mirror_bucket" --fast-list --checksum --stats=10s; then
    printf 'Miroir réussi pour le bucket %s\n' "$bucket"
  else
    printf 'Erreur: échec du miroir pour le bucket %s\n' "$bucket" >&2
    failures=$((failures + 1))
  fi
done

if (( failures > 0 )); then
  write_mirror_status 0 "$failures"
  printf '[%s] Réplication miroir terminée avec %s erreur(s)\n' "$(now)" "$failures" >&2
  exit 1
fi

write_mirror_status 1 0
printf '[%s] Réplication miroir MinVault terminée avec succès\n' "$(now)"

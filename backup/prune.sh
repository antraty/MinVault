#!/usr/bin/env bash
set -euo pipefail

LOCK_FILE="${LOCK_FILE:-/run/minvault/backup.lock}"
LOG_FILE="${PRUNE_LOG_FILE:-/var/log/minvault/prune.log}"

: "${RESTIC_REPOSITORY:?RESTIC_REPOSITORY est requis}"
: "${RESTIC_PASSWORD:?RESTIC_PASSWORD est requis}"
: "${AWS_ACCESS_KEY_ID:?AWS_ACCESS_KEY_ID est requis}"
: "${AWS_SECRET_ACCESS_KEY:?AWS_SECRET_ACCESS_KEY est requis}"

mkdir -p "$(dirname "$LOCK_FILE")" "$(dirname "$LOG_FILE")"
exec 9>"$LOCK_FILE"
if ! flock -n 9; then
  printf '%s opération déjà en cours\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" >&2
  exit 75
fi

exec >> >(tee -a "$LOG_FILE") 2>&1
printf '[%s] Début de la rétention restic\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
restic forget \
  --keep-daily "${RESTIC_KEEP_DAILY:-7}" \
  --keep-weekly "${RESTIC_KEEP_WEEKLY:-4}" \
  --keep-monthly "${RESTIC_KEEP_MONTHLY:-6}" \
  --prune
printf '[%s] Rétention restic terminée\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"

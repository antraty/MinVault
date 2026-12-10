#!/usr/bin/env bash
set -euo pipefail

export PATH="${HOME}/.local/bin:${PATH}"
: "${MINIO_ROOT_USER:?MINIO_ROOT_USER est requis}"
: "${MINIO_ROOT_PASSWORD:?MINIO_ROOT_PASSWORD est requis}"
: "${APP_DOCS_SECRET:?APP_DOCS_SECRET est requis}"
: "${APP_MEDIA_SECRET:?APP_MEDIA_SECRET est requis}"

MINIO_ENDPOINT="${MINIO_ENDPOINT:-https://s3.localhost}"
MC_INSECURE="${MC_INSECURE:-1}"
MC_FLAGS=()
[[ "$MC_INSECURE" == "1" ]] && MC_FLAGS+=(--insecure)

mc_setup_aliases() {
  printf "%s\n%s\n" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" | mc "${MC_FLAGS[@]}" alias set vault "$MINIO_ENDPOINT" >/dev/null
  printf "%s\n%s\n" app-docs "$APP_DOCS_SECRET" | mc "${MC_FLAGS[@]}" alias set docs-user "$MINIO_ENDPOINT" >/dev/null
  printf "%s\n%s\n" app-media "$APP_MEDIA_SECRET" | mc "${MC_FLAGS[@]}" alias set media-user "$MINIO_ENDPOINT" >/dev/null
}

fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
ok() { printf 'OK: %s\n' "$*"; }

# shellcheck source=SCRIPTDIR/../scripts/lib-backup-mc.sh
source "$(dirname "${BASH_SOURCE[0]}")/../scripts/lib-backup-mc.sh"

#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ -e .env ]]; then
  printf 'Refusing to overwrite an existing CI environment file.\n' >&2
  exit 1
fi

./scripts/gen-env.sh >/dev/null

set_env() {
  local key="$1"
  local value="$2"
  local tmp_file
  tmp_file="$(mktemp .env.XXXXXX)"
  MINVAULT_KEY="$key" MINVAULT_VALUE="$value" awk '
    BEGIN {
      key = ENVIRON["MINVAULT_KEY"]
      value = ENVIRON["MINVAULT_VALUE"]
      found = 0
    }
    index($0, key "=") == 1 {
      print key "=" value
      found = 1
      next
    }
    { print }
    END {
      if (!found) print key "=" value
    }
  ' .env > "$tmp_file"
  chmod 600 "$tmp_file"
  mv "$tmp_file" .env
}

if [[ "${CI_SITE_B:-0}" == "1" ]]; then
  set_env MIRROR_ENDPOINT "http://minio-site-b:9000"
  set_env MIRROR_ACCESS_KEY "siteb-mirror-admin"
  set_env MIRROR_SECRET_KEY "$(openssl rand -hex 24)"
fi

chmod 600 .env
printf 'Generated ephemeral CI environment without printing secret values.\n'

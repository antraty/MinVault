#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_EXAMPLE="${ROOT_DIR}/.env.example"
ENV_FILE="${ROOT_DIR}/.env"

if [[ -e "$ENV_FILE" ]]; then
  printf 'Refusing to overwrite existing .env.\n' >&2
  exit 1
fi

umask 077
tmp_file="$(mktemp "${ROOT_DIR}/.env.XXXXXX")"
cleanup() { rm -f "$tmp_file"; }
trap cleanup EXIT

while IFS= read -r line || [[ -n "$line" ]]; do
  if [[ "$line" =~ ^([A-Z][A-Z0-9_]*)=(.*CHANGER_.*)$ ]]; then
    key="${BASH_REMATCH[1]}"
    if [[ "$key" == "MINIO_KMS_SECRET_KEY" ]]; then
      value="minvault-sse:$(openssl rand -base64 32 | tr -d '\n')"
    else
      value="$(openssl rand -hex 24)"
    fi
    line="${key}=${value}"
  fi
  printf '%s\n' "$line" >> "$tmp_file"
done < "$ENV_EXAMPLE"

chmod 600 "$tmp_file"
mv "$tmp_file" "$ENV_FILE"
trap - EXIT
printf 'Created .env from .env.example with generated secrets; secret values were not printed.\n'

#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_EXAMPLE="${ROOT_DIR}/.env.example"
ENV_FILE="${ROOT_DIR}/.env"

if [[ ! -f "$ENV_FILE" ]]; then
  printf 'Environment file is missing: .env\nRun: make env\n' >&2
  exit 1
fi

mapfile -t expected_keys < <(
  sed -n 's/^\([A-Z][A-Z0-9_]*\)=.*/\1/p' "$ENV_EXAMPLE" | sort -u
)
mapfile -t actual_keys < <(
  sed -n 's/^\([A-Z][A-Z0-9_]*\)=.*/\1/p' "$ENV_FILE" | sort -u
)

missing=0
for key in "${expected_keys[@]}"; do
  found=0
  for actual_key in "${actual_keys[@]}"; do
    if [[ "$actual_key" == "$key" ]]; then
      found=1
      break
    fi
  done
  if (( ! found )); then
    printf 'Missing environment variable: %s\n' "$key" >&2
    missing=1
  fi
done

while IFS= read -r key; do
  [[ -z "$key" ]] && continue
  printf 'Environment variable is still a placeholder: %s\n' "$key" >&2
  missing=1
done < <(
  awk -F= '/^[A-Z][A-Z0-9_]*=.*CHANGER_/ { print $1 }' "$ENV_FILE"
)

if (( missing )); then
  printf 'Environment is incomplete. Run "make env" only when .env does not exist, or fill the listed variables from .env.example.\n' >&2
  exit 1
fi

printf 'Environment variable names and non-placeholder values are complete.\n'

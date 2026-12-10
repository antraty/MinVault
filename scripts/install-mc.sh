#!/usr/bin/env bash
set -euo pipefail

readonly mc_version="RELEASE.2025-08-13T08-35-41Z"
readonly mc_sha256="01f866e9c5f9b87c2b09116fa5d7c06695b106242d829a8bb32990c00312e891"
readonly mc_url="https://github.com/minio/mc/releases/download/${mc_version}/mc.linux-amd64.${mc_version}"
readonly install_path="${MC_INSTALL_PATH:-/usr/local/bin/mc}"

download="$(mktemp)"
trap 'rm -f -- "$download"' EXIT

curl --fail --silent --show-error --location --retry 3 \
  --retry-all-errors --output "$download" "$mc_url"
printf '%s  %s\n' "$mc_sha256" "$download" | sha256sum --check --status

if [[ -w "$(dirname "$install_path")" ]]; then
  install -m 0755 "$download" "$install_path"
else
  sudo install -m 0755 "$download" "$install_path"
fi

"$install_path" --version

#!/usr/bin/env bash
# End-to-end verification of MinVault Portal (v1.3):
# health, /metrics isolation, upload v1/v2, versions, non-destructive restore,
# presigned URL download (SigV4 + Host), and bucket allowlist.
set -euo pipefail

export PATH="${HOME}/.local/bin:${PATH}"

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

ENV_FILE="${ENV_FILE:-${ROOT_DIR}/.env}"
if [[ ! -f "$ENV_FILE" ]]; then
  printf 'RESULT: FAIL: missing env file (%s)\n' "$ENV_FILE" >&2
  exit 1
fi

set -a
# shellcheck source=/dev/null
source "$ENV_FILE"
set +a

for cmd in curl jq sha256sum docker; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    printf 'RESULT: FAIL: required command not found: %s\n' "$cmd" >&2
    exit 1
  fi
done

PORTAL_USER="${PORTAL_USER:-portal}"
PORTAL_PASSWORD="${PORTAL_PASSWORD:-}"
if [[ -z "$PORTAL_PASSWORD" ]]; then
  printf 'RESULT: FAIL: PORTAL_PASSWORD is empty\n' >&2
  exit 1
fi

HTTPS_PORT="${NGINX_HTTPS_PORT:-8443}"
PORTAL_BASE="https://portal.localhost:${HTTPS_PORT}"
TEST_KEY="e2e-portal-$(date +%s).txt"

tmp_dir="$(mktemp -d)"
cleanup() {
  rm -rf "$tmp_dir"
}
trap cleanup EXIT

# 1. /health public via Nginx, /metrics blocked (404) via Nginx
health_code="$(curl -k -s -o /dev/null -w '%{http_code}' "${PORTAL_BASE}/health")"
if [[ "$health_code" != "200" ]]; then
  printf 'RESULT: FAIL: /health returned %s (expected 200)\n' "$health_code" >&2
  exit 1
fi

metrics_pub_code="$(curl -k -s -o /dev/null -w '%{http_code}' "${PORTAL_BASE}/metrics")"
if [[ "$metrics_pub_code" != "404" ]]; then
  printf 'RESULT: FAIL: /metrics via Nginx returned %s (expected 404)\n' "$metrics_pub_code" >&2
  exit 1
fi

# 2. /metrics reachable from internal Docker network
if ! docker compose exec -T api python -c \
  "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/metrics', timeout=3).status == 200 else 1)"; then
  printf 'RESULT: FAIL: internal /metrics probe failed\n' >&2
  exit 1
fi

# 3. Bucket allowlist check
bad_bucket_code="$(curl -k -s -o /dev/null -w '%{http_code}' \
  -u "${PORTAL_USER}:${PORTAL_PASSWORD}" \
  "${PORTAL_BASE}/api/v1/files/backups")"
if [[ "$bad_bucket_code" != "400" ]]; then
  printf 'RESULT: FAIL: disallowed bucket returned %s (expected 400)\n' "$bad_bucket_code" >&2
  exit 1
fi

# 4. Upload v1, then modify with v2
printf 'minvault-portal-v1-content\n' > "${tmp_dir}/v1.txt"
printf 'minvault-portal-v2-modified\n' > "${tmp_dir}/v2.txt"
expected_sha="$(sha256sum "${tmp_dir}/v1.txt" | awk '{print $1}')"

v1_resp="$(curl -k -fsS -u "${PORTAL_USER}:${PORTAL_PASSWORD}" \
  -F "file=@${tmp_dir}/v1.txt;type=text/plain" \
  -F "key=${TEST_KEY}" \
  "${PORTAL_BASE}/api/v1/files/documents")"
v1_id="$(jq -r '.version_id // empty' <<<"$v1_resp")"
if [[ -z "$v1_id" ]]; then
  printf 'RESULT: FAIL: v1 upload did not return version_id (%s)\n' "$v1_resp" >&2
  exit 1
fi

v2_resp="$(curl -k -fsS -u "${PORTAL_USER}:${PORTAL_PASSWORD}" \
  -F "file=@${tmp_dir}/v2.txt;type=text/plain" \
  -F "key=${TEST_KEY}" \
  "${PORTAL_BASE}/api/v1/files/documents")"
v2_id="$(jq -r '.version_id // empty' <<<"$v2_resp")"
if [[ -z "$v2_id" || "$v2_id" == "$v1_id" ]]; then
  printf 'RESULT: FAIL: v2 upload did not create a distinct version (%s)\n' "$v2_resp" >&2
  exit 1
fi

# 5. List versions and restore v1 non-destructively
versions_json="$(curl -k -fsS -u "${PORTAL_USER}:${PORTAL_PASSWORD}" \
  "${PORTAL_BASE}/api/v1/files/documents/${TEST_KEY}/versions")"
version_count="$(jq '.versions | length' <<<"$versions_json")"
if (( version_count < 2 )); then
  printf 'RESULT: FAIL: expected >= 2 versions, got %s\n' "$version_count" >&2
  exit 1
fi

restore_resp="$(curl -k -fsS -u "${PORTAL_USER}:${PORTAL_PASSWORD}" \
  -H 'Content-Type: application/json' \
  -d "{\"version_id\":\"${v1_id}\"}" \
  "${PORTAL_BASE}/api/v1/files/documents/${TEST_KEY}/restore")"
v3_id="$(jq -r '.version_id // empty' <<<"$restore_resp")"
if [[ -z "$v3_id" || "$v3_id" == "$v1_id" || "$v3_id" == "$v2_id" ]]; then
  printf 'RESULT: FAIL: restore did not create a new version (%s)\n' "$restore_resp" >&2
  exit 1
fi

versions_after="$(curl -k -fsS -u "${PORTAL_USER}:${PORTAL_PASSWORD}" \
  "${PORTAL_BASE}/api/v1/files/documents/${TEST_KEY}/versions")"
version_count_after="$(jq '.versions | length' <<<"$versions_after")"
if (( version_count_after < 3 )); then
  printf 'RESULT: FAIL: expected >= 3 versions after non-destructive restore, got %s\n' "$version_count_after" >&2
  exit 1
fi

# 6. Presigned URL download and SHA-256 verification
presign_resp="$(curl -k -fsS -u "${PORTAL_USER}:${PORTAL_PASSWORD}" \
  "${PORTAL_BASE}/api/v1/files/documents/${TEST_KEY}/download-url")"
presigned_url="$(jq -r '.url // empty' <<<"$presign_resp")"
if [[ -z "$presigned_url" ]]; then
  printf 'RESULT: FAIL: empty presigned URL (%s)\n' "$presign_resp" >&2
  exit 1
fi

curl -k -fsS -o "${tmp_dir}/downloaded.txt" "$presigned_url"
actual_sha="$(sha256sum "${tmp_dir}/downloaded.txt" | awk '{print $1}')"
if [[ "$actual_sha" != "$expected_sha" ]]; then
  printf 'RESULT: FAIL: SHA-256 mismatch after restore (expected %s, got %s)\n' \
    "$expected_sha" "$actual_sha" >&2
  exit 1
fi

printf 'RESULT: PASS\n'

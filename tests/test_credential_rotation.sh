#!/usr/bin/env bash
# End-to-end credential rotation verification for all six service accounts.
set -euo pipefail

export PATH="${HOME}/.local/bin:${PATH}"

script_path="${BASH_SOURCE[0]}"
if [[ "$script_path" == */* ]]; then
  script_dir="${script_path%/*}"
else
  script_dir="."
fi
ROOT_DIR="$(cd "${script_dir}/.." && pwd)"
cd "$ROOT_DIR"

ENV_FILE="${ENV_FILE:-${ROOT_DIR}/.env}"
export ENV_FILE

# Credential rotation rewrites .env and invalidates the current secrets.
# CI enables it explicitly; local runs must opt in to avoid accidental rotation.
if [[ "${ALLOW_CREDENTIAL_ROTATION:-0}" != "1" && "${GITHUB_ACTIONS:-}" != "true" ]]; then
  printf 'RESULT: SKIP: credential rotation mutates %s; set ALLOW_CREDENTIAL_ROTATION=1 to run locally.\n' "$ENV_FILE" >&2
  exit 0
fi

# shellcheck source=SCRIPTDIR/../minio/service-accounts.sh
source "${ROOT_DIR}/minio/service-accounts.sh"

read_env_var() {
  local key="$1"
  (
    set -a
    # shellcheck source=/dev/null
    source "$ENV_FILE"
    set +a
    printf '%s' "${!key:-}"
  )
}

if [[ ! -f "$ENV_FILE" ]]; then
  printf 'RESULT: FAIL: missing env file (%s)\n' "$ENV_FILE" >&2
  exit 1
fi

for cmd in mc docker grep sleep; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    printf 'RESULT: FAIL: required command not found: %s\n' "$cmd" >&2
    exit 1
  fi
done

if [[ ! -x "${ROOT_DIR}/scripts/rotate-credential.sh" ]]; then
  printf 'RESULT: FAIL: rotation script not executable: %s\n' "${ROOT_DIR}/scripts/rotate-credential.sh" >&2
  exit 1
fi

if [[ -z "${MINIO_ENDPOINT:-}" ]]; then
  env_endpoint="$(read_env_var MINIO_ENDPOINT)"
  if [[ -n "$env_endpoint" ]]; then
    MINIO_ENDPOINT="$env_endpoint"
  else
    env_https_port="$(read_env_var NGINX_HTTPS_PORT)"
    if [[ -n "$env_https_port" && "$env_https_port" != "443" ]]; then
      MINIO_ENDPOINT="https://s3.localhost:${env_https_port}"
    else
      MINIO_ENDPOINT="https://s3.localhost"
    fi
  fi
fi

if [[ -z "${MC_INSECURE:-}" ]]; then
  env_mc_insecure="$(read_env_var MC_INSECURE)"
  MC_INSECURE="${env_mc_insecure:-1}"
fi
export MINIO_ENDPOINT MC_INSECURE

MC=(mc)
if [[ "$MC_INSECURE" == "1" ]]; then
  MC+=(--insecure)
fi

read -r -a ACCOUNTS <<< "$ACCOUNT_NAMES"

cleanup_aliases() {
  local acct
  for acct in "${ACCOUNTS[@]}"; do
    "${MC[@]}" alias remove "rot-test-${acct}-old" >/dev/null 2>&1 || true
    "${MC[@]}" alias remove "rot-test-${acct}-new" >/dev/null 2>&1 || true
  done
}

trap cleanup_aliases EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

is_network_or_timeout_error() {
  local text="$1"
  grep -qiE \
    'timeout|timed out|connection refused|connection reset|dial tcp|no such host|network is unreachable|temporary failure in name resolution|502 bad gateway|503 service unavailable|504 gateway timeout|tls:|x509:|i/o timeout|context deadline exceeded|client\.timeout|unexpected eof|: eof' <<<"$text"
}

is_auth_rejection_error() {
  local text="$1"
  grep -qE \
    'AccessDenied|Access Denied|SignatureDoesNotMatch|InvalidAccessKeyId|does not match the signature' <<<"$text"
}

single_line() {
  local text="$1"
  text="${text//$'\n'/ }"
  text="${text//$'\r'/ }"
  printf '%s' "$text"
}

target_bucket_for_account() {
  case "$1" in
    app-docs) printf 'documents' ;;
    app-media) printf 'media' ;;
    app-logs) printf 'logs' ;;
    auditeur) printf 'documents' ;;
    backup-agent) printf 'backups' ;;
    app-portal) printf 'documents' ;;
    *) return 1 ;;
  esac
}

wait_for_backup_container() {
  # The backup consumer is force-recreated after its credential rotation. Its
  # image may be unpacked and its cron process started on a busy CI runner;
  # wait for the actual exec seam instead of assuming a 30-second startup.
  local deadline=$((SECONDS + 120))
  while (( SECONDS < deadline )); do
    if docker compose exec -T backup true >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  return 1
}

ACCOUNT_FAIL_REASON=""

test_account() {
  local account="$1"
  local account_prefix secret_var_ref secret_var bucket
  local old_secret new_secret old_alias new_alias output backup_cid

  ACCOUNT_FAIL_REASON=""
  account_prefix="ACCOUNT_${account//-/_}"
  secret_var_ref="${account_prefix}_SECRET_VAR"
  secret_var="${!secret_var_ref:-}"
  if [[ -z "$secret_var" ]]; then
    ACCOUNT_FAIL_REASON="no secret variable mapping for account ${account}"
    return 1
  fi

  if ! bucket="$(target_bucket_for_account "$account")"; then
    ACCOUNT_FAIL_REASON="no target bucket mapping for account ${account}"
    return 1
  fi

  old_secret="$(read_env_var "$secret_var")"
  if [[ -z "$old_secret" ]]; then
    ACCOUNT_FAIL_REASON="missing ${secret_var} in ${ENV_FILE}"
    return 1
  fi

  old_alias="rot-test-${account}-old"
  new_alias="rot-test-${account}-new"

  # 1. Authorized S3 operation with current secret must succeed.
  if ! output="$(printf "%s\n%s\n" "$account" "$old_secret" | "${MC[@]}" alias set "$old_alias" "$MINIO_ENDPOINT" 2>&1)"; then
    ACCOUNT_FAIL_REASON="step 1 (current secret alias set): $(single_line "$output")"
    return 1
  fi
  if ! output="$("${MC[@]}" ls --json "${old_alias}/${bucket}" 2>&1)"; then
    ACCOUNT_FAIL_REASON="step 1 (current secret S3 operation on ${bucket}): $(single_line "$output")"
    return 1
  fi

  # 2. Rotate credential in place.
  if ! output="$("${ROOT_DIR}/scripts/rotate-credential.sh" "$account" 2>&1)"; then
    ACCOUNT_FAIL_REASON="step 2 (rotate-credential.sh): $(single_line "$output")"
    return 1
  fi
  sleep 1

  # 3. Same S3 operation with old secret must return explicit auth rejection.
  if output="$("${MC[@]}" ls --json "${old_alias}/${bucket}" 2>&1)"; then
    ACCOUNT_FAIL_REASON="step 3 (old secret on ${bucket}): expected authentication rejection, but operation succeeded"
    return 1
  fi
  if is_network_or_timeout_error "$output"; then
    ACCOUNT_FAIL_REASON="step 3 (old secret on ${bucket}): network error or timeout: $(single_line "$output")"
    return 1
  fi
  if ! is_auth_rejection_error "$output"; then
    ACCOUNT_FAIL_REASON="step 3 (old secret on ${bucket}): expected explicit auth rejection (AccessDenied/SignatureDoesNotMatch), got: $(single_line "$output")"
    return 1
  fi

  # 4. Same S3 operation with new secret read from .env must succeed.
  new_secret="$(read_env_var "$secret_var")"
  if [[ -z "$new_secret" ]]; then
    ACCOUNT_FAIL_REASON="step 4: missing ${secret_var} in ${ENV_FILE} after rotation"
    return 1
  fi
  if [[ "$new_secret" == "$old_secret" ]]; then
    ACCOUNT_FAIL_REASON="step 4: ${secret_var} in ${ENV_FILE} did not change after rotation"
    return 1
  fi
  # Keep the caller environment in sync with .env so later docker compose
  # calls cannot re-inject the previous secret from the inherited environment.
  export "${secret_var}=${new_secret}"
  if ! output="$(printf "%s\n%s\n" "$account" "$new_secret" | "${MC[@]}" alias set "$new_alias" "$MINIO_ENDPOINT" 2>&1)"; then
    ACCOUNT_FAIL_REASON="step 4 (new secret alias set): $(single_line "$output")"
    return 1
  fi
  if ! output="$("${MC[@]}" ls --json "${new_alias}/${bucket}" 2>&1)"; then
    ACCOUNT_FAIL_REASON="step 4 (new secret S3 operation on ${bucket}): $(single_line "$output")"
    return 1
  fi

  # 5. For backup-agent, run one full backup cycle from the recreated backup container.
  if [[ "$account" == "backup-agent" ]]; then
    if ! wait_for_backup_container; then
      ACCOUNT_FAIL_REASON="step 5: recreated backup container did not become ready within 120 s"
      return 1
    fi
    backup_cid="$(docker compose ps -q backup 2>/dev/null || true)"
    if [[ -z "$backup_cid" ]]; then
      ACCOUNT_FAIL_REASON="step 5: recreated backup container is not running"
      return 1
    fi
    if ! output="$(docker compose exec -T backup /usr/local/bin/backup.sh 2>&1)"; then
      ACCOUNT_FAIL_REASON="step 5 (backup cycle in recreated container): $(single_line "$output")"
      return 1
    fi
  fi

  return 0
}

failures=0
for account in "${ACCOUNTS[@]}"; do
  if test_account "$account"; then
    printf '[%s] RESULT: PASS\n' "$account"
  else
    printf '[%s] RESULT: FAIL: %s\n' "$account" "${ACCOUNT_FAIL_REASON:-unknown failure}"
    failures=$((failures + 1))
  fi
done

if (( failures > 0 )); then
  printf 'RESULT: FAIL: %d/%d account(s) failed credential rotation\n' "$failures" "${#ACCOUNTS[@]}"
  exit 1
fi

printf 'RESULT: PASS\n'

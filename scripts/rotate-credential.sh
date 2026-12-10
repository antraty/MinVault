#!/usr/bin/env bash
# Rotation en place d'un credential de service MinIO (v1.1).
# Usage : ./scripts/rotate-credential.sh <compte>
set -euo pipefail

export PATH="${HOME}/.local/bin:${PATH}"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

ENV_FILE="${ENV_FILE:-${ROOT_DIR}/.env}"
ENV_TMP="${ENV_FILE}.tmp"
LOCK_FILE="/tmp/minvault-rotate.lock"
LOCK_ACQUIRED=0
rotation_pending=0
consumer_refresh=0
consumer_service=""
old_secret=""

# shellcheck source=SCRIPTDIR/../minio/service-accounts.sh
source "${ROOT_DIR}/minio/service-accounts.sh"

usage() {
  printf 'Usage: %s <compte>\n' "$(basename "$0")" >&2
  printf 'Comptes autorisés : %s\n' "$ACCOUNT_NAMES" >&2
}

cleanup() {
  local status=$?
  trap - EXIT
  set +e
  if (( rotation_pending == 1 || consumer_refresh == 1 )); then
    # Relire le fichier atomiquement remplacé couvre aussi un signal juste après mv.
    # shellcheck disable=SC1090
    old_secret="$(source "$ENV_FILE"; printf '%s' "${!secret_var}")"
    export "${secret_var}=${old_secret}"
  fi
  if (( rotation_pending == 1 )); then
    if ! printf "%s\n%s\n" "$account" "$old_secret" | "${MC[@]}" admin user add "$MINIO_ALIAS" >/dev/null; then
      printf 'Erreur critique: restauration du secret précédent impossible pour %s.\n' "$account" >&2
      status=1
    fi
  fi
  if (( consumer_refresh == 1 )); then
    # .env reste la source de vérité, même après une erreur ou un signal.
    if ! docker compose --env-file "$ENV_FILE" up -d --no-deps --force-recreate "$consumer_service"; then
      printf 'Erreur: redémarrage du consommateur %s impossible.\n' "$consumer_service" >&2
      status=1
    fi
  fi
  rm -f "$ENV_TMP"
  if (( LOCK_ACQUIRED == 1 )); then
    flock -u 9 2>/dev/null || true
    exec 9>&- 2>/dev/null || true
  fi
  exit "$status"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

acquire_lock() {
  exec 9>"$LOCK_FILE"
  if ! flock -n 9; then
    exec 9>&- 2>/dev/null || true
    printf 'Erreur: une rotation est déjà en cours (verrou actif: %s).\n' "$LOCK_FILE" >&2
    exit 1
  fi
  LOCK_ACQUIRED=1
}

generate_secret() {
  local raw clean=""
  while (( ${#clean} < 32 )); do
    raw="$(openssl rand -base64 48)"
    clean+="${raw//[^A-Za-z0-9]/}"
  done
  printf '%s' "${clean:0:32}"
}

update_env_file() {
  local env_file="$1"
  local key="$2"
  local value="$3"
  local tmp_file="${env_file}.tmp"
  local found=0
  local line

  (
    umask 077
    : >"$tmp_file"
  )
  chmod 600 "$tmp_file"

  while IFS= read -r line || [[ -n "$line" ]]; do
    if [[ "$line" == "${key}="* ]]; then
      if (( found == 0 )); then
        printf '%s=%s\n' "$key" "$value" >>"$tmp_file"
        found=1
      fi
    else
      printf '%s\n' "$line" >>"$tmp_file"
    fi
  done <"$env_file"

  if (( found == 0 )); then
    printf '%s=%s\n' "$key" "$value" >>"$tmp_file"
  fi

  if ! mv "$tmp_file" "$env_file"; then
    printf 'Erreur: impossible de remplacer %s atomiquement.\n' "$env_file" >&2
    exit 1
  fi
}

if (( $# != 1 )); then
  printf 'Erreur: exactement un nom de compte est requis.\n' >&2
  usage
  exit 1
fi

account="$1"
read -r -a account_names <<< "$ACCOUNT_NAMES"
valid_account=0
for candidate in "${account_names[@]}"; do
  if [[ "$candidate" == "$account" ]]; then
    valid_account=1
    break
  fi
done
if (( valid_account == 0 )); then
  printf 'Erreur: compte inconnu ou hors rotation: %s (autorisés: %s)\n' \
    "$account" "$ACCOUNT_NAMES" >&2
  exit 1
fi

account_prefix="ACCOUNT_${account//-/_}"
secret_var_ref="${account_prefix}_SECRET_VAR"
policies_ref="${account_prefix}_POLICIES"
group_ref="${account_prefix}_GROUP"

secret_var="${!secret_var_ref}"
policies_str="${!policies_ref}"
group="${!group_ref}"

for cmd in openssl flock mc; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    printf 'Erreur: la commande %s est requise.\n' "$cmd" >&2
    exit 1
  fi
done
if [[ "$account" == "backup-agent" || "$account" == "app-portal" ]] && ! command -v docker >/dev/null 2>&1; then
  printf 'Erreur: la commande docker est requise pour %s.\n' "$account" >&2
  exit 1
fi

if [[ ! -f "$ENV_FILE" ]]; then
  printf 'Erreur: fichier .env introuvable (%s).\n' "$ENV_FILE" >&2
  exit 1
fi

caller_minio_endpoint="${MINIO_ENDPOINT:-}"
caller_minio_alias="${MINIO_ALIAS:-}"
caller_mc_insecure="${MC_INSECURE:-}"
caller_minio_root_user="${MINIO_ROOT_USER:-}"
caller_minio_root_password="${MINIO_ROOT_PASSWORD:-}"

set -a
# shellcheck source=/dev/null
source "$ENV_FILE"
set +a

if [[ -n "$caller_minio_endpoint" ]]; then MINIO_ENDPOINT="$caller_minio_endpoint"; fi
if [[ -n "$caller_minio_alias" ]]; then MINIO_ALIAS="$caller_minio_alias"; fi
if [[ -n "$caller_mc_insecure" ]]; then MC_INSECURE="$caller_mc_insecure"; fi
if [[ -n "$caller_minio_root_user" ]]; then MINIO_ROOT_USER="$caller_minio_root_user"; fi
if [[ -n "$caller_minio_root_password" ]]; then MINIO_ROOT_PASSWORD="$caller_minio_root_password"; fi

MINIO_ENDPOINT="${MINIO_ENDPOINT:-https://s3.localhost}"
MINIO_ALIAS="${MINIO_ALIAS:-vault}"
MC_INSECURE="${MC_INSECURE:-1}"

for var in MINIO_ROOT_USER MINIO_ROOT_PASSWORD; do
  if [[ -z "${!var:-}" || "${!var}" == CHANGER_* ]]; then
    printf 'Erreur: la variable %s doit être définie dans .env\n' "$var" >&2
    exit 1
  fi
done

acquire_lock

MC=(mc)
if [[ "$MC_INSECURE" == "1" ]]; then
  MC+=(--insecure)
fi

if ! printf "%s\n%s\n" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" | "${MC[@]}" alias set "$MINIO_ALIAS" "$MINIO_ENDPOINT" >/dev/null; then
  printf 'Erreur: impossible de configurer alias mc %s (%s).\n' "$MINIO_ALIAS" "$MINIO_ENDPOINT" >&2
  exit 1
fi

new_secret="$(generate_secret)"

consumer_service=""
case "$account" in
  backup-agent) consumer_service="backup" ;;
  app-portal) consumer_service="api" ;;
esac

old_secret="${!secret_var}"
"${MC[@]}" admin user info "$MINIO_ALIAS" "$account" >/dev/null
if [[ "$account" == "backup-agent" ]] || {
  [[ -n "$consumer_service" ]] &&
  [[ -n "$(docker compose ps --status running -q "$consumer_service")" ]]
}; then
  consumer_refresh=1
fi

# user add met à jour le secret en place et conserve politiques et groupes.
# Préparer le rollback avant l'appel : une coupure réseau peut masquer son succès.
rotation_pending=1
printf "%s\n%s\n" "$account" "$new_secret" | "${MC[@]}" admin user add "$MINIO_ALIAS" >/dev/null

update_env_file "$ENV_FILE" "$secret_var" "$new_secret"
rotation_pending=0

# Aligner l'environnement du shell courant sur .env : sans cela, une valeur
# héritée du parent (ex. $GITHUB_ENV) primerait sur .env lors du compose up.
export "${secret_var}=${new_secret}"

if (( consumer_refresh == 1 )); then
  docker compose --env-file "$ENV_FILE" up -d --no-deps --force-recreate \
    --wait --wait-timeout 120 "$consumer_service"
  consumer_refresh=0
fi

printf 'Rotation réussie pour le compte %s (%s mis à jour dans .env).\n' "$account" "$secret_var"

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

# shellcheck source=SCRIPTDIR/../minio/service-accounts.sh
source "${ROOT_DIR}/minio/service-accounts.sh"

usage() {
  printf 'Usage: %s <compte>\n' "$(basename "$0")" >&2
  printf 'Comptes autorisés : %s\n' "$ACCOUNT_NAMES" >&2
}

cleanup() {
  rm -f "$ENV_TMP"
  if (( LOCK_ACQUIRED == 1 )); then
    rm -f "$LOCK_FILE"
    flock -u 9 2>/dev/null || true
    exec 9>&- 2>/dev/null || true
  fi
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
  chmod --reference="$env_file" "$tmp_file" 2>/dev/null || chmod 600 "$tmp_file"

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

if ! "${MC[@]}" alias set "$MINIO_ALIAS" "$MINIO_ENDPOINT" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null; then
  printf 'Erreur: impossible de configurer alias mc %s (%s).\n' "$MINIO_ALIAS" "$MINIO_ENDPOINT" >&2
  exit 1
fi

new_secret="$(generate_secret)"

consumer_service=""
case "$account" in
  backup-agent) consumer_service="backup" ;;
  app-portal) consumer_service="api" ;;
esac

if [[ -n "$consumer_service" ]]; then
  if [[ -n "$(docker compose ps -q "$consumer_service" 2>/dev/null || true)" ]]; then
    printf 'Arrêt du conteneur %s avant rotation...\n' "$consumer_service"
    if ! docker compose stop "$consumer_service" >/dev/null; then
      printf 'Erreur: échec de arrêt du conteneur %s.\n' "$consumer_service" >&2
      exit 1
    fi
  fi
fi

# MinIO ne permet pas de modifier le secret en place : supprimer puis recréer
# le compte, puis réappliquer politiques et appartenance aux groupes.
# .env n'est réécrit qu'après réussite de toutes les commandes mc admin ;
# en cas d'échec MinIO, .env conserve son contenu initial.
if "${MC[@]}" admin user info "$MINIO_ALIAS" "$account" >/dev/null 2>&1; then
  if ! "${MC[@]}" admin user remove "$MINIO_ALIAS" "$account" >/dev/null; then
    printf 'Erreur: échec de suppression du compte %s dans MinIO; .env conservé intact.\n' "$account" >&2
    exit 1
  fi
fi

if ! "${MC[@]}" admin user add "$MINIO_ALIAS" "$account" "$new_secret" >/dev/null; then
  printf 'Erreur: échec de création du compte %s dans MinIO (mc admin user add); .env conservé intact.\n' "$account" >&2
  exit 1
fi

read -r -a policies <<< "$policies_str"
for policy in "${policies[@]}"; do
  if ! "${MC[@]}" admin policy attach "$MINIO_ALIAS" "$policy" --user "$account" >/dev/null; then
    printf 'Erreur: échec attachement de la politique %s à %s; .env conservé intact.\n' "$policy" "$account" >&2
    exit 1
  fi
done

if [[ -n "$group" ]]; then
  if ! "${MC[@]}" admin group add "$MINIO_ALIAS" "$group" "$account" >/dev/null; then
    printf 'Erreur: échec ajout de %s au groupe %s; .env conservé intact.\n' "$account" "$group" >&2
    exit 1
  fi
  group_policies_ref="GROUP_${group}_POLICIES"
  if [[ -n "${!group_policies_ref:-}" ]]; then
    read -r -a group_policies <<< "${!group_policies_ref}"
    for policy in "${group_policies[@]}"; do
      if ! "${MC[@]}" admin policy attach "$MINIO_ALIAS" "$policy" --group "$group" >/dev/null; then
        printf 'Erreur: échec attachement de la politique %s au groupe %s; .env conservé intact.\n' "$policy" "$group" >&2
        exit 1
      fi
    done
  fi
fi

update_env_file "$ENV_FILE" "$secret_var" "$new_secret"

# Aligner l'environnement du shell courant sur .env : sans cela, une valeur
# héritée du parent (ex. $GITHUB_ENV) primerait sur .env lors du compose up.
export "${secret_var}=${new_secret}"

if [[ -n "$consumer_service" ]]; then
  printf 'Recréation du conteneur %s pour charger le nouveau secret...\n' "$consumer_service"
  if ! env "${secret_var}=${new_secret}" \
    docker compose --env-file "${ROOT_DIR}/.env" \
    up -d --no-deps --force-recreate "$consumer_service"; then
    printf 'Erreur: échec de recréation du conteneur %s.\n' "$consumer_service" >&2
    exit 1
  fi
fi

printf 'Rotation réussie pour le compte %s (%s mis à jour dans .env).\n' "$account" "$secret_var"

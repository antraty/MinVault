#!/usr/bin/env bash
set -euo pipefail

# Provisioning v0.4. Le script peut être relancé sans recréer ni casser les ressources.
export PATH="${HOME}/.local/bin:${PATH}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
POLICY_DIR="${ROOT_DIR}/minio/policies"
# shellcheck source=SCRIPTDIR/../scripts/lib-backup-mc.sh
source "${ROOT_DIR}/scripts/lib-backup-mc.sh"
# shellcheck source=SCRIPTDIR/service-accounts.sh
source "${ROOT_DIR}/minio/service-accounts.sh"
read -r -a account_names <<< "$ACCOUNT_NAMES"
MINIO_ENDPOINT="${MINIO_ENDPOINT:-https://s3.localhost}"
MINIO_ALIAS="${MINIO_ALIAS:-vault}"
MC_INSECURE="${MC_INSECURE:-1}"

required_vars=(
  MINIO_ROOT_USER MINIO_ROOT_PASSWORD
  BACKUP_MINIO_ROOT_USER BACKUP_MINIO_ROOT_PASSWORD
  BACKUP_WRITE_USER BACKUP_WRITE_SECRET
  BACKUP_PRUNE_USER BACKUP_PRUNE_SECRET
)
for account in "${account_names[@]}"; do
  secret_ref="ACCOUNT_${account//-/_}_SECRET_VAR"
  required_vars+=("${!secret_ref}")
done
for variable in "${required_vars[@]}"; do
  if [[ -z "${!variable:-}" || "${!variable}" == CHANGER_* ]]; then
    printf 'Erreur: la variable %s doit être définie dans .env\n' "$variable" >&2
    exit 1
  fi
done

# La clé maître SSE est obligatoire : MinIO refuserait de démarrer si elle est
# mal formée, mais l'erreur serait cryptique. On échoue ici avec un message net.
validate_sse_key() {
  local value="${MINIO_KMS_SECRET_KEY:-}"
  if [[ -z "$value" ]]; then
    printf 'Erreur: MINIO_KMS_SECRET_KEY doit être défini dans .env\n' >&2
    exit 1
  fi
  if [[ "$value" == CHANGER_* || "$value" != *:* ]]; then
    printf 'Erreur: MINIO_KMS_SECRET_KEY doit avoir la forme nom:secret-base64\n' >&2
    exit 1
  fi
  local encoded="${value#*:}"
  local size
  if ! size="$(printf '%s' "$encoded" | base64 -d 2>/dev/null | wc -c)"; then
    printf "Erreur: le secret de MINIO_KMS_SECRET_KEY n'est pas du base64 valide\n" >&2
    exit 1
  fi
  size="${size//[[:space:]]/}"
  if [[ "$size" != "32" ]]; then
    printf 'Erreur: le secret de MINIO_KMS_SECRET_KEY doit décoder 32 octets (obtenu: %s)\n' "$size" >&2
    exit 1
  fi
}

validate_sse_key

command -v mc >/dev/null 2>&1 || {
  echo "Erreur: le client mc doit être installé et présent dans PATH." >&2
  exit 1
}

MC=(mc)
if [[ "$MC_INSECURE" == "1" ]]; then
  MC+=(--insecure)
fi

# `docker compose up -d` rend la main avant que Nginx et MinIO soient prêts.
# Attendre l'endpoint réel évite un échec de provisioning au premier lancement
# sur des volumes vides, sans délai fixe arbitraire.
wait_for_minio_endpoint() {
  local deadline=$((SECONDS + 120))
  until curl --insecure --silent --fail \
    "${MINIO_ENDPOINT}/minio/health/cluster" >/dev/null 2>&1; do
    if (( SECONDS >= deadline )); then
      printf 'Erreur: MinIO pas prêt après 120 s (%s)\n' \
        "$MINIO_ENDPOINT" >&2
      exit 1
    fi
    sleep 1
  done
}

wait_for_minio_endpoint
printf "%s\n%s\n" "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" | "${MC[@]}" alias set "$MINIO_ALIAS" "$MINIO_ENDPOINT" >/dev/null

ensure_policy() {
  local policy_name="$1"
  local policy_file="$2"
  local current desired
  desired="$(jq -Sc 'walk(if type == "array" then sort else . end)' "$POLICY_DIR/$policy_file")"
  current="$("${MC[@]}" admin policy info --json "$MINIO_ALIAS" "$policy_name" 2>/dev/null | jq -Sc '.policyInfo.Policy | walk(if type == "array" then sort else . end)')" || current=""
  if [[ "$current" != "$desired" ]]; then
    "${MC[@]}" admin policy create "$MINIO_ALIAS" "$policy_name" "$POLICY_DIR/$policy_file"
    printf 'Politique synchronisée : %s\n' "$policy_name"
  else
    printf 'Politique inchangée : %s\n' "$policy_name"
  fi
}

ensure_user() {
  local access_key="$1"
  local secret_key="$2"
  if ! "${MC[@]}" admin user info "$MINIO_ALIAS" "$access_key" >/dev/null 2>&1; then
    printf "%s\n%s\n" "$access_key" "$secret_key" | "${MC[@]}" admin user add "$MINIO_ALIAS"
    printf 'Utilisateur créé : %s\n' "$access_key"
  else
    printf 'Utilisateur déjà présent : %s\n' "$access_key"
  fi
}

ensure_backup_policy() {
  local policy_name="$1"
  local policy_file="$2"
  local current desired
  desired="$(jq -Sc 'walk(if type == "array" then sort else . end)' "$POLICY_DIR/$policy_file")"
  current="$(mc_backup admin policy info --json backup "$policy_name" 2>/dev/null |
    jq -Sc '.policyInfo.Policy | walk(if type == "array" then sort else . end)')" || current=""
  if [[ "$current" != "$desired" ]]; then
    mc_backup admin policy create backup "$policy_name" /dev/stdin <"$POLICY_DIR/$policy_file"
    printf 'Politique de sauvegarde synchronisée : %s\n' "$policy_name"
  else
    printf 'Politique de sauvegarde inchangée : %s\n' "$policy_name"
  fi
}

ensure_backup_user() {
  local access_key="$1"
  local secret_key="$2"
  local policy_name="$3"
  if ! mc_backup admin user info backup "$access_key" >/dev/null 2>&1; then
    printf '%s\n%s\n' "$access_key" "$secret_key" | mc_backup admin user add backup
    printf 'Utilisateur de sauvegarde créé : %s\n' "$access_key"
  fi
  mc_backup admin policy attach backup "$policy_name" --user "$access_key"
}

attach_policy_user() {
  local policy_name="$1"
  local access_key="$2"
  "${MC[@]}" admin policy attach "$MINIO_ALIAS" "$policy_name" --user "$access_key"
}

attach_policy_group() {
  local policy_name="$1"
  local group="$2"
  local attempt
  for attempt in 1 2 3 4 5; do
    if "${MC[@]}" admin policy attach "$MINIO_ALIAS" "$policy_name" \
      --group "$group"; then
      return 0
    fi
    if (( attempt < 5 )); then
      sleep 2
    fi
  done
  printf 'Erreur: impossible d\x27attacher %s au groupe %s après 5 tentatives\n' \
    "$policy_name" "$group" >&2
  return 1
}

ensure_policy rw-documents rw-documents.json
ensure_policy rw-media rw-media.json
ensure_policy write-logs write-logs.json
ensure_policy readonly-all readonly-all.json
ensure_policy backup-readonly backup-readonly.json
ensure_policy backup-immutable-write backup-immutable-write.json
ensure_policy rw-portal rw-portal.json

for bucket in documents media logs backups; do
  if [[ "$bucket" == "backups" ]]; then
    "${MC[@]}" mb --ignore-existing --with-lock "$MINIO_ALIAS/$bucket" >/dev/null
  else
    "${MC[@]}" mb --ignore-existing "$MINIO_ALIAS/$bucket" >/dev/null
  fi
  "${MC[@]}" anonymous set none "$MINIO_ALIAS/$bucket" >/dev/null
  "${MC[@]}" version enable "$MINIO_ALIAS/$bucket" >/dev/null
  # Conserver les règles distinctes, dédupliquer les configurations identiques.
  lifecycle="$("${MC[@]}" ilm rule ls --json "$MINIO_ALIAS/$bucket")" || {
    jq -e '.error.cause.error.Code == "NoSuchLifecycleConfiguration"' <<<"$lifecycle" >/dev/null || exit 1
    lifecycle='{"config":{"Rules":[]}}'
  }
  current_rules="$(jq -Sc '.config' <<<"$lifecycle")"
  desired_rules="$(jq -Sc '
    .config | .Rules |= unique_by(del(.ID)) |
    if any(.Rules[]; (del(.ID) == {
      Expiration:{ExpiredObjectDeleteMarker:true},
      NoncurrentVersionExpiration:{NoncurrentDays:30},Status:"Enabled"}))
    then . else .Rules += [{ID:"minvault-noncurrent-30d",
      Expiration:{ExpiredObjectDeleteMarker:true},
      NoncurrentVersionExpiration:{NoncurrentDays:30},Status:"Enabled"}] end
  ' <<<"$lifecycle")"
  if [[ "$current_rules" != "$desired_rules" ]]; then
    printf '%s\n' "$desired_rules" | "${MC[@]}" ilm rule import "$MINIO_ALIAS/$bucket"
  fi
  printf 'Bucket sécurisé et versionné : %s\n' "$bucket"
done

# Object Lock cannot be enabled on an existing bucket. Keep the legacy bucket
# intact and provision a dedicated immutable bucket instead.
"${MC[@]}" mb --ignore-existing --with-lock "$MINIO_ALIAS/backups-immutable" >/dev/null
"${MC[@]}" anonymous set none "$MINIO_ALIAS/backups-immutable" >/dev/null
"${MC[@]}" version enable "$MINIO_ALIAS/backups-immutable" >/dev/null
"${MC[@]}" retention set --default compliance "${BACKUP_RETENTION:-30d}" "$MINIO_ALIAS/backups-immutable"

retry_encrypt_sse() {
  local target="$1"
  shift
  local attempt
  for attempt in 1 2 3 4 5; do
    if "$@" encrypt set sse-s3 "$target" >/dev/null; then
      return 0
    fi
    if (( attempt < 5 )); then
      sleep 3
    fi
  done
  printf 'Erreur: échec de activation SSE-S3 sur %s après 5 tentatives\n' \
    "$target" >&2
  exit 1
}

# Chiffrement au repos : chiffrement par défaut appliqué au niveau du bucket,
# afin qu'un client qui omet l'en-tête SSE obtienne malgré tout un objet chiffré.
# Forward-only : les objets antérieurs restent en clair (voir docs/adr/0001).
for bucket in documents media logs backups backups-immutable; do
  retry_encrypt_sse "$MINIO_ALIAS/$bucket" "${MC[@]}"
  printf 'Chiffrement SSE-S3 par défaut : %s\n' "$bucket"
done

# L'instance de sauvegarde n'est joignable que depuis le réseau Compose : le
# provisioning passe par un conteneur jetable (voir scripts/lib-backup-mc.sh).
# Le dépôt restic est créé ici pour que son chiffrement soit en place avant que
# restic n'y écrive quoi que ce soit.
mc_backup_configure
backup_buckets=(restic-repo)
backup_mirror_buckets=()
if [[ -z "${MIRROR_ENDPOINT:-}" || "${MIRROR_ENDPOINT}" == "http://minio-backup:9000" ]]; then
  for bucket in documents media logs; do
    backup_buckets+=("${MIRROR_BUCKET_PREFIX:-minvault}-${bucket}")
    backup_mirror_buckets+=("${MIRROR_BUCKET_PREFIX:-minvault}-${bucket}")
  done
else
  printf "MIRROR_ENDPOINT externe : chiffrement des buckets miroir à la charge de l’opérateur.\n"
fi
for bucket in "${backup_buckets[@]}"; do
  if [[ " ${backup_mirror_buckets[*]} " == *" $bucket "* ]]; then
    if ! mc_backup mb --ignore-existing --with-lock "backup/$bucket" >/dev/null; then
      printf 'Erreur : impossible de créer le bucket miroir verrouillé %s\n' "$bucket" >&2
      exit 1
    fi
  else
    mc_backup mb --ignore-existing "backup/$bucket" >/dev/null
    mc_backup version enable "backup/$bucket" >/dev/null
  fi
  mc_backup anonymous set none "backup/$bucket" >/dev/null
  if [[ " ${backup_mirror_buckets[*]} " == *" $bucket "* ]]; then
    if ! mc_backup retention set --default compliance "${BACKUP_RETENTION:-30d}" "backup/$bucket"; then
      printf 'Erreur : %s existe sans Object Lock ; MinIO ne peut pas activer Object Lock après création. Choisir un nouveau MIRROR_BUCKET_PREFIX et migrer les données avant de retirer le bucket existant.\n' "$bucket" >&2
      exit 1
    fi
  fi
  lifecycle="$(mc_backup ilm rule ls --json "backup/$bucket")" || {
    jq -e '.error.cause.error.Code == "NoSuchLifecycleConfiguration"' <<<"$lifecycle" >/dev/null || exit 1
    lifecycle='{"config":{"Rules":[]}}'
  }
  current_rules="$(jq -Sc '.config' <<<"$lifecycle")"
  desired_rules="$(jq -Sc '
    .config | .Rules |= unique_by(del(.ID)) |
    if any(.Rules[]; (del(.ID) == {
      Expiration:{ExpiredObjectDeleteMarker:true},
      NoncurrentVersionExpiration:{NoncurrentDays:30},Status:"Enabled"}))
    then . else .Rules += [{ID:"minvault-noncurrent-30d",
      Expiration:{ExpiredObjectDeleteMarker:true},
      NoncurrentVersionExpiration:{NoncurrentDays:30},Status:"Enabled"}] end
  ' <<<"$lifecycle")"
  if [[ "$current_rules" != "$desired_rules" ]]; then
    printf '%s\n' "$desired_rules" | mc_backup ilm rule import "backup/$bucket"
  fi
  retry_encrypt_sse "backup/$bucket" mc_backup
  printf 'Chiffrement SSE-S3 par défaut : minio-backup/%s\n' "$bucket"
done

ensure_backup_policy backup-daily-write backup-daily-write.json
ensure_backup_policy backup-retention backup-retention.json
ensure_backup_user "$BACKUP_WRITE_USER" "$BACKUP_WRITE_SECRET" backup-daily-write
ensure_backup_user "$BACKUP_PRUNE_USER" "$BACKUP_PRUNE_SECRET" backup-retention

for account in "${account_names[@]}"; do
  account_prefix="ACCOUNT_${account//-/_}"
  secret_ref="${account_prefix}_SECRET_VAR"
  secret_var="${!secret_ref}"
  policies_ref="${account_prefix}_POLICIES"

  ensure_user "$account" "${!secret_var}"
  read -r -a policies <<< "${!policies_ref}"
  for policy in "${policies[@]}"; do
    attach_policy_user "$policy" "$account"
  done
done

for account in "${account_names[@]}"; do
  group_ref="ACCOUNT_${account//-/_}_GROUP"
  group="${!group_ref}"
  [[ -n "$group" ]] || continue

  if ! "${MC[@]}" admin group info "$MINIO_ALIAS" "$group" >/dev/null 2>&1; then
    "${MC[@]}" admin group add "$MINIO_ALIAS" "$group" "$account"
  else
    "${MC[@]}" admin group add "$MINIO_ALIAS" "$group" "$account" >/dev/null 2>&1 || true
  fi

  policies_ref="GROUP_${group}_POLICIES"
  read -r -a policies <<< "${!policies_ref}"
  for policy in "${policies[@]}"; do
    attach_policy_group "$policy" "$group"
  done
done

printf '\nProvisioning v0.4 terminé.\n'
"${MC[@]}" admin info "$MINIO_ALIAS"

#!/usr/bin/env bash
#
# Test E2E v1.2 — réplication miroir, conservation, failover et restauration.
#
# Vérifie sur Site A et Site B (minio-site-b par défaut en profil site-b, ou
# MIRROR_ENDPOINT courant) :
#   1. Écriture de témoins sur documents, media et logs (SHA-256 + SSE-S3).
#   2. Réplication via /usr/local/bin/mirror.sh dans le conteneur backup.
#   3. Contrôle d'intégrité rclone check --one-way entre Site A et Site B.
#   4. Suppression d'un témoin sur Site A et conservation sur Site B.
#   5. Arrêt total des 4 nœuds de Site A et lecture/SHA-256 depuis Site B.
#   6. Redémarrage de Site A, attente de santé (minio1..4 + nginx), restauration
#      depuis Site B et vérification finale des empreintes SHA-256.
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ -f .env && -z "${MINIO_ROOT_USER:-}" ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

export PATH="${HOME}/.local/bin:${PATH}"

MINIO_ENDPOINT="${MINIO_ENDPOINT:-https://s3.localhost}"
MC_INSECURE="${MC_INSECURE:-1}"
# shellcheck source=/dev/null
source "${ROOT_DIR}/tests/lib-minio-readiness.sh"
MIRROR_BUCKET_PREFIX="${MIRROR_BUCKET_PREFIX:-minvault}"
SITE_B_ENDPOINT="${MIRROR_ENDPOINT:-http://minio-backup:9000}"
SITE_B_USER="${MIRROR_ACCESS_KEY:-${BACKUP_MINIO_ROOT_USER:-}}"
SITE_B_PASSWORD="${MIRROR_SECRET_KEY:-${BACKUP_MINIO_ROOT_PASSWORD:-}}"
BACKUP_MC_IMAGE="${BACKUP_MC_IMAGE:-alpine:3.21@sha256:bc21487101ae47172509130ee1092cc273a831968d64b617776d1f69c81e42ab}"
BACKUP_MC_NETWORK="${BACKUP_MC_NETWORK:-minvault_network}"

export SITE_B_ENDPOINT SITE_B_USER SITE_B_PASSWORD

TMP_DIR="$(mktemp -d)"
REASON=""
SITE_A_STOPPED=0
TIMESTAMP="$(date +%s)-$$"
WITNESS_NAME="mirror-e2e-${TIMESTAMP}.txt"
READINESS_NAME="mirror-readiness-${TIMESTAMP}.txt"
BUCKETS=(documents media logs)

fail() {
  REASON="$*"
  exit 1
}

on_error() {
  local status=$1 line=$2 function=$3
  REASON="echec ligne ${line}, fonction ${function}, code ${status}"
}

ensure_site_a_running() {
  if (( SITE_A_STOPPED == 1 )); then
    docker compose start minio1 minio2 minio3 minio4 >/dev/null 2>&1 || true
    SITE_A_STOPPED=0
  fi
}

finish() {
  local status=$?
  trap - EXIT
  ensure_site_a_running
  rm -rf "$TMP_DIR"
  if (( status == 0 )); then
    printf 'RESULT: PASS\n'
  else
    printf 'RAISON : %s\n' "${REASON:-echec inattendu}" >&2
    printf 'RESULT: FAIL\n'
  fi
  exit "$status"
}

trap 'on_error "$?" "$LINENO" "${FUNCNAME[0]:-main}"' ERR
trap finish EXIT

for variable in MINIO_ROOT_USER MINIO_ROOT_PASSWORD SITE_B_USER SITE_B_PASSWORD; do
  [[ -n "${!variable:-}" ]] || fail "la variable $variable est requise"
done
for tool in mc docker curl jq sha256sum python3; do
  command -v "$tool" >/dev/null 2>&1 || fail "la commande $tool est requise"
done

MC=(mc)
if [[ "$MC_INSECURE" == "1" ]]; then
  MC+=(--insecure)
fi

"${MC[@]}" alias set vault "$MINIO_ENDPOINT" \
  "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null

site_b_mc() {
  local binary
  binary="$(command -v mc)"
  if readlink -f "$binary" >/dev/null 2>&1; then
    binary="$(readlink -f "$binary")"
  fi
  docker run --rm --interactive \
    --network "$BACKUP_MC_NETWORK" \
    --env SITE_B_ENDPOINT \
    --env SITE_B_USER \
    --env SITE_B_PASSWORD \
    --volume "${binary}:/usr/local/bin/mc:ro" \
    "$BACKUP_MC_IMAGE" sh -c '
      mc alias set siteb "$SITE_B_ENDPOINT" \
        "$SITE_B_USER" "$SITE_B_PASSWORD" >/dev/null &&
      exec mc "$@"
    ' -- "$@"
}

site_a_nodes_can_read() {
  local bucket="$1" object="$2" expected_file="$3" binary
  binary="$(command -v mc)"
  if readlink -f "$binary" >/dev/null 2>&1; then
    binary="$(readlink -f "$binary")"
  fi
  docker run --rm --interactive \
    --network "$BACKUP_MC_NETWORK" \
    --env MINIO_ROOT_USER \
    --env MINIO_ROOT_PASSWORD \
    --volume "${binary}:/usr/local/bin/mc:ro" \
    --volume "${expected_file}:/tmp/minvault-expected.txt:ro" \
    "$BACKUP_MC_IMAGE" sh -c '
      bucket="$1"
      object="$2"
      for node in minio1 minio2 minio3 minio4; do
        mc alias set node "http://$node:9000" \
          "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null &&
        mc cat "node/$bucket/$object" >/tmp/minvault-actual.txt || exit 1
        cmp -s /tmp/minvault-expected.txt /tmp/minvault-actual.txt || exit 1
      done
    ' -- "$bucket" "$object"
}

backup_running() {
  [[ -n "$(docker compose ps --status running -q backup 2>/dev/null || true)" ]]
}

run_in_backup() {
  if backup_running; then
    docker compose exec -T backup "$@"
  else
    docker compose run --rm backup "$@"
  fi
}

run_in_backup_env() {
  local assignment="$1"
  shift
  if backup_running; then
    docker compose exec -T -e "$assignment" backup "$@"
  else
    docker compose run --rm -e "$assignment" backup "$@"
  fi
}

wait_for_site_b() {
  local deadline=$((SECONDS + 120))
  while (( SECONDS < deadline )); do
    if site_b_mc ls "siteb/" >/dev/null 2>&1; then
      return 0
    fi
    sleep 3
  done
  fail "Site B injoignable apres 120s"
}

sse_algorithm() {
  python3 -c '
import json, sys
document = json.loads(sys.stdin.readline())
metadata = {key.lower(): value for key, value in document.get("metadata", {}).items()}
print(metadata.get("x-amz-server-side-encryption", ""))
'
}

assert_site_a_encrypted() {
  local target="$1"
  local algorithm
  algorithm="$("${MC[@]}" stat --json "$target" | sse_algorithm)"
  if [[ "$algorithm" != "AES256" ]]; then
    fail "objet $target non chiffre en SSE-S3 sur Site A (${algorithm:-absent})"
  fi
}

wait_for_site_a_healthy() {
  local deadline=$((SECONDS + 180))
  local svc container health
  local bucket data_ready
  local -A canary_written=()
  while (( SECONDS < deadline )); do
    local all_healthy=1
    for svc in minio1 minio2 minio3 minio4 nginx; do
      container="$(docker compose ps -q "$svc" 2>/dev/null || true)"
      if [[ -z "$container" ]]; then
        all_healthy=0
        break
      fi
      health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$container" 2>/dev/null || true)"
      if [[ "$health" != "healthy" ]]; then
        all_healthy=0
        break
      fi
    done
    # Le healthcheck Compose couvre déjà /minio/health/cluster, mais on le
    # revérifie explicitement nœud par nœud : un nœud peut être "online" et
    # accepter /minio/health/live tout en n'ayant pas encore rétabli le quorum
    # de son set Erasure. Dans cette fenêtre, une lecture peut renvoyer un
    # ancien marqueur de suppression (404) alors que l'objet existe ailleurs.
    if (( all_healthy == 1 )); then
      for svc in minio1 minio2 minio3 minio4; do
        if ! mv_minio_cluster_ready "$svc"; then
          all_healthy=0
          break
        fi
      done
    fi
    if (( all_healthy == 1 )) && \
       curl --insecure --silent --fail "${MINIO_ENDPOINT}/minio/health/live" >/dev/null 2>&1 && \
       "${MC[@]}" admin info --json vault 2>/dev/null | jq -e '(.info.servers | length == 4) and all(.info.servers[]; .state == "online")' >/dev/null 2>&1; then
      data_ready=1
      for bucket in "${BUCKETS[@]}"; do
        if [[ "${canary_written[$bucket]:-0}" != 1 ]]; then
          if "${MC[@]}" cp "$TMP_DIR/src/${bucket}.txt" \
            "vault/${bucket}/${READINESS_NAME}" >/dev/null 2>&1; then
            canary_written[$bucket]=1
          fi
        fi
        if [[ "${canary_written[$bucket]:-0}" != 1 ]] || \
           ! site_a_nodes_can_read "$bucket" "$READINESS_NAME" \
             "$TMP_DIR/src/${bucket}.txt" >/dev/null 2>&1 || \
           ! "${MC[@]}" cat "vault/${bucket}/${READINESS_NAME}" \
             >"$TMP_DIR/site-a-gateway-${bucket}.txt" 2>/dev/null || \
           ! cmp -s "$TMP_DIR/src/${bucket}.txt" \
             "$TMP_DIR/site-a-gateway-${bucket}.txt"; then
          data_ready=0
          break
        fi
      done
      if (( data_ready == 1 )); then
        for bucket in "${BUCKETS[@]}"; do
          "${MC[@]}" rm "vault/${bucket}/${READINESS_NAME}" >/dev/null 2>&1 || true
        done
        printf 'Site A et passerelle Nginx retablis; objets neufs lus sur les quatre noeuds pour chaque bucket.\n'
        return 0
      fi
    fi
    sleep 3
  done
  fail "Site A, ses noeuds de donnees ou passerelle Nginx non sains apres redemarrage (120s)"
}

mkdir -p "$TMP_DIR/src" "$TMP_DIR/siteb" "$TMP_DIR/restored"

# 1. Ecriture des temoins sur Site A + empreintes SHA-256 + controle SSE-S3.
for bucket in "${BUCKETS[@]}"; do
  printf 'MinVault mirror witness (%s) %s\nunicode: sauvegarde verifiee\n' \
    "$bucket" "$TIMESTAMP" >"$TMP_DIR/src/${bucket}.txt"
  "${MC[@]}" cp "$TMP_DIR/src/${bucket}.txt" "vault/${bucket}/${WITNESS_NAME}" >/dev/null
  assert_site_a_encrypted "vault/${bucket}/${WITNESS_NAME}"
done
( cd "$TMP_DIR/src" && sha256sum ./*.txt | sort ) >"$TMP_DIR/expected.sha256"
printf '1/6 Temoins ecrits et chiffres en SSE-S3 sur Site A.\n'

# 2. Execution du miroir vers Site B.
wait_for_site_b
run_in_backup /usr/local/bin/mirror.sh
printf '2/6 Replication miroir executee vers %s.\n' "$SITE_B_ENDPOINT"

# 2b. Echec partiel : un bucket absent doit faire echouer le run, sans ecraser
# l'horodatage du dernier succes complet. Un run complet resynchronise ensuite.
last_success_before="$(run_in_backup cat /status/last_mirror.prom 2>/dev/null | awk \
  '/^minvault_mirror_last_success_timestamp_seconds / { print $2; exit }')" || true
[[ -n "$last_success_before" ]] || \
  fail "horodatage du dernier succes miroir absent"
if run_in_backup_env "MIRROR_BUCKETS=documents absent-bucket-${TIMESTAMP}" \
  /usr/local/bin/mirror.sh; then
  fail "un echec partiel du miroir aurait du retourner un code non nul"
fi
mirror_status="$(run_in_backup cat /status/last_mirror.prom 2>/dev/null)" || true
grep -qx 'minvault_mirror_success 0' <<<"$mirror_status" || \
  fail "le statut miroir ne signale pas l'echec partiel (minvault_mirror_success != 0)"
last_success_after="$(awk \
  '/^minvault_mirror_last_success_timestamp_seconds / { print $2; exit }' \
  <<<"$mirror_status")"
[[ "$last_success_after" == "$last_success_before" ]] || \
  fail "horodatage du dernier succes miroir non preserve lors d'un echec partiel"
run_in_backup /usr/local/bin/mirror.sh
printf '2b/6 Echec partiel signale (success=0), horodatage preserve, miroir resynchronise.\n'

# 3. Controle d'integrite rclone check --one-way entre Site A et Site B.
for bucket in "${BUCKETS[@]}"; do
  run_in_backup rclone check \
    "vault:${bucket}" "remote:${MIRROR_BUCKET_PREFIX}-${bucket}" --one-way
done
printf '3/6 Controle integrite rclone check --one-way valide.\n'

# 4. Suppression d'un temoin sur Site A et verification de conservation sur Site B.
"${MC[@]}" rm "vault/documents/${WITNESS_NAME}" >/dev/null
if "${MC[@]}" stat "vault/documents/${WITNESS_NAME}" >/dev/null 2>&1; then
  fail "le temoin documents/${WITNESS_NAME} existe encore apres suppression sur Site A"
fi
run_in_backup /usr/local/bin/mirror.sh
if ! site_b_mc cat "siteb/${MIRROR_BUCKET_PREFIX}-documents/${WITNESS_NAME}" \
  >"$TMP_DIR/deleted-check.txt"; then
  fail "impossible de lire le temoin sur Site B apres suppression sur Site A"
fi
cmp -s "$TMP_DIR/src/documents.txt" "$TMP_DIR/deleted-check.txt" || \
  fail "contenu altere sur Site B apres suppression sur Site A"
printf '4/6 Copie conservee sur Site B apres suppression sur Site A.\n'

# 5. Simulation de sinistre total Site A : arret des 4 noeuds + lecture Site B.
SITE_A_STOPPED=1
docker compose stop minio1 minio2 minio3 minio4 >/dev/null
for bucket in "${BUCKETS[@]}"; do
  site_b_mc cat "siteb/${MIRROR_BUCKET_PREFIX}-${bucket}/${WITNESS_NAME}" \
    >"$TMP_DIR/siteb/${bucket}.txt" || \
    fail "lecture directe impossible sur Site B pour ${bucket}/${WITNESS_NAME}"
done
( cd "$TMP_DIR/siteb" && sha256sum ./*.txt | sort ) >"$TMP_DIR/siteb.sha256"
diff -u "$TMP_DIR/expected.sha256" "$TMP_DIR/siteb.sha256" || \
  fail "empreintes SHA-256 divergentes sur Site B pendant la panne Site A"
printf '5/6 Failover valide : donnees lues et verifiees sur Site B avec Site A arrete.\n'

# 6. Redemarrage Site A, attente sante minio1..4 + nginx, et restauration depuis Site B.
docker compose start minio1 minio2 minio3 minio4 >/dev/null
SITE_A_STOPPED=0
wait_for_site_a_healthy
# Le healthcheck et `mc admin info` peuvent être verts alors qu'un nœud sert
# encore un ancien marqueur de suppression. On exige la propriété réellement
# utilisée par la restauration : un cycle suppression + écriture + lecture vu
# à l'identique par les quatre nœuds.
mv_prepare_node_aliases || fail "impossible de joindre directement les noeuds MinIO"
mv_wait_for_read_consistency || fail "coherence lecture-apres-ecriture non etablie apres redemarrage"

for bucket in "${BUCKETS[@]}"; do
  "${MC[@]}" rm "vault/${bucket}/${WITNESS_NAME}" >/dev/null 2>&1 || true
done

for bucket in "${BUCKETS[@]}"; do
  site_b_mc cat "siteb/${MIRROR_BUCKET_PREFIX}-${bucket}/${WITNESS_NAME}" \
    >"$TMP_DIR/restored/${bucket}.upload"
  "${MC[@]}" cp "$TMP_DIR/restored/${bucket}.upload" "vault/${bucket}/${WITNESS_NAME}" >/dev/null
  assert_site_a_encrypted "vault/${bucket}/${WITNESS_NAME}"
  "${MC[@]}" cat "vault/${bucket}/${WITNESS_NAME}" >"$TMP_DIR/restored/${bucket}.txt"
done
( cd "$TMP_DIR/restored" && sha256sum ./*.txt | sort ) >"$TMP_DIR/restored.sha256"
diff -u "$TMP_DIR/expected.sha256" "$TMP_DIR/restored.sha256" || \
  fail "empreintes SHA-256 divergentes apres restauration sur Site A"
printf '6/6 Restauration depuis Site B vers Site A validee par SHA-256.\n'

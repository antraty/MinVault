#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

export PATH="${HOME}/.local/bin:${PATH}"
set -a
# shellcheck source=/dev/null
source .env
set +a
export MINIO_ROOT_USER MINIO_ROOT_PASSWORD APP_DOCS_SECRET APP_MEDIA_SECRET
export MINIO_ENDPOINT="${MINIO_ENDPOINT:-https://s3.localhost}"
export MC_INSECURE="${MC_INSECURE:-1}"
export NGINX_HTTP_PORT="${NGINX_HTTP_PORT:-80}"
export NGINX_HTTPS_PORT="${NGINX_HTTPS_PORT:-443}"
# shellcheck source=/dev/null
source "${ROOT_DIR}/tests/lib-minio-readiness.sh"

# compose run backup ne démarre ni Nginx ni les quatre nœuds.
# Attendre la pile complète avant le provisioning et les assertions.
docker compose up -d --build --wait --wait-timeout 180

./minio/init.sh
./scripts/smoke-test.sh
./tests/test_policies.sh
./tests/test_anonymous.sh
./tests/test_versioning.sh
bash ./tests/test_sse.sh
bash ./tests/test_object_lock.sh

docker compose run --rm backup /usr/local/bin/backup.sh
bash ./tests/test_mirror.sh
for bucket in documents media logs; do
  docker compose run --rm backup rclone check "vault:$bucket" "remote:${MIRROR_BUCKET_PREFIX:-minvault}-$bucket" --one-way
done
docker compose run --rm backup /usr/local/bin/restore-test.sh

docker compose stop minio1
trap 'docker compose start minio1 >/dev/null' EXIT
sleep 5
mc --insecure cp "${ROOT_DIR}/README.md" vault/documents/v08-failover-test.md >/dev/null
mc --insecure stat vault/documents/v08-failover-test.md >/dev/null
ok="OK: failover MinIO conserve lecture/ecriture pendant l'arret d'un nœud"
printf '%s\n' "$ok"

# Le portail utilise minio1 directement : terminer le scénario de panne avant
# de tester ses endpoints. Le trap reste actif si le redémarrage échoue.
docker compose start minio1 >/dev/null
deadline=$((SECONDS + 180))
# Le healthcheck Compose de minio1 (/minio/health/cluster) est un premier
# filtre : il vérifie le quorum d'écriture vu par le nœud, mais pas encore la
# cohérence des lectures. La sonde fonctionnelle ci-dessous couvre ce point.
until [[ "$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q minio1)")" == "healthy" ]] && \
  mc --insecure admin info --json vault | jq -e \
  '(.info.servers | length == 4) and all(.info.servers[]; .state == "online" and all(.drives[]; .state == "ok"))' >/dev/null; do
  if (( SECONDS >= deadline )); then
    printf 'FAIL: cluster non disponible après le test de panne\n' >&2
    exit 1
  fi
  sleep 2
done
# Comme dans test_mirror.sh : les endpoints de santé ne garantissent pas la
# convergence du set Erasure. Vérifier un vrai cycle suppression + écriture +
# lecture sur chaque nœud avant de solliciter le portail.
mv_prepare_node_aliases || { printf 'FAIL: alias des noeuds MinIO indisponibles\n' >&2; exit 1; }
mv_wait_for_read_consistency || { printf 'FAIL: coherence MinIO non etablie apres le test de panne\n' >&2; exit 1; }
trap - EXIT

if [[ -n "$(docker compose ps -q api 2>/dev/null || true)" ]]; then
  bash ./tests/test_portal.sh
else
  printf 'SKIP: test_portal.sh (conteneur api non démarré)\n'
fi

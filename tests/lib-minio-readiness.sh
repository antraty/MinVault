#!/usr/bin/env bash
#
# Sondes de disponibilité MinIO partagées par les tests.
#
# Vrai si le nœud répond 200 sur /minio/health/cluster (quorum d'écriture vu
# localement). La readiness complète est vérifiée par le canari fonctionnel.
mv_minio_cluster_ready() {
  local svc="$1"
  docker compose exec -T "$svc" sh -c '
    exec 3<>/dev/tcp/127.0.0.1/9000 || exit 1
    printf "GET /minio/health/cluster HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n" >&3 || exit 1
    read -r status <&3 || exit 1
    case "$status" in *" 200 "*) exit 0;; *) exit 1;; esac
  ' >/dev/null 2>&1
}

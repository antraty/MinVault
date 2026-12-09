#!/usr/bin/env bash
#
# Sondes de disponibilité MinIO partagées par les tests.
#
# Les endpoints /minio/health/cluster et `mc admin info` ne rapportent que le
# quorum vu depuis le cache de chaque nœud. Après un redémarrage à froid, un
# nœud peut encore servir un ancien marqueur de suppression (404) ou refuser
# une écriture avec SlowDownWrite alors que ces contrôles sont au vert. Le seul
# signal fiable est l'opération réellement attendue : un cycle
# suppression + écriture + lecture que les quatre nœuds observent.

MV_MC=(mc)
if [[ "${MC_INSECURE:-1}" == "1" ]]; then
  MV_MC+=(--insecure)
fi

# Vrai si le nœud répond 200 sur /minio/health/cluster (quorum d'écriture vu
# localement). Nécessaire mais pas suffisant : voir mv_wait_for_read_consistency.
mv_minio_cluster_ready() {
  local svc="$1"
  docker compose exec -T "$svc" sh -c '
    exec 3<>/dev/tcp/127.0.0.1/9000 || exit 1
    printf "GET /minio/health/cluster HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n" >&3 || exit 1
    read -r status <&3 || exit 1
    case "$status" in *" 200 "*) exit 0;; *) exit 1;; esac
  ' >/dev/null 2>&1
}

# Crée un alias mc pointant directement sur un nœud (contourne Nginx, qui
# répartit les requêtes et masquerait un nœud en retard).
mv_minio_node_alias() {
  local svc="$1" alias="$2" ip
  ip="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "minvault-${svc}" 2>/dev/null || true)"
  [[ -n "$ip" ]] || return 1
  "${MV_MC[@]}" alias set "$alias" "http://${ip}:9000" \
    "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null 2>&1
}

mv_prepare_node_aliases() {
  local idx
  for idx in 1 2 3 4; do
    mv_minio_node_alias "minio${idx}" "mvnode${idx}" || return 1
  done
}

mv_purge_object() {
  "${MV_MC[@]}" rm --force --versions "$1" >/dev/null 2>&1 || true
}

# Attend que chaque nœud puisse coordonner un cycle
# écriture v1 -> suppression (marqueur) -> écriture v2, et que les quatre
# nœuds renvoient la même version v2. Boucle sur la propriété observable, sans
# durée fixe arbitraire : MinIO n'expose aucun signal de convergence.
mv_wait_for_read_consistency() {
  local timeout="${1:-240}"
  local deadline=$((SECONDS + timeout))
  local attempt=0 idx peer key target want ver content ok
  local tmp stamp
  tmp="$(mktemp -d)"
  stamp="$(date +%s)-$$"
  printf 'readiness v1\n' >"$tmp/v1"
  printf 'readiness v2\n' >"$tmp/v2"
  while (( SECONDS < deadline )); do
    attempt=$((attempt + 1))
    ok=1
    for idx in 1 2 3 4; do
      target="mvnode${idx}"
      key="readiness-canary-${stamp}-${attempt}-n${idx}.txt"
      mv_purge_object "${target}/documents/${key}"
      if ! "${MV_MC[@]}" cp "$tmp/v1" "${target}/documents/${key}" >/dev/null 2>&1; then
        ok=0
        continue
      fi
      "${MV_MC[@]}" rm "${target}/documents/${key}" >/dev/null 2>&1 || true
      if ! "${MV_MC[@]}" cp "$tmp/v2" "${target}/documents/${key}" >/dev/null 2>&1; then
        ok=0
        mv_purge_object "${target}/documents/${key}"
        continue
      fi
      want="$("${MV_MC[@]}" stat --json "${target}/documents/${key}" 2>/dev/null | jq -r '.versionID // empty' 2>/dev/null || true)"
      if [[ -z "$want" ]]; then
        ok=0
        mv_purge_object "${target}/documents/${key}"
        continue
      fi
      for peer in 1 2 3 4; do
        ver="$("${MV_MC[@]}" stat --json "mvnode${peer}/documents/${key}" 2>/dev/null | jq -r '.versionID // empty' 2>/dev/null || true)"
        content="$("${MV_MC[@]}" cat "mvnode${peer}/documents/${key}" 2>/dev/null | tr -d '\n' 2>/dev/null || true)"
        if [[ "$ver" != "$want" || "$content" != "readiness v2" ]]; then
          ok=0
          break
        fi
      done
      mv_purge_object "${target}/documents/${key}"
    done
    if (( ok == 1 )); then
      rm -rf "$tmp"
      printf 'Coherence lecture-apres-ecriture confirmee sur les 4 noeuds (tentative %d).\n' "$attempt"
      return 0
    fi
    sleep 1
  done
  rm -rf "$tmp"
  return 1
}

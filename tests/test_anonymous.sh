#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=SCRIPTDIR/lib.sh
source "$(dirname "$0")/lib.sh"

status="$(curl --insecure --silent --output /dev/null --write-out '%{http_code}' \
  "$MINIO_ENDPOINT/documents/minvault-anonymous-test.txt")"
[[ "$status" == "403" ]] || fail "accès anonyme attendu 403, obtenu $status"
ok 'accès anonyme refusé (403)'

status="$(curl --insecure --silent --output /dev/null --write-out '%{http_code}' \
  "$MINIO_ENDPOINT/minio/v2/metrics/cluster")"
[[ "$status" == "404" ]] || fail "métriques publiques attendu 404, obtenu $status"
ok 'métriques publiques bloquées (404)'

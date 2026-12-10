#!/usr/bin/env sh
set -eu

if [ "$#" -gt 0 ]; then
  exec "$@"
fi

PRUNE_CRON="${PRUNE_CRON:-0 4 * * 0}"
printf '%s /usr/local/bin/prune.sh\n' "$PRUNE_CRON" > /etc/crontabs/root
echo "Planification de rétention active: $PRUNE_CRON"
exec crond -f -l 2

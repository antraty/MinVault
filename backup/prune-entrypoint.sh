#!/usr/bin/env sh
set -eu

if [ "$#" -gt 0 ]; then
  exec "$@"
fi

PRUNE_CRON="${PRUNE_CRON:-0 4 * * 0}"
CRONTAB_FILE="/etc/minvault/prune-crontab"
printf '%s /usr/local/bin/prune.sh\n' "$PRUNE_CRON" > "$CRONTAB_FILE"
echo "Planification de rétention active: $PRUNE_CRON"
exec /usr/local/bin/supercronic "$CRONTAB_FILE"

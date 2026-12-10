#!/usr/bin/env sh
set -eu

if [ "$#" -gt 0 ]; then
  exec "$@"
fi

BACKUP_CRON="${BACKUP_CRON:-0 2 * * *}"
CRONTAB_FILE="/etc/minvault/crontab"
printf '%s /usr/local/bin/backup.sh\n' "$BACKUP_CRON" > "$CRONTAB_FILE"
RESTORE_TEST_CRON="${RESTORE_TEST_CRON:-0 3 * * 0}"
printf '%s /usr/local/bin/restore-test.sh\n' "$RESTORE_TEST_CRON" >> "$CRONTAB_FILE"

if [ -n "${MIRROR_CRON:-}" ]; then
  printf '%s /usr/local/bin/mirror.sh\n' "$MIRROR_CRON" >> "$CRONTAB_FILE"
  echo "Planification miroir active: $MIRROR_CRON"
fi

echo "Planification backup active: $BACKUP_CRON"
echo "Planification du test de restauration active: $RESTORE_TEST_CRON"
exec /usr/local/bin/supercronic "$CRONTAB_FILE"

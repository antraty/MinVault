FROM alpine:3.21@sha256:bc21487101ae47172509130ee1092cc273a831968d64b617776d1f69c81e42ab

# hadolint ignore=DL3018
RUN apk add --no-cache bash ca-certificates rclone restic tzdata && \
    mkdir -p /staging /status /var/log/minvault /run/minvault

COPY backup.sh /usr/local/bin/backup.sh
COPY mirror.sh /usr/local/bin/mirror.sh
COPY restore.sh /usr/local/bin/restore.sh
COPY restore-test.sh /usr/local/bin/restore-test.sh
COPY prune.sh /usr/local/bin/prune.sh
COPY prune-entrypoint.sh /usr/local/bin/prune-entrypoint.sh
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
COPY crontab /etc/minvault/crontab.example
RUN chmod 0755 \
    /usr/local/bin/backup.sh \
    /usr/local/bin/mirror.sh \
    /usr/local/bin/restore.sh \
    /usr/local/bin/restore-test.sh \
    /usr/local/bin/prune.sh \
    /usr/local/bin/prune-entrypoint.sh \
    /usr/local/bin/entrypoint.sh

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]

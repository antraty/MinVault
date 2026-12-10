FROM alpine:3.21@sha256:bc21487101ae47172509130ee1092cc273a831968d64b617776d1f69c81e42ab

SHELL ["/bin/ash", "-o", "pipefail", "-c"]

# hadolint ignore=DL3018
RUN apk add --no-cache bash ca-certificates rclone restic su-exec tzdata wget && \
    addgroup -S backup && adduser -S -G backup backup && \
    mkdir -p /staging /status /var/log/minvault /run/minvault /etc/minvault && \
    chown -R backup:backup /staging /status /var/log/minvault /run/minvault /etc/minvault && \
    # Docker may create named volumes as root before mounting them. These
    # dedicated, single-purpose paths are sticky so the non-root scheduler can
    # operate on both fresh and pre-existing volumes without a root daemon.
    chmod 1777 /staging /status /var/log/minvault /run/minvault /etc/minvault

ARG SUPERCRONIC_VERSION=v0.2.52
ARG SUPERCRONIC_SHA256=e618162b8c48b42027460defcfebf68349011c99c65e263a9965623a035be48f
RUN wget -q -O /usr/local/bin/supercronic \
      "https://github.com/aptible/supercronic/releases/download/${SUPERCRONIC_VERSION}/supercronic-linux-amd64" && \
    echo "${SUPERCRONIC_SHA256}  /usr/local/bin/supercronic" | sha256sum -c - && \
    chmod 0755 /usr/local/bin/supercronic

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

USER backup:backup

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]

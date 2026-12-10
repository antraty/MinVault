FROM python:3.11-alpine@sha256:a10f809ab1427854290907316e1b8a76e4e2ab781cbf1138f42cdeb70f4c665c

RUN addgroup -g 1000 audit \
    && adduser -D -H -u 1000 -G audit audit \
    && mkdir -p /var/log/audit \
    && chown audit:audit /var/log/audit

WORKDIR /app
COPY receiver.py .

USER 1000:1000
EXPOSE 9102
ENTRYPOINT ["python", "-u", "/app/receiver.py"]

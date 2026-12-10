FROM python:3.11-alpine@sha256:a10f809ab1427854290907316e1b8a76e4e2ab781cbf1138f42cdeb70f4c665c

COPY exporter.py /usr/local/bin/backup-exporter.py
RUN chmod 0755 /usr/local/bin/backup-exporter.py

USER nobody
EXPOSE 9101
ENTRYPOINT ["python3", "/usr/local/bin/backup-exporter.py"]

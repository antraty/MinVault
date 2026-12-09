import gzip
import hmac
import json
import logging
import os
import shutil
import threading
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

JOURNAL = Path("/var/log/audit/events.ndjson")
CAP_BYTES = 1024**3
RETENTION_SECONDS = 90 * 86400
MAX_BODY_BYTES = 8 * 1024**2
SOURCES = ("primary", "backup")
COUNTER_SOURCES = (*SOURCES, "unknown")


class Journal:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.events = dict.fromkeys(COUNTER_SOURCES, 0)
        self.errors = dict.fromkeys(COUNTER_SOURCES, 0)

    def rotate(self, timestamp):
        date = datetime.fromtimestamp(timestamp, UTC).strftime("%Y%m%dT%H%M%S")
        archive = self.path.with_name(f"events-{date}-{time.time_ns()}.ndjson.gz")
        temporary = archive.with_suffix(".tmp")
        try:
            with self.path.open("rb") as source, gzip.open(temporary, "wb") as target:
                shutil.copyfileobj(source, target)
            temporary.replace(archive)
            self.path.unlink()
        finally:
            temporary.unlink(missing_ok=True)

    def maintain(self, incoming_bytes=0):
        now = time.time()
        if self.path.exists() and self.path.stat().st_size:
            last_write = self.path.stat().st_mtime
            previous_day = datetime.fromtimestamp(last_write, UTC).date()
            today = datetime.fromtimestamp(now, UTC).date()
            if previous_day != today or self.path.stat().st_size + incoming_bytes > CAP_BYTES:
                self.rotate(last_write)

        active_bytes = self.path.stat().st_size if self.path.exists() else 0
        archives = []
        total_bytes = active_bytes
        for archive in sorted(self.path.parent.glob("events-*.ndjson.gz")):
            stat = archive.stat()
            if now - stat.st_mtime >= RETENTION_SECONDS:
                archive.unlink()
                continue
            archives.append((archive, stat.st_size))
            total_bytes += stat.st_size

        for archive, size in archives:
            if total_bytes + incoming_bytes <= CAP_BYTES:
                break
            archive.unlink()
            total_bytes -= size

    def append(self, source, events):
        lines = [json.dumps({**event, "source": source}) for event in events]
        data = ("\n".join(lines) + "\n").encode()
        with self.lock:
            self.maintain(len(data))
            with self.path.open("ab") as journal:
                journal.write(data)
                journal.flush()
                os.fsync(journal.fileno())
            self.events[source] += len(events)

    def metrics(self):
        with self.lock:
            files = list(self.path.parent.glob("events-*.ndjson.gz"))
            if self.path.exists():
                files.append(self.path)
            size = sum(path.stat().st_size for path in files)
            lines = [
                "# TYPE audit_events_total counter",
                *(f'audit_events_total{{source="{source}"}} {count}'
                  for source, count in self.events.items()),
                "# TYPE audit_webhook_errors_total counter",
                *(f'audit_webhook_errors_total{{source="{source}"}} {count}'
                  for source, count in self.errors.items()),
                "# TYPE audit_journal_bytes gauge",
                f"audit_journal_bytes {size}",
            ]
        return ("\n".join(lines) + "\n").encode()


def parse_events(body):
    payload = body.decode("utf-8")
    try:
        events = json.loads(payload)
    except json.JSONDecodeError:
        events = [json.loads(line) for line in payload.splitlines() if line.strip()]
    if isinstance(events, dict):
        events = [events]
    if not isinstance(events, list) or not events or not all(
        isinstance(event, dict) for event in events
    ):
        raise ValueError("expected one or more JSON objects")
    return events


class Receiver(BaseHTTPRequestHandler):
    def respond(self, status, body=b"", content_type="text/plain; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/health":
            self.respond(200, b"OK\n")
        elif path == "/metrics":
            self.respond(200, self.server.journal.metrics(), "text/plain; version=0.0.4")
        else:
            self.respond(404)

    def reject(self, source, status, message):
        with self.server.journal.lock:
            self.server.journal.errors[source] += 1
        self.respond(status, message)

    def do_POST(self):
        target = urlsplit(self.path)
        if target.path != "/audit":
            self.respond(404)
            return
        token = os.environ.get("MINIO_AUDIT_WEBHOOK_AUTH_TOKEN", "")
        if not token or not hmac.compare_digest(
            self.headers.get("Authorization", "").encode(), token.encode()
        ):
            self.close_connection = True
            self.respond(401, b"Unauthorized\n")
            return
        source = parse_qs(target.query, keep_blank_values=True).get(
            "source", [os.environ.get("SOURCE", "")]
        )[0]
        if source not in SOURCES:
            self.reject("unknown", 400, b"Invalid audit source\n")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1:
                raise ValueError("missing request body")
            if length > MAX_BODY_BYTES:
                self.reject(source, 413, b"Audit payload too large\n")
                return
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError("incomplete request body")
            events = parse_events(body)
        except (ValueError, TimeoutError):
            self.reject(source, 400, b"Invalid audit payload\n")
            return
        try:
            self.server.journal.append(source, events)
        except OSError:
            logging.exception("Could not persist audit events")
            self.reject(source, 503, b"Could not persist audit events\n")
            return
        self.respond(200, b"OK\n")


class AuditServer(ThreadingHTTPServer):
    def __init__(self):
        self.journal = Journal(JOURNAL)
        self.journal.maintain()
        self.next_maintenance = time.monotonic() + 60
        super().__init__(("0.0.0.0", 9102), Receiver)

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(15)
        return connection, address

    def service_actions(self):
        if time.monotonic() < self.next_maintenance:
            return
        self.next_maintenance = time.monotonic() + 60
        try:
            with self.journal.lock:
                self.journal.maintain()
        except OSError:
            logging.exception("Audit journal maintenance failed")


if __name__ == "__main__":
    with AuditServer() as server:
        server.serve_forever()

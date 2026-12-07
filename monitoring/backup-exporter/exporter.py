#!/usr/bin/env python3
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATUS_FILE = os.environ.get("STATUS_FILE", "/status/last_backup.prom")
MIRROR_STATUS_FILE = os.environ.get(
    "MIRROR_STATUS_FILE", "/status/last_mirror.prom"
)


def build_metrics_body(status_file=None, mirror_status_file=None):
    """Collecte les métriques de sauvegarde et, si présent, celles du miroir."""
    backup_path = STATUS_FILE if status_file is None else status_file
    mirror_path = (
        MIRROR_STATUS_FILE if mirror_status_file is None else mirror_status_file
    )
    try:
        with open(backup_path, "rb") as stream:
            body = stream.read()
    except FileNotFoundError:
        body = (
            b"# HELP minvault_backup_success Whether the last backup completed successfully.\n"
            b"# TYPE minvault_backup_success gauge\n"
            b"minvault_backup_success 0\n"
        )
    try:
        with open(mirror_path, "rb") as stream:
            mirror_body = stream.read()
    except FileNotFoundError:
        mirror_body = b""
    if mirror_body:
        if body and not body.endswith(b"\n"):
            body += b"\n"
        body += mirror_body
        if not body.endswith(b"\n"):
            body += b"\n"
    return body


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/metrics", "/healthz"):
            self.send_error(404)
            return
        if self.path == "/healthz":
            body = b"ok\n"
        else:
            body = build_metrics_body()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        return

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9101), Handler).serve_forever()

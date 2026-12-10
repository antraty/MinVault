#!/usr/bin/env python3
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATUS_FILE = os.environ.get("STATUS_FILE", "/status/last_backup.prom")
MIRROR_STATUS_FILE = os.environ.get(
    "MIRROR_STATUS_FILE", "/status/last_mirror.prom"
)
RESTORE_TEST_STATUS_FILE = os.environ.get(
    "RESTORE_TEST_STATUS_FILE", "/status/restore-test.status"
)


def build_metrics_body(
    status_file=None, mirror_status_file=None, restore_test_status_file=None
):
    """Collecte les métriques de sauvegarde, miroir et restauration."""
    backup_path = STATUS_FILE if status_file is None else status_file
    mirror_path = (
        MIRROR_STATUS_FILE if mirror_status_file is None else mirror_status_file
    )
    restore_test_path = (
        RESTORE_TEST_STATUS_FILE
        if restore_test_status_file is None
        else restore_test_status_file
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
    try:
        with open(restore_test_path, "r", encoding="utf-8") as stream:
            fields = dict(
                item.split("=", 1)
                for item in stream.read().split()[1:]
                if "=" in item
            )
    except FileNotFoundError:
        fields = {}
    if fields:
        result = fields.get("result")
        lines = [
            "# HELP minvault_restore_test_success Whether the last restore test passed.",
            "# TYPE minvault_restore_test_success gauge",
        ]
        if result is not None:
            lines.append(
                f"minvault_restore_test_success {1 if result == 'PASS' else 0}"
            )
        for field, metric in (
            ("rto_seconds", "minvault_restore_test_rto_seconds"),
            ("rpo_seconds", "minvault_restore_test_rpo_seconds"),
            (
                "last_success_timestamp_seconds",
                "minvault_restore_test_last_success_timestamp_seconds",
            ),
        ):
            value = fields.get(field)
            if value is not None and value.isdigit() and (
                field != "last_success_timestamp_seconds" or int(value) > 0
            ):
                lines.extend(
                    [f"# TYPE {metric} gauge", f"{metric} {value}"]
                )
        if body and not body.endswith(b"\n"):
            body += b"\n"
        body += ("\n".join(lines) + "\n").encode()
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

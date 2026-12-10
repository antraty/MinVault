import importlib.util
import tempfile
import unittest
from pathlib import Path


EXPORTER_PATH = (
    Path(__file__).resolve().parents[1]
    / "monitoring"
    / "backup-exporter"
    / "exporter.py"
)
SPEC = importlib.util.spec_from_file_location("backup_exporter", EXPORTER_PATH)
exporter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(exporter)


class BackupExporterTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_exports_restore_result_rto_rpo_and_last_success(self):
        backup = self.directory / "backup.prom"
        mirror = self.directory / "mirror.prom"
        restore = self.directory / "restore.status"
        backup.write_text("minvault_backup_success 1\n", encoding="utf-8")
        mirror.write_text("minvault_mirror_success 1\n", encoding="utf-8")
        restore.write_text(
            "2026-01-01T00:00:00Z result=PASS rto_seconds=0 "
            "rpo_seconds=86400 last_success_timestamp_seconds=1767225600\n",
            encoding="utf-8",
        )

        body = exporter.build_metrics_body(backup, mirror, restore).decode()

        self.assertIn("minvault_backup_success 1", body)
        self.assertIn("minvault_mirror_success 1", body)
        self.assertIn("minvault_restore_test_success 1", body)
        self.assertIn("minvault_restore_test_rto_seconds 0", body)
        self.assertIn("minvault_restore_test_rpo_seconds 86400", body)
        self.assertIn(
            "minvault_restore_test_last_success_timestamp_seconds 1767225600",
            body,
        )

    def test_failed_run_keeps_last_success_timestamp_and_reports_failure(self):
        restore = self.directory / "restore.status"
        restore.write_text(
            "2026-01-02T00:00:00Z result=FAIL rto_seconds=unknown "
            "rpo_seconds=86400 last_success_timestamp_seconds=1767225600\n",
            encoding="utf-8",
        )

        body = exporter.build_metrics_body(
            self.directory / "missing-backup.prom",
            self.directory / "missing-mirror.prom",
            restore,
        ).decode()

        self.assertIn("minvault_restore_test_success 0", body)
        self.assertIn(
            "minvault_restore_test_last_success_timestamp_seconds 1767225600",
            body,
        )
        self.assertNotIn("minvault_restore_test_rto_seconds", body)

    def test_missing_restore_status_does_not_emit_restore_metrics(self):
        body = exporter.build_metrics_body(
            self.directory / "missing-backup.prom",
            self.directory / "missing-mirror.prom",
            self.directory / "missing-restore.status",
        ).decode()

        self.assertNotIn("minvault_restore_test_", body)


if __name__ == "__main__":
    unittest.main()

import gzip
import os
import tempfile
import time
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from audit.receiver import RETENTION_SECONDS, Journal


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)
        self.path = self.directory / "events.ndjson"
        self.journal = Journal(self.path)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_rotate_compresses_journal_and_removes_active_file(self):
        self.path.write_bytes(b'{"event":"one"}\n')

        self.journal.rotate(datetime(2025, 1, 2, 3, 4, 5, tzinfo=UTC).timestamp())

        archives = list(self.directory.glob("events-20250102T030405-*.ndjson.gz"))
        self.assertEqual(len(archives), 1)
        self.assertEqual(gzip.open(archives[0], "rb").read(), b'{"event":"one"}\n')
        self.assertFalse(self.path.exists())

    def test_active_journal_rotates_when_next_write_exceeds_cap(self):
        with patch("audit.receiver.CAP_BYTES", 1500):
            self.journal.append("primary", [{"event": "x" * 1000}])
            self.journal.append("backup", [{"event": "y" * 1000}])

        archives = list(self.directory.glob("events-*.ndjson.gz"))
        self.assertEqual(len(archives), 1)
        self.assertIn(b'"source": "primary"', gzip.open(archives[0], "rb").read())
        self.assertIn(b'"source": "backup"', self.path.read_bytes())

    def test_total_size_cap_evicts_oldest_archive_first(self):
        oldest = self.directory / "events-20250101.ndjson.gz"
        newest = self.directory / "events-20250102.ndjson.gz"
        oldest.write_bytes(b"a" * 60)
        newest.write_bytes(b"b" * 20)
        self.path.write_bytes(b"c" * 10)

        with patch("audit.receiver.CAP_BYTES", 100):
            self.journal.maintain(incoming_bytes=20)

        self.assertFalse(oldest.exists())
        self.assertTrue(newest.exists())
        self.assertEqual(self.path.read_bytes(), b"c" * 10)

    def test_retention_removes_expired_archives_only(self):
        expired = self.directory / "events-expired.ndjson.gz"
        recent = self.directory / "events-recent.ndjson.gz"
        expired.write_bytes(b"expired")
        recent.write_bytes(b"recent")
        now = time.time()
        expired_time = now - 101
        recent_time = now - 10
        expired.touch()
        recent.touch()
        os.utime(expired, (expired_time, expired_time))
        os.utime(recent, (recent_time, recent_time))

        with patch("audit.receiver.RETENTION_SECONDS", 100):
            self.journal.maintain()

        self.assertFalse(expired.exists())
        self.assertTrue(recent.exists())

    def test_default_retention_is_ninety_days(self):
        self.assertEqual(RETENTION_SECONDS, 90 * 86400)


if __name__ == "__main__":
    unittest.main()

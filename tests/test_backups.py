import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from scripts.common import atomic_write, backup_existing, digest, read_json


class BackupTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.game = Path(directory.name) / "Synthetic"
        self.path = self.game / "context/game-info.json"
        self.path.parent.mkdir(parents=True)
        self.original = b'{"title": "example"}\r\n'
        self.path.write_bytes(self.original)
        self.backups = self.game / "backups"

    def snapshot(self, path=None):
        return backup_existing(path or self.path, self.game, workflow="update", release_version="1.0", language="en")

    def test_names_sort_and_same_second_collision_keeps_each_version(self):
        earlier = datetime(2026, 12, 1, 14, 30, tzinfo=timezone.utc)
        later = datetime(2026, 12, 2, 19, tzinfo=timezone.utc)
        with patch("scripts.common.datetime") as clock:
            clock.now.side_effect = [earlier, earlier, later]
            first = self.snapshot()
            self.path.write_bytes(b"next revision")
            second = self.snapshot()
            self.path.write_bytes(b"another revision")
            third = self.snapshot()

        names = ["20261201-143000", "20261201-143000-000001", "20261202-190000"]
        self.assertEqual(sorted(item.name for item in self.backups.iterdir() if item.is_dir()), names)
        self.assertEqual([item.read_bytes() for item in (first, second, third)],
                         [self.original, b"next revision", b"another revision"])
        manifest = read_json(self.backups / names[0] / "manifest.json")
        self.assertEqual(manifest, {
            "createdAt": "2026-12-01T14:30:00Z", "game": "Synthetic", "releaseVersion": "1.0",
            "language": "en", "workflow": "update", "files": {"context/game-info.json": digest(first)},
        })

    def test_deleted_name_does_not_reorder_same_second_snapshots(self):
        created = datetime(2026, 12, 1, 14, 30, tzinfo=timezone.utc)
        with patch("scripts.common.datetime") as clock:
            clock.now.return_value = created
            first = self.snapshot()
            self.path.write_bytes(b"second")
            self.snapshot()
            first.unlink()
            first.parent.rmdir()
            (first.parents[1] / "manifest.json").unlink()
            first.parents[1].rmdir()
            self.path.write_bytes(b"third")
            third = self.snapshot()
        self.assertEqual(third.parents[1].name, "20261201-143000-000002")

    def test_identical_content_reuses_copy_only_at_same_relative_path(self):
        saved = self.snapshot()
        self.assertEqual(self.snapshot(), saved)
        self.path.write_bytes(b"new revision")
        self.assertNotEqual(self.snapshot(), saved)
        self.path.write_bytes(self.original)
        self.assertEqual(self.snapshot(), saved)
        other = self.path.with_name("other.json")
        other.write_bytes(self.original)
        self.assertNotEqual(self.snapshot(other), saved)
        self.assertEqual(len(list(self.backups.glob("*/manifest.json"))), 3)

    def test_legacy_backup_is_preserved_and_reused_when_byte_identical(self):
        saved = self.backups / digest(self.path)[:24] / self.path.relative_to(self.game)
        saved.parent.mkdir(parents=True)
        saved.write_bytes(self.original)
        self.assertEqual(self.snapshot(), saved)
        self.assertEqual(list(self.backups.glob("*/manifest.json")), [])
        saved.write_bytes(self.original.replace(b"\r\n", b"\n"))
        new = self.snapshot()
        self.assertNotEqual(saved, new)
        self.assertEqual(saved.read_bytes(), self.original.replace(b"\r\n", b"\n"))
        self.assertEqual(new.read_bytes(), self.original)

    def test_missing_or_damaged_snapshot_blocks_reuse(self):
        saved = self.snapshot()
        saved.write_bytes(b"damaged")
        with self.assertRaisesRegex(ValueError, "integrity check failed"):
            self.snapshot()
        saved.unlink()
        with self.assertRaisesRegex(ValueError, "integrity check failed"):
            self.snapshot()
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertEqual(len(list(self.backups.glob("*/manifest.json"))), 1)

    def test_manifest_write_failure_leaves_no_published_snapshot(self):
        with patch("scripts.common.write_json", side_effect=OSError("write failed")):
            with self.assertRaisesRegex(OSError, "write failed"):
                self.snapshot()
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertEqual([item for item in self.backups.iterdir() if item.is_dir()], [])
        self.assertTrue(self.snapshot().is_file())

    def test_verification_failure_removes_staging_and_keeps_active_file(self):
        def corrupt_copy(path, content, base):
            atomic_write(path, b"invalid" if isinstance(content, bytes) else content, base)

        with patch("scripts.common.atomic_write", side_effect=corrupt_copy):
            with self.assertRaisesRegex(ValueError, "integrity check failed"):
                self.snapshot()
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertEqual([item for item in self.backups.iterdir() if item.is_dir()], [])

    def test_missing_source_is_a_noop_and_deleted_directory_is_recreated(self):
        self.assertIsNone(self.snapshot(self.path.with_name("missing.json")))
        self.assertFalse(self.backups.exists())
        saved = self.snapshot()
        snapshot = saved.parent.parent
        saved.unlink()
        saved.parent.rmdir()
        (snapshot / "manifest.json").unlink()
        snapshot.rmdir()
        (self.backups / ".processing.lock").unlink()
        self.backups.rmdir()
        self.assertEqual(self.path.read_bytes(), self.original)
        restored = self.snapshot()
        self.assertEqual(restored.read_bytes(), self.original)
        self.assertTrue((restored.parent.parent / "manifest.json").is_file())

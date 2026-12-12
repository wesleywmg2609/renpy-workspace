import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.analysis import analysis_path
from scripts.common import ROOT, read_json
from scripts.source import discover, inventory, select
from scripts.source_exclusions import FILENAME, LEGACY_FILENAME, load_source_exclusions
from scripts.workspace import arguments, run


class SourceExclusionTests(unittest.TestCase):
    def setUp(self):
        location = tempfile.TemporaryDirectory()
        self.addCleanup(location.cleanup)
        self.root = Path(location.name)
        self.game = self.root / "games/Fixture"
        self.release = self.game / "original/Nested/Fixture 1"
        shutil.copytree(ROOT / "tests/fixtures/moon-harbor", self.release)
        for name in ("assets", "schemas", "templates"):
            shutil.copytree(ROOT / name, self.root / name)
        self.selection = "Nested/Fixture 1"

    def invoke(self, command, *flags):
        return run(arguments([command, self.game.name, *flags]), self.root)

    def write_exclusions(self, *records, release=None):
        (self.game / FILENAME).write_text(json.dumps({"schemaVersion": 1, "releases": {
            release or self.selection: {"exclusions": records},
        }}), encoding="utf-8")

    def test_rejects_unsafe_paths_and_missing_reasons(self):
        for path in ("../story.rpy", "/story.rpy", "C:/story.rpy", "a\\story.rpy",
                     "a/./story.rpy", "a//story.rpy", "a/story.rpy:stream", "NUL.rpy", "a/*.rpy", "story.txt"):
            with self.subTest(path=path):
                self.write_exclusions({"path": path, "reason": "fixture"})
                with self.assertRaisesRegex(ValueError, FILENAME):
                    load_source_exclusions(self.game)
        self.write_exclusions({"path": "story.rpy"})
        with self.assertRaisesRegex(ValueError, "reason"):
            load_source_exclusions(self.game)

    def test_excludes_version_and_other_script_only_for_selected_release(self):
        self.assertEqual(discover(self.game)[0]["version"], "1.0")
        second = self.game / "original/Fixture 2"
        shutil.copytree(self.release, second)
        self.write_exclusions({"path": "options.rpy", "reason": "fixture metadata"},
                              {"path": "script.rpy", "reason": "local extra script"})
        self.assertIsNone(select(self.game, self.selection)["version"])
        first = inventory(select(self.game, self.selection))[0]
        self.assertNotIn("script.rpy", first)
        self.assertIn("tl/schinese/story.rpy", first)
        other = select(self.game, "Fixture 2")
        self.assertEqual(other["version"], "1.0")
        self.assertIn("script.rpy", inventory(other)[0])

    def test_migration_merges_release_records_and_verifies_backup(self):
        legacy = self.game / LEGACY_FILENAME
        legacy.write_text(json.dumps({
            self.selection: ["tl/schinese/story.rpy", "tl/schinese/test.rpy"],
            "Other Fixture": ["tl/tchinese/other.rpy"],
        }), encoding="utf-8")
        self.write_exclusions({"path": "tl/schinese/story.rpy", "reason": "explicit reason wins"})
        old = legacy.read_bytes()
        before = inventory(select(self.game))
        self.invoke("versions")
        self.assertTrue(legacy.exists())
        self.assertEqual(self.invoke("analysis")["status"], "completed")
        self.assertFalse(legacy.exists())
        releases = read_json(self.game / FILENAME)["releases"]
        self.assertEqual({item["path"]: item["reason"] for item in releases[self.selection]["exclusions"]}, {
            "tl/schinese/story.rpy": "explicit reason wins",
            "tl/schinese/test.rpy": "installed-translation-patch",
        })
        self.assertIn("Other Fixture", releases)
        self.assertTrue(any(path.read_bytes() == old for path in (self.game / "backups").glob(f"*/{LEGACY_FILENAME}")))
        self.assertEqual(inventory(select(self.game)), before)
        migrated = (self.game / FILENAME).read_bytes()
        self.assertEqual(self.invoke("analysis")["status"], "reused")
        self.assertEqual((self.game / FILENAME).read_bytes(), migrated)

    def test_migration_failure_leaves_legacy_file_and_does_not_create_empty_config(self):
        legacy = self.game / LEGACY_FILENAME
        legacy.write_text('{"Broken":["../escape.rpy"]}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, LEGACY_FILENAME):
            self.invoke("analysis")
        self.assertTrue(legacy.exists())
        self.assertFalse((self.game / FILENAME).exists())

        legacy.write_text("{}", encoding="utf-8")
        with patch("scripts.source_exclusions.backup_existing", side_effect=OSError("backup failed")):
            with self.assertRaisesRegex(OSError, "backup failed"):
                self.invoke("analysis")
        self.assertTrue(legacy.exists())
        self.assertEqual(self.invoke("analysis")["status"], "completed")
        self.assertFalse(legacy.exists())
        self.assertFalse((self.game / FILENAME).exists())

    def test_root_release_uses_legacy_dot_selector(self):
        root_game = self.root / "games/Root Release"
        shutil.copytree(ROOT / "tests/fixtures/moon-harbor", root_game / "original")
        legacy = root_game / LEGACY_FILENAME
        legacy.write_text('{".":["tl/schinese/story.rpy"]}', encoding="utf-8")
        entry = select(root_game)
        self.assertEqual(entry["selection"], ".")
        self.assertNotIn("tl/schinese/story.rpy", inventory(entry)[0])
        self.assertEqual(run(arguments(["analysis", root_game.name]), self.root)["status"], "completed")
        self.assertIn(".", read_json(root_game / FILENAME)["releases"])

    def test_excluded_installed_patch_does_not_change_localization_or_auto_mode(self):
        local = self.release / "game/tl/schinese/story.rpy"
        body = local.read_bytes()
        local.unlink()
        baseline = inventory(select(self.game))
        local.write_bytes(body)
        local.with_suffix(".rpyc").write_bytes(b"compiled installed fixture")
        self.write_exclusions({"path": "tl/schinese/story.rpy", "reason": "installed-translation-patch"})
        before = {path: path.read_bytes() for path in (local, local.with_suffix(".rpyc"))}
        self.assertEqual(inventory(select(self.game)), baseline)
        result = self.invoke("translate")
        self.assertEqual((result["selectedMode"], result["status"]), ("generate", "blocked"))
        self.assertEqual(read_json(analysis_path(self.game))["localizations"], {})
        self.assertFalse((self.game / "context/extracted-scripts/tl/schinese/story.rpy").exists())
        self.assertEqual({path: path.read_bytes() for path in before}, before)

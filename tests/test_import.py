import errno
import json
import shutil
import stat
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from scripts.common import ROOT
from scripts.source import IMPORT_RECEIPT, select
from scripts.workspace import arguments, run

FIXTURE = ROOT / "tests/fixtures/moon-harbor"


class ImportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / "workspace"
        self.root.mkdir()
        self.package = self.base / "wrapper" / "MoonHarbor-1.0-pc"
        shutil.copytree(FIXTURE, self.package)
        (self.package / "launcher.exe").write_bytes(b"synthetic launcher")

    def import_path(self, source, *flags):
        return run(arguments(["import", str(source), *flags]), self.root)

    def archive(self):
        path = self.base / "download.ZIP"
        with ZipFile(path, "w") as archive:
            for item in self.package.rglob("*"):
                if item.is_file():
                    archive.write(item, f"Outer/Inner/{self.package.name}/{item.relative_to(self.package).as_posix()}")
        return path

    def test_copy_relative_nested_and_existing_workflows(self):
        options = self.package / "game/options.rpy"
        options.write_text('define config.name = _("Moon Harbor Dispatch")\n'
                           'define config.version = "1.0"\n', encoding="utf-8")
        with chdir(self.base):
            result = self.import_path("wrapper")
        game = self.root / "games/Moon Harbor Dispatch"
        self.assertEqual(result["status"], "imported")
        self.assertEqual(result["source"], str(self.package.parent))
        self.assertEqual(result["version"], "1.0")
        self.assertEqual(run(arguments(["list"]), self.root), [game.name])
        release = select(game, "1.0")["path"]
        self.assertEqual(release, Path(result["destination"]))
        self.assertEqual(release, game / "original/1.0")
        self.assertFalse((release / IMPORT_RECEIPT).exists())
        self.assertTrue((release / "game/tl/schinese/story.rpy").is_file())
        self.assertEqual((release / "launcher.exe").read_bytes(), (self.package / "launcher.exe").read_bytes())
        for directory in ("templates", "schemas"):
            shutil.copytree(ROOT / directory, self.root / directory)
        outcome = run(arguments(["analysis", game.name, "--version", "1.0"]), self.root)
        self.assertNotEqual(outcome["status"], "failed", outcome)
        self.assertTrue((game / "context/game-info.json").is_file())

    def test_zip_fallback_and_move_rejection(self):
        (self.package / "game/options.rpy").unlink()
        archive = self.archive()
        with self.assertRaisesRegex(ValueError, "extracted directories only"):
            self.import_path(archive, "--move")
        result = self.import_path(archive)
        self.assertEqual((result["name"], result["version"]), ("MoonHarbor", "1.0"))
        self.assertTrue(archive.exists())
        self.assertEqual(Path(result["destination"]), self.root / "games/MoonHarbor/original/1.0")
        self.assertEqual((Path(result["destination"]) / "launcher.exe").read_bytes(), b"synthetic launcher")

    def test_ambiguous_literals_and_overrides(self):
        options = self.package / "game/options.rpy"
        with options.open("a", encoding="utf-8") as stream:
            stream.write('\ndefine config.name = "Another game"\ndefine config.version = "2.0"\n')
        with self.assertRaisesRegex(ValueError, "Supply --name"):
            self.import_path(self.package)
        with self.assertRaisesRegex(ValueError, "Supply --version"):
            self.import_path(self.package, "--name", "My Game")
        result = self.import_path(self.package, "--name", "My Game", "--version", "3.1")
        self.assertEqual(len(result["warnings"]), 2)
        self.assertEqual(select(self.root / "games/My Game", "3.1")["version"], "3.1")

    def test_missing_version_needs_override(self):
        self.package.rename(self.package.with_name("game-directory"))
        release = self.package.with_name("game-directory")
        (release / "game/options.rpy").write_text('define config.name = "Harbor"\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Supply --version"):
            self.import_path(release)

    def test_migrate_preserves_analysis_and_source_exclusions(self):
        game = self.root / "games/MoonHarbor"
        original = game / "original"
        original.mkdir(parents=True)
        release = original / self.package.name
        self.package.rename(release)
        (release / "game/options.rpy").write_text('define config.name = "Harbor"\n', encoding="utf-8")
        for directory in ("templates", "schemas"):
            shutil.copytree(ROOT / directory, self.root / directory)
        run(arguments(["analysis", game.name, "--version", release.name]), self.root)
        info = game / "context/game-info.json"
        original_info = info.read_bytes()
        exclusions = game / "source-exclusions.json"
        excluded = [{"path": "tl/schinese/story.rpy", "reason": "installed-translation-patch"}]
        exclusions.write_text(json.dumps({"schemaVersion": 1, "releases": {
            release.name: {"exclusions": excluded},
        }}), encoding="utf-8")

        command = arguments(["migrate", game.name, release.name, "1.0"])
        with patch("scripts.migrate.render_reports", side_effect=OSError("report failed")):
            with self.assertRaisesRegex(OSError, "report failed"):
                run(command, self.root)
        self.assertTrue(release.is_dir())
        self.assertEqual(info.read_bytes(), original_info)

        result = run(command, self.root)
        self.assertEqual(result["status"], "migrated")
        self.assertFalse(release.exists())
        self.assertEqual(select(game)["selection"], "1.0")
        updated_info = json.loads(info.read_bytes())
        self.assertEqual(updated_info["originalRoot"], "1.0")
        self.assertEqual(updated_info["gameVersion"], "1.0")
        self.assertEqual(updated_info["sourceFingerprint"], json.loads(original_info)["sourceFingerprint"])
        self.assertEqual(json.loads(exclusions.read_bytes())["releases"], {"1.0": {"exclusions": excluded}})

    def test_auto_migrate_infers_package_version_for_one_release(self):
        game = self.root / "games/MoonHarbor"
        release = game / "original" / self.package.name
        release.parent.mkdir(parents=True)
        self.package.rename(release)
        (release / "game/options.rpy").write_text('define config.name = "Harbor"\n', encoding="utf-8")
        command = arguments(["migrate", game.name])
        self.assertEqual(run(command, self.root)["status"], "migrated")
        self.assertEqual(select(game)["selection"], "1.0")
        self.assertEqual(run(command, self.root)["status"], "unchanged")
        self.assertFalse((select(game)["path"] / IMPORT_RECEIPT).exists())

        shutil.copytree(FIXTURE, release)
        with self.assertRaisesRegex(ValueError, "requires exactly one release"):
            run(command, self.root)
        self.assertTrue(release.is_dir())

    def test_migrate_preserves_matching_import_receipt(self):
        game = self.root / "games/MoonHarbor"
        release = game / "original" / self.package.name
        release.parent.mkdir(parents=True)
        self.package.rename(release)
        receipt = release / IMPORT_RECEIPT
        receipt.write_bytes(b'{"release":"2.0","version":"2.0"}')
        command = arguments(["migrate", game.name, release.name, "1.0"])
        with self.assertRaisesRegex(ValueError, "metadata conflicts"):
            run(command, self.root)
        payload = b'{"release":"1.0","version":"1.0"}'
        receipt.write_bytes(payload)
        self.assertEqual(run(command, self.root)["status"], "migrated")
        self.assertEqual((select(game)["path"] / IMPORT_RECEIPT).read_bytes(), payload)

    def test_legacy_import_remains_selectable_and_blocks_duplicate(self):
        game = self.root / "games/MoonHarbor"
        release = game / "original/MoonHarbor-1.0a"
        shutil.copytree(self.package, release)
        (release / IMPORT_RECEIPT).write_text(
            json.dumps({"release": release.name, "version": "1.0a"}), encoding="utf-8"
        )
        self.assertEqual(select(game, "1.0a")["path"], release)
        self.assertEqual(select(game, release.name)["path"], release)
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.import_path(self.package, "--name", game.name, "--version", "1.0A")
        self.assertEqual(list(release.parent.iterdir()), [release])

    def test_duplicate_preserves_artifacts_and_source(self):
        result = self.import_path(self.package)
        release = Path(result["destination"])
        context = release.parent.parent / "context"
        context.mkdir()
        artifact = context / "game-info.json"
        artifact.write_text("existing", encoding="utf-8")
        # A manually imported folder may have a different directory name.
        release.rename(release.with_name("Manually named release"))
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.import_path(self.package, "--move")
        self.assertTrue(self.package.is_dir())
        self.assertEqual(artifact.read_text(encoding="utf-8"), "existing")
        self.assertTrue((release.with_name("Manually named release") / "launcher.exe").is_file())

    def test_invalid_and_multiple_releases(self):
        empty = self.base / "invalid"
        empty.mkdir()
        with self.assertRaisesRegex(ValueError, "found 0"):
            self.import_path(empty)
        shutil.copytree(FIXTURE, self.package.with_name("Second"))
        with self.assertRaisesRegex(ValueError, "found 2"):
            self.import_path(self.package.parent)

    def test_unsafe_archive_paths_and_link(self):
        for bad in ("../escape.txt", "C:/escape.txt", "/escape.txt", r"wrapper\escape.txt",
                    "AUX.txt", "nested/trailing. ", "name:stream", "case/two"):
            with self.subTest(entry=bad):
                archive = self.archive()
                with ZipFile(archive, "a") as zipped:
                    if bad == "case/two":
                        zipped.writestr("Case/one", b"one")
                    # ZipInfo normalizes backslashes on Windows when constructed.
                    entry = ZipInfo("placeholder")
                    entry.filename = bad
                    zipped.writestr(entry, b"invalid")
                with self.assertRaises(ValueError):
                    self.import_path(archive)
                self.assertTrue(archive.is_file())
                self.assertEqual(list((self.root / "temp").iterdir()), [])
        archive = self.archive()
        info = ZipInfo("pointer")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        with ZipFile(archive, "a") as zipped:
            zipped.writestr(info, "../escape.txt")
        with self.assertRaisesRegex(ValueError, "link or special file"):
            self.import_path(archive)
        self.assertFalse((self.base / "escape.txt").exists())
        self.assertFalse((self.root / "games").exists())

    def test_invalid_override(self):
        for bad in ("../outside", "AUX", ".example", "Game."):
            with self.subTest(name=bad), self.assertRaises(ValueError):
                self.import_path(self.package, "--name", bad)

    def test_move_nested_uses_rename(self):
        with patch("scripts.import_game.shutil.copytree", side_effect=AssertionError("unexpected copy")):
            result = self.import_path(self.package.parent, "--move")
        self.assertFalse(self.package.exists())
        self.assertTrue(self.package.parent.is_dir())
        self.assertTrue(Path(result["destination"]).is_dir())

    def test_cross_volume_move(self):
        rename = Path.rename

        def cross_volume(path, target):
            if path == self.package:
                raise OSError(errno.EXDEV, "cross-volume rename")
            return rename(path, target)

        with patch.object(Path, "rename", cross_volume):
            result = self.import_path(self.package, "--move")
        self.assertFalse(self.package.exists())
        self.assertTrue(Path(result["destination"]).is_dir())

    def test_move_rollback_after_interruption(self):
        rename = Path.rename

        def interrupted(path, target):
            if target.parent.name == "original":
                raise KeyboardInterrupt()
            return rename(path, target)

        with patch.object(Path, "rename", interrupted):
            with self.assertRaises(KeyboardInterrupt):
                self.import_path(self.package, "--move")
        self.assertTrue((self.package / "launcher.exe").exists())
        self.assertFalse((self.package / IMPORT_RECEIPT).exists())
        self.assertEqual(list((self.root / "temp").iterdir()), [])
        self.assertEqual(run(arguments(["versions", "Moon Harbor Dispatch"]), self.root), [])

    def test_partial_copy_never_publishes(self):
        def fail_copy(source, destination):
            destination.mkdir()
            raise OSError("copy interrupted")

        with patch("scripts.import_game.shutil.copytree", side_effect=fail_copy):
            with self.assertRaisesRegex(OSError, "copy interrupted"):
                self.import_path(self.package)
        self.assertTrue(self.package.is_dir())
        self.assertEqual(list((self.root / "temp").iterdir()), [])
        self.assertEqual(run(arguments(["versions", "Moon Harbor Dispatch"]), self.root), [])

import json
import hashlib
import pickle
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest
import zlib
from pathlib import Path
from zipfile import ZipFile
from unittest.mock import patch

from scripts.analysis import ANALYSIS_CACHE_VERSION, analysis_path
from scripts.common import ARTIFACT_PATHS, ROOT, backup_existing, digest, game_lock, load_config, read_json, safe_target, stable_id, template, validate_json
from scripts.compiled import HEADER
from scripts.extraction import archive_scripts
from scripts.localization import detect, localized_dialogue_block, translation_index
from scripts.renpy import condition, parse_source
from scripts.source import discover, inventory, select
from scripts.translation import assert_translation, normalize_thought
from scripts.workflow import process, validate_outputs
from scripts.workspace import arguments, run

FIXTURE = ROOT / "tests/fixtures/moon-harbor"


class FixtureWorkspace(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name)
        self.game = self.workspace / "games/Harbor 港口"
        self.original = self.game / "original/Nested Folder/Game One"
        shutil.copytree(FIXTURE, self.original)
        for directory in ("assets", "templates", "schemas"):
            shutil.copytree(ROOT / directory, self.workspace / directory)
        self.entry = select(self.game)

    def process(self, language="en", scope="process", **reviews):
        return process(self.game, self.entry, language, scope, root=self.workspace, **reviews)

    def test_recursive_discovery_and_ambiguity(self):
        self.assertEqual(self.entry["version"], "1.0")
        self.assertEqual(self.entry["selection"], "Nested Folder/Game One")
        second = self.game / "original/Second"
        shutil.copytree(FIXTURE, second)
        (second / "game/options.rpy").write_text('define config.version = "2.0"\n', encoding="utf-8")
        self.assertEqual(len(discover(self.game)), 2)
        with self.assertRaisesRegex(ValueError, "Select one"):
            select(self.game)
        self.assertEqual(select(self.game, "2.0")["path"], second)

    def test_inventory_includes_installed_script_files(self):
        before = inventory(self.entry)
        local = self.original / "game/tl/schinese/workspace_preview.rpy"
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_text("# Workspace patch", encoding="utf-8")
        compiled = local.with_suffix(".rpyc")
        compiled.write_bytes(b"compiled patch")
        installed, fingerprint = inventory(select(self.game))
        self.assertNotEqual(fingerprint, before[1])
        for path in (local, compiled):
            self.assertEqual(installed[f"tl/schinese/{path.name}"], digest(path))
        local.write_text("# Changed patch", encoding="utf-8")
        self.assertNotEqual(inventory(select(self.game))[1], fingerprint)
        local.unlink()
        compiled.unlink()
        self.assertEqual(inventory(select(self.game)), before)

    def test_inventory_excludes_marked_test_patches_for_selected_release(self):
        before = inventory(self.entry)
        game = self.original / "game"
        local = game / "tl/schinese/test_patch.rpy"
        local.write_text("# Test patch", encoding="utf-8")
        local.with_suffix(".rpyc").write_bytes(b"compiled test patch")
        config = self.game / "test-patches.json"
        config.write_text(
            json.dumps({self.entry["selection"]: ["tl/schinese/test_patch.rpy"]}), encoding="utf-8")

        selected = select(self.game)
        self.assertEqual(inventory(selected), before)
        self.assertTrue(local.is_file())
        self.assertTrue(local.with_suffix(".rpyc").is_file())
        self.assertIn("tl/schinese/story.rpy", inventory(selected)[0])

        config.write_text(json.dumps({"Other Release": ["tl/schinese/test_patch.rpy"]}), encoding="utf-8")
        self.assertIn("tl/schinese/test_patch.rpy", inventory(select(self.game))[0])

    def test_english_default_and_invalid_config(self):
        path = self.workspace / "config.json"
        self.assertEqual(load_config(self.workspace).documentation_language, "en")
        path.write_text("{}", encoding="utf-8")
        self.assertEqual(load_config(self.workspace).documentation_language, "en")
        path.write_text('{"outputLanguage":"ZH-cn"}', encoding="utf-8")
        self.assertEqual(load_config(self.workspace).documentation_language, "zh-CN")
        path.write_text('{"outputLanguage":"../../zh"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unsupported outputLanguage"):
            run(arguments(["analysis", self.game.name]), self.workspace)
        self.assertFalse((self.game / "context").exists())

    def test_preferred_output_language_and_fallback(self):
        path = self.workspace / "config.json"
        for preferred, fallback, expected in (
            ("zh-tw", "en", "zh-TW"),
            ("ja", "en", "en"),
            ("Japanese", "zh-CN", "zh-CN"),
        ):
            with self.subTest(preferred=preferred, fallback=fallback):
                path.write_text(json.dumps({"language": {
                    "preferred": preferred, "fallback": fallback, "preserveOriginalText": True,
                }}), encoding="utf-8")
                self.assertEqual(load_config(self.workspace).documentation_language, expected)

    def test_process_export_resume_and_legacy_checkpoint(self):
        before = inventory(self.entry)
        first = self.process()
        self.assertEqual(first["status"], "completed", first)
        self.assertEqual(first["selectedMode"], "export")
        self.assertEqual(set(first["validation"]), {"analysis", "translation"})
        self.assertEqual(first["validation"]["translation"]["status"], "PASS")
        report = Path(first["report"]).read_text(encoding="utf-8")
        self.assertIn("| zh-CN | Completed | auto | export | 8 / 8 | Passed | Completed |", report)
        self.assertNotIn("Walkthrough", report)
        self.assertTrue((self.game / "translation/zh-cn.zip").is_file())

        path = self.game / "context/processing-progress.en.json"
        current = read_json(Path(first["progress"]))
        legacy = {"sourceFingerprint": current["sourceFingerprint"], "targetLanguage": "zh-CN",
                  "lastUpdated": "2020-01-01", "status": "blocked",
                  "stages": {"walkthrough": {"status": "completed", "output": "walkthrough/index.en.html"}}}
        path.write_text(json.dumps(legacy), encoding="utf-8")
        legacy_bytes = path.read_bytes()
        status = run(arguments(["status", self.game.name]), self.workspace)
        self.assertEqual(status["status"], "completed")
        self.assertEqual(path.read_bytes(), legacy_bytes)
        with patch("scripts.analysis.readable_sources", side_effect=AssertionError("re-extracted sources")):
            self.process()
        self.assertFalse(path.exists())
        backup = next((self.game / "backups").glob("*/context/processing-progress.en.json"))
        self.assertEqual(backup.read_bytes(), legacy_bytes)

        self.process("zh-CN")
        self.assertIn("处理进度", (self.game / "progress.md").read_text(encoding="utf-8"))
        self.assertEqual(before, inventory(self.entry))
        self.assertFalse((self.game / "walkthrough").exists())

    def test_user_managed_zip_is_preserved_across_builds(self):
        archive = self.game / "translation/zh-cn.zip"
        archive.parent.mkdir()
        archive.write_bytes(b"user-managed archive")
        args = ["translate", self.game.name]
        first = run(arguments([*args, "--no-zip"]), self.workspace)
        self.assertIsNone(first["zipPath"])
        second = run(arguments(args), self.workspace)
        self.assertIsNone(second["zipPath"])
        run(arguments(["process", self.game.name]), self.workspace)
        self.assertIsNone(read_json(self.game / "translation/patch-manifest.zh-cn.json")["zipPath"])
        self.assertEqual(archive.read_bytes(), b"user-managed archive")
        result = validate_outputs(self.game, "en", ("translation",), self.workspace)[0]
        self.assertEqual(result["status"], "PASS")

    def test_translation_gate_and_reviewed_patch(self):
        for path in (self.original / "game/tl/schinese").glob("*.rpy"):
            path.unlink()
        first = self.process()
        self.assertEqual(first["status"], "blocked", first)
        self.assertEqual(first["blockingReason"], "reviewed-translations-required")
        self.assertGreater(first["coverage"]["dialogue"]["total"], 0)
        self.assertFalse((self.game / "translation").exists())
        self.assertFalse((self.game / "walkthrough").exists())
        self.assertFalse((self.game / "translation").exists())
        _, fingerprint = inventory(self.entry)
        png = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360606060000000050001a5f645400000000049454e44ae426082")
        replacement = self.game / "translation/images/schinese/overlays/notice-zh-cn.png"
        replacement.parent.mkdir(parents=True)
        replacement.write_bytes(png)
        menu_source = self.game / "translation/images/schinese/gui/notice.png"
        menu_source.parent.mkdir(parents=True)
        menu_source.write_bytes(png)
        review = {"sourceFingerprint": fingerprint, "strings": {
            "Answer the signal": "回应信号", "Leave the tower": "离开信号塔",
            "Keeper": "守塔人",
            "Wait at the pier": "在码头等候", "Search the shore": "搜索海岸",
        }, "imageText": [{
            "image": "sign idle", "file": "images/sign.webp", "size": [320, 120],
            "font": "gui/fonts/sign.ttf", "labels": [{
                "rect": [20, 10, 280, 80], "text": "灯塔", "fontSize": 36,
                "background": "#000000", "color": "#ffffff", "align": "center",
            }],
        }, {
            "image": "opening notice", "file": "images/notice.webp", "size": [1, 1],
            "replacement": "overlays/notice-zh-cn.png",
        }, {
            "image": "menu notice", "file": "gui/notice.png", "size": [1, 1],
            "replacement": "gui/notice.png", "fileLookup": True,
        }], "dialogue": [
            {"id": "keeper_signal", "original": [["keeper", "Will you answer the signal?"]], "translated": ["你会回应信号吗？"]},
            {"id": "keeper_harbor", "original": [["keeper", "You can see the harbor from here."]],
             "translated": ["你可以从这里看到港口。"]},
            {"id": "home_quiet", "original": [[None, "The path is quiet."]], "translated": ["这条小路很安静。"]},
        ]}
        result = self.process(scope="translation", translation_review=review)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["validation"]["status"], "PASS")
        script_path = self.game / "translation/game/tl/schinese/harbor_港口_schinese.rpy"
        script = script_path.read_text(encoding="utf-8")
        self.assertTrue(script.startswith("# Generated by Ren'Py Workspace."))
        companion = script_path.with_name(f"{script_path.stem}_image_text.rpy")
        rendered = companion.read_text(encoding="utf-8")
        self.assertIn("'灯塔', 'gui/fonts/sign.ttf', 36", rendered)
        self.assertIn("Image('tl/schinese/overlays/notice-zh-cn.png')", rendered)
        self.assertIn("# Localized PNG: 'gui/notice.png'", rendered)
        self.assertNotIn("renpy.image('menu notice'", rendered)
        with ZipFile(self.game / "translation/zh-cn.zip") as package:
            self.assertEqual(package.read(f"game/tl/schinese/{companion.name}"), companion.read_bytes())
            self.assertNotIn("game/images/sign.webp", package.namelist())
            self.assertEqual(package.read("game/tl/schinese/overlays/notice-zh-cn.png"), png)
            self.assertEqual(package.read("game/tl/schinese/gui/notice.png"), png)
        self.assertIn("translate schinese keeper_signal:", script)
        self.assertIn('language_titles["schinese"] = "简体中文"', script)
        self.assertEqual(run(arguments(["status", self.game.name]), self.workspace)["status"], "in-progress")
        validate_outputs(self.game, "en", ("translation",), self.workspace)
        self.assertEqual(run(arguments(["status", self.game.name]), self.workspace)["status"], "completed")
        report = (self.game / "progress.md").read_text(encoding="utf-8")
        self.assertIn("| zh-CN | Completed | auto | generate | 8 / 8 | Passed | Completed |", report)
        self.assertNotIn("Walkthrough", report)

        legacy = script.replace("# Generated by Ren'Py Workspace.", "# Generated by Visual Novel Workspace.", 1)
        script_path.write_text(legacy, encoding="utf-8")
        validated = validate_outputs(self.game, "en", ("translation",), self.workspace)
        self.assertEqual(validated[0]["status"], "PASS")

        self.process(scope="translation", translation_review={
            "sourceFingerprint": fingerprint, "imageText": [],
        })
        self.assertFalse(companion.exists())
        self.assertFalse((companion.parent / "overlays/notice-zh-cn.png").exists())
        self.assertFalse((companion.parent / "gui/notice.png").exists())
        with ZipFile(self.game / "translation/zh-cn.zip") as package:
            self.assertNotIn(f"game/tl/schinese/{companion.name}", package.namelist())
            self.assertNotIn("game/tl/schinese/overlays/notice-zh-cn.png", package.namelist())
            self.assertNotIn("game/tl/schinese/gui/notice.png", package.namelist())

    def test_tracking_validation_is_independent_and_detects_stale_artifacts(self):
        self.process()
        self.process(target_language="zh-TW")

        def status(target):
            return run(arguments(["status", self.game.name, "--target-language", target]), self.workspace)

        files = [self.game / name for name in ("progress.json", "progress.md", "validation.json", "validation.md")]
        before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in files}
        self.assertEqual(status("zh-CN")["status"], "completed")
        self.assertEqual(status("zh-TW")["status"], "completed")
        run(arguments(["handoff", self.game.name, "--file", "script.rpy"]), self.workspace)
        self.assertEqual(before, {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in files})

        patch_file = self.game / read_json(self.game / "translation/patch-manifest.zh-cn.json")["path"]
        patch_file.write_bytes(patch_file.read_bytes() + b"# Modified outside the workflow\n")
        self.assertEqual(status("zh-CN")["validation"]["translation"]["status"], "stale")
        self.assertEqual(status("zh-CN")["status"], "in-progress")
        self.assertEqual(status("zh-TW")["status"], "completed")
        validation_before = read_json(self.game / "validation.json")
        self.assertEqual(validate_outputs(self.game, "en", ("translation",), self.workspace)[0]["status"], "FAIL")
        validation_after = read_json(self.game / "validation.json")
        self.assertEqual(validation_after["analysis"], validation_before["analysis"])
        self.assertEqual(validation_after["translation"]["zh-TW"], validation_before["translation"]["zh-TW"])
        self.assertEqual(status("zh-CN")["status"], "failed")

        self.process(scope="translation")
        validate_outputs(self.game, "en", ("translation",), self.workspace)
        self.assertEqual(status("zh-CN")["status"], "completed")
        with (self.original / "game/script.rpy").open("a", encoding="utf-8") as source:
            source.write("\n# Source changed since analysis\n")
        for target in ("zh-CN", "zh-TW"):
            self.assertEqual(status(target)["validation"]["analysis"]["status"], "stale")
            self.assertEqual(status(target)["status"], "in-progress")

    def test_reports_migrate_legacy_state_and_regenerate_deterministically(self):
        self.process()
        current = read_json(self.game / "progress.json")
        legacy_paths = {
            self.game / "context/analysis-progress.json": json.dumps(current["analysis"]),
            self.game / "translation/progress.zh-cn.json": json.dumps(current["translation"]["zh-CN"]),
            self.game / "context/processing-report.en.md": "# Historical processing report\n",
            self.game / "context/validation-report.en.md": "# Prior validation\n\nOld findings\n",
        }
        for path, text in legacy_paths.items():
            path.write_text(text, encoding="utf-8")
        bytes_before = {path: path.read_bytes() for path in legacy_paths}
        for name in ("progress.json", "progress.md", "validation.json", "validation.md"):
            (self.game / name).unlink()

        status = run(arguments(["status", self.game.name]), self.workspace)
        self.assertEqual(status["translation"]["status"], "completed")
        self.assertFalse((self.game / "progress.json").exists())
        self.assertTrue(all(path.exists() for path in legacy_paths))

        analysis = arguments(["analysis", self.game.name])
        with patch("scripts.tracking.atomic_write", side_effect=OSError("cannot render")):
            with self.assertRaisesRegex(OSError, "cannot render"):
                run(analysis, self.workspace)
        self.assertTrue(all(path.read_bytes() == content for path, content in bytes_before.items()))
        run(analysis, self.workspace)
        for path, original in bytes_before.items():
            self.assertFalse(path.exists())
            relative = path.relative_to(self.game)
            self.assertTrue(any(saved.read_bytes() == original for saved in (
                self.game / "backups").glob(f"*/{relative.as_posix()}")))
        migrated = read_json(self.game / "progress.json")
        self.assertEqual(migrated["translation"]["zh-CN"]["summary"], current["translation"]["zh-CN"]["summary"])
        self.assertEqual(read_json(self.game / "validation.json")["analysis"]["status"], "stale")
        self.assertNotIn("Old findings", (self.game / "validation.md").read_text(encoding="utf-8"))
        self.assertIn("processing-report.en.md", (self.game / "progress.md").read_text(encoding="utf-8"))

        report = self.game / "progress.md"
        expected = report.read_bytes()
        report.unlink()
        run(analysis, self.workspace)
        self.assertEqual(report.read_bytes(), expected)
        settings = self.workspace / "config.json"
        settings.write_text('{"language":{"preferred":"zh-TW"}}', encoding="utf-8")
        run(analysis, self.workspace)
        self.assertIn("處理進度", report.read_text(encoding="utf-8"))
        self.assertIn("驗證報告", (self.game / "validation.md").read_text(encoding="utf-8"))
        self.assertEqual(read_json(self.game / "progress.json"), migrated)

    def test_tracking_migration_rejects_invalid_legacy_without_removal(self):
        legacy = self.game / "context/analysis-progress.json"
        legacy.parent.mkdir()
        legacy.write_text("{malformed", encoding="utf-8")
        report = legacy.with_name("validation-report.en.md")
        report.write_text("Existing evidence", encoding="utf-8")
        with self.assertRaises(ValueError):
            run(arguments(["analysis", self.game.name]), self.workspace)
        self.assertEqual(legacy.read_text(encoding="utf-8"), "{malformed")
        self.assertEqual(report.read_text(encoding="utf-8"), "Existing evidence")
        self.assertFalse((self.game / "progress.json").exists())

    def test_translation_checkpoint_requires_visible_overlay_strings(self):
        for path in (self.original / "game/tl/schinese").glob("*.rpy"):
            path.unlink()
        source = self.original / "game/script.rpy"
        with source.open("a", encoding="utf-8") as handle:
            handle.write(
                '\nlabel overlay_example:\n'
                '    show screen time_card\n'
                '    show text _("At the harbor")\n'
                '    show screen later_card\n'
                '\nscreen time_card():\n'
                '    use card_text\n'
                '\nscreen card_text():\n'
                '    text _("A few minutes later...")\n'
                '    text _("{size=45}[score]")\n'
                '\nscreen later_card():\n'
                '    text _("The next day...")\n'
            )
        end = source.read_text(encoding="utf-8").splitlines().index('    show text _("At the harbor")') + 1
        _, fingerprint = inventory(self.entry)
        review = {
            "sourceFingerprint": fingerprint,
            "lastReviewedSource": {"file": "script.rpy", "line": end},
            "strings": {},
        }
        with self.assertRaises(ValueError) as error:
            self.process(scope="translation", translation_review=review)
        self.assertIn("A few minutes later...", str(error.exception))
        self.assertIn(f"script.rpy:{end}: At the harbor", str(error.exception))
        self.assertFalse((self.game / "translation").exists())

        review["strings"].update({"A few minutes later...": "几分钟后……", "At the harbor": "在港口"})
        result = self.process(scope="translation", translation_review=review)
        self.assertEqual(result["status"], "partial")
        self.assertFalse(result["validation"]["errors"])

    def test_translation_checkpoint_requires_separate_gallery_replay_text(self):
        for path in (self.original / "game/tl/schinese").glob("*.rpy"):
            path.unlink()
        game = self.original / "game"
        source = game / "script.rpy"
        with source.open("a", encoding="utf-8") as handle:
            handle.write('\nlabel replay_example:\n    show harbor arrival with dissolve\n'
                         '    "Welcome." id harbor_story\n    show later scene\n')
        (game / "gallery.rpy").write_text(
            'define replays = [\n'
            '    ["harbor arrival", "thumb", "harbor_replay", _("Harbor arrival"), [], [], []],\n'
            '    ["later scene", "later", "later_replay", _("Later scene"), [], [], []],\n]\n',
            encoding="utf-8",
        )
        (game / "gallery_replay.rpy").write_text(
            'label harbor_replay:\n    "Welcome." id harbor_gallery\n    menu:\n'
            '        "Wave back":\n            jump harbor_replay_end\n'
            'label harbor_replay_end:\n    "Until next time." id harbor_gallery_end\n'
            '    $ renpy.end_replay()\n'
            'label later_replay:\n    "Later." id harbor_later\n    $ renpy.end_replay()\n',
            encoding="utf-8",
        )
        _, fingerprint = inventory(self.entry)
        checkpoint = {"file": "script.rpy", "line": len(source.read_text(encoding="utf-8").splitlines()) - 1}
        review = {"sourceFingerprint": fingerprint, "lastReviewedSource": checkpoint,
                  "dialogue": [{"id": "harbor_story", "original": [[None, "Welcome."]], "translated": ["欢迎。"]}]}
        with self.assertRaisesRegex(ValueError, "Unreviewed gallery replay text") as error:
            self.process(scope="translation", translation_review=review)
        self.assertIn("Harbor arrival (gallery title)", str(error.exception))
        self.assertIn("Wave back (choice)", str(error.exception))
        self.assertIn("gallery_replay.rpy:2 (dialogue)", str(error.exception))
        self.assertIn("gallery_replay.rpy:7 (dialogue)", str(error.exception))
        self.assertNotIn("later_replay", str(error.exception))
        self.assertFalse((self.game / "translation").exists())

        review["strings"] = {"Harbor arrival": "抵达港口", "Wave back": "挥手回应"}
        review["dialogue"].extend([
            {"id": "harbor_gallery", "original": [[None, "Welcome."]], "translated": ["欢迎。"]},
            {"id": "harbor_gallery_end", "original": [[None, "Until next time."]], "translated": ["下次见。"]},
        ])
        result = self.process(scope="translation", translation_review=review)
        self.assertFalse(result["validation"]["errors"])

    def test_custom_translation_name_and_legacy_manifest(self):
        for path in (self.original / "game/tl/schinese").glob("*.rpy"):
            path.unlink()
        _, fingerprint = inventory(self.entry)
        review = {"sourceFingerprint": fingerprint, "strings": {"Answer the signal": "回应信号"}}
        config = self.workspace / "config.json"
        config.write_text('{"translationFilename":"../invalid.rpy"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "without directories"):
            self.process(scope="translation", translation_review=review)

        config.write_text('{"translationFilename":"custom_patch.rpy"}', encoding="utf-8")
        first = self.process(scope="translation", translation_review=review)
        self.assertFalse(first["validation"]["errors"])
        directory = self.game / "translation"
        manifest_path = directory / "patch-manifest.zh-cn.json"
        manifest = read_json(manifest_path)
        self.assertEqual(manifest["path"], "translation/game/tl/schinese/custom_patch.rpy")
        self.assertIn("`custom_patch.rpy`", (directory / "README.en.md").read_text(encoding="utf-8"))

        config.write_text('{"translationFilename":"changed_{language}.rpy"}', encoding="utf-8")
        rerun = self.process(scope="translation", translation_review=review)
        self.assertFalse(rerun["validation"]["errors"])
        self.assertEqual(read_json(manifest_path), manifest)
        self.assertFalse((directory / "game/tl/schinese/changed_schinese.rpy").exists())
        self.assertFalse(validate_outputs(self.game, "en", ("translation",), self.workspace)[0]["errors"])
        manifest_path.rename(directory / "patch-manifest.json")
        self.assertFalse(validate_outputs(self.game, "en", ("translation",), self.workspace)[0]["errors"])
        self.process("zh-TW", scope="translation")
        self.assertEqual(read_json(manifest_path), manifest)
        self.assertIn("zh-CN", read_json(self.game / "progress.json")["translation"])
        self.assertFalse((directory / "patch-manifest.zh-tw.json").exists())

    def test_translation_readme_refreshes_from_json_without_rebuilding_patch(self):
        for path in (self.original / "game/tl/schinese").glob("*.rpy"):
            path.unlink()
        _, fingerprint = inventory(self.entry)
        review = {"sourceFingerprint": fingerprint, "strings": {"Answer the signal": "回应信号"}}
        self.process("zh-CN", scope="translation", translation_review=review)
        directory = self.game / "translation"
        readme = directory / "README.zh-cn.md"
        before = readme.read_bytes()
        manifest = read_json(directory / "patch-manifest.zh-cn.json")
        script = self.game / manifest["path"]
        patch_before = script.read_bytes(), script.stat().st_mtime_ns
        (script.parent / "fonts.rpy").write_text("# font companion\n", encoding="utf-8")
        inputs = directory / "readme.zh-cn.json"
        inputs.write_text(json.dumps({
            "sourceFingerprint": fingerprint,
            "COMPANION_FILES": ["fonts.rpy"],
            "KNOWN_ISSUES": "Game-specific notes.",
        }), encoding="utf-8")
        result = self.process("zh-CN", scope="translation")
        self.assertFalse(result["validation"]["errors"])
        content = readme.read_text(encoding="utf-8")
        self.assertIn("GitHub Pages 公开补丁目录", content)
        self.assertIn("台词：0 /", content)
        self.assertIn("Game-specific notes.", content)
        self.assertEqual(content.count("`fonts.rpy`"), 2)
        self.assertEqual((script.read_bytes(), script.stat().st_mtime_ns), patch_before)
        self.assertEqual(next((self.game / "backups").glob("*/translation/README.zh-cn.md")).read_bytes(), before)
        self.process("zh-TW", scope="translation")
        traditional = (directory / "README.zh-tw.md").read_text(encoding="utf-8")
        self.assertIn("GitHub Pages 公開補丁目錄", traditional)
        self.assertNotIn("Game-specific notes.", traditional)

    def test_translation_review_resumes_legacy_files_and_saves_batches(self):
        for path in (self.original / "game/tl/schinese").glob("*.rpy"):
            path.unlink()
        _, fingerprint = inventory(self.entry)
        previous = {
            "sourceFingerprint": fingerprint,
            "strings": {"Answer the signal": "回应信号"},
            "characterVoices": {"keeper": {"displayName": "守塔人"}},
        }
        legacy = self.game / "context/translation-review.zh-cn.json"
        legacy.parent.mkdir()
        legacy.write_text(json.dumps(previous), encoding="utf-8")

        outcome = self.process(scope="translation")
        self.assertFalse(outcome["validation"]["errors"])
        review_path = self.game / "translation/review.zh-cn.json"
        saved = read_json(review_path)
        self.assertEqual(saved["schemaVersion"], "1.0.0")
        self.assertEqual(saved["strings"], previous["strings"])
        legacy_checkpoint = review_path.with_name("checkpoint.zh-cn.json")
        review_path.rename(legacy_checkpoint)

        submitted = {
            "sourceFingerprint": fingerprint,
            "strings": {"Leave the tower": "离开灯塔"},
            "characterVoices": {"signal": {"displayName": "信号员"}},
        }
        outcome = self.process(scope="translation", translation_review=submitted)
        self.assertFalse(outcome["validation"]["errors"])
        saved = read_json(review_path)
        self.assertEqual(saved["strings"], {**previous["strings"], **submitted["strings"]})
        self.assertEqual(saved["characterVoices"], {**previous["characterVoices"], **submitted["characterVoices"]})
        self.assertEqual(read_json(legacy), previous)
        self.assertEqual(read_json(legacy_checkpoint)["strings"], previous["strings"])
        backups = self.game / "backups"
        patch_backup = next(backups.glob("*/translation/game/tl/schinese/*.rpy"))
        snapshot = backups / patch_backup.relative_to(backups).parts[0]
        manifest = read_json(snapshot / "manifest.json")
        self.assertEqual((manifest["releaseVersion"], manifest["language"], manifest["workflow"]),
                         ("1.0", "zh-CN", "translation"))
        self.assertEqual(manifest["files"][patch_backup.relative_to(snapshot).as_posix()], digest(patch_backup))

    def test_update_invalidates_affected_sources(self):
        self.process()
        second = self.game / "original/Second"
        shutil.copytree(FIXTURE, second)
        (second / "game/options.rpy").write_text('define config.version = "2.0"\n', encoding="utf-8")
        self.entry = select(self.game, "2.0")
        result = self.process(scope="update")
        self.assertIn(result["status"], {"completed", "partial"}, result)
        self.assertIn("options.rpy", result["changes"]["changed"])
        self.assertIn("script.rpy", result["changes"]["unchanged"])
        self.assertEqual(read_json(self.game / "context/game-info.json")["gameVersion"], "2.0")
        analyzed = next((self.game / "backups").glob("*/context/script-analysis.json"))
        manifest = read_json(analyzed.parents[1] / "manifest.json")
        self.assertEqual((manifest["releaseVersion"], manifest["language"], manifest["workflow"]), ("1.0", None, "update"))
        report = next((self.game / "backups").glob("*/progress.md"))
        self.assertEqual(read_json(report.parent / "manifest.json")["releaseVersion"], "1.0")

    def test_backup_integrity_failure_aborts_analysis_replacement(self):
        self.process(scope="analysis")
        active = analysis_path(self.game)
        before = active.read_bytes()
        info = self.game / "context/game-info.json"
        previous_info = info.read_bytes()
        backup = backup_existing(active, self.game, workflow="analysis", release_version="1.0")
        backup.write_bytes(b"damaged backup")
        second = self.game / "original/Second"
        shutil.copytree(FIXTURE, second)
        (second / "game/options.rpy").write_text('define config.version = "2.0"\n', encoding="utf-8")
        self.entry = select(self.game, "2.0")
        with self.assertRaisesRegex(ValueError, "Backup integrity check failed"):
            self.process(scope="analysis")
        self.assertEqual(active.read_bytes(), before)
        self.assertEqual(info.read_bytes(), previous_info)

    def test_read_only_write_target(self):
        with self.assertRaisesRegex(ValueError, "Read-only"):
            safe_target(self.original / "new.rpy", self.game)

    def test_patch_uses_verified_compiled_dialogue_id(self):
        (self.original / "game/tl/schinese/story.rpy").unlink()
        source = self.original / "game/script.rpy"
        original = 'The light is fading.'
        with source.open("a", encoding="utf-8") as handle:
            handle.write(f'\nlabel light:\n    "{original}" with dissolve\n    "{original}"with Dissolve (.75)\n')
            handle.write('    menu:\n        keeper "Stay?"\n        "Yes":\n            pass\n')
            handle.write(r'    keeper "Try  the \“metric\” system: 90\%." with dissolve' + '\n')
            handle.write('    keeper "Together." (multiple=2) with dissolve\n')
            handle.write('    "At once." (multiple=2)\n')
            handle.write("    keeper \"*Nods* Qué bien.\" (what_style='foreign') with dissolve\n")
        lines = source.read_text(encoding="utf-8").splitlines()
        renpy = types.ModuleType("renpy")
        ast = types.ModuleType("renpy.ast")
        parameter = types.ModuleType("renpy.parameter")
        ast.PyExpr = type("PyExpr", (str,), {"__module__": ast.__name__})
        parameter.ArgumentInfo = type("ArgumentInfo", (), {"__module__": parameter.__name__})
        menu_line = lines.index('        keeper "Stay?"') + 1
        first_line = lines.index(f'    "{original}" with dissolve') + 1
        fields = ("filename", "linenumber", "identifier", "language", "who", "what", "interact", "with_", "arguments")
        ast.TranslateSay = type("TranslateSay", (), {"__module__": ast.__name__, "__slots__": fields})
        renpy.ast = ast
        records = []
        for line, speaker, what, interact, transition in (
            (first_line, None, original, True, "dissolve"),
            (first_line + 1, None, original, True, "Dissolve (.75)"),
            (menu_line, "keeper", "Stay?", False, None),
            (len(lines) - 3, "keeper", "Try the “metric” system: 90%%.", True, "dissolve"),
            (len(lines) - 2, "keeper", "Together.", True, "dissolve"),
            (len(lines) - 1, None, "At once.", True, None),
            (len(lines), "keeper", "*Nods* Qué bien.", True, "dissolve"),
        ):
            node = ast.TranslateSay()
            node.with_ = transition
            node.filename, node.linenumber = "game/script.rpy", line
            node.identifier, node.language = f"light_{line}", None
            node.who, node.what, node.interact = speaker, what, interact
            if line >= len(lines) - 2:
                node.arguments = parameter.ArgumentInfo()
                argument = ("what_style", "'foreign'") if line == len(lines) else ("multiple", "2")
                node.arguments.arguments = [(argument[0], ast.PyExpr(argument[1]))]
            records.append(node)
        with patch.dict(sys.modules, {"renpy": renpy, "renpy.ast": ast, "renpy.parameter": parameter}):
            payload = zlib.compress(pickle.dumps(({}, records), protocol=4))
        header = HEADER + struct.pack("<IIIIII", 2, len(HEADER) + 24, len(payload), 0, 0, 0)
        source.with_suffix(".rpyc").write_bytes(header + payload + hashlib.md5(source.read_bytes()).digest())

        self.process(scope="analysis")
        evidence = read_json(analysis_path(self.game))
        self.assertEqual([unit["compiledId"] for unit in evidence["scripts"]["script.rpy"]["dialogue"][-7:]],
                         [node.identifier for node in records])
        rows = [
            {"id": records[1].identifier, "original": [[None, original]], "translated": ["光线渐渐暗了。"]},
            {"id": records[2].identifier, "original": [["keeper", "Stay?"]], "translated": ["留下吗？"]},
            {"id": records[3].identifier, "original": [["keeper", "Try the “metric” system: 90%%."]], "translated": ["试试公制，90%%。"]},
            {"id": records[4].identifier, "original": [["keeper", "Together."]], "translated": ["一起。"]},
            {"id": records[5].identifier, "original": [[None, "At once."]], "translated": ["马上。"]},
            {"id": records[6].identifier, "original": [["keeper", "*Nods* Qué bien."]],
             "translated": ["（点头）Qué bien."]},
        ]
        review = {"sourceFingerprint": evidence["sourceFingerprint"], "dialogue": rows}
        patch_result = self.process(scope="translation", translation_review=review)
        self.assertEqual(patch_result["validation"]["status"], "WARNING")
        manifest = read_json(self.game / "translation/patch-manifest.zh-cn.json")
        self.assertEqual(manifest["dialogue"], rows)
        output = (self.game / manifest["path"]).read_text(encoding="utf-8")
        self.assertIn('    "光线渐渐暗了。" with Dissolve (.75)', output)
        self.assertIn('    keeper "留下吗？" nointeract', output)
        self.assertIn('    keeper "试试公制，90%%。" with dissolve', output)
        self.assertIn('    keeper "一起。" (multiple=2) with dissolve', output)
        self.assertIn('    "马上。" (multiple=2)', output)
        self.assertIn('    keeper "（点头）Qué bien." (what_style="foreign") with dissolve', output)

        with source.open("a", encoding="utf-8") as handle:
            handle.write("# Changed readable source\n")
        self.process(scope="analysis")
        evidence = read_json(analysis_path(self.game))
        self.assertEqual(evidence["dialogueIdRecovery"]["matched"], 0)
        self.assertIn("checksum", evidence["dialogueIdRecovery"]["unavailable"]["script.rpy"])
        review["sourceFingerprint"] = evidence["sourceFingerprint"]
        with self.assertRaisesRegex(ValueError, "Cannot verify dialogue translation ID"):
            self.process(scope="translation", translation_review=review)


    def test_analysis_reuses_evidence_without_documentation(self):
        result = self.process(scope="analysis")
        self.assertEqual(result["validation"]["status"], "PASS")
        context = self.game / "context"
        progress_path = self.game / "progress.json"
        progress = read_json(progress_path)
        progress["analysis"]["writeups"] = {"en": "partial"}
        progress_path.write_text(json.dumps(progress), encoding="utf-8")
        evidence_path = analysis_path(self.game)
        before = evidence_path.read_bytes()

        result = validate_outputs(self.game, "en", ("analysis",), self.workspace)
        self.assertEqual(result[0]["status"], "PASS")
        self.assertEqual(self.process(scope="analysis")["status"], "reused")
        self.assertEqual(evidence_path.read_bytes(), before)
        self.assertEqual(read_json(progress_path)["analysis"]["status"], "completed")
        self.assertNotIn("writeups", read_json(progress_path)["analysis"])
        self.assertEqual(list(context.glob("*.md")), [])
        self.assertTrue((self.game / "validation.md").is_file())
        # Analysis must remain independent of translation target languages and not create target glossaries.
        self.assertFalse((context / "glossary.en.json").exists())
        self.assertFalse((context / "glossary.zh-cn.json").exists())
        self.assertFalse((context / "glossary.zh-tw.json").exists())
        self.process("zh-TW", scope="analysis")
        self.assertEqual(evidence_path.read_bytes(), before)


    def test_analysis_rebuilds_version_24_caches_after_renpy_84_parser_fix(self):
        source = self.original / "game/percent.rpy"
        source_text = 'label percent:\n' + r'    "Meter: 90\%\, paid \$50."' + '\n'
        source.write_text(source_text, encoding="utf-8")
        corrected = "Meter: 90%%, paid $50."
        stale = r"Meter: 90%%\, paid \$50."
        compiled_id = "percent_12345678"
        magic = b"_2025-07-06"
        engine = self.original / "renpy/script.py"
        engine.parent.mkdir()
        engine.write_text(f"RPYC_MAGIC = {magic!r}\n", encoding="utf-8")

        ast = types.ModuleType("renpy.ast")
        ast.TranslateSay = type("TranslateSay", (), {"__module__": ast.__name__})
        node = ast.TranslateSay()
        node.filename, node.linenumber = "game/percent.rpy", 2
        node.identifier, node.what = compiled_id, corrected
        with patch.dict(sys.modules, {"renpy": types.ModuleType("renpy"), "renpy.ast": ast}):
            sys.modules["renpy"].ast = ast
            payload = zlib.compress(pickle.dumps(({}, [node]), protocol=4))
        header = HEADER + struct.pack("<IIIIII", 2, len(HEADER) + 24, len(payload), 0, 0, 0)
        source.with_suffix(".rpyc").write_bytes(
            header + payload + hashlib.md5(source.read_bytes() + magic).digest())

        def parse_stale_source(name, text):
            parsed = parse_source(name, text)
            if name == source.name:
                parsed["dialogue"][0]["text"] = stale
            return parsed

        with patch("scripts.analysis.ANALYSIS_CACHE_VERSION", 24), patch(
                "scripts.analysis.parse_source", side_effect=parse_stale_source):
            self.process(scope="analysis")

        evidence_path = analysis_path(self.game)
        old_evidence = read_json(evidence_path)
        old_dialogue = old_evidence["scripts"][source.name]["dialogue"][0]
        self.assertEqual(old_evidence["formatVersion"], 24)
        self.assertEqual(old_dialogue["text"], stale)
        self.assertNotIn("compiledId", old_dialogue)
        cache_dir = self.game / "context/analysis-cache"
        old_batch = cache_dir / f"{stable_id(24, source.name, source_text)}.json"
        self.assertEqual(read_json(old_batch)["dialogue"][0]["text"], stale)

        self.assertEqual(self.process(scope="analysis")["status"], "completed")
        evidence = read_json(evidence_path)
        dialogue = evidence["scripts"][source.name]["dialogue"][0]
        self.assertEqual(evidence["formatVersion"], ANALYSIS_CACHE_VERSION)
        self.assertEqual(evidence["sourceFingerprint"], old_evidence["sourceFingerprint"])
        self.assertEqual(evidence["inventory"], old_evidence["inventory"])
        self.assertEqual(dialogue["text"], corrected)
        self.assertEqual(dialogue["compiledId"], compiled_id)
        fresh_batch = cache_dir / f"{stable_id(ANALYSIS_CACHE_VERSION, source.name, source_text)}.json"
        self.assertEqual(read_json(fresh_batch)["dialogue"][0]["text"], corrected)

        with patch("scripts.analysis.readable_sources", side_effect=AssertionError("re-extracted sources")):
            self.assertEqual(self.process(scope="analysis")["status"], "reused")
        self.assertEqual(read_json(evidence_path), evidence)

    def test_analysis_prunes_stale_source_snapshots(self):
        source = self.original / "game/tl/schinese/story.rpy"
        snapshots = self.game / "context/extracted-scripts"
        translated = snapshots / "tl/schinese/story.rpy"
        self.process(scope="analysis")
        self.assertTrue(translated.is_file())

        source.unlink()
        self.assertEqual(self.process(scope="analysis")["status"], "completed")
        self.assertFalse(translated.exists())

        translated.write_text("# Old snapshot", encoding="utf-8")
        self.assertEqual(self.process(scope="analysis")["status"], "reused")
        self.assertFalse(translated.exists())
        evidence = read_json(analysis_path(self.game))
        self.assertEqual({path.relative_to(snapshots).as_posix() for path in snapshots.rglob("*.rpy")},
                         set(evidence["lineCounts"]))

    def test_analysis_leaves_translation_artifacts_alone(self):
        source = self.original / "game/tl/schinese/story.rpy"
        source.unlink()
        self.assertEqual(self.process(scope="analysis")["status"], "completed")
        self.assertFalse((self.game / "translation").exists())
        self.assertFalse((self.game / "walkthrough").exists())
        _, fingerprint = inventory(self.entry)
        self.process(scope="translation", translation_review={
            "sourceFingerprint": fingerprint, "strings": {"Answer the signal": "回应信号"},
        })
        translation = self.game / "translation"
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in translation.rglob("*") if p.is_file()}
        self.assertTrue(any(p.suffix == ".rpy" for p in before))
        self.assertEqual(self.process(scope="analysis")["status"], "reused")
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns)
                                  for p in translation.rglob("*") if p.is_file()})
        self.assertFalse((self.game / "walkthrough").exists())

    def test_generate_ignores_legacy_authored_runtime_source(self):

        directory = self.game / "translation"
        directory.mkdir()
        source = directory / "runtime.zh-cn.rpy"
        source.write_text("# Legacy companion source\n", encoding="utf-8")
        manifest_path = directory / "patch-manifest.zh-cn.json"

        (self.original / "game/tl/schinese/story.rpy").unlink()
        _, fingerprint = inventory(self.entry)
        self.process(scope="translation", translation_review={
            "sourceFingerprint": fingerprint, "strings": {"Answer the signal": "回应信号"},
        })
        manifest = read_json(manifest_path)
        patch_file = self.game / manifest["path"]
        name = f"{patch_file.stem}_runtime.rpy"
        self.assertNotIn(name, manifest["companions"])
        self.assertFalse(patch_file.with_name(name).exists())
        with ZipFile(self.game / manifest["zipPath"]) as archive:
            self.assertNotIn(f"game/tl/schinese/{name}", archive.namelist())
            self.assertNotIn(name, archive.read("README.md").decode())

    def test_generate_accepts_recovered_fallback_label_as_regular_string(self):
        original = self.original / "game"
        (original / "tl/schinese/story.rpy").unlink()
        (original / "hud.rpy").write_text(
            'screen notice(message):\n'
            '    text "{size=25}" + message + "{/size}"\n'
            'init python:\n'
            '    def show_stat(key):\n'
            '        if key == "Losses":\n'
            '            label = __("Lost matches")\n'
            '        else:\n'
            '            label = key\n'
            '        renpy.show_screen("notice", label)\n',
            encoding="utf-8",
        )
        (original / "stats.rpy").write_text(
            'label stats:\n'
            '    $ show_stat("Wins")\n'
            '    show screen notice(__("Rank changed"))\n'
            '    show screen notice("{b}[hero] advanced{/b}\\nLevel: 2/5") with Dissolve(0.2)\n'
            '    return\n',
            encoding="utf-8",
        )
        _, fingerprint = inventory(self.entry)
        popup = "{b}[hero] advanced{/b}\nLevel: 2/5"
        translated_popup = "{b}[hero]已晋级{/b}\n等级：2/5"
        self.process(scope="translation", translation_review={
            "sourceFingerprint": fingerprint, "strings": {"Wins": "胜场", popup: translated_popup},
        })
        evidence = read_json(analysis_path(self.game))
        self.assertIn("Wins", evidence["scripts"]["stats.rpy"]["strings"])
        self.assertIn(popup, evidence["scripts"]["stats.rpy"]["strings"])
        manifest = read_json(self.game / "translation/patch-manifest.zh-cn.json")
        self.assertEqual(manifest["strings"]["Wins"], "胜场")
        self.assertEqual(manifest["strings"][popup], translated_popup)
        patch = self.game / manifest["path"]
        companion = patch.with_name(f"{patch.stem}_fonts.rpy").read_text(encoding="utf-8")
        self.assertIn(f"_ws_screen_label_rules = {{'notice': [(0, '', {('Wins', popup)!r})]}}", companion)
        self.assertIn('old "Wins"\n    new "胜场"', (self.game / manifest["path"]).read_text(encoding="utf-8"))

    def test_generate_localizes_extracted_replay_name_defaults(self):
        import textwrap

        original = self.original / "game"
        (original / "tl/schinese/story.rpy").unlink()
        (original / "defaults.rpy").write_text(
            'default persistent.hero_name = "Mark"\n'
            'default persistent.friend_name = __("Mila")\n'
            'default persistent.replay_title = "Master"\n'
            'default persistent.user_name = "Mila"\n',
            encoding="utf-8",
            newline="\r\n",
        )
        (original / "gallery.rpy").write_text(
            'screen gallery():\n'
            '    textbutton "Replay" action Replay(\n'
            '        "sample", scope={"hero": Character(persistent.hero_name),\n'
            '                         "friend": Character(name=persistent.friend_name),\n'
            '                         "nickname": persistent.replay_title, "user": persistent.user_name})\n'
            '    input value VariableInputValue("persistent.replay_title")\n'
            '    text "[persistent.friend_name] replay"\n'
            'label story:\n'
            '    $ nickname = __("Title prefix ") + hero_name\n'
            '    if nickname == "Daddy":\n'
            '        return\n',
            encoding="utf-8",
        )
        _, fingerprint = inventory(self.entry)
        self.process(scope="translation", translation_review={
            "sourceFingerprint": fingerprint, "strings": {"Mark": "马克", "Mila": "米拉", "Master": "主人", "Daddy": "爸爸"},
        })
        evidence = read_json(analysis_path(self.game))
        self.assertEqual(evidence["scripts"]["defaults.rpy"]["strings"], ["Daddy", "Mark", "Master", "Mila"])
        manifest = read_json(self.game / "translation/patch-manifest.zh-cn.json")
        self.assertEqual(manifest["strings"]["Mark"], "马克")
        self.assertEqual(manifest["strings"]["Mila"], "米拉")
        patch_path = self.game / manifest["path"]
        companion = patch_path.with_name(f"{patch_path.stem}_fonts.rpy").read_text(encoding="utf-8")
        code = re.split(r"\n(?=\S)", companion.split("init 999 python:\n", 1)[1], maxsplit=1)[0]
        prefs = types.SimpleNamespace(language="schinese")
        substitutions = types.SimpleNamespace(interpolate=lambda text, scope: text)
        config = types.SimpleNamespace(font_name_map={}, always_shown_screens=[], replace_text=None, custom_text_tags={})
        values = types.SimpleNamespace(hero_name="Mark", friend_name="Mila", replay_title="Daddy", user_name="Mila")
        input_value = type("Input", (), {"get_text": lambda self: "", "set_text": lambda self, value: None})
        exec(textwrap.dedent(code), {
            "renpy": types.SimpleNamespace(substitutions=substitutions, translate_string=lambda value, lang: value,
                                            call_replay=lambda label, scope: scope),
            "_preferences": prefs,
            "config": config,
            "persistent": values,
            "VariableInputValue": input_value,
            "FontGroup": lambda: types.SimpleNamespace(add=lambda *args: None),
        })
        scope = {"persistent": values}
        gallery = "[persistent.hero_name] / {b}[persistent.friend_name]{/b} / [persistent.user_name]"
        self.assertEqual(substitutions.interpolate(gallery, scope),
                         "[persistent.hero_name!t] / {b}[persistent.friend_name!t]{/b} / [persistent.user_name]")
        self.assertEqual(substitutions.interpolate("[[persistent.friend_name]", scope), "[[persistent.friend_name]")
        self.assertEqual(substitutions.interpolate("[persistent.replay_title]", scope), "[persistent.replay_title!t]")
        self.assertEqual(values.replay_title, "Daddy")
        self.assertEqual(values.friend_name, "Mila")
        values.friend_name = "Custom"
        self.assertEqual(substitutions.interpolate("[persistent.friend_name]", scope), "[persistent.friend_name]")
        prefs.language = None
        self.assertEqual(substitutions.interpolate(gallery, scope), gallery)

    def test_downstream_workflows_reuse_current_analysis(self):
        self.process(scope="analysis")
        context = self.game / "context"
        paths = [analysis_path(self.game), context / "game-info.json"]
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in paths}
        analysis_before = read_json(self.game / "progress.json")["analysis"]
        with patch("scripts.analysis.readable_sources", side_effect=AssertionError("re-extracted sources")), patch(
                "scripts.analysis.detect", side_effect=AssertionError("redetected localization")):
            result = self.process(scope="translation")
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["selectedMode"], "export")
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in paths})
        self.assertEqual(read_json(self.game / "progress.json")["analysis"], analysis_before)
        self.assertTrue((self.game / "translation/zh-cn.zip").is_file())

    def test_downstream_reuses_analysis_with_reported_source_gaps(self):
        (self.original / "game/opaque.rpyc").write_bytes(b"unsupported fixture")
        self.assertEqual(self.process(scope="analysis")["status"], "partial")
        with patch("scripts.analysis.readable_sources", side_effect=AssertionError("re-extracted sources")):
            result = self.process(scope="translation")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["selectedMode"], "export")
        self.assertEqual(read_json(self.game / "progress.json")["analysis"]["status"], "in-progress")

    def test_downstream_repairs_missing_stale_and_interrupted_analysis(self):
        context = self.game / "context"
        self.assertEqual(self.process(scope="translation")["status"], "completed")
        progress = self.game / "progress.json"
        incomplete = read_json(progress)
        incomplete["analysis"] = {}
        progress.write_text(json.dumps(incomplete), encoding="utf-8")
        with patch("scripts.analysis.readable_sources", side_effect=AssertionError("re-extracted sources")):
            self.process(scope="translation")
        incomplete = read_json(progress)
        incomplete["analysis"]["units"].clear()
        progress.write_text(json.dumps(incomplete), encoding="utf-8")
        with patch("scripts.analysis.readable_sources", side_effect=AssertionError("re-extracted sources")):
            self.process(scope="translation")
        self.assertEqual(len(read_json(progress)["analysis"]["units"]), len(inventory(self.entry)[0]))

        analysis = analysis_path(self.game)
        stale = read_json(analysis)
        stale["formatVersion"] -= 1
        analysis.write_text(json.dumps(stale), encoding="utf-8")
        self.process(scope="translation")
        self.assertGreater(read_json(analysis)["formatVersion"], stale["formatVersion"])

        source = self.original / "game/script.rpy"
        with source.open("a", encoding="utf-8") as stream:
            stream.write("\n# Changed source\n")
        snapshot = context / "extracted-scripts/script.rpy"
        marker = context / ".analysis-pending"
        with patch("scripts.analysis.recover_dialogue_ids", side_effect=RuntimeError("interrupted")):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                self.process(scope="translation")
        self.assertTrue(marker.exists())
        snapshot.unlink()
        self.process(scope="translation")
        self.assertFalse(marker.exists())
        _, fingerprint = inventory(self.entry)
        self.assertEqual(read_json(analysis)["sourceFingerprint"], fingerprint)
        self.assertTrue(snapshot.read_text(encoding="utf-8").endswith("# Changed source\n"))

    def test_compiled_script_with_trusted_export(self):
        original = self.original / "game/script.rpy"
        exported = self.game / "context/source-exports/v1"
        exported.mkdir(parents=True)
        shutil.copy2(original, exported / "script.rpy")
        original.unlink()
        compiled = original.with_suffix(".rpyc")
        compiled.write_bytes(b"synthetic compiled script placeholder")
        options = arguments(["analysis", self.game.name, "--source-export", "context/source-exports/v1"])
        result = run(options, self.workspace)
        self.assertNotEqual(result["status"], "failed", result)
        evidence = read_json(analysis_path(self.game))
        self.assertIn("script.rpy", evidence["scripts"])
        self.assertTrue(any(edge["target"] == "dawn" and edge["destination"] for edge in evidence["controlFlow"]))
        self.assertEqual(compiled.read_bytes(), b"synthetic compiled script placeholder")
        self.assertNotEqual(validate_outputs(self.game, "en", ("analysis",), self.workspace)[0]["status"], "FAIL")

    def _build_rpyc2_fixture(self):
        renpy = types.ModuleType("renpy")
        ast = types.ModuleType("renpy.ast")
        ast.PyExpr = type("PyExpr", (str,), {"__module__": ast.__name__})
        ast.PyCode = type("PyCode", (), {
            "__module__": ast.__name__,
            "__getstate__": lambda self: (1, self._source, ("game/compiled_only.rpy", 1), "exec"),
        })
        ast.Init = type("Init", (), {"__module__": ast.__name__})
        ast.Python = type("Python", (), {"__module__": ast.__name__})
        ast.Label = type("Label", (), {"__module__": ast.__name__})
        ast.Say = type("Say", (), {"__module__": ast.__name__})
        ast.Menu = type("Menu", (), {"__module__": ast.__name__})
        ast.If = type("If", (), {"__module__": ast.__name__})
        ast.Jump = type("Jump", (), {"__module__": ast.__name__})
        ast.Return = type("Return", (), {"__module__": ast.__name__})
        renpy.ast = ast

        py_code = ast.PyCode()
        py_code._source = "flag = True\n"
        py_node = ast.Python()
        py_node.code = py_code
        init_node = ast.Init()
        init_node.priority = -1
        init_node.block = [py_node]

        say_node = ast.Say()
        say_node.who = "keeper"
        say_node.what = "Welcome to the tower."
        say_node.interact = True

        jump_node = ast.Jump()
        jump_node.target = "dawn"
        jump_node.expression = False

        menu_node = ast.Menu()
        menu_node.items = [
            ("Choose a path", None, None),
            ("Enter", ast.PyExpr("flag"), [jump_node]),
        ]
        menu_node.item_arguments = [None, None]

        if_node = ast.If()
        if_node.entries = [
            (ast.PyExpr("flag"), [say_node]),
            (ast.PyExpr("True"), [menu_node]),
        ]

        label_node = ast.Label()
        label_node.name = "compiled_scene"
        label_node.block = [if_node, menu_node]

        eof_return = ast.Return()
        eof_return.expression = None

        with patch.dict(sys.modules, {"renpy": renpy, "renpy.ast": ast}):
            payload = zlib.compress(pickle.dumps(({"version": 5003000}, [init_node, label_node, eof_return]), protocol=4))
        header = HEADER + struct.pack("<IIIIII", 1, len(HEADER) + 24, len(payload), 0, 0, 0)
        return header + payload

    def test_decompile_compiled_only_rpyc_automatically(self):
        compiled = self.original / "game/compiled_only.rpyc"
        blob = self._build_rpyc2_fixture()
        compiled.write_bytes(blob)
        result = self.process(scope="analysis")
        self.assertEqual(result["status"], "completed", result)
        evidence = read_json(analysis_path(self.game))
        self.assertEqual(evidence["limitations"], [])
        self.assertIn("compiled_only.rpy", evidence["scripts"])
        dialogue = [row["text"] for row in evidence["scripts"]["compiled_only.rpy"]["dialogue"]]
        self.assertIn("Welcome to the tower.", dialogue)
        choices = [opt["original"] for c in evidence["scripts"]["compiled_only.rpy"]["choices"] for opt in c["options"]]
        self.assertIn("Enter", choices)
        self.assertEqual(compiled.read_bytes(), blob)

    def test_decompile_cli_command(self):
        compiled = self.original / "game/compiled_only.rpyc"
        compiled.write_bytes(self._build_rpyc2_fixture())
        broken = self.original / "game/broken.rpyc"
        broken.write_bytes(b"not a valid rpyc")
        result = run(arguments(["decompile", self.game.name]), self.workspace)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["decompiled"], ["compiled_only.rpy"])
        self.assertIn("broken.rpy", result["failed"])
        exported = self.game / result["output"] / "compiled_only.rpy"
        self.assertTrue(exported.is_file())
        content = exported.read_text(encoding="utf-8")
        self.assertIn("init -1 python:", content)
        self.assertIn('keeper "Welcome to the tower."', content)
        self.assertIn('"Enter" if flag:', content)

    def test_decompile_rejects_unsafe_pickle_opcode(self):
        from scripts.decompile import decompile_rpyc
        # Protocol 0 'c' (GLOBAL) + 'R' (REDUCE) is allowed only for inert objects,
        # while 'i' (INST) is outside AST_OPS and must be rejected.
        bad_payload = zlib.compress(b"(i__main__\nEvil\n.")
        bad_rpyc = HEADER + struct.pack("<IIIIII", 1, len(HEADER) + 24, len(bad_payload), 0, 0, 0) + bad_payload
        with self.assertRaisesRegex(ValueError, "Unsupported compiled script opcode"):
            decompile_rpyc(bad_rpyc)

    def test_translation_bundles_cjk_font_companion_when_missing(self):
        shutil.rmtree(self.original / "game/tl")
        (self.original / "game/gui.rpy").write_text(
            'define gui.interface_text_font = "Russian.otf"\n'
            'define gui.menu_label = _("Open Menu")\n'
            'define Thoughts = Character(_("Thoughts"))\n'
            'define comments = [\n'
            '    [__("Is this prerecorded?", "Nope.")],\n'
            ']\n'
            'label state_check:\n'
            '    $ StreamMode = __("Chat")\n'
            '    if StreamMode != "Chat":\n'
            '        pass\n'
            'screen banner():\n'
            '    text "{size=+10}Goal Reached! - " + goal_name\n',
            encoding="utf-8",
        )
        font_asset = self.workspace / "assets/fonts/NotoSansSC-Regular.otf"
        font_asset.parent.mkdir(parents=True, exist_ok=True)
        font_asset.write_bytes(b"synthetic-otf-bytes")
        _, fingerprint = inventory(self.entry)
        review = {
            "schemaVersion": "1.0.0",
            "sourceFingerprint": fingerprint,
            "strings": {"Open Menu": "打开菜单", "Is this prerecorded?": "这是录播吗？", "Chat": "公屏", "Goal Reached! - ": "目标达成！ - "},
            "dialogue": [],
        }
        result = self.process(language="zh-CN", scope="translation", translation_review=review)
        self.assertEqual(result["status"], "partial", result)
        self.assertTrue(any("StreamMode = __(...)" in w for w in result["validation"]["warnings"]), result["validation"])
        tl_dir = self.game / "translation/game/tl/schinese"
        bundled_font = tl_dir / "NotoSansSC-Regular.otf"
        manifest = read_json(self.game / "translation/patch-manifest.zh-cn.json")
        patch_stem = Path(manifest["path"]).stem
        font_script = tl_dir / f"{patch_stem}_fonts.rpy"
        self.assertTrue(bundled_font.is_file())
        self.assertEqual(bundled_font.read_bytes(), b"synthetic-otf-bytes")
        self.assertTrue(font_script.is_file())
        script_text = font_script.read_text(encoding="utf-8")
        self.assertIn("tl/schinese/NotoSansSC-Regular.otf", script_text)
        self.assertIn('"Russian.otf"', script_text)
        self.assertIn('"DejaVuSans.ttf"', script_text)
        self.assertIn("translate schinese python:", script_text)
        self.assertIn("translate None python:", script_text)
        self.assertIn("_ws_active.add(_ws_cjk_font, 0x0020, 0x007e)", script_text)
        self.assertIn("config.font_name_map.update(_ws_cjk_groups_active)", script_text)
        self.assertIn("config.font_name_map.update(_ws_cjk_groups_fallback)", script_text)
        self.assertNotIn("del config.font_name_map", script_text)
        self.assertIn('_ws_char.what_prefix = "（"', script_text)
        self.assertIn('for _ws_list_name in ("comments",):', script_text)
        self.assertIn('renpy.translate_string(_ws_orig, "schinese")', script_text)
        self.assertIn('_ws_prefix_keys = ("Goal Reached! - ",)', script_text)
        self.assertIn('config.replace_text = _ws_replace_text', script_text)
        self.assertIn('config.custom_text_tags[_ws_tag_name] = _ws_wrap_tag()', script_text)
        self.assertIn('old "Are you sure you want to quit?"', script_text)
        self.assertIn('new "确定要退出游戏吗？"', script_text)
        self.assertIn("screen _ws_language_switcher():", script_text)
        self.assertIn('action Language("schinese")', script_text)
        readme = (self.game / "translation/README.zh-cn.md").read_text(encoding="utf-8")
        self.assertIn(font_script.name, readme)
        self.assertIn("NotoSansSC-Regular.otf", readme)

    def test_parse_source_extracts_bare_screen_textbuttons_and_labels(self):
        parsed = parse_source("screens.rpy", (
            'screen navigation():\n'
            '    textbutton "Scene gallery" action Show("SceneGallery")\n'
            '    textbutton "New game":\n'
            '        action Start()\n'
            '    label ("Dialogue box opacity")\n'
        ))
        self.assertTrue({"Scene gallery", "New game", "Dialogue box opacity"} <= set(parsed["strings"]))

    def test_parse_source_supports_quoted_speaker_and_escaped_space(self):
        parsed = parse_source("intro.rpy", (
            'label Intro:\n'
            '    "{color=#b1eb34}Mrs Mercer{/color}" "0\\%\\ interest."\n'
        ))
        self.assertEqual(len(parsed["dialogue"]), 1)
        self.assertEqual(parsed["dialogue"][0]["speaker"], '"{color=#b1eb34}Mrs Mercer{/color}"')
        self.assertEqual(parsed["dialogue"][0]["text"], "0%% interest.")
        self.assertIn("{color=#b1eb34}Mrs Mercer{/color}", parsed["strings"])

    def test_handoff_and_glossary_punctuation_lint(self):
        shutil.rmtree(self.original / "game/tl")
        (self.original / "game/scene2.rpy").write_text(
            'label harbor_check:\n'
            '    keeper "Welcome to Moon Harbor." id harbor_welcome\n'
            '    keeper "Stay alert at Moon Harbor..." id harbor_alert\n',
            encoding="utf-8",
        )
        self.process(language="zh-CN", scope="analysis")
        _, fingerprint = inventory(self.entry)
        info = read_json(self.game / "context/game-info.json")
        glossary = template("glossary", self.workspace)
        glossary.update(gameId=info["gameId"], gameVersion=info["gameVersion"], language="zh-CN", entries=[])
        glossary["entries"].append({
            "id": "term-harbor",
            "category": "location",
            "original": "Moon Harbor",
            "preferredTranslation": "月港",
            "alternatives": [],
            "preserveOriginal": False,
            "translationSource": "reviewed",
            "notes": "",
            "status": "approved",
            "sources": [{"file": "scene2.rpy", "line": 2, "label": "harbor_check"}],
        })
        (self.game / "context/glossary.zh-cn.json").write_text(json.dumps(glossary, ensure_ascii=False, indent=2), encoding="utf-8")
        review = {
            "schemaVersion": "1.0.0",
            "sourceFingerprint": fingerprint,
            "characterVoices": {"keeper": {"displayName": "守望者", "voiceNotes": "沉稳"}},
            "strings": {},
            "dialogue": [{
                "id": "harbor_welcome",
                "original": [["keeper", "Welcome to Moon Harbor."]],
                "translated": ["欢迎来到月亮港..."],
            }],
        }
        self.process(language="zh-CN", scope="translation", translation_review=review)
        validation = validate_outputs(self.game, "zh-CN", ("translation",), self.workspace)[0]
        self.assertEqual(validation["status"], "WARNING")
        self.assertTrue(any("ASCII '...'" in w for w in validation["warnings"]), validation["warnings"])
        self.assertTrue(any("Moon Harbor" in w for w in validation["warnings"]), validation["warnings"])

        pack = run(arguments(["handoff", self.game.name, "--file", "scene2.rpy", "--start", "1", "--end", "10"]), self.workspace)
        self.assertEqual(pack["file"], "scene2.rpy")
        self.assertEqual([item["id"] for item in pack["uncoveredDialogue"]], ["harbor_alert"])
        self.assertEqual(pack["glossary"][0]["preferredTranslation"], "月港")
        self.assertIn("keeper", pack["characterVoices"])
        self.assertEqual(len(pack["speakerExamples"]["keeper"]), 1)

    def test_per_game_cli_lock_releases(self):
        with game_lock(self.game):
            with self.assertRaisesRegex(ValueError, "Another operation"):
                run(arguments(["analysis", self.game.name]), self.workspace)
        self.assertNotEqual(run(arguments(["analysis", self.game.name]), self.workspace)["status"], "failed")


class SharedTests(unittest.TestCase):

    def test_normalize_chinese_thought_cues(self):
        self.assertEqual(normalize_thought("*Sighs* (Time to go.)", "*叹气* (该走了。)"),
                         "*叹气* （该走了。）")
        self.assertEqual(normalize_thought("(Think, [name].)", "{i}(好好想想，[name]。){/i}"),
                         "{i}（好好想想，[name]。）{/i}")
        self.assertEqual(normalize_thought("(That's a thought.)", "（这是一个想法。）"), "（这是一个想法。）")
        self.assertEqual(normalize_thought("Use the item (optional).", "使用道具 (可选)。"), "使用道具 (可选)。")
        self.assertEqual(normalize_thought("(I should go.)", "我该走了。"), "我该走了。")

    def test_templates_and_schemas(self):
        directory = ROOT / "templates/data"
        self.assertEqual({path.relative_to(directory).as_posix() for path in directory.rglob("*.json")},
                         {f"{name}.example.json" for name in ARTIFACT_PATHS.values()})
        schemas = ROOT / "schemas"
        self.assertEqual({path.relative_to(schemas).as_posix() for path in schemas.rglob("*.schema.json")},
                         {f"{name}.schema.json" for name in ARTIFACT_PATHS.values()})
        self.assertFalse((ROOT / "examples").exists())
        self.assertTrue((FIXTURE / "game/tl/schinese/story.rpy").is_file())
        for schema in ARTIFACT_PATHS:
            validate_json(schema, template(schema))

    def test_documented_example_links_resolve(self):
        documents = list(ROOT.glob("README*.md"))
        documents.extend((ROOT / ".agents/skills").glob("*/SKILL.md"))
        references = set()
        for document in documents:
            references.update(re.findall(r"templates/data/[a-z0-9_./-]+\.json", document.read_text(encoding="utf-8")))
        self.assertIn("templates/data/translation/review.example.json", references)
        for reference in references:
            self.assertTrue((ROOT / reference).is_file(), reference)

    def test_static_options_effects_and_conditions(self):
        script = (FIXTURE / "game/script.rpy").read_text(encoding="utf-8-sig")
        data = parse_source("script.rpy", script)
        self.assertEqual(len(data["choices"]), 2)
        parameterized = parse_source("script.rpy", script.replace("menu:", "menu(yoffset=200):"))
        self.assertEqual(len(parameterized["choices"]), len(data["choices"]))
        self.assertEqual(parameterized["choices"][0]["options"][0]["effects"],
                         data["choices"][0]["options"][0]["effects"])
        self.assertEqual(len(data["dialogue"]), 3)
        first, second = data["choices"]
        self.assertEqual(first["options"][0]["effects"][0]["operation"], "add")
        self.assertEqual(first["options"][1]["effects"][-1]["target"], "return_home")
        self.assertEqual(second["availability"]["operator"], "ge")
        self.assertEqual(second["options"][0]["availability"]["type"], "not")
        self.assertEqual(condition("renpy.random.randint(0, 4)")["type"], "unresolved")

    def test_empty_nested_label_keeps_dialogue_and_menu_at_same_indent(self):
        script = (
            'label start:\n'
            '    jump arrival\n'
            '    label arrival:\n'
            '    mc "We made it."\n'
            '    menu:\n'
            '        "Continue":\n'
            '            jump done\n'
            'label done:\n'
            '    mc "Finished."\n'
        )

        parsed = parse_source("script.rpy", script)
        self.assertEqual([(unit["source"]["label"], unit["text"]) for unit in parsed["dialogue"]],
                         [("arrival", "We made it."), ("done", "Finished.")])
        choice, = parsed["choices"]
        self.assertEqual(choice["source"]["label"], "arrival")
        self.assertEqual(choice["options"][0]["original"], "Continue")

    def test_localization_reads_commented_string_pairs(self):
        script = (
            'translate chinese strings:\n'
            '    old "Follow them." # Original choice\n'
            '    new "跟上他们。"# TODO: Translation updated\n'
        )
        self.assertEqual(translation_index({"tl/chinese/story.rpy": script})["chinese"]["strings"],
                         {"Follow them.": "跟上他们。"})

    def test_localization_python_blocks_are_not_dialogue_ids(self):
        index = translation_index({"tl/chinese/story.rpy": (
            'translate chinese python:\n'
            '    first = 1\n'
            'translate chinese python:\n'
            '    second = 2\n'
            'translate chinese strings:\n'
            '    old "Continue"\n'
            '    new "继续"\n'
        )})
        self.assertEqual(index["chinese"]["conflicts"], [])
        self.assertEqual(index["chinese"]["dialogue"], {})
        self.assertEqual(index["chinese"]["strings"], {"Continue": "继续"})

    def test_localization_recognizes_punctuation_only_dialogue(self):
        examples = (
            (". . . !!!", "……！！！", True),
            ("[mc!u]?", "[mc!u]？", True),
            ("[mc!u]?", "[name]？", False),
            ("[mc]?", "[mc]?", False),
            ("Are you sure?", "Are you sure？", False),
        )
        for source, target, expected in examples:
            with self.subTest(source=source, target=target):
                block = {"original": [["mc", source, None]], "translated": [["mc", target, None]]}
                self.assertEqual(localized_dialogue_block(block), expected)

    def test_localization_content_and_variants(self):
        from scripts.localization import select_translation_mode
        base = parse_source("script.rpy", (FIXTURE / "game/script.rpy").read_text(encoding="utf-8-sig"))
        parsed = {"script.rpy": base}
        localization = (FIXTURE / "game/tl/schinese/story.rpy").read_text(encoding="utf-8-sig")
        def check(text, hints=()):
            return detect(translation_index({"tl/translated.rpy": text}), parsed, hints)
        detected_sc = check(localization)
        self.assertEqual(detected_sc["chineseVariants"]["zh-CN"]["coverageStatus"], "complete")
        self.assertEqual(select_translation_mode(detected_sc, "zh-CN", "auto")["selectedMode"], "export")
        self.assertEqual(select_translation_mode(detected_sc, "zh-TW", "auto")["selectedMode"], "convert")

        traditional = detect(translation_index({"tl/tchinese.rpy": localization.replace("schinese", "tchinese")}), parsed, [])
        self.assertEqual(traditional["chineseVariants"]["zh-TW"]["coverageStatus"], "complete")
        self.assertEqual(select_translation_mode(traditional, "zh-TW", "auto")["selectedMode"], "export")
        self.assertEqual(select_translation_mode(traditional, "zh-CN", "auto")["selectedMode"], "convert")
        self.assertEqual(select_translation_mode(traditional, "zh-CN", "generate")["selectedMode"], "generate")

        iface = check('translate schinese strings:\n    old "Answer the signal"\n    new "回应信号"\n')
        self.assertEqual(iface["chineseVariants"]["zh-CN"]["coverageStatus"], "interface-only")
        stale = check(localization.replace("The path is quiet.", "An older line."))
        self.assertEqual(stale["chineseVariants"]["zh-CN"]["coverageStatus"], "outdated")
        empty = check("# font here")
        self.assertIsNone(empty["chineseVariants"]["zh-CN"])
        self.assertEqual(select_translation_mode(empty, "zh-CN", "auto")["selectedMode"], "generate")
        opaque_empty = check("", ["archive inaccessible"])
        self.assertFalse(opaque_empty["accessible"])
        native = detect({}, parsed, [], "zh-CN")
        self.assertEqual(native["sourceLanguage"], "zh-CN")

    def test_tokens_preserved(self):
        assert_translation("Hello, [name]! {b}Wait{/b}", "你好，[name]！{b}等一下{/b}")
        with self.assertRaisesRegex(ValueError, "placeholder"):
            assert_translation("Hello, [name]!", "你好！")

    def test_implicit_text_tag_closures_preserve_source_stack(self):
        assert_translation("{i}One more thing.", "{i}还有一件事。")
        assert_translation("{{i} literal", "{{i} 字面量")
        with self.assertRaisesRegex(ValueError, "remain open"):
            assert_translation("{b}{i}Text", "{i}{b}译文")
        with self.assertRaisesRegex(ValueError, "mismatched"):
            assert_translation("{b}{i}Text{/i}{/b}", "{b}{i}译文{/b}{/i}")

    def test_preserves_legacy_source_nesting_without_allowing_extra_closes(self):
        assert_translation("{color=#fff}{b}Thanks{/color}", "{color=#fff}{b}致谢{/color}")
        with self.assertRaisesRegex(ValueError, "mismatched"):
            assert_translation("{color=#fff}{b}Thanks{/color}", "{b}{/color}{color=#fff}致谢")
        with self.assertRaisesRegex(ValueError, "mismatched"):
            assert_translation("Thanks{/b}", "致谢{/b}")
        assert_translation(" tokens!{/size}{/i}", " 代币！{/size}{/i}", allow_fragment_closes=True)
        with self.assertRaisesRegex(ValueError, "mismatched"):
            assert_translation(" tokens!{/size}{/i}", " 代币！{/i}{/size}", allow_fragment_closes=True)

    def test_extracts_default_names_and_static_speaker_labels(self):
        parsed = parse_source("script.rpy", """define pas = Character("Public address system")
define thought = Character("")
define player = DynamicCharacter("player")
label start:
    $ player = __("Orion")
    $ data = custom__("Unrelated")
""")
        self.assertEqual(parsed["strings"], ["Orion", "Public address system"])

    def test_extracts_literal_input_prompts_and_bare_menu_captions(self):
        source = """label start:
    $ name = renpy.input("Name?", exclude="{}")
    $ response = renpy.input(prompt_variable)
    menu:
        "Choose a name"
        "Yes":
            pass
    menu:
        e "Does this work?"
        "Yes":
            pass
"""
        parsed = parse_source("script.rpy", source)
        self.assertEqual(parsed["strings"], ["Choose a name", "Name?"])
        self.assertEqual([line["text"] for line in parsed["dialogue"]], ["Does this work?"])
        self.assertEqual(parsed["choices"][0]["prompt"], "Choose a name")

    def test_rpa_readable_source(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "scripts.rpa"
            body = b'label start:\n    "Hello"\n'
            key = 0x12345678
            start = len(b"RPA-3.0 0000000000000000 00000000\n")
            header = f"RPA-3.0 {start + len(body):016x} {key:08x}\n".encode()
            archive.write_bytes(header + body + zlib.compress(pickle.dumps({
                "story/script.rpy": [(start ^ key, len(body) ^ key, b"")],
            }, protocol=4)))
            self.assertEqual(dict(archive_scripts(archive))["story/script.rpy"], body.decode())

    def test_unwrapped_show_text_and_percentage_prose(self):
        from scripts.translation import assert_translation, render_font_companion
        parsed = parse_source("Intro.rpy", """label start:
    show text "{font=fonts/Russian.otf}{size=150}Three months later...{/size}{/font}" at truecenter
    show text "{size=80}5{/size}" at truecenter
""")
        self.assertEqual(parsed["strings"], ["Three months later..."])
        companion = render_font_companion("schinese", "tl/schinese/NotoSansSC-Regular.otf", (),
                                          include_font_remap=False, replace_text_exact=("Three months later...",),
                                          translate_choice_items=True,
                                          default_input_rules=(("MC", "Mark", "Choose your nickname.", "Marky"),))
        self.assertIn('_ws_exact_keys = {"Three months later..."}', companion)
        self.assertIn("if _ws_s in _ws_exact_keys:", companion)
        self.assertIn("renpy.store.menu = _ws_display_menu", companion)
        self.assertIn("renpy.input = _ws_input", companion)
        assert_translation("I'm 90% sure you were joking.", "我九成确定你是在开玩笑。")
        esc_parsed = parse_source("Esc.rpy", 'label start:\n    Mila "Took 70\\%\\ and 50\\%\\..., 10\\%\\, and \\$50."\n')
        self.assertEqual(esc_parsed["dialogue"][0]["text"], "Took 70%% and 50%%..., 10%%, and $50.")
        from scripts.extraction import rpyc_magic
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(rpyc_magic({"path": root}), b"")
            (root / "renpy").mkdir()
            (root / "renpy" / "script.py").write_text('RPYC_MAGIC = b"_2025-07-06"\n', encoding="utf-8")
            self.assertEqual(rpyc_magic({"path": root}), b"_2025-07-06")

    def test_concatenated_tl_fragments_and_ui_glossary_lint(self):
        from scripts.translation import concatenated_tl_fragments, render_font_companion
        from scripts.validation import lint_translations
        with tempfile.TemporaryDirectory() as directory:
            game = Path(directory)
            snap = game / "context" / "extracted-scripts" / "Stream.rpy"
            snap.parent.mkdir(parents=True, exist_ok=True)
            snap.write_text(
                'init python:\n'
                '    def Tip(a, b, c):\n'
                '        add(__("{i}{size=+15}Tipped ") + str(b) + __(" tokens - {b}\\"") + c)\n'
                '        add(__("{i}{size=+15}Tipped ") + str(b) + __(" tokens!{/size}{/i}"))\n'
                '        add(__("{size=+15}{color=#bd0000}Goal Reached! ") + c)\n'
                'screen s:\n'
                '    text str(b) + __(" tokens{/size}")\n',
                encoding="utf-8",
            )
            prefixes, suffixes = concatenated_tl_fragments(game, {"scripts": {"Stream.rpy": {}}})
            self.assertEqual(prefixes, [("Goal Reached! ", "{size=+15}{color=#bd0000}Goal Reached! "),
                                        ("Tipped ", "{i}{size=+15}Tipped ")])
            self.assertEqual(suffixes, [(" tokens - ", ' tokens - {b}"'),
                                        (" tokens!", " tokens!{/size}{/i}")])
            companion = render_font_companion("schinese", "tl/schinese/NotoSansSC-Regular.otf", (),
                                              include_font_remap=False,
                                              replace_text_tl_prefixes=prefixes,
                                              replace_text_tl_suffixes=suffixes)
            self.assertIn("_ws_tl_prefix_map =", companion)
            self.assertIn("_ws_tl_suffix_map =", companion)
            self.assertNotIn("_ws_get_font", companion)
            scaled = render_font_companion("schinese", "tl/schinese/NotoSansSC-Regular.otf", ("DejaVuSans.ttf",),
                                           include_font_remap=True, font_scale=0.83, font_scale_min_size=18)
            self.assertIn("if _ws_fn == _ws_cjk_font and _ws_size >= 18:", scaled)
            self.assertIn("_ws_size * 0.83", scaled)
            unscaled = render_font_companion("schinese", "tl/schinese/NotoSansSC-Regular.otf", ("DejaVuSans.ttf",),
                                             include_font_remap=True)
            self.assertNotIn("_ws_get_font", unscaled)
            glossary = {
                "schemaVersion": "1.0.0", "gameId": "g", "gameVersion": None, "language": "zh-CN",
                "entries": [
                    {"id": "ui-chat", "category": "ui", "original": "CHAT", "preferredTranslation": "CHAT",
                     "alternatives": [], "preserveOriginal": True, "translationSource": "reviewed",
                     "notes": "", "status": "approved", "sources": []},
                    {"id": "ui-pm", "category": "ui", "original": "PM", "preferredTranslation": "PM",
                     "alternatives": [], "preserveOriginal": True, "translationSource": "reviewed",
                     "notes": "", "status": "approved", "sources": []},
                ],
            }
            (game / "context" / "glossary.zh-cn.json").write_text(json.dumps(glossary), encoding="utf-8")
            ok_findings = lint_translations(game, {
                "dialogue": [{"id": "d1", "original": [[None, "Let's chat in PM."]], "translated": ["咱们私信聊。"]}],
                "strings": {"CHAT": "CHAT", "CHAT ": "CHAT ", "PM": "PM"},
            })
            self.assertEqual(ok_findings, [])
            bad_findings = lint_translations(game, {"dialogue": [], "strings": {"CHAT": "聊天", "PM": "私信"}})
            self.assertEqual(len(bad_findings), 2)

            glossary["entries"].append({
                "original": "Con", "category": "character",
                "preferredTranslation": "康恩", "caseSensitive": True,
            })
            (game / "context" / "glossary.zh-cn.json").write_text(json.dumps(glossary), encoding="utf-8")
            self.assertEqual(lint_translations(game, {"strings": {"Don't con me.": "别骗我。"}}), [])
            self.assertIn("glossary term 'Con' not matched",
                          lint_translations(game, {"strings": {"Find Con.": "找他。"}})[0])

    def test_screen_label_style_and_empty_translatable_string(self):
        from scripts.translation import source_strings
        parsed = parse_source(
            "screens.rpy",
            'screen history():\n'
            '    if h.who:\n'
            '        label h.who:\n'
            '            style "history_name"\n'
            '    textbutton _("")\n'
            '    textbutton _("History")\n',
        )
        self.assertEqual(parsed["dialogue"], [])
        self.assertEqual(parsed["labels"], [])
        self.assertEqual(parsed["strings"], ["History"])
        self.assertEqual(source_strings({"scripts": {"screens.rpy": {"choices": [], "strings": ["", "History"]}}}),
                         {"History"})

    def test_unwrapped_tooltip_action_extraction_and_hook(self):
        from scripts.translation import has_unwrapped_tooltip_action, render_font_companion
        sample = (
            'screen ConversationDisplay():\n'
            '    default msgsizett = Tooltip("")\n'
            '    default msgcounttt = Tooltip("")\n'
            '    bar:\n'
            '        hovered msgsizett.Action("Message font size")\n'
            '        unhovered msgsizett.Action("")\n'
            '    bar:\n'
            '        hovered msgcounttt.Action("{b}How many messages to show.{/b}\\n\\n{size=-3}Less than 50.{/size}")\n'
            '        unhovered msgcounttt.Action("")\n'
        )
        parsed = parse_source("ThirdPersonMessages.rpy", sample)
        self.assertEqual(
            parsed["strings"],
            [
                "Message font size",
                "{b}How many messages to show.{/b}\n\n{size=-3}Less than 50.{/size}",
            ],
        )
        with tempfile.TemporaryDirectory() as directory:
            game = Path(directory)
            snap = game / "context" / "extracted-scripts" / "ThirdPersonMessages.rpy"
            snap.parent.mkdir(parents=True, exist_ok=True)
            snap.write_text(sample, encoding="utf-8")
            self.assertTrue(has_unwrapped_tooltip_action(game, {"scripts": {"ThirdPersonMessages.rpy": {}}}))
        companion = render_font_companion(
            "schinese", "tl/schinese/NotoSansSC-Regular.otf", (),
            include_font_remap=False, translate_tooltip_actions=True,
        )
        self.assertIn("Tooltip.Action = _ws_tooltip_action", companion)
        self.assertIn("Tooltip.action = _ws_tooltip_action", companion)
        plain_companion = render_font_companion(
            "schinese", "tl/schinese/NotoSansSC-Regular.otf", (),
            include_font_remap=False, translate_tooltip_actions=False,
        )
        self.assertNotIn("_ws_tooltip_action", plain_companion)

    def test_mid_concat_screen_text_prefix_and_fullwidth_parens(self):
        from scripts.translation import concatenated_text_prefixes, render_font_companion
        sample = (
            'screen say(who, what):\n'
            '    text who + " {size=21}(In "+CurrentLang[0]+"){/size}" id "who"\n'
            '    text who + " {size=21}{i}{b}*" + SpeakerStatus + "*{/b}{/i}{/size}" id "who"\n'
        )
        parsed = parse_source("screens.rpy", sample)
        self.assertEqual(parsed["strings"], ["(In "])
        with tempfile.TemporaryDirectory() as directory:
            game = Path(directory)
            snap = game / "context" / "extracted-scripts" / "screens.rpy"
            snap.parent.mkdir(parents=True, exist_ok=True)
            snap.write_text(sample, encoding="utf-8")
            self.assertEqual(concatenated_text_prefixes(game, {"scripts": {"screens.rpy": {}}}), ["(In "])
        companion = render_font_companion(
            "schinese", "tl/schinese/NotoSansSC-Regular.otf", (),
            include_font_remap=False, replace_text_prefixes=("(In ",),
        )
        self.assertIn('"(In ",', companion)
        self.assertIn('_ws_key.startswith("(") and _ws_tr.startswith("（") and _ws_s.endswith(")")', companion)

    def test_lint_ascii_parens_preserves_text_emoticons(self):
        from scripts.validation import lint_translations
        with tempfile.TemporaryDirectory() as directory:
            game = Path(directory)
            ok = lint_translations(game, {
                "dialogue": [
                    {"id": "d1", "original": [[None, "Hi :)"]], "translated": ["嗨 :)"]},
                    {"id": "d2", "original": [[None, "Sad :( and wink ;)"]], "translated": ["难过 :( 眨眼 ;)"]},
                    {"id": "d3", "original": [[None, "Happy (^^)"]], "translated": ["开心 (^^)"]},
                    {"id": "d4", "original": [[None, "Note (ok)"]], "translated": ["备注（好的）"]},
                ],
                "strings": {"Time [Fmt(t)]": "剩余 [Fmt(t)]"},
            })
            self.assertEqual(ok, [])
            bad = lint_translations(game, {
                "dialogue": [{"id": "d5", "original": [[None, "Note (ok)"]], "translated": ["备注 (好的)"]}],
                "strings": {},
            })
            self.assertEqual(len(bad), 1)
            self.assertIn("ASCII '()'", bad[0])

    def test_keyword_only_tooltip_action_extraction_hook_and_runtime(self):
        import textwrap
        import types
        from scripts.analysis import ANALYSIS_CACHE_VERSION, compatible_analysis
        from scripts.translation import has_unwrapped_tooltip_action, render_font_companion

        keyword_only_screen = (
            'screen KeywordOnlyTips():\n'
            '    default tip = Tooltip("")\n'
            '    textbutton "A":\n'
            '        hovered tip.Action(value="Help")\n'
            '        unhovered tip.Action(value="")\n'
            '    textbutton "B":\n'
            '        hovered tip.action(value="{b}Details{/b}")\n'
            '        unhovered tip.action(value="")\n'
            '    textbutton "C":\n'
            '        hovered tip.Action(value=dynamic_tip)\n'
            '    textbutton "D":\n'
            '        hovered tip.Action(value=__("Wrapped"))\n'
        )
        parsed = parse_source("KeywordTips.rpy", keyword_only_screen)
        self.assertIn("Help", parsed["strings"])
        self.assertIn("{b}Details{/b}", parsed["strings"])
        self.assertIn("Wrapped", parsed["strings"])
        self.assertNotIn("dynamic_tip", parsed["strings"])

        dynamic_and_wrapped_only = (
            'screen SafeTips():\n'
            '    default tip = Tooltip("")\n'
            '    textbutton "C":\n'
            '        hovered tip.Action(value=dynamic_tip)\n'
            '    textbutton "D":\n'
            '        hovered tip.Action(value=__("Wrapped"))\n'
            '    textbutton "E":\n'
            '        hovered tip.action(dynamic_tip)\n'
            '    textbutton "F":\n'
            '        hovered tip.action(_("Wrapped2"))\n'
        )
        with tempfile.TemporaryDirectory() as directory:
            game = Path(directory)
            snap_dir = game / "context" / "extracted-scripts"
            snap_dir.mkdir(parents=True, exist_ok=True)
            (snap_dir / "KeywordTips.rpy").write_text(keyword_only_screen, encoding="utf-8")
            (snap_dir / "SafeTips.rpy").write_text(dynamic_and_wrapped_only, encoding="utf-8")
            self.assertTrue(has_unwrapped_tooltip_action(game, {"scripts": {"KeywordTips.rpy": {}}}))
            self.assertFalse(has_unwrapped_tooltip_action(game, {"scripts": {"SafeTips.rpy": {}}}))

            # Verify cache version invalidates older saved analysis without changing sourceFingerprint.
            old_evidence = {
                "formatVersion": ANALYSIS_CACHE_VERSION - 1,
                "sourceFingerprint": "same-fp",
                "inventory": {"KeywordTips.rpy": "hash"},
                "scripts": {}, "controlFlow": {}, "dialogueIdRecovery": {},
                "localizations": {}, "limitations": [], "sourceCoverage": {}, "compiledEvidence": {},
            }
            self.assertFalse(compatible_analysis(game, old_evidence, {"KeywordTips.rpy": "hash"}, "same-fp"))

        companion = render_font_companion(
            "schinese", "tl/schinese/NotoSansSC-Regular.otf", (),
            include_font_remap=False, translate_tooltip_actions=True,
        )
        self.assertIn("def _ws_tooltip_action(self, value):", companion)

        # Execute the generated init python block against a mock Ren'Py Tooltip class.
        init_body = textwrap.dedent(companion.split("init 999 python:\n", 1)[1])

        class FakeTooltip:
            def __init__(self, default=""):
                self.default = default
                self.value = default

            def Action(self, value):
                return ("tooltip-action", self, value)

            action = Action

        translations = {("Help", "schinese"): "帮助", ("{b}Details{/b}", "schinese"): "{b}详情{/b}"}
        prefs = types.SimpleNamespace(language="schinese")
        fake_renpy = types.SimpleNamespace(
            translate_string=lambda text, lang=None: translations.get((text, lang), text),
        )
        namespace = {"Tooltip": FakeTooltip, "_preferences": prefs, "renpy": fake_renpy}
        exec(compile(init_body, "<companion>", "exec"), namespace)

        tip = FakeTooltip("")
        # Target language: positional & keyword, Action & action
        self.assertEqual(tip.Action("Help")[2], "帮助")
        self.assertEqual(tip.Action(value="Help")[2], "帮助")
        self.assertEqual(tip.action("{b}Details{/b}")[2], "{b}详情{/b}")
        self.assertEqual(tip.action(value="{b}Details{/b}")[2], "{b}详情{/b}")
        # Empty string and non-string values pass through unchanged
        self.assertEqual(tip.Action("")[2], "")
        self.assertEqual(tip.Action(value="")[2], "")
        self.assertEqual(tip.action(42)[2], 42)
        self.assertIsNone(tip.action(value=None)[2])
        # Original language: passthrough unchanged for both spellings and argument styles
        prefs.language = None
        self.assertEqual(tip.Action("Help")[2], "Help")
        self.assertEqual(tip.Action(value="Help")[2], "Help")
        self.assertEqual(tip.action("{b}Details{/b}")[2], "{b}Details{/b}")
        self.assertEqual(tip.action(value="{b}Details{/b}")[2], "{b}Details{/b}")

    def test_unwrapped_helper_call_extraction_and_wrapper(self):
        import textwrap
        import types
        from scripts.translation import render_font_companion, unwrapped_helper_call_slots

        sample = (
            'label day2:\n'
            '    $ StreamAdd(chat, "Me", __("Line 1"))\n'
            '    $ StreamAdd(chat, "Me", __("Line 2"))\n'
            '    $ StreamAdd(chat, "Me", "{b}Pvt only:{/b}\\nAnal 2000tk")\n'
        )
        parsed = parse_source("Day2.rpy", sample)
        self.assertIn("{b}Pvt only:{/b}\nAnal 2000tk", parsed["strings"])
        self.assertNotIn("Me", parsed["strings"])

        with tempfile.TemporaryDirectory() as directory:
            game = Path(directory)
            snap = game / "context" / "extracted-scripts" / "Day2.rpy"
            snap.parent.mkdir(parents=True, exist_ok=True)
            snap.write_text(sample, encoding="utf-8")
            self.assertEqual(unwrapped_helper_call_slots(game, {"scripts": {"Day2.rpy": {}}}), [("StreamAdd", 2)])

        companion = render_font_companion(
            "schinese", "tl/schinese/NotoSansSC-Regular.otf", (),
            include_font_remap=False, translate_helper_calls=(("StreamAdd", 2),),
        )
        init_body = textwrap.dedent(companion.split("init 999 python:\n", 1)[1])
        seen = []
        prefs = types.SimpleNamespace(language="schinese")
        fake_renpy = types.SimpleNamespace(
            translate_string=lambda text, lang=None: "仅限私密秀" if (text, lang) == ("Pvt only", "schinese") else text,
        )
        namespace = {
            "StreamAdd": lambda chat, who, what: seen.append((chat, who, what)),
            "_preferences": prefs,
            "renpy": fake_renpy,
        }
        exec(compile(init_body, "<companion>", "exec"), namespace)
        namespace["StreamAdd"]("pm", "Mila", "Pvt only")
        prefs.language = None
        namespace["StreamAdd"]("pm", "Mila", "Pvt only")
        self.assertEqual(seen, [("pm", "Mila", "仅限私密秀"), ("pm", "Mila", "Pvt only")])

    def test_unwrapped_label_arguments_and_concatenated_tip_text(self):
        import textwrap
        import types
        from scripts.translation import (
            concatenated_tl_fragments, render_font_companion, unwrapped_show_text_strings,
        )

        sample = (
            'label scene:\n'
            '    call transition(__("Later..."), "internal") from return_a\n'
            '    call transition("Two hours later...", "camera") from return_b\n'
            '    call transition("") from return_c\n'
            '    call unrelated("Unmarked") from return_d\n'
            '    $ emit(__("{i}Paid ") + str(amount) + __(" coins!{/i}"))\n'
        )
        self.assertEqual(set(parse_source("story.rpy", sample)["strings"]), {
            "Later...", "Two hours later...", "{i}Paid ", " coins!{/i}",
        })
        with tempfile.TemporaryDirectory() as directory:
            game = Path(directory)
            snap = game / "context" / "extracted-scripts" / "story.rpy"
            snap.parent.mkdir(parents=True)
            snap.write_text(sample, encoding="utf-8")
            analysis = {"scripts": {"story.rpy": {}}}
            overlays = unwrapped_show_text_strings(game, analysis)
            prefixes, suffixes = concatenated_tl_fragments(game, analysis)

        companion = render_font_companion(
            "schinese", "font.otf", (), include_font_remap=False,
            replace_text_exact=overlays, replace_text_tl_prefixes=prefixes, replace_text_tl_suffixes=suffixes,
        )
        translations = {
            "Two hours later...": "两小时后……",
            "{i}Paid ": "{i}已支付 ",
            " coins!{/i}": " 枚金币！{/i}",
        }
        preferences = types.SimpleNamespace(language="schinese")
        config = types.SimpleNamespace(replace_text=None, custom_text_tags={})
        namespace = {
            "_preferences": preferences,
            "config": config,
            "renpy": types.SimpleNamespace(translate_string=lambda value, _: translations.get(value, value)),
        }
        init_body = textwrap.dedent(companion.split("init 999 python:\n", 1)[1])
        exec(compile(init_body, "<companion>", "exec"), namespace)
        self.assertEqual(config.replace_text("Two hours later..."), "两小时后……")
        self.assertEqual(config.replace_text("Paid 23 coins!"), "已支付 23 枚金币！")
        preferences.language = None
        self.assertEqual(config.replace_text("Paid 23 coins!"), "Paid 23 coins!")

    def test_extracts_rendered_fallback_labels_across_scripts(self):
        from scripts.renpy import displayed_fallback_evidence

        sources = {
            "hud.rpy": (
                'screen notice(count, message):\n'
                '    text "{size=20}[message!tq] = {/size}"\n'
                'init python:\n'
                '    def update_stat(character, key, count):\n'
                '        if key == "Losses":\n'
                '            label = __("Lost matches")\n'
                '            unit = "matches"\n'
                '        elif key == "Draws":\n'
                '            label = _("Tied matches")\n'
                '        else:\n'
                '            label = key\n'
                '        if persistent.show_stats:\n'
                '            renpy.show_screen("notice", count, str(character + ": " + label))\n'
                '    def update_hidden(key):\n'
                '        if key == "Losses":\n'
                '            label = __("Lost matches")\n'
                '        else:\n'
                '            label = key\n'
                '        renpy.show_screen("notice", label, "Tally")\n'
            ),
            "story.rpy": (
                'label start:\n'
                '    $ update_stat("Mira", "Wins", 1) # displayed\n'
                '    $ update_stat("Mira", "Losses", 1)\n'
                '    $ update_stat("Mira", "Draws", 1)\n'
                '    $ update_stat("Mira", dynamic_key, 1)\n'
                '    $ update_hidden("InternalOnly")\n'
            ),
        }
        strings, screens = displayed_fallback_evidence(sources)
        self.assertEqual(strings, {"story.rpy": {"Wins"}})
        self.assertEqual(screens, {("notice", 1, ": "): {"Wins"}})

    def test_generated_companion_applies_source_derived_display_fixes(self):
        import textwrap
        from scripts.renpy import character_name_suffixes, script_lines
        from scripts.translation import progress_display_units, render_font_companion, translated_lookup_functions

        source = {
            "stream.rpy": (
                'define actions = {\n'
                '    __("Wave"): 3,\n'
                '}\n'
                'init python:\n'
                '    def lookup(amount):\n'
                '        by_amount = {price: label for label, price in actions.items()}\n'
                '        return by_amount.get(amount)\n'
                '    def message():\n'
                '        emit("{b}Goal: " + goal + " " + str(done) + "/" + str(total) + "tk{/b}")\n'
                'screen progress():\n'
                '    text "{i}Goal: " + goal + " " + str(done) + "/" + str(total) + "{/i}" yalign 0.5\n'
                '    text "{i}Score: " + goal + " " + str(done) + "/" + str(total) + "{/i}" yalign 0.5\n'
            ),
        }
        lookups = translated_lookup_functions(source)
        self.assertEqual(lookups, {"lookup": {"Wave"}})
        units = progress_display_units(source)
        self.assertEqual(units, [("Goal: ", "tk")])
        story = 'label start:\n    $ Inner = Character(person.name + "\'s Thoughts")\n'
        self.assertIn("'s Thoughts", parse_source("story.rpy", story)["strings"])
        suffixes = sorted(character_name_suffixes(script_lines(story)))
        companion = render_font_companion(
            "schinese", "font.otf", (), include_font_remap=False,
            screen_label_rules={"notice": [(1, ": ", ("Wins",))]},
            lookup_labels=("Wave",),
            replace_text_prefixes=("Goal: ",), progress_units=units,
            speaker_suffixes=suffixes,
        )
        translations = {"Wins": "胜场", "Wave": "挥手", "Goal: ": "目标：", "Mira": "米拉", "'s Thoughts": "的内心"}
        prefs = types.SimpleNamespace(language="schinese")
        config = types.SimpleNamespace(replace_text=None, custom_text_tags={})
        renpy = types.SimpleNamespace(
            show_screen=lambda name, *args, **kwargs: (name, args, kwargs),
            translate_string=lambda value, language: translations.get(value, value),
        )
        inner = types.SimpleNamespace(name="Mira's Thoughts")
        namespace = {"_preferences": prefs, "config": config, "renpy": renpy, "Inner": inner}
        code = textwrap.dedent(companion.split("init 999 python:\n", 1)[1])
        exec(compile(code, "<companion>", "exec"), namespace)
        self.assertEqual(renpy.show_screen("notice", 7, "米拉: Wins", _tag="stat"),
                         ("notice", (7, "米拉: 胜场"), {"_tag": "stat"}))
        self.assertEqual(renpy.show_screen("other", 7, "米拉: Wins")[1][1], "米拉: Wins")
        self.assertEqual(config.replace_text("(Wave)\n"), "(挥手)\n")
        self.assertEqual(config.replace_text("Goal: Challenge 0/1250"), "目标：Challenge 0/1250tk")
        self.assertEqual(config.replace_text("目标：Challenge 0/1250tk"), "目标：Challenge 0/1250tk")
        self.assertEqual(config.replace_text("Score: Challenge 0/1250"), "Score: Challenge 0/1250")
        self.assertEqual(config.replace_text("Mira's Thoughts "), "米拉的内心 ")
        self.assertEqual(config.replace_text("Other's Thoughts"), "Other's Thoughts")
        inner.name = "自定名's Thoughts"
        self.assertEqual(config.replace_text(inner.name), "自定名的内心")
        prefs.language = None
        self.assertEqual(config.replace_text(inner.name), "自定名's Thoughts")
        self.assertEqual(renpy.show_screen("notice", 7, "Mira: Wins")[1][1], "Mira: Wins")
        self.assertEqual(config.replace_text("(Wave)"), "(Wave)")
        self.assertEqual(config.replace_text("Goal: Challenge 0/1250"), "Goal: Challenge 0/1250")

    def test_generated_language_switcher_hides_when_preferences_are_covered(self):
        import textwrap
        from scripts.translation import render_font_companion

        companion = render_font_companion(
            "schinese", "font.otf", (), include_font_remap=False, include_language_switcher=True,
        )
        code = re.split(r"\n(?=\S)", companion.split("init 999 python:\n", 1)[1], maxsplit=1)[0]
        prefs = types.SimpleNamespace(layer="screens", modal=False)
        active = {}
        renpy = types.SimpleNamespace(
            get_screen=lambda name, **kwargs: active.get("menu" if name == "preferences" else name),
            get_zorder_list=lambda layer: [(tag, 0) for tag in active],
        )
        namespace = {"renpy": renpy, "config": types.SimpleNamespace(always_shown_screens=[])}
        exec(textwrap.dedent(code), namespace)
        visible = namespace["_ws_show_language_switcher"]
        self.assertFalse(visible())
        active["menu"] = prefs
        self.assertTrue(visible())
        active["decorations"] = types.SimpleNamespace(modal=False)
        self.assertTrue(visible())
        active["gallery"] = types.SimpleNamespace(modal=True)
        self.assertFalse(visible())
        active["gallery_settings"] = types.SimpleNamespace(modal=True)
        del active["gallery"]
        self.assertFalse(visible())
        del active["gallery_settings"]
        self.assertTrue(visible())

    def test_replay_text_inputs_use_the_current_language_until_edited(self):
        import textwrap
        from scripts.renpy import replay_text_defaults
        from scripts.translation import render_font_companion

        source = {"gallery.rpy": (
            'default persistent.Player = __("Mark")\n'
            'default persistent.Nick = __("Marky")\n'
            'default persistent.Title = __("Master")\n'
            'default persistent.Unrelated = "Keep me"\n'
            'screen options():\n'
            '    vbox:\n'
            '        text __("{u}Player name:{/u}")\n'
            '        input value VariableInputValue("persistent.Player")\n'
            '    vbox:\n'
            '        text __("{u}Player nickname:{/u}")\n'
            '        input value VariableInputValue("persistent.Nick")\n'
            '        input value VariableInputValue("persistent.Title")\n'
            '        input value VariableInputValue("persistent.Unrelated")\n'
            'screen gallery():\n'
            '    button:\n'
            '        action Replay("scene", scope={"MC": Character(persistent.Player), "MCNick": persistent.Nick, "title": persistent.Title})\n'
        )}
        rules = replay_text_defaults(source)
        self.assertEqual(rules, [("MC", "Player", "Mark", True), ("MCNick", "Nick", "Marky", False),
                                 ("title", "Title", "Master", False)])
        companion = render_font_companion(
            "schinese", "font.otf", (), include_font_remap=False,
            replay_names=[("Player", "Mark"), ("Nick", "Marky"), ("Title", "Master"), ("Title", "Daddy")],
            replay_defaults=rules,
        )
        code = textwrap.dedent(companion.split("init 999 python:\n", 1)[1])
        data = types.SimpleNamespace(Player="Mark", Nick="Marky", Title="Master")
        prefs = types.SimpleNamespace(language=None)

        class Input:
            def __init__(self, field="Nick"):
                self.field = "persistent." + field

            def get_text(self):
                return getattr(data, self.field.split(".")[1])

            def set_text(self, value):
                setattr(data, self.field.split(".")[1], value)

        def character(name):
            return types.SimpleNamespace(name=name, copy=character)

        substitutions = types.SimpleNamespace(interpolate=lambda text, scope: text)
        translations = {"Mark": "马克", "Marky": "马克", "Master": "主人", "Daddy": "爹地"}
        renpy = types.SimpleNamespace(
            substitutions=substitutions,
            call_replay=lambda label, scope: scope,
            translate_string=lambda value, lang: translations.get(value, value) if lang == "schinese" else value,
        )
        exec(code, {"persistent": data, "renpy": renpy, "VariableInputValue": Input, "_preferences": prefs})

        def replay():
            return renpy.call_replay("scene", {"MC": character(data.Player), "MCNick": data.Nick, "title": data.Title})

        self.assertEqual(Input().get_text(), "")
        self.assertEqual(replay()["MCNick"], "Marky")
        prefs.language = "schinese"
        self.assertEqual(Input().get_text(), "")
        self.assertEqual(replay()["MC"].name, "马克")
        self.assertEqual(replay()["MCNick"], "马克")
        self.assertEqual(Input("Title").get_text(), "")
        self.assertEqual(replay()["title"], "主人")
        data.Title = "Daddy"
        self.assertEqual(substitutions.interpolate("[persistent.Title]", {"persistent": data}), "[persistent.Title!t]")
        Input("Title").set_text("Daddy")
        self.assertEqual(substitutions.interpolate("[persistent.Title]", {"persistent": data}), "[persistent.Title]")
        self.assertEqual(replay()["title"], "Daddy")
        Input("Title").set_text("")
        self.assertEqual(replay()["title"], "主人")
        self.assertEqual(substitutions.interpolate("[persistent.Nick]", {"persistent": data}), "[persistent.Nick!t]")
        Input().set_text("Marky")
        self.assertEqual(Input().get_text(), "Marky")
        self.assertEqual(replay()["MCNick"], "Marky")
        self.assertEqual(substitutions.interpolate("[persistent.Nick]", {"persistent": data}), "[persistent.Nick]")
        Input().set_text("马克")
        prefs.language = None
        self.assertEqual(replay()["MCNick"], "马克")
        Input().set_text("")
        self.assertEqual(Input().get_text(), "")
        self.assertEqual(replay()["MCNick"], "Marky")

    def test_gitignore(self):
        files = ["games/Example/original/game/script.rpy", "games/Example/context/game-info.json",
                 "games/Example/translation/game/tl/schinese/a.rpy",
                 "games/Example/backups/20261201-143000/manifest.json"]
        for path in files:
            self.assertEqual(subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT).returncode, 0, path)
        for path in ("games/.gitkeep", "templates/documentation/progress.md", "tests/fixtures/moon-harbor/game/script.rpy"):
            self.assertEqual(subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT).returncode, 1, path)

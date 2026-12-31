"""Comprehensive tests for the refactored translation CLI, modes, OpenCC conversion, and coexistence."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from scripts.analysis import analysis_path
from scripts.common import ROOT, load_config, read_json, resolve_cli_defaults, validate_json
from scripts.localization import convert_chinese_text, detect, select_translation_mode, translation_index
from scripts.source import inventory, select
from scripts.workflow import process, validate_outputs
from scripts.workspace import arguments, run

FIXTURE = ROOT / "tests/fixtures/moon-harbor"


class TranslationModesAndCLITests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name)
        self.game = self.workspace / "games/Eclipsis"
        self.original = self.game / "original/Eclipsis-1.0"
        shutil.copytree(FIXTURE, self.original)
        for directory in ("assets", "templates", "schemas"):
            shutil.copytree(ROOT / directory, self.workspace / directory)
        self.entry = select(self.game)

    def _add_tchinese_from_fixture(self):
        sc_file = self.original / "game/tl/schinese/story.rpy"
        tc_dir = self.original / "game/tl/tchinese"
        tc_dir.mkdir(parents=True, exist_ok=True)
        sc_text = sc_file.read_text(encoding="utf-8")
        tc_text = (
            sc_text
            .replace("translate schinese", "translate tchinese")
            .replace("回应信号", "回應訊號")
            .replace("守望者", "守望者")
            .replace("软件", "軟體")
            .replace("小路很安静。", "小路很安靜。")
            .replace("你会回应信号吗？", "你會回應訊號嗎？")
        )
        (tc_dir / "story.rpy").write_text(tc_text, encoding="utf-8")
        self.entry = select(self.game)

    def test_cli_defaults_and_argument_distribution(self):
        config = load_config(self.workspace)
        opts = arguments(["analysis", "Eclipsis"])
        self.assertEqual(opts.command, "analysis")
        self.assertIsNone(opts.source_language)
        self.assertEqual(resolve_cli_defaults(vars(opts), config)["source_language"], "en")
        self.assertIsNone(opts.version)
        self.assertIsNone(opts.source_export)
        self.assertFalse(hasattr(opts, "target_language"))
        self.assertFalse(hasattr(opts, "mode"))
        self.assertFalse(hasattr(opts, "translation_review"))

        # Analysis rejects translation-specific flags and removed --traditional-chinese
        for bad_args in (
            ["process", "Eclipsis", "--zip"],
            ["process", "Eclipsis", "--no-zip"],
            ["analysis", "Eclipsis", "--target-language", "zh-TW"],
            ["analysis", "Eclipsis", "--mode", "export"],
            ["analysis", "Eclipsis", "--traditional-chinese", "reuse"],
            ["translate", "Eclipsis", "--traditional-chinese", "generate"],
            ["process", "Eclipsis", "--traditional-chinese", "reuse"],
            ["update", "Eclipsis", "--traditional-chinese", "generate"],
            ["translate", "Eclipsis", "--mode", "reuse"],
            ["translate", "Eclipsis", "--from-localization", "schinese"],
        ):
            with self.subTest(bad_args=bad_args), self.assertRaises(SystemExit):
                arguments(bad_args)

        # Translation, process, update defaults
        for cmd in ("translate", "process", "update"):
            opts = arguments([cmd, "Eclipsis"])
            self.assertIsNone(opts.target_language)
            self.assertIsNone(opts.mode)
            resolved = resolve_cli_defaults(vars(opts), config)
            self.assertEqual(resolved["source_language"], "en")
            self.assertEqual(resolved["target_language"], "zh-CN")
            self.assertEqual(resolved["mode"], "auto")
            self.assertIsNone(opts.translation_review)
            self.assertEqual(hasattr(opts, "package_zip"), cmd != "process")

        # Handoff, status, validate accept --target-language defaulting to zh-CN
        for cmd in ("handoff", "status", "validate"):
            opts = arguments([cmd, "Eclipsis"])
            self.assertIsNone(opts.target_language)
            self.assertEqual(resolve_cli_defaults(vars(opts), config)["target_language"], "zh-CN")
            opts_tw = arguments([cmd, "Eclipsis", "--target-language", "zh-TW"])
            self.assertEqual(opts_tw.target_language, "zh-TW")
        handoff = arguments(["handoff", "Eclipsis"])
        self.assertEqual(resolve_cli_defaults(vars(handoff), config)["examples"], 5)

    def test_translation_subcommand_has_been_replaced_by_translate(self):
        flags = [self.game.name, "--target-language", "zh-CN", "--mode", "export"]
        canonical = arguments(["translate", *flags])
        self.assertEqual(canonical.command, "translate")
        self.assertEqual(run(canonical, self.workspace)["selectedMode"], "export")
        with self.assertRaises(SystemExit) as error:
            arguments(["translation", *flags])
        self.assertEqual(error.exception.code, 2)

    def test_configured_defaults_precedence_across_commands(self):
        config_path = self.workspace / "config.json"
        settings = {
            "analysis": {"sourceLanguage": "zh-TW"},
            "translation": {"targetLanguage": "zh-TW", "mode": "convert"},
            "handoff": {"examples": 0},
            "outputLanguage": "eng",
            "translationFilename": "localized_{language}.rpy",
        }
        config_path.write_text(json.dumps(settings), encoding="utf-8")
        before = config_path.read_bytes()
        validate_json("workspace-config", settings)
        config = load_config(self.workspace)

        def invoke(command, *args):
            return run(arguments([command, self.game.name, *args]), self.workspace)

        self.assertEqual(invoke("analysis")["status"], "completed")
        info_path = self.game / "context/game-info.json"
        self.assertEqual(read_json(info_path)["sourceLanguage"], "zh-TW")
        self.assertNotIn("targetLanguage", read_json(info_path))
        opts = arguments(["analysis", self.game.name, "--source-language", "en"])
        self.assertEqual(resolve_cli_defaults(vars(opts), config)["source_language"], "en")
        for command in ("translate", "process", "update"):
            with self.subTest(command=command):
                opts = arguments([command, self.game.name, "--target-language", "zh-CN"])
                resolved = resolve_cli_defaults(vars(opts), config)
                self.assertEqual((resolved["source_language"], resolved["target_language"], resolved["mode"]),
                                 ("zh-TW", "zh-CN", "convert"))
                result = invoke(command)
                self.assertEqual(result["targetLanguage"], "zh-TW")
                self.assertEqual(result["selectedMode"], "convert")
        translated = self.game / "translation/game/tl/tchinese/localized_tchinese.rpy"
        self.assertTrue(translated.is_file())
        self.assertEqual(invoke("validate", "translation")[0]["targetLanguage"], "zh-TW")
        self.assertEqual(invoke("status")["targetLanguage"], "zh-TW")
        self.assertEqual(invoke("status")["outputLanguage"], "en")
        handoff = invoke("handoff", "--file", "script.rpy")
        self.assertEqual(handoff["targetLanguage"], "zh-TW")
        self.assertEqual(handoff["speakerExamples"], {})
        opts = arguments(["handoff", self.game.name])
        self.assertEqual(resolve_cli_defaults(vars(opts), config)["examples"], 0)
        opts = arguments(["handoff", self.game.name, "--examples", "2"])
        self.assertEqual(resolve_cli_defaults(vars(opts), config)["examples"], 2)
        self.assertEqual(invoke("translate", "--target-language", "zh-CN", "--mode", "export")["selectedMode"], "export")
        self.assertEqual(read_json(info_path)["sourceLanguage"], "zh-TW")
        self.assertEqual(config_path.read_bytes(), before)

    def test_partial_config_help_and_validation(self):
        config_path = self.workspace / "config.json"
        config_path.write_text('{"translation":{"targetLanguage":"zh-TW"}}', encoding="utf-8")
        config = load_config(self.workspace)
        status = run(arguments(["status", self.game.name]), self.workspace)
        self.assertEqual((status["targetLanguage"], status["outputLanguage"]), ("zh-TW", "en"))
        captured = io.StringIO()
        with redirect_stdout(captured), self.assertRaises(SystemExit) as help_exit:
            arguments(["translate", "--help"], config=config)
        self.assertEqual(help_exit.exception.code, 0)
        help_text = " ".join(captured.getvalue().split())
        self.assertIn("Default: zh-TW (config.json: translation.targetLanguage)", help_text)
        self.assertIn("Default: auto (built-in fallback, configurable via translation.mode in config.json)", help_text)

        for settings, message in (
            ('{"analysis":[]}', r"analysis must be an object"),
            ('{"analysis":{"sourceLanguage":"jp"}}', r"analysis.sourceLanguage.*en, zh-CN, zh-TW"),
            ('{"translation":{"targetLanguage":"en"}}', r"translation.targetLanguage.*zh-CN, zh-TW"),
            ('{"translation":{"mode":"reuse"}}', r"translation.mode.*auto, export, convert, generate"),
            ('{"handoff":{"examples":-1}}', r"handoff.examples.*non-negative integer"),
            ('{"handoff":{"examples":2.0}}', r"handoff.examples.*non-negative integer"),
            ('{"handoff":{"examples":false}}', r"handoff.examples.*non-negative integer"),
            ('{"handoff":{"examples":null}}', r"handoff.examples.*non-negative integer"),
            ('{"unused":NaN}', r"Cannot read .*config.json.*NaN"),
            ('{"handoff":', r"Cannot read .*config.json"),
        ):
            with self.subTest(settings=settings), self.assertRaisesRegex(ValueError, message):
                config_path.write_text(settings, encoding="utf-8")
                load_config(self.workspace)
        with self.assertRaises(SystemExit):
            arguments(["handoff", self.game.name, "--examples", "-1"])

    def test_module_uses_its_workspace_config_from_another_directory(self):
        shutil.copytree(ROOT / "scripts", self.workspace / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        config_path = self.workspace / "config.json"
        config_path.write_text('{"translation":{"targetLanguage":"zh-TW"},"outputLanguage":"eng"}', encoding="utf-8")
        other = self.workspace / "other"
        other.mkdir()
        (other / "config.json").write_text("{ this config has invalid JSON", encoding="utf-8")
        invocation = [sys.executable, "-m", "scripts.workspace", "status", self.game.name]
        env = {**os.environ, "PYTHONPATH": str(self.workspace)}
        result = subprocess.run(invocation, cwd=other, env=env, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["targetLanguage"], "zh-TW")
        config_path.write_text("{ malformed", encoding="utf-8")
        failed = subprocess.run(invocation, cwd=other, env=env, capture_output=True, text=True)
        self.assertEqual(failed.returncode, 2)
        self.assertIn(str(config_path), failed.stderr)

    def test_incompatible_cli_argument_combinations(self):
        review_file = self.workspace / "review.json"
        review_file.write_text(json.dumps({"schemaVersion": "1.0.0", "sourceFingerprint": "0" * 20, "strings": {}, "dialogue": []}), encoding="utf-8")
        for mode in ("export", "convert"):
            opts = arguments(["translate", self.game.name, "--mode", mode, "--translation-review", str(review_file)])
            with self.assertRaisesRegex(ValueError, "--translation-review cannot be used"):
                run(opts, self.workspace)

    def test_analysis_independence_and_reuse_across_target_languages(self):
        first = run(arguments(["analysis", self.game.name]), self.workspace)
        self.assertEqual(first["status"], "completed")
        info = read_json(self.game / "context/game-info.json")
        self.assertNotIn("targetLanguage", info)
        self.assertNotIn("traditionalChineseDecision", info)
        self.assertNotIn("translationDecision", info["localization"])
        self.assertIn("zh-CN", info["localization"]["chineseVariants"])
        self.assertIn("zh-TW", info["localization"]["chineseVariants"])

        # Both zh-CN (export) and zh-TW (convert) reuse the exact same analysis without re-extracting.
        with patch("scripts.analysis.readable_sources", side_effect=AssertionError("re-extracted")):
            res_cn = run(arguments(["translate", self.game.name, "--target-language", "zh-CN"]), self.workspace)
            res_tw = run(arguments(["translate", self.game.name, "--target-language", "zh-TW"]), self.workspace)
        self.assertEqual(res_cn["selectedMode"], "export")
        self.assertEqual(res_tw["selectedMode"], "convert")
        self.assertEqual(res_cn["status"], "completed")
        self.assertEqual(res_tw["status"], "completed")

    def test_export_zh_cn_and_convert_to_zh_tw_coexistence(self):
        # Add a supporting resource to original tl/schinese to verify export preserves supporting files.
        support = self.original / "game/tl/schinese/credits.txt"
        support.write_text("Localization credits\n", encoding="utf-8")
        before_original = inventory(select(self.game))

        res_cn = run(arguments(["translate", self.game.name, "--target-language", "zh-CN", "--mode", "export"]), self.workspace)
        self.assertEqual(res_cn["selectedMode"], "export")
        self.assertEqual(res_cn["provenance"]["sources"], ["exported"])
        self.assertEqual(res_cn["reviewStatus"], "unreviewed")
        self.assertFalse((self.game / "translation/review.zh-cn.json").exists())
        self.assertTrue((self.game / "translation/game/tl/schinese/credits.txt").is_file())
        self.assertTrue((self.game / "translation/zh-cn.zip").is_file())

        res_tw = run(arguments(["translate", self.game.name, "--target-language", "zh-TW", "--mode", "convert"]), self.workspace)
        self.assertEqual(res_tw["selectedMode"], "convert")
        self.assertEqual(res_tw["provenance"]["sources"], ["converted"])
        self.assertEqual(res_tw["reviewStatus"], "unreviewed")
        self.assertFalse((self.game / "translation/review.zh-tw.json").exists())
        self.assertTrue((self.game / "translation/zh-tw.zip").is_file())

        # Both manifests, progress files, READMEs, patches, and ZIPs coexist cleanly.
        manifest_cn = read_json(self.game / "translation/patch-manifest.zh-cn.json")
        manifest_tw = read_json(self.game / "translation/patch-manifest.zh-tw.json")
        self.assertEqual(manifest_cn["targetLanguage"], "zh-CN")
        self.assertEqual(manifest_tw["targetLanguage"], "zh-TW")
        self.assertEqual(manifest_tw["sourceLocalization"]["openccProfile"], "s2twp")
        self.assertTrue((self.game / "translation/README.en.md").is_file())
        self.assertTrue((self.game / "translation/README.zh-tw.en.md").is_file())
        self.assertIn("Traditional Chinese", (self.game / "translation/README.zh-tw.en.md").read_text(encoding="utf-8"))

        # Verify ZIP contents for both targets.
        with ZipFile(self.game / "translation/zh-cn.zip") as zcn:
            cn_names = set(zcn.namelist())
            self.assertIn("README.md", cn_names)
            self.assertIn("game/tl/schinese/credits.txt", cn_names)
        with ZipFile(self.game / "translation/zh-tw.zip") as ztw:
            tw_names = set(ztw.namelist())
            self.assertIn("README.md", tw_names)
            self.assertTrue(any(name.startswith("game/tl/tchinese/") and name.endswith(".rpy") for name in tw_names))

        # Validate both targets independently.
        val_cn = run(arguments(["validate", self.game.name, "translation", "--target-language", "zh-CN"]), self.workspace)
        val_tw = run(arguments(["validate", self.game.name, "translation", "--target-language", "zh-TW"]), self.workspace)
        self.assertEqual(val_cn[0]["status"], "PASS")
        self.assertEqual(val_tw[0]["status"], "PASS")

        # Original files untouched.
        self.assertEqual(inventory(select(self.game)), before_original)

    def test_export_zh_tw_and_convert_to_zh_cn(self):
        self._add_tchinese_from_fixture()
        shutil.rmtree(self.original / "game/tl/schinese")

        res_tw = run(arguments(["translate", self.game.name, "--target-language", "zh-TW", "--mode", "export"]), self.workspace)
        self.assertEqual(res_tw["selectedMode"], "export")
        self.assertEqual(res_tw["status"], "completed")

        res_cn = run(arguments(["translate", self.game.name, "--target-language", "zh-CN", "--mode", "convert"]), self.workspace)
        self.assertEqual(res_cn["selectedMode"], "convert")
        self.assertEqual(res_cn["status"], "completed")
        manifest_cn = read_json(self.game / "translation/patch-manifest.zh-cn.json")
        self.assertEqual(manifest_cn["sourceLocalization"]["openccProfile"], "tw2sp")
        # Verify Traditional -> Simplified conversion actually converted characters while keeping original keys.
        self.assertEqual(manifest_cn["strings"]["Answer the signal"], "回应信号")

    def test_both_chinese_localizations_prefer_export_in_auto_mode(self):
        self._add_tchinese_from_fixture()
        res_cn = run(arguments(["translate", self.game.name, "--target-language", "zh-CN"]), self.workspace)
        res_tw = run(arguments(["translate", self.game.name, "--target-language", "zh-TW"]), self.workspace)
        self.assertEqual(res_cn["selectedMode"], "export")
        self.assertEqual(res_tw["selectedMode"], "export")

    def test_strict_modes_raise_clear_errors_when_unavailable(self):
        shutil.rmtree(self.original / "game/tl")
        with self.assertRaisesRegex(ValueError, "Cannot export zh-CN"):
            run(arguments(["translate", self.game.name, "--target-language", "zh-CN", "--mode", "export"]), self.workspace)
        with self.assertRaisesRegex(ValueError, "Cannot convert to zh-CN"):
            run(arguments(["translate", self.game.name, "--target-language", "zh-CN", "--mode", "convert"]), self.workspace)
        # Auto mode falls back to generate and blocks cleanly without fabricating review data.
        res = run(arguments(["translate", self.game.name, "--target-language", "zh-CN", "--mode", "auto"]), self.workspace)
        self.assertEqual(res["status"], "blocked")
        self.assertEqual(res["selectedMode"], "generate")

    def test_partial_localization_coverage_reported_accurately(self):
        # Keep only one string in tl/schinese/story.rpy so coverage is partial.
        (self.original / "game/tl/schinese/story.rpy").write_text(
            'translate schinese strings:\n    old "Answer the signal"\n    new "回应信号"\n',
            encoding="utf-8",
        )
        res = run(arguments(["translate", self.game.name, "--target-language", "zh-CN", "--mode", "export"]), self.workspace)
        self.assertEqual(res["status"], "partial")
        self.assertEqual(res["selectedMode"], "export")
        self.assertEqual(res["validation"]["status"], "WARNING")
        progress = read_json(self.game / "progress.json")["translation"]["zh-CN"]
        self.assertEqual(progress["status"], "in-progress")
        self.assertGreater(progress["summary"]["pending"], 0)
        self.assertEqual(progress["summary"]["reviewed"], 0)

    def test_opencc_preserves_renpy_syntax_and_placeholders(self):
        src_cn = "你好，[player_name]！{b}软件设置{/b}已完成 %d%%，点击 [[继续]] {{原样}}。"
        converted_tw = convert_chinese_text(src_cn, "zh-TW")
        self.assertIn("[player_name]", converted_tw)
        self.assertIn("{b}", converted_tw)
        self.assertIn("{/b}", converted_tw)
        self.assertIn("%d%%", converted_tw)
        self.assertIn("[[繼續]]", converted_tw)
        self.assertIn("{{原樣}}", converted_tw)
        self.assertIn("軟體設定", converted_tw)

        back_cn = convert_chinese_text(converted_tw, "zh-CN")
        self.assertIn("[player_name]", back_cn)
        self.assertIn("软件设置", back_cn)

    def test_handoff_and_status_respect_target_language(self):
        shutil.rmtree(self.original / "game/tl")
        run(arguments(["analysis", self.game.name]), self.workspace)
        _, fp = inventory(select(self.game))
        review_tw = self.workspace / "review_tw.json"
        review_tw.write_text(json.dumps({
            "schemaVersion": "1.0.0",
            "targetLanguage": "zh-TW",
            "sourceFingerprint": fp,
            "strings": {"Answer the signal": "回應訊號"},
            "dialogue": [],
            "characterVoices": {"keeper": {"displayName": "守望者"}},
        }, ensure_ascii=False), encoding="utf-8")
        res = run(arguments([
            "process", self.game.name, "--target-language", "zh-TW", "--mode", "generate",
            "--translation-review", str(review_tw),
        ]), self.workspace)
        self.assertEqual(res["targetLanguage"], "zh-TW")
        self.assertEqual(res["selectedMode"], "generate")
        self.assertIn("zh-TW", read_json(self.game / "progress.json")["translation"])
        self.assertTrue((self.game / "translation/review.zh-tw.json").is_file())
        self.assertFalse((self.game / "translation/review.zh-cn.json").exists())

        handoff_tw = run(arguments(["handoff", self.game.name, "--target-language", "zh-TW", "--file", "script.rpy"]), self.workspace)
        self.assertEqual(handoff_tw["targetLanguage"], "zh-TW")
        self.assertIn("keeper", handoff_tw["characterVoices"])
        self.assertIsNotNone(handoff_tw["coverage"])

        status_tw = run(arguments(["status", self.game.name, "--target-language", "zh-TW"]), self.workspace)
        status_cn = run(arguments(["status", self.game.name, "--target-language", "zh-CN"]), self.workspace)
        self.assertEqual(status_tw["targetLanguage"], "zh-TW")
        self.assertEqual(status_tw["translation"]["selectedMode"], "generate")
        self.assertEqual(status_cn["translation"]["status"], "pending")
        self.assertEqual(status_cn["status"], "in-progress")

    def test_update_workflow_with_target_language(self):
        res = run(arguments(["update", self.game.name, "--target-language", "zh-TW", "--mode", "convert"]), self.workspace)
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["targetLanguage"], "zh-TW")
        self.assertEqual(res["selectedMode"], "convert")
        self.assertTrue((self.game / "context/changelog.en.md").is_file())
        self.assertTrue((self.game / "translation/zh-tw.zip").is_file())

    def test_legacy_game_info_migration_reuses_script_analysis(self):
        run(arguments(["analysis", self.game.name]), self.workspace)
        info_path = self.game / "context/game-info.json"
        legacy_info = read_json(info_path)
        legacy_info["traditionalChineseDecision"] = "reuse"
        legacy_info["localization"] = {
            "sourceLanguage": "en",
            "targetLanguage": "schinese",
            "availableLanguages": ["schinese"],
            "existingChinese": {
                "detected": True, "variant": "zh-CN", "languageId": "schinese",
                "sourcePaths": ["tl/schinese/story.rpy"], "coverageStatus": "complete",
                "coveragePercentage": 100.0, "versionCompatibility": "compatible", "accessible": True,
            },
            "translationRequired": False,
            "translationDecision": "skip-existing",
            "decisionReason": "complete-simplified",
        }
        info_path.write_text(json.dumps(legacy_info, indent=2), encoding="utf-8")

        with patch("scripts.analysis.readable_sources", side_effect=AssertionError("should reuse script-analysis")):
            res = run(arguments(["analysis", self.game.name]), self.workspace)
        self.assertEqual(res["status"], "reused")
        migrated = read_json(info_path)
        self.assertIn("chineseVariants", migrated["localization"])
        self.assertNotIn("traditionalChineseDecision", migrated)

    def test_all_cli_help_commands_succeed_and_exclude_traditional_chinese(self):
        commands = [
            [],
            ["analysis"], ["compare"], ["decompile"], ["handoff"], ["import"],
            ["list"], ["process"], ["status"], ["translate"], ["update"],
            ["validate"], ["versions"],
        ]
        for sub in commands:
            proc = subprocess.run(
                [sys.executable, "-m", "scripts.workspace", *sub, "--help"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, f"Failed help for {sub}: {proc.stderr}")
            self.assertNotIn("--traditional-chinese", proc.stdout)
            if sub == ["analysis"]:
                self.assertNotIn("--target-language", proc.stdout)
                self.assertNotIn("--mode", proc.stdout)
                self.assertNotIn("--translation-review", proc.stdout)
            if sub in (["translate"], ["process"], ["update"]):
                self.assertIn("--target-language", proc.stdout)
                self.assertIn("--mode", proc.stdout)
                self.assertIn("--translation-review", proc.stdout)


if __name__ == "__main__":
    unittest.main()

import copy
import pickle
import shutil
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

from tools.analysis import analysis_path
from tools.common import ROOT, game_lock, output_language, read_json, safe_target, validate_json
from tools.extraction import archive_scripts
from tools.localization import detect, translation_index
from tools.renpy import condition, parse_source
from tools.source import discover, inventory, select
from tools.translation import assert_translation
from tools.walkthrough import canonical_path, render, verify_html
from tools.workflow import process, validate_outputs
from tools.workspace import arguments, run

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

    def test_english_default_and_invalid_config(self):
        path = self.workspace / "config.json"
        self.assertEqual(output_language(self.workspace), "en")
        path.write_text("{}", encoding="utf-8")
        self.assertEqual(output_language(self.workspace), "en")
        path.write_text('{"outputLanguage":"ZH-cn"}', encoding="utf-8")
        self.assertEqual(output_language(self.workspace), "zh-CN")
        path.write_text('{"outputLanguage":"../../zh"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unsupported outputLanguage"):
            run(arguments(["walkthrough", self.game.name]), self.workspace)
        self.assertFalse((self.game / "context").exists())

    def test_process_skip_resume_and_language_coexistence(self):
        before = inventory(self.entry)
        first = self.process()
        self.assertIn(first["status"], {"completed", "partial"}, first)
        self.assertEqual(first["validation"]["translation"]["status"], "SKIPPED")
        report = Path(first["report"]).read_text(encoding="utf-8")
        self.assertIn("| Translation | Skipped | SKIPPED | Reuse existing localization |", report)
        self.assertIn("walkthrough/index.en.html", report)
        self.assertNotIn("vn_workspace.rpy", report)
        self.assertFalse((self.game / "translation").exists())
        en = canonical_path(self.game, "en")
        en_before = en.read_bytes()
        self.process()
        self.assertEqual(en_before, en.read_bytes())
        second = self.process("zh-CN")
        self.assertIn(second["status"], {"completed", "partial"}, second)
        zh_data = read_json(canonical_path(self.game, "zh-CN"))
        def first_choice(data):
            return data["chapters"][0]["choices"][0]
        self.assertEqual(first_choice(read_json(en))["id"], first_choice(zh_data)["id"])
        self.assertEqual(first_choice(zh_data)["options"][0]["displayText"], "回应信号")
        self.assertEqual(first_choice(zh_data)["options"][0]["translationSource"], "existing-game-localization")
        self.assertEqual(en_before, en.read_bytes())
        self.assertEqual(before, inventory(self.entry))
        self.assertTrue((self.game / "context/processing-progress.zh-cn.json").is_file())
        self.assertIn("| 角色 | 关联角色 | 关系 | 可信度 |\n",
                      (self.game / "context/relationships.zh-cn.md").read_text(encoding="utf-8"))
        self.assertEqual(validate_outputs(self.game, "zh-CN", ("walkthrough",), self.workspace)[0]["status"], "PASS")

        config = self.workspace / "config.json"
        config.write_text('{"outputLanguage":"zh-TW"}', encoding="utf-8")
        zh_before = canonical_path(self.game, "zh-CN").read_bytes()
        run(arguments(["process", self.game.name]), self.workspace)
        tw = canonical_path(self.game, "zh-TW")
        tw_data = read_json(tw)
        self.assertEqual(tw_data["metadata"]["outputLanguage"], "zh-TW")
        self.assertIsNone(first_choice(tw_data)["options"][0]["displayText"])
        self.assertEqual(zh_before, canonical_path(self.game, "zh-CN").read_bytes())
        self.assertEqual(en_before, en.read_bytes())
        self.assertIn("# 角色關係", (self.game / "context/relationships.zh-tw.md").read_text(encoding="utf-8"))
        self.assertEqual(validate_outputs(self.game, "zh-TW", ("walkthrough",), self.workspace)[0]["status"], "WARNING")
        self.assertIn(str(tw.with_name("index.zh-tw.html")), run(arguments(["regenerate", "--all"]), self.workspace))

    def test_analysis_accepts_optional_evidence(self):
        _, fingerprint = inventory(self.entry)
        review = {"outputLanguage": "en", "sourceFingerprint": fingerprint, "relationships": {"rows": [{
            "character": "Keeper", "relatedCharacter": "Player", "relationship": "Asks for help",
            "originalCharacter": "The Keeper", "originalRelatedCharacter": "Player",
            "confidence": "Inferred",
        }], "RELATIONSHIP_DEVELOPMENT": {"text": "The keeper asks the player to answer the signal."}}}
        self.process(scope="analysis", analysis_review=review)
        report = self.game / "context/relationships.en.md"
        text = report.read_text(encoding="utf-8")
        self.assertIn("| Keeper (The Keeper) | Player | Asks for help | Inferred |\n", text)
        self.assertNotIn("## Source References", text)
        self.assertIn("The keeper asks the player to answer the signal.", text)
        evidence_path = analysis_path(self.game)
        before = evidence_path.read_bytes()
        validate_outputs(self.game, "en", ("analysis",), self.workspace)
        self.assertEqual(before, evidence_path.read_bytes())
        invalid = copy.deepcopy(review)
        invalid["relationships"]["rows"][0]["evidence"] = [{"file": "script.rpy", "line": 999}]
        with self.assertRaisesRegex(ValueError, "Invalid evidence for relationship row"):
            self.process(scope="analysis", analysis_review=invalid)

    def test_translation_gate_and_reviewed_patch(self):
        for path in (self.original / "game/tl/schinese").glob("*.rpy"):
            path.unlink()
        first = self.process()
        self.assertEqual(first["status"], "blocked", first)
        self.assertFalse((self.game / "translation").exists())
        self.assertFalse((self.game / "walkthrough").exists())
        self.assertIn(self.process(scope="walkthrough")["status"], {"completed", "partial"})
        self.assertFalse((self.game / "translation").exists())
        _, fingerprint = inventory(self.entry)
        review = {"sourceFingerprint": fingerprint, "strings": {
            "Answer the signal": "回应信号", "Leave the tower": "离开信号塔",
            "Wait at the pier": "在码头等候", "Search the shore": "搜索海岸",
        }, "dialogue": [
            {"id": "keeper_signal", "original": [["keeper", "Will you answer the signal?"]], "translated": ["你会回应信号吗？"]},
            {"id": "keeper_harbor", "original": [["keeper", "You can see the harbor from here."]],
             "translated": ["你可以从这里看到港口。"]},
            {"id": "home_quiet", "original": [[None, "The path is quiet."]], "translated": ["这条小路很安静。"]},
        ]}
        result = self.process(scope="translation", translation_review=review)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["validation"]["status"], "PASS")
        script = (self.game / "translation/game/tl/schinese/vn_workspace.rpy").read_text(encoding="utf-8")
        self.assertIn("translate schinese keeper_signal:", script)
        self.assertIn('language_titles["schinese"] = "简体中文"', script)
        result = self.process()
        self.assertIn(result["status"], {"completed", "partial"})
        report = Path(result["report"]).read_text(encoding="utf-8")
        self.assertIn("| Translation | Reused | PASS | translation/game/tl/schinese/vn_workspace.rpy |", report)
        self.assertIn("| Walkthrough | Walkthrough choices (", report)
        self.assertIn("walkthrough/index.en.html", report)

    def test_update_invalidates_affected_sources(self):
        self.process()
        path = canonical_path(self.game, "en")
        before = path.read_bytes()
        second = self.game / "original/Second"
        shutil.copytree(FIXTURE, second)
        (second / "game/options.rpy").write_text('define config.version = "2.0"\n', encoding="utf-8")
        self.entry = select(self.game, "2.0")
        result = self.process(scope="update")
        self.assertIn(result["status"], {"completed", "partial"}, result)
        self.assertIn("options.rpy", result["changes"]["changed"])
        self.assertIn("script.rpy", result["changes"]["unchanged"])
        self.assertEqual(read_json(path)["game"]["version"], "2.0")
        self.assertTrue(any(item.read_bytes() == before for item in
                            (self.game / "backups").glob("*/walkthrough/choices.en.json")))

    def test_read_only_write_target(self):
        with self.assertRaisesRegex(ValueError, "Read-only"):
            safe_target(self.original / "new.rpy", self.game)


    def test_sparse_reviews_stay_partial_and_preserve_prior_evidence(self):
        _, fingerprint = inventory(self.entry)
        content = {"text": "An analyzed line.", "evidence": [{"file": "script.rpy", "line": 6}]}
        base = {"sourceFingerprint": fingerprint, "outputLanguage": "en"}
        review = {**base, "reviewComplete": True, "characters": {"CHARACTER_NAME": content},
                  "relationships": {"RELATIONSHIP_DEVELOPMENT": content},
                  "story-summary": {"STORY_OVERVIEW": content},
                  "game-mechanics": {"MECHANICS_OVERVIEW": content}}
        run_result = self.process(analysis_review=review)
        self.assertEqual(run_result["status"], "partial", run_result)
        self.process(scope="analysis", analysis_review={**base, "story-summary": {"CHAPTER_SUMMARY": content}})
        relationships = (self.game / "context/relationships.en.md").read_text(encoding="utf-8")
        self.assertIn("An analyzed line.", relationships)
        self.assertEqual(read_json(self.game / "context/analysis-progress.json")["writeups"]["en"], "partial")

    def test_compatible_patch_updates_chinese_review_wording(self):
        (self.original / "game/tl/schinese/story.rpy").unlink()
        self.process(scope="analysis")
        analysis = read_json(analysis_path(self.game))
        options = [item for choices in analysis["scripts"]["script.rpy"]["choices"] for item in choices["options"]]
        review = {"sourceFingerprint": analysis["sourceFingerprint"], "outputLanguage": "zh-CN",
                  "choices": {item["id"]: "攻略用语" for item in options},
                  "chapters": [{"id": "signal", "title": "信号塔",
                                "choiceIds": [analysis["scripts"]["script.rpy"]["choices"][0]["id"]]}]}
        self.process("zh-CN", "walkthrough", walkthrough_review=review)
        before = read_json(canonical_path(self.game, "zh-CN"))
        self.assertEqual(before["chapters"][0]["choices"][0]["options"][0]["displayText"], "攻略用语")
        self.process("zh-CN", "translation", translation_review={
            "sourceFingerprint": analysis["sourceFingerprint"], "strings": {"Answer the signal": "回应信号"},
        })
        self.process("zh-CN", "walkthrough")
        after = read_json(canonical_path(self.game, "zh-CN"))
        self.assertEqual(after["chapters"][0]["title"], "信号塔")
        self.assertEqual(after["chapters"][0]["choices"][0]["options"][0]["displayText"], "回应信号")
        self.assertEqual(after["chapters"][0]["choices"][0]["options"][1]["displayText"], "攻略用语")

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

    def test_per_game_cli_lock_releases(self):
        with game_lock(self.game):
            with self.assertRaisesRegex(ValueError, "Another operation"):
                run(arguments(["analysis", self.game.name]), self.workspace)
        self.assertNotEqual(run(arguments(["analysis", self.game.name]), self.workspace)["status"], "failed")


class SharedTests(unittest.TestCase):
    def test_templates_schemas_and_embedded_data(self):
        for path in (ROOT / "templates/data").glob("*.json"):
            validate_json(path.stem, read_json(path))
        for language, data in read_json(ROOT / "templates/walkthrough/preview-data.json").items():
            data["game"]["title"] = "<script>test</script>"
            data["chapters"][0]["choices"][0]["prompt"]["original"] = "</script><script>test</script>"
            filename = ROOT / f"templates/walkthrough/preview.{language.lower()}.html"
            html = render(data, filename)
            self.assertNotIn("<script>test</script>", html)
            verify_html(html, data, filename)
            self.assertIn("../../assets/css/styles.css", html)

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

    def test_localization_content_and_variants(self):
        base = parse_source("script.rpy", (FIXTURE / "game/script.rpy").read_text(encoding="utf-8-sig"))
        parsed = {"script.rpy": base}
        localization = (FIXTURE / "game/tl/schinese/story.rpy").read_text(encoding="utf-8-sig")
        def check(text, hints=()):
            return detect(translation_index({"tl/translated.rpy": text}), parsed, hints)
        self.assertEqual(check(localization)["translationDecision"], "skip-existing")
        traditional = translation_index({"tl/tchinese.rpy": localization.replace("schinese", "tchinese")})
        self.assertEqual(detect(traditional, parsed, [])["translationDecision"], "requires-confirmation")
        self.assertEqual(detect(traditional, parsed, [], traditional="reuse")["translationDecision"], "skip-existing")
        self.assertEqual(detect(traditional, parsed, [], traditional="generate")["translationDecision"], "generate")
        self.assertEqual(check('translate schinese strings:\n    old "Answer the signal"\n    new "回应信号"\n')
                         ["existingChinese"]["coverageStatus"], "interface-only")
        self.assertEqual(check(localization.replace("The path is quiet.", "An older line."))
                         ["translationDecision"], "update-existing")
        self.assertEqual(check("# font here")["translationDecision"], "generate")
        self.assertEqual(check("", ["archive inaccessible"])["translationDecision"], "blocked")
        self.assertEqual(check(localization, ["archive inaccessible"])["translationDecision"], "requires-confirmation")
        self.assertEqual(detect({}, parsed, [], "zh-CN")["translationDecision"], "skip-native")

    def test_tokens_preserved(self):
        assert_translation("Hello, [name]! {b}Wait{/b}", "你好，[name]！{b}等一下{/b}")
        with self.assertRaisesRegex(ValueError, "placeholder"):
            assert_translation("Hello, [name]!", "你好！")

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

    def test_gitignore(self):
        files = ["games/Example/original/game/script.rpy", "games/Example/context/game-info.json",
                 "games/Example/translation/game/tl/schinese/a.rpy", "games/Example/walkthrough/index.en.html"]
        for path in files:
            self.assertEqual(subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT).returncode, 0, path)
        for path in ("games/.gitkeep", "templates/walkthrough/index.html", "tests/fixtures/moon-harbor/game/script.rpy"):
            self.assertEqual(subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT).returncode, 1, path)

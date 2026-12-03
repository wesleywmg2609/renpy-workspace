"""Centralized scoped validation with localized evidence reports."""
from .analysis import analysis_path, pending_path
from .common import LANGUAGES, ROOT, localized, read_json, validate_json
from .documents import messages, table_row, write_document
from .localization import translation_index
from .translation import (LEGACY_PATCH_HEADER, PATCH_HEADER, assert_translation, patch_info, patch_path, patch_progress,
                          registered_dialogue, render_patch, reviewed_dialogue, source_strings)
from .walkthrough import canonical_path, now, verify_data, verify_html

SCOPES = ("analysis", "translation", "walkthrough")


def validate_scope(game, info, scope, language, root=ROOT, write_report=True, source_matches=True, *, evidence=None):
    labels = messages(language, root)
    checked = []
    errors = []
    warnings = []
    display_scope = labels.get(scope, scope)
    directory = "context" if scope == "analysis" else scope
    interrupted = pending_path(game).exists()
    if (scope == "translation" and source_matches and not interrupted
            and info["localization"]["translationDecision"].startswith("skip")):
        status = "SKIPPED"
        directory = "context"
        checked.append(table_row(display_scope, status, labels["staticOnly"]))
    else:
        schema = {"analysis": "game-info", "translation": "translation-progress", "walkthrough": "choices"}[scope]
        try:
            if not source_matches:
                raise ValueError("Source inventory changed since the output was generated.")
            if interrupted:
                raise ValueError("Analysis was interrupted. Repeat the selected workflow to recover.")
            evidence = read_json(analysis_path(game)) if evidence is None else evidence
            if info["sourceFingerprint"] != evidence["sourceFingerprint"]:
                raise ValueError("Analysis source fingerprints differ.")
            if scope == "analysis":
                validate_json("game-info", info, root)
                validate_json("script-analysis", evidence, root)
                context = game / "context"
                found_glossary = False
                for variant in LANGUAGES.values():
                    path = context / localized("glossary.json", variant)
                    if path.is_file():
                        glossary = read_json(path)
                        validate_json("glossary", glossary, root)
                        if glossary.get("language", variant) != variant:
                            raise ValueError(f"Glossary language does not match its filename: {path.name}")
                        found_glossary = True
                if not found_glossary:
                    validate_json("glossary", read_json(context / "glossary.json"), root)
                progress = read_json(game / "context/analysis-progress.json")
                validate_json("analysis-progress", progress, root)
                if info["sourceFingerprint"] != progress["sourceFingerprint"]:
                    raise ValueError("Analysis source fingerprints differ.")
                warnings.extend(info["limitations"])
            elif scope == "translation":
                manifest = patch_info(game)
                if manifest is None:
                    raise ValueError("No generated translation patch.")
                validate_json("translation-patch-manifest", manifest, root)
                progress = patch_progress(game)
                validate_json(schema, progress, root)
                if manifest["sourceFingerprint"] != info["sourceFingerprint"] or progress["sourceFingerprint"] != info["sourceFingerprint"]:
                    raise ValueError("Translation patch is stale.")
                target = manifest["target"]
                if not isinstance(manifest["path"], str):
                    raise ValueError("Invalid managed translation patch path.")
                path = patch_path(game, target, recorded=manifest["path"], root=root)
                from .common import safe_target
                safe_target(path, game)
                script = path.read_text(encoding="utf-8")
                index = translation_index({str(path): script})[target]
                verified = list(reviewed_dialogue(evidence, manifest["dialogue"]))
                expected_script = render_patch(target, manifest["strings"], evidence, manifest["dialogue"],
                                               manifest.get("languageMenuLabel"))
                if script.startswith(LEGACY_PATCH_HEADER + "\n"):
                    script = PATCH_HEADER + script[len(LEGACY_PATCH_HEADER):]
                if script != expected_script or not set(manifest["strings"]) <= source_strings(evidence):
                    raise ValueError("Patch includes statements outside the reviewed source.")
                existing = evidence["localizations"].get(target, {"strings": {}, "dialogue": {}, "conflicts": []})
                for old, new in index["strings"].items():
                    assert_translation(old, new)
                actual_dialogue = {identity: block["translated"] for identity, block in index["dialogue"].items()}
                expected = {identity: [[item["speaker"], text, None] for item, text in statements]
                            for identity, statements in verified}
                if (index["conflicts"] or existing["conflicts"] or index["strings"] != manifest["strings"]
                        or actual_dialogue != expected or any(
                            registered_dialogue(identity, statements, existing["dialogue"])
                            for identity, statements in verified)
                        or set(index["strings"]).intersection(existing["strings"])):
                    raise ValueError("Patch differs from reviewed content or duplicates existing localization.")
                if manifest["status"] != "completed":
                    warnings.append(labels["partialLocalization"])
            else:
                canonical = canonical_path(game, language)
                data = read_json(canonical)
                verify_data(data, language, root)
                if (data["game"]["id"] != info["gameId"] or
                        data["game"]["version"] != (info["gameVersion"] or info["originalRoot"]) or
                        data["metadata"]["sourceFingerprint"] != info["sourceFingerprint"]):
                    raise ValueError("Walkthrough source or game differs from the current analysis.")
                html_path = canonical.with_name(localized("index.html", language))
                verify_html(html_path.read_text(encoding="utf-8"), data, html_path, root)
                if data["metadata"]["analysisStatus"] == "partial":
                    warnings.append(labels["partial"])
                for chapter in data["chapters"]:
                    for choice in chapter["choices"]:
                        ref = choice["source"]
                        if ref["file"] not in evidence["lineCounts"] or ref["line"] > evidence["lineCounts"][ref["file"]]:
                            raise ValueError("Walkthrough contains a stale source reference.")
        except (OSError, ValueError, TypeError, KeyError) as error:
            errors.append(str(error))
        status = "FAIL" if errors else "WARNING" if warnings else "PASS"
        checked.append(table_row(display_scope, status, labels["staticOnly"]))
    if write_report and not (scope == "translation" and directory == "context"):
        loc = info["localization"]
        decision = loc["translationDecision"]
        loc_status = labels.get(decision, labels["unknown"])
        values = {"GAME_TITLE": info["title"], "GAME_VERSION": info["gameVersion"] or info["originalRoot"],
                  "TASK": display_scope, "VALIDATION_DATE": now(), "STATUS": status,
                  "PASSED": int(status == "PASS"), "FAILED": int(status == "FAIL"), "WARNINGS": len(warnings),
                  "SKIPPED": int(status == "SKIPPED"), "UNRESOLVED": len(warnings), "CHECK_ROWS": "\n".join(checked),
                  "ERRORS": "\n".join("- " + text for text in errors) or labels["none"],
                  "WARNING_DETAILS": "\n".join("- " + text for text in warnings) or labels["none"],
                  "VERIFICATION_SCOPE": labels["staticOnly"], "SKIP_REASONS": labels["none"],
                  "LOCALIZATION_VERIFICATION": loc_status + " · " + labels["staticOnly"],
                  "UNRESOLVED_FINDINGS": "\n".join("- " + text for text in warnings) or labels["none"]}
        path = game / directory / localized("validation-report.md", language)
        write_document(path, "validation-report", language, values, game, root)
    return {"scope": scope, "status": status, "errors": errors, "warnings": warnings}

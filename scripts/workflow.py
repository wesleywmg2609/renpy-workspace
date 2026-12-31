"""Orchestrate independent stages and the unified tracking state."""
from .analysis import ensure_analysis, ensure_glossary, read_analysis_cache
from .common import (DEFAULT_TARGET_LANGUAGE, DEFAULT_TRANSLATION_FILENAME, DEFAULT_TRANSLATION_MODE, ROOT,
                     atomic_write, backup_existing, game_lock, load_config, localized,
                     normalize_source_language, normalize_target_language, normalize_translation_mode,
                     now, read_json, template, validate_json, version_for_fingerprint, write_json)
from .documents import document_text, messages, review_paths, saved_review
from .localization import select_translation_mode
from .source import attach_export, inventory, select
from .source_exclusions import migrate_source_exclusions
from .tracking import (current_section, load_progress, migrate_tracking, render_reports, save_progress,
                       save_validation, status_view, sync_validation, write_changed)
from .translation import create_patch, patch_info
from .validation import SCOPES, validate_scope


def backup_review(path, game, language, workflow, info, prior_info):
    if path.is_file():
        review = read_json(path)
        version = version_for_fingerprint(review.get("sourceFingerprint"), info, prior_info)
        backup_existing(path, game, workflow=workflow, release_version=version, language=language)


def generate_translation(game, info, evidence, language, review=None, root=ROOT, *,
                         target_language=DEFAULT_TARGET_LANGUAGE, mode=DEFAULT_TRANSLATION_MODE,
                         workflow="translation", prior_info=None, entry=None,
                         translation_filename=DEFAULT_TRANSLATION_FILENAME, package_zip=None):
    target_language = normalize_target_language(target_language)
    mode = normalize_translation_mode(mode)
    resolution = select_translation_mode(info["localization"], target_language, mode)
    selected_mode = resolution["selectedMode"]
    if review is not None and selected_mode in {"export", "convert"}:
        raise ValueError(f"--translation-review cannot be used with --mode {selected_mode}.")
    ensure_glossary(game, info, target_language, root)

    if selected_mode in {"export", "convert"}:
        return create_patch(
            game, info, evidence, language, None, root,
            target_language=target_language, mode=mode, workflow=workflow, entry=entry,
            translation_filename=translation_filename, package_zip=package_zip,
        )

    name = "translation-review"
    review_path, legacy = review_paths(game, target_language)
    previous, submitted = saved_review(review_path, review, info["sourceFingerprint"], legacy=legacy)
    for source_review in (previous, submitted):
        if source_review and source_review.get("targetLanguage") and source_review["targetLanguage"] != target_language:
            raise ValueError(
                f"Review targetLanguage ({source_review['targetLanguage']}) does not match {target_language}."
            )
    merged = {**template(name, root), **previous, **submitted} if previous or submitted else {}
    if merged:
        merged["targetLanguage"] = target_language
        validate_json(name, merged, root)
    if submitted and previous:
        for key in ("strings", "characterVoices", "companion"):
            merged[key] = {**previous.get(key, {}), **submitted.get(key, {})}
        dialogue = {row["id"]: row for row in previous.get("dialogue", [])}
        dialogue.update((row["id"], row) for row in submitted.get("dialogue", []))
        merged["dialogue"] = list(dialogue.values())
    status, details = create_patch(
        game, info, evidence, language, merged, root,
        target_language=target_language, mode=mode, workflow=workflow, entry=entry,
        translation_filename=translation_filename, package_zip=package_zip,
    )
    if status != "blocked" and merged and (merged != previous or not review_path.is_file()):
        backup_review(review_path, game, target_language, workflow, info, prior_info)
        write_json(review_path, merged, game)
    return status, details


def process(game, entry, language, scope="process", *, source_language=None,
            target_language=DEFAULT_TARGET_LANGUAGE, mode=DEFAULT_TRANSLATION_MODE,
            translation_review=None, translation_filename=None, package_zip=None, root=ROOT):
    if scope not in {"analysis", "translation", "process", "update"}:
        raise ValueError(f"Unknown processing scope: {scope}")
    source_language = normalize_source_language(source_language)
    target_language = normalize_target_language(target_language)
    mode = normalize_translation_mode(mode)
    if scope != "analysis" and translation_review is not None and mode in {"export", "convert"}:
        raise ValueError(f"--translation-review cannot be used with --mode {mode}.")

    with game_lock(game):
        migrate_source_exclusions(game)
        migrate_tracking(game, language, root)
        files, fingerprint = inventory(entry)
        prior_info = read_analysis_cache(game / "context/game-info.json")
        info = {"title": game.name, "gameVersion": entry["version"], "originalRoot": entry["selection"],
                "sourceFingerprint": fingerprint, "sourceLanguage": source_language}
        stage = "analysis"
        outcomes = {}
        changes = {}
        details = {}
        try:
            info, evidence, changes, reused = ensure_analysis(
                game, entry, files, fingerprint, source_language, root, workflow=scope,
            )
            if scope != "translation":
                outcomes["analysis"] = validate_scope(
                    game, info, "analysis", language, root, write_report=scope != "analysis", evidence=evidence,
                )
            if scope == "analysis":
                status = "reused" if reused else "partial" if evidence["limitations"] else "completed"
                if outcomes["analysis"]["status"] == "FAIL":
                    status = "failed"
                    current = load_progress(game)["analysis"]
                    save_progress(game, info, "analysis", {**current, "status": "failed",
                                  "reason": "static-validation-failed"}, root)
                return {"status": status, "changes": changes, "validation": outcomes["analysis"]}
            if outcomes.get("analysis", {}).get("status") != "FAIL":
                stage = "translation"
                progress = load_progress(game)
                previous = current_section(progress["translation"].get(target_language), progress)
                save_progress(game, info, stage, {**previous, "status": "in-progress",
                              "requestedMode": mode, "startedAt": now()}, root, target=target_language)
                if translation_filename is None:
                    translation_filename = load_config(root).translation_filename
                status, details = generate_translation(
                    game, info, evidence, language, translation_review, root,
                    target_language=target_language, mode=mode, workflow=scope, prior_info=prior_info,
                    entry=entry, translation_filename=translation_filename, package_zip=package_zip,
                )
                if status == "blocked":
                    coverage = details.get("coverage", {})
                    total = sum(part["total"] for part in coverage.values())
                    save_progress(game, info, stage, {
                        "status": "blocked", "requestedMode": mode, "selectedMode": details.get("selectedMode"),
                        "blockingReason": details.get("reason"), "reviewStatus": details.get("reviewStatus"),
                        "lastUpdated": now(), "coverage": coverage, "provenance": details.get("provenance"),
                        "summary": {"total": total, "completed": 0, "pending": total, "failed": 0, "reviewed": 0},
                    }, root, target=target_language)
                else:
                    outcomes[stage] = validate_scope(
                        game, info, stage, language, root, write_report=scope != "translation",
                        target_language=target_language, evidence=evidence,
                    )
                if scope == "translation":
                    keys = ("targetLanguage", "requestedMode", "selectedMode", "provenance", "reviewStatus",
                            "path", "zipPath", "coverage", "reason")
                    result = {"status": status, **{key: details[key] for key in keys if key in details}}
                    if stage in outcomes:
                        result["validation"] = outcomes[stage]
                        if outcomes[stage]["status"] == "FAIL":
                            result["status"] = "failed"
                            current = load_progress(game)["translation"][target_language]
                            save_progress(game, info, stage, {**current, "status": "failed",
                                          "reason": "static-validation-failed"}, root, target=target_language)
                        elif outcomes[stage]["status"] == "WARNING" and status in {"completed", "reused"}:
                            result["status"] = "partial"
                    return result
        except (ValueError, OSError, KeyError, TypeError) as error:
            save_progress(game, info, stage, {
                "status": "failed", "lastUpdated": now(), "errors": [str(error)],
                **({"requestedMode": mode} if stage == "translation" else {}),
            }, root, target=target_language)
            if scope in SCOPES:
                raise
        finally:
            progress = load_progress(game)
            sync_validation(game, progress, root)
            render_reports(game, language, root)

        view = status_view(game, target_language, language)
        if scope == "update" and outcomes.get("analysis", {}).get("status") != "FAIL" and "analysis" in outcomes:
            write_changelog(game, info, changes, view, outcomes, language, root)
        result = {
            "status": view["status"], "targetLanguage": target_language, "requestedMode": mode,
            "selectedMode": view["translation"].get("selectedMode"), "report": str(game / "progress.md"),
            "progress": str(game / "progress.json"), "changes": changes, "validation": outcomes,
            "warnings": [warning for outcome in outcomes.values() for warning in outcome["warnings"]],
            "errors": [*view["analysis"].get("errors", []), *view["translation"].get("errors", []),
                       *(error for outcome in outcomes.values() for error in outcome["errors"])],
        }
        if view["status"] == "blocked":
            result["blockingReason"] = view["translation"].get("blockingReason")
            result["coverage"] = view["translation"].get("coverage")
        return result


def write_changelog(game, info, changes, view, outcomes, language, root):
    labels = messages(language, root)
    path = game / "context" / localized("changelog.md", language)
    previous = path.read_text(encoding="utf-8") if path.is_file() else ""
    marker = f'<!-- source: {info["sourceFingerprint"]} -->'
    if marker in previous:
        return
    translation = view["translation"]
    fields = {
        "GAME_TITLE": info["title"], "GAME_VERSION": info["gameVersion"] or info["originalRoot"], "DATE": now(),
        "LOCALIZATION_CHANGES": ", ".join(info["localization"].get("availableLanguages", [])) or labels["none"],
        "TRANSLATION_UPDATES": labels.get(translation.get("status"), labels["unknown"]),
        "VALIDATION_RESULTS": ", ".join(f"{labels[scope]}: {result['status']}" for scope, result in outcomes.items()),
        "KNOWN_ISSUES": "\n".join(info["limitations"] + translation.get("errors", [])) or labels["none"],
    }
    fields.update({key.upper(): "\n".join(changes.get(key, [])) or labels["none"]
                   for key in ("added", "changed", "removed")})
    report = document_text("changelog", language, fields, root)
    atomic_write(path, report + "\n" + marker + "\n" + ("\n" + previous if previous else ""), game)


def validate_outputs(game, language, scopes=SCOPES, root=ROOT, *, target_language=DEFAULT_TARGET_LANGUAGE):
    with game_lock(game):
        migrate_source_exclusions(game)
        migrate_tracking(game, language, root)
        info = read_json(game / "context/game-info.json")
        progress = load_progress(game)
        validate_json("progress", progress, root)
        write_changed(game / "progress.json", progress, game)
        entry = attach_export(game, select(game, info["originalRoot"]), info.get("sourceExport"))
        _, fingerprint = inventory(entry)
        results = []
        for scope in scopes:
            if scope == "translation" and patch_info(game, target_language) is None:
                result = {"scope": scope, "targetLanguage": target_language, "status": "PENDING",
                          "errors": [], "warnings": []}
                save_validation(game, info, scope, result, root, target=target_language, status="pending")
            else:
                result = validate_scope(
                    game, info, scope, language, root, source_matches=fingerprint == info["sourceFingerprint"],
                    target_language=target_language,
                )
            results.append(result)
        sync_validation(game, load_progress(game), root)
        render_reports(game, language, root)
        return results

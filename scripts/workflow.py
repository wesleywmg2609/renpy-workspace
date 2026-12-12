"""Orchestrate independent stages and per-language checkpoints."""
from .analysis import ensure_analysis, ensure_glossary, read_analysis_cache
from .common import (DEFAULT_TARGET_LANGUAGE, DEFAULT_TRANSLATION_FILENAME, DEFAULT_TRANSLATION_MODE, ROOT,
                     backup_existing, load_config, localized,
                     localized_target, normalize_source_language, normalize_target_language,
                     normalize_translation_mode, now, read_json, template, validate_json,
                     version_for_fingerprint, write_json)
from .documents import document_text, messages, processing_report_version, saved_review, table_row, write_document
from .localization import select_translation_mode
from .source import inventory
from .translation import create_patch, patch_info, patch_progress
from .validation import SCOPES, validate_scope


def backup_review(path, game, language, workflow, info, prior_info):
    if path.is_file():
        review = read_json(path)
        version = version_for_fingerprint(review.get("sourceFingerprint"), info, prior_info)
        backup_existing(path, game, workflow=workflow, release_version=version, language=language)


def generate_translation(game, info, evidence, language, review=None, root=ROOT, *,
                         target_language=DEFAULT_TARGET_LANGUAGE, mode=DEFAULT_TRANSLATION_MODE,
                         workflow="translation", prior_info=None, entry=None,
                         translation_filename=DEFAULT_TRANSLATION_FILENAME):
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
            translation_filename=translation_filename,
        )

    context = game / "context"
    name = "translation-review"
    directory = game / "translation"
    review_path = directory / localized("review.json", target_language)
    legacy = (
        directory / localized("checkpoint.json", target_language),
        directory / localized("translation-checkpoint.json", target_language),
        context / localized("translation-review.json", target_language),
    ) if target_language == DEFAULT_TARGET_LANGUAGE else ()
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
        translation_filename=translation_filename,
    )
    if status != "blocked" and merged and (merged != previous or not review_path.is_file()):
        backup_review(review_path, game, target_language, workflow, info, prior_info)
        write_json(review_path, merged, game)
    return status, details


def process(game, entry, language, scope="process", *, source_language=None,
            target_language=DEFAULT_TARGET_LANGUAGE, mode=DEFAULT_TRANSLATION_MODE,
            translation_review=None, translation_filename=None, root=ROOT):
    if scope not in {*SCOPES, "process", "update"}:
        raise ValueError(f"Unknown processing scope: {scope}")
    source_language = normalize_source_language(source_language)
    target_language = normalize_target_language(target_language)
    mode = normalize_translation_mode(mode)
    if scope in {"translation", "process", "update"} and translation_review is not None and mode in {"export", "convert"}:
        raise ValueError(f"--translation-review cannot be used with --mode {mode}.")

    files, fingerprint = inventory(entry)
    prior_info = read_analysis_cache(game / "context/game-info.json")
    if scope == "analysis":
        info, evidence, changes, reused = ensure_analysis(
            game, entry, files, fingerprint, source_language, root, workflow="analysis",
        )
        result = {"status": "reused" if reused else info["analysisStatus"], "changes": changes}
        result["validation"] = validate_scope(game, info, "analysis", language, root, evidence=evidence)
        if result["validation"]["status"] == "FAIL":
            result["status"] = "failed"
        elif result["validation"]["status"] == "WARNING" and result["status"] in {"completed", "reused"}:
            result["status"] = "partial"
        return result

    if translation_filename is None:
        translation_filename = load_config(root).translation_filename

    if scope == "translation":
        info, evidence, changes, reused = ensure_analysis(
            game, entry, files, fingerprint, source_language, root, workflow="translation",
        )
        status, details = generate_translation(
            game, info, evidence, language, translation_review, root,
            target_language=target_language, mode=mode, workflow="translation",
            prior_info=prior_info, entry=entry, translation_filename=translation_filename,
        )
        result = {
            "status": status,
            "targetLanguage": target_language,
            "requestedMode": details["requestedMode"],
            "selectedMode": details["selectedMode"],
            "provenance": details["provenance"],
            "reviewStatus": details["reviewStatus"],
        }
        for key in ("path", "zipPath", "coverage", "reason"):
            if key in details:
                result[key] = details[key]
        if result["status"] != "blocked":
            result["validation"] = validate_scope(
                game, info, "translation", language, root, target_language=target_language, evidence=evidence,
            )
            if result["validation"]["status"] == "FAIL":
                result["status"] = "failed"
            elif result["validation"]["status"] == "WARNING" and result["status"] in {"completed", "reused"}:
                result["status"] = "partial"
        return result

    labels = messages(language, root)
    path = game / "context" / localized_target("processing-progress.json", target_language, language)
    previous = read_json(path) if path.is_file() else None
    progress = template("processing-progress", root)
    progress.update(
        gameId=previous["gameId"] if previous else game.name,
        gameVersion=entry["version"],
        sourceFingerprint=fingerprint,
        outputLanguage=language,
        targetLanguage=target_language,
        requestedMode=mode,
        selectedMode=None,
    )
    if previous and (previous["sourceFingerprint"] != fingerprint
                     or previous.get("stages", {}).keys() != progress["stages"].keys()):
        backup_existing(path, game, workflow=scope, release_version=previous.get("gameVersion"), language=language)
    outcomes = {}
    info = None
    change_summary = {}
    translation_coverage = labels["unknown"]
    translation_details = {}

    def checkpoint(stage, status, verification=None):
        progress["currentStage"] = stage
        progress["stages"][stage]["status"] = status
        progress["stages"][stage]["updatedAt"] = now()
        if verification:
            progress["stages"][stage]["validationStatus"] = verification
        if status in {"completed", "reused", "skipped"}:
            progress["lastCheckpoint"] = stage
        progress["lastUpdated"] = now()
        validate_json("processing-progress", progress, root)
        write_json(path, progress, game)

    progress["status"] = "running"
    checkpoint("preflight", "completed")
    stage = "analysis"
    try:
        checkpoint(stage, "running")
        info, evidence, change_summary, reused = ensure_analysis(
            game, entry, files, fingerprint, source_language, root, workflow=scope,
        )
        progress["gameId"] = info["gameId"]
        if previous and previous["sourceFingerprint"] == fingerprint and not any(
                change_summary.get(key) for key in ("added", "changed", "removed")):
            change_summary = previous.get("changes", change_summary)
        progress["changes"] = change_summary
        outcomes[stage] = validate_scope(game, info, stage, language, root, evidence=evidence)
        if outcomes[stage]["status"] == "FAIL":
            raise ValueError("; ".join(outcomes[stage]["errors"]))
        analysis_status = "partial" if outcomes[stage]["status"] == "WARNING" else "reused" if reused else "completed"
        checkpoint(stage, analysis_status, outcomes[stage]["status"])
        checkpoint("localizationDetection", "completed")
        stage = "translation"
        checkpoint(stage, "running")
        translation_status, translation_details = generate_translation(
            game, info, evidence, language, translation_review, root,
            target_language=target_language, mode=mode, workflow=scope,
            prior_info=prior_info, entry=entry, translation_filename=translation_filename,
        )
        progress["selectedMode"] = translation_details.get("selectedMode")
        translation_stage = progress["stages"][stage]
        translation_stage["targetLanguage"] = target_language
        translation_stage["requestedMode"] = translation_details.get("requestedMode", mode)
        translation_stage["selectedMode"] = translation_details.get("selectedMode")
        translation_stage["decision"] = translation_details.get("selectedMode") or mode
        translation_stage["required"] = translation_details.get("selectedMode") == "generate"
        translation_stage["provenance"] = translation_details.get("provenance")
        if translation_status == "blocked":
            progress["warnings"].append(translation_details.get("reason") or "reviewed-translations-required")
            checkpoint(stage, "blocked")
        else:
            outcomes[stage] = validate_scope(
                game, info, stage, language, root, target_language=target_language, evidence=evidence,
            )
            if outcomes[stage]["status"] == "FAIL":
                raise ValueError("; ".join(outcomes[stage]["errors"]))
            translation_stage["output"] = patch_info(game, target_language)["path"]
            translation_stage["zipPath"] = translation_details.get("zipPath")
            summary = patch_progress(game, target_language)["summary"]
            translation_coverage = f'{summary["completed"]} / {summary["total"]}'
            checkpoint(stage, translation_status, outcomes[stage]["status"])
            stage = "finalValidation"
            final = "WARNING" if any(result["status"] == "WARNING" for result in outcomes.values()) else "PASS"
            checkpoint(stage, "partial" if final == "WARNING" else "completed", final)
    except (ValueError, OSError, KeyError, TypeError) as error:
        progress["errors"].append(str(error))
        checkpoint(stage, "failed", "FAIL")

    states = {item["status"] for item in progress["stages"].values()}
    overall = ("failed" if "failed" in states else "blocked" if "blocked" in states
               else "partial" if "partial" in states else "completed")
    progress["status"] = overall
    progress["limitations"] = info["limitations"] if info else []
    checkpoint(stage, progress["stages"][stage]["status"])
    if info:
        info.pop("walkthroughStatus", None)
        info.update(
            processingStatus=overall,
            translationStatus=progress["stages"]["translation"]["status"],
            validationStatus="FAIL" if overall == "failed" else "WARNING" if overall in {"blocked", "partial"} else "PASS",
        )
        validate_json("game-info", info, root)
        write_json(game / "context" / "game-info.json", info, game)

    localization = (info or {}).get("localization", {})
    variants = localization.get("chineseVariants", {})
    detected_variants = [variant for variant, item in variants.items() if isinstance(item, dict)]
    primary_loc = variants.get(target_language) or next((item for item in variants.values() if isinstance(item, dict)), {})
    report = game / "context" / localized_target("processing-report.md", target_language, language)
    stage_statuses = {
        key: labels["partialStatus"] if item["status"] == "partial" else labels.get(item["status"], item["status"])
        for key, item in progress["stages"].items()
    }
    selected_mode = translation_details.get("selectedMode")
    values = {
        "GAME_TITLE": game.name,
        "GAME_VERSION": entry["version"] or entry["selection"],
        "DATE": now(),
        "PROCESSING_STATUS": labels["partialStatus"] if overall == "partial" else labels.get(overall, overall),
        "STAGE_ROWS": "\n".join(table_row(
            labels.get(key, key), stage_statuses[key],
            item.get("validationStatus", "—"),
            item.get("output", labels.get(item.get("skipReason"), "—")),
        ) for key, item in progress["stages"].items()),
        "CHINESE_DETECTED": labels.get(str(bool(detected_variants)).lower(), labels["unknown"]),
        "CHINESE_VARIANT": ", ".join(detected_variants) or labels["none"],
        "LOCALIZATION_COVERAGE": labels.get(primary_loc.get("coverageStatus"), labels["absent"]),
        "LOCALIZATION_COMPATIBILITY": labels.get(primary_loc.get("versionCompatibility"), labels["unknown"]),
        "TRANSLATION_ACTION": labels.get(selected_mode, selected_mode or labels["unknown"]),
        "TRANSLATION_REQUIRED": labels.get(str(selected_mode == "generate").lower(), labels["unknown"]),
        "DECISION_REASON": labels.get(translation_details.get("reason"), labels["unknown"]),
        "LOCALIZATION_VERIFICATION": labels["staticOnly"],
        "ANALYSIS_STATUS": stage_statuses["analysis"],
        "TRANSLATION_STATUS": stage_statuses["translation"],
        "TRANSLATION_COVERAGE": translation_coverage,
        "REUSED_WORK": ", ".join(labels.get(key, key) for key, item in progress["stages"].items()
                                 if item["status"] == "reused") or labels["none"],
        "COMPLETED_WORK": ", ".join(labels.get(key, key) for key, item in progress["stages"].items()
                                    if item["status"] == "completed") or labels["none"],
        "SKIPPED_WORK": ", ".join(labels.get(key, key) for key, item in progress["stages"].items()
                                  if item["status"] == "skipped") or labels["none"],
        "BLOCKED_WORK": "\n".join("- " + issue for issue in progress["errors"] + [
            labels.get(warning, warning) for warning in progress["warnings"]]) or labels["none"],
        "VALIDATION_SUMMARY": labels["staticOnly"],
        "LIMITATIONS": "\n".join(progress["limitations"]) or labels["none"],
        "OUTPUT_ROWS": "\n".join(table_row(labels.get(key, key), item["output"])
                                 for key, item in progress["stages"].items() if "output" in item) or labels["none"],
    }
    report_version = processing_report_version(report, game, language, root)
    backup_existing(report, game, workflow=scope, release_version=report_version, language=language)
    write_document(report, "processing-report", language, values, game, root)
    if scope == "update" and info:
        update_path = game / "context" / localized("changelog.md", language)
        existing = update_path.read_text(encoding="utf-8") if update_path.is_file() else ""
        update_fields = {
            **values,
            "ADDED": "\n".join(change_summary.get("added", [])) or labels["none"],
            "CHANGED": "\n".join(change_summary.get("changed", [])) or labels["none"],
            "REMOVED": "\n".join(change_summary.get("removed", [])) or labels["none"],
        }
        marker = f"<!-- source: {fingerprint} -->"
        if marker not in existing:
            text = document_text("changelog", language, update_fields, root)
            from .common import atomic_write
            atomic_write(update_path, text + "\n" + marker + "\n" + ("\n" + existing if existing else ""), game)
    return {
        "status": overall,
        "targetLanguage": target_language,
        "requestedMode": mode,
        "selectedMode": selected_mode,
        "report": str(report),
        "progress": str(path),
        "changes": change_summary,
        "validation": outcomes,
        "warnings": progress["warnings"],
        "errors": progress["errors"],
    }


def validate_outputs(game, language, scopes=SCOPES, root=ROOT, *, target_language=DEFAULT_TARGET_LANGUAGE):
    from .source import attach_export, select
    info = read_json(game / "context/game-info.json")
    entry = attach_export(game, select(game, info["originalRoot"]), info.get("sourceExport"))
    _, fingerprint = inventory(entry)
    return [
        validate_scope(
            game, info, scope, language, root,
            source_matches=fingerprint == info["sourceFingerprint"],
            target_language=target_language,
        )
        for scope in scopes
    ]

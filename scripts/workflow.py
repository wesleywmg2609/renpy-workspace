"""Orchestrate independent stages and per-language checkpoints."""
from .analysis import ensure_analysis, read_analysis_cache
from .common import (ROOT, TRANSLATION_LANGUAGE, backup_existing, localized, read_json, template,
                     validate_json, version_for_fingerprint, write_json)
from .documents import messages, processing_report_version, saved_review, table_row, write_document
from .source import inventory
from .translation import create_patch, patch_info, patch_progress
from .validation import SCOPES, validate_scope
from .walkthrough import build_choices, canonical_path, generate, now

STAGES = ("preflight", "analysis", "localizationDetection", "translation", "walkthrough", "finalValidation")


def backup_review(path, game, language, workflow, info, prior_info):
    if path.is_file():
        review = read_json(path)
        version = version_for_fingerprint(review.get("sourceFingerprint"), info, prior_info)
        backup_existing(path, game, workflow=workflow, release_version=version, language=language)


def generate_translation(game, info, evidence, language, review=None, root=ROOT, *,
                         workflow="translation", prior_info=None):
    decision = info["localization"]["translationDecision"]
    if decision in {"blocked", "requires-confirmation"} or decision.startswith("skip"):
        return create_patch(game, info, evidence, language, review, root, workflow=workflow)
    context = game / "context"
    name = "translation-review"
    directory = game / "translation"
    review_path = directory / localized("review.json", TRANSLATION_LANGUAGE)
    previous, submitted = saved_review(
        review_path, review, info["sourceFingerprint"], legacy=(
            directory / localized("checkpoint.json", TRANSLATION_LANGUAGE),
            directory / localized("translation-checkpoint.json", TRANSLATION_LANGUAGE),
            context / localized("translation-review.json", TRANSLATION_LANGUAGE),
        ),
    )
    merged = {**template(name, root), **previous, **submitted} if previous or submitted else {}
    if merged:
        validate_json(name, merged, root)
    if submitted and previous:
        for key in ("strings", "characterVoices"):
            merged[key] = {**previous.get(key, {}), **submitted.get(key, {})}
        dialogue = {row["id"]: row for row in previous.get("dialogue", [])}
        dialogue.update((row["id"], row) for row in submitted.get("dialogue", []))
        merged["dialogue"] = list(dialogue.values())
    status, strings = create_patch(game, info, evidence, language, merged, root, workflow=workflow)
    if status != "blocked" and merged and (merged != previous or not review_path.is_file()):
        backup_review(review_path, game, TRANSLATION_LANGUAGE, workflow, info, prior_info)
        write_json(review_path, merged, game)
    return status, strings


def generate_walkthrough(game, info, evidence, language, review=None, strings=None, root=ROOT, *,
                         workflow="walkthrough", prior_info=None):
    canonical = canonical_path(game, language)
    if (strings is None and language == TRANSLATION_LANGUAGE
            and not info["localization"]["translationDecision"].startswith("skip")):
        manifest = patch_info(game)
        if manifest and manifest["sourceFingerprint"] == info["sourceFingerprint"]:
            strings = manifest["strings"]
    destination = canonical.with_name(localized("index.html", language))
    name = "walkthrough-review"
    review_path = game / "walkthrough" / localized("review.json", language)
    legacy = (review_path.with_name(localized("notes.json", language)),
              review_path.with_name(localized("walkthrough-notes.json", language)),
              game / "context" / localized("walkthrough-review.json", language))
    previous_review, submitted = saved_review(review_path, review, info["sourceFingerprint"], language, legacy=legacy)
    merged = {**template(name, root), **previous_review, **submitted} if previous_review or submitted else {}
    if merged:
        validate_json(name, merged, root)
    for key in ("choices", "captionEvidence"):
        if key in submitted:
            merged[key] = {**previous_review.get(key, {}), **submitted[key]}
    if "annotations" in submitted:
        annotations = {(item["choiceId"], item["optionId"]): item for item in previous_review.get("annotations", [])}
        for item in submitted["annotations"]:
            key = item["choiceId"], item["optionId"]
            annotations[key] = {**annotations.get(key, {}), **item}
        merged["annotations"] = list(annotations.values())
    data = build_choices(info, evidence, language, messages(language, root), merged,
                         strings if language == TRANSLATION_LANGUAGE else {}, root)
    if canonical.is_file():
        previous = read_json(canonical)
        if previous["metadata"].get("sourceFingerprint") != info["sourceFingerprint"]:
            version = previous.get("game", {}).get("version")
            backup_existing(canonical, game, workflow=workflow, release_version=version, language=language)
            backup_existing(destination, game, workflow=workflow, release_version=version, language=language)
        elif not submitted:
            data["metadata"]["generatedAt"] = previous["metadata"]["generatedAt"]
            if previous == data and validate_scope(
                    game, info, "walkthrough", language, root, write_report=False, evidence=evidence)["status"] != "FAIL":
                if merged and (merged != previous_review or not review_path.is_file()):
                    backup_review(review_path, game, language, workflow, info, prior_info)
                    write_json(review_path, merged, game)
                status = "reused" if data["metadata"]["analysisStatus"] == "completed" else "partial"
                return status, destination
            data["metadata"]["generatedAt"] = now()
    generate(data, destination, game, root, canonical)
    if merged and (merged != previous_review or not review_path.is_file()):
        backup_review(review_path, game, language, workflow, info, prior_info)
        write_json(review_path, merged, game)
    return data["metadata"]["analysisStatus"], destination


def process(game, entry, language, scope="process", *, source_language=None,
            translation_review=None, walkthrough_review=None, root=ROOT, traditional=None):
    files, fingerprint = inventory(entry)
    prior_info = read_analysis_cache(game / "context/game-info.json")
    if scope in {"analysis", "translation", "walkthrough"}:
        info, evidence, changes, reused = ensure_analysis(
            game, entry, files, fingerprint, source_language, root, traditional,
            glossary_language=TRANSLATION_LANGUAGE if scope == "translation" else language, workflow=scope,
        )
        if scope == "analysis":
            result = {"status": "reused" if reused else info["analysisStatus"], "changes": changes}
        elif scope == "translation":
            status, _ = generate_translation(
                game, info, evidence, language, translation_review, root, workflow=scope, prior_info=prior_info)
            result = {"status": status, "decision": info["localization"]["translationDecision"]}
        else:
            status, destination = generate_walkthrough(
                game, info, evidence, language, walkthrough_review, root=root, workflow=scope, prior_info=prior_info)
            result = {"status": status, "path": str(destination)}
        if result["status"] != "blocked":
            result["validation"] = validate_scope(game, info, scope, language, root, evidence=evidence)
            if result["validation"]["status"] == "FAIL":
                result["status"] = "failed"
            elif result["validation"]["status"] == "WARNING" and result["status"] in {"completed", "reused"}:
                result["status"] = "partial"
        return result

    labels = messages(language, root)
    path = game / "context" / localized("processing-progress.json", language)
    previous = read_json(path) if path.is_file() else None
    progress = template("processing-progress", root)
    progress.update(gameId=previous["gameId"] if previous else game.name,
                    gameVersion=entry["version"], sourceFingerprint=fingerprint, outputLanguage=language)
    if previous and previous["sourceFingerprint"] != fingerprint:
        backup_existing(path, game, workflow=scope, release_version=previous.get("gameVersion"), language=language)
    outcomes = {}
    info = None
    change_summary = {}
    translation_coverage = labels["unknown"]
    walkthrough_coverage = labels["unknown"]
    walkthrough_translation_source = labels["unknown"]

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
            game, entry, files, fingerprint, source_language, root, traditional, workflow=scope,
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
        translation_status, strings = generate_translation(
                game, info, evidence, language, translation_review, root, workflow=scope, prior_info=prior_info)
        translation_stage = progress["stages"][stage]
        translation_stage["decision"] = info["localization"]["translationDecision"]
        translation_stage["required"] = info["localization"]["translationRequired"]
        if translation_status == "blocked":
            progress["warnings"].append(("reviewed-translations-required" if info["localization"]["translationRequired"]
                                         else info["localization"]["decisionReason"] or "reviewed-translations-required"))
            checkpoint(stage, "blocked")
        else:
            outcomes[stage] = validate_scope(game, info, stage, language, root, evidence=evidence)
            if outcomes[stage]["status"] == "FAIL":
                raise ValueError("; ".join(outcomes[stage]["errors"]))
            if translation_status == "skipped":
                translation_stage["skipReason"] = translation_stage["decision"]
                coverage = info["localization"]["existingChinese"]["coveragePercentage"]
                if coverage is not None:
                    translation_coverage = f"{coverage:g}%"
            else:
                translation_stage["output"] = patch_info(game)["path"]
                summary = patch_progress(game)["summary"]
                translation_coverage = f'{summary["completed"]} / {summary["total"]}'
            checkpoint(stage, translation_status, outcomes[stage]["status"])
            stage = "walkthrough"
            checkpoint(stage, "running")
            status, destination = generate_walkthrough(
                game, info, evidence, language, walkthrough_review, strings, root, workflow=scope, prior_info=prior_info)
            progress["stages"][stage]["output"] = destination.relative_to(game).as_posix()
            outcomes[stage] = validate_scope(game, info, stage, language, root, evidence=evidence)
            if outcomes[stage]["status"] == "FAIL":
                raise ValueError("; ".join(outcomes[stage]["errors"]))
            walkthrough = read_json(canonical_path(game, language))
            choice_count = sum(len(chapter["choices"]) for chapter in walkthrough["chapters"])
            walkthrough_coverage = f'{labels["choices"]} ({choice_count})'
            walkthrough_translation_source = labels[walkthrough["metadata"]["translationSource"]]
            checkpoint(stage, status, outcomes[stage]["status"])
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
        info.update(processingStatus=overall, translationStatus=progress["stages"]["translation"]["status"],
                    walkthroughStatus=progress["stages"]["walkthrough"]["status"],
                    validationStatus="FAIL" if overall == "failed" else "WARNING" if overall in {"blocked", "partial"} else "PASS")
        validate_json("game-info", info, root)
        write_json(game / "context" / "game-info.json", info, game)
    localization = (info or {}).get("localization", {})
    detected = localization.get("existingChinese", {})
    report = game / "context" / localized("processing-report.md", language)
    stage_statuses = {key: labels["partialStatus"] if item["status"] == "partial" else labels.get(item["status"], item["status"])
                      for key, item in progress["stages"].items()}
    values = {
        "GAME_TITLE": game.name, "GAME_VERSION": entry["version"] or entry["selection"], "DATE": now(),
        "PROCESSING_STATUS": labels["partialStatus"] if overall == "partial" else labels.get(overall, overall),
        "STAGE_ROWS": "\n".join(table_row(labels.get(key, key), stage_statuses[key],
                              item.get("validationStatus", "—"), item.get("output", labels.get(item.get("skipReason"), "—")))
                              for key, item in progress["stages"].items()),
        "CHINESE_DETECTED": labels.get(str(detected.get("detected")).lower(), labels["unknown"]),
        "CHINESE_VARIANT": detected.get("variant") or labels["unknown"],
        "LOCALIZATION_COVERAGE": labels.get(detected.get("coverageStatus"), labels["unknown"]),
        "LOCALIZATION_COMPATIBILITY": labels.get(detected.get("versionCompatibility"), labels["unknown"]),
        "TRANSLATION_ACTION": labels.get(localization.get("translationDecision"), labels["unknown"]),
        "TRANSLATION_REQUIRED": labels.get(str(localization.get("translationRequired")).lower(), labels["unknown"]),
        "DECISION_REASON": labels.get(localization.get("decisionReason"), labels["unknown"]),
        "LOCALIZATION_VERIFICATION": labels["staticOnly"],
        "ANALYSIS_STATUS": stage_statuses["analysis"],
        "TRANSLATION_STATUS": stage_statuses["translation"], "TRANSLATION_COVERAGE": translation_coverage,
        "WALKTHROUGH_STATUS": stage_statuses["walkthrough"], "WALKTHROUGH_COVERAGE": walkthrough_coverage,
        "TRANSLATION_SOURCE": walkthrough_translation_source,
        "REUSED_WORK": ", ".join(labels.get(key, key) for key, item in progress["stages"].items()
                                  if item["status"] == "reused") or labels["none"],
        "COMPLETED_WORK": ", ".join(labels.get(key, key) for key, item in progress["stages"].items()
                                      if item["status"] == "completed") or labels["none"],
        "SKIPPED_WORK": ", ".join(labels.get(key, key) for key, item in progress["stages"].items()
                                    if item["status"] == "skipped") or labels["none"],
        "BLOCKED_WORK": "\n".join("- " + issue for issue in progress["errors"] + [
            labels.get(warning, warning) for warning in progress["warnings"]]) or labels["none"],
        "VALIDATION_SUMMARY": labels["staticOnly"], "LIMITATIONS": "\n".join(progress["limitations"]) or labels["none"],
        "OUTPUT_ROWS": "\n".join(table_row(labels.get(key, key), item["output"])
                                 for key, item in progress["stages"].items() if "output" in item) or labels["none"],
    }
    report_version = processing_report_version(report, game, language, root)
    backup_existing(report, game, workflow=scope, release_version=report_version, language=language)
    write_document(report, "processing-report", language, values, game, root)
    if scope == "update" and info:
        update_path = game / "context" / localized("changelog.md", language)
        existing = update_path.read_text(encoding="utf-8") if update_path.is_file() else ""
        update_fields = {**values, "ADDED": "\n".join(change_summary.get("added", [])) or labels["none"],
                         "CHANGED": "\n".join(change_summary.get("changed", [])) or labels["none"],
                         "REMOVED": "\n".join(change_summary.get("removed", [])) or labels["none"]}
        from .documents import document_text
        marker = f'<!-- source: {fingerprint} -->'
        if marker not in existing:
            text = document_text("changelog", language, update_fields, root)
            from .common import atomic_write
            atomic_write(update_path, text + "\n" + marker + "\n" + ("\n" + existing if existing else ""), game)
    return {"status": overall, "report": str(report), "progress": str(path), "changes": change_summary,
            "validation": outcomes, "warnings": progress["warnings"], "errors": progress["errors"]}


def validate_outputs(game, language, scopes=SCOPES, root=ROOT):
    from .source import attach_export, select
    info = read_json(game / "context/game-info.json")
    entry = attach_export(game, select(game, info["originalRoot"]), info.get("sourceExport"))
    _, fingerprint = inventory(entry)
    return [validate_scope(game, info, scope, language, root, source_matches=fingerprint == info["sourceFingerprint"])
            for scope in scopes]

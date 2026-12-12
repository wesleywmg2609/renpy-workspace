"""Release tracking and deterministic progress and validation reports."""
import re

from .common import (ROOT, TARGET_LANGUAGES, atomic_write, backup_existing, digest, localized,
                     now, read_json, safe_target, stable_id, validate_json, write_json)
from .documents import document_text, messages, review_paths, saved_review, table_row


LEGACY_GAME_STATUS = {"analysisStatus", "translationStatus", "validationStatus", "processingStatus"}


def optional(path, default=None):
    return read_json(path) if path.is_file() else default


def identity(game, info=None):
    if info is None:
        info = optional(game / "context/game-info.json", {})
    return {
        "game": game.name, "version": info.get("gameVersion"), "release": info.get("originalRoot"),
        "sourceLanguage": info.get("sourceLanguage"), "sourceFingerprint": info.get("sourceFingerprint"),
    }


def empty(game):
    return {"schemaVersion": 1, **identity(game), "analysis": {}, "translation": {}}


def stage_status(status):
    return {"partial": "in-progress", "running": "in-progress", "reused": "completed",
            "skipped": "completed"}.get(status, status or "pending")


def without_validation(value):
    if isinstance(value, dict):
        stripped = {k: without_validation(v) for k, v in value.items()
                    if k not in {"validationStatus", "validation", "finalValidation"}}
        if "status" in stripped:
            stripped["status"] = stage_status(stripped["status"])
        return stripped
    if isinstance(value, list):
        return [without_validation(v) for v in value]
    return value


def legacy_paths(game):
    langs = r"(?:\.(?:en|zh-cn|zh-tw)){0,2}"
    for folder, names in (
        ("context", (r"analysis-progress\.json", rf"processing-progress{langs}\.json",
                     rf"processing-report{langs}\.md", rf"validation-report{langs}\.md",
                     rf"(?:analysis-)?validation(?:-report)?{langs}\.json")),
        ("translation", (r"progress(?:\.zh-(?:cn|tw))?\.json", rf"validation-report{langs}\.md",
                         rf"(?:translation-)?validation(?:-report)?{langs}\.json")),
    ):
        pattern = re.compile("|".join(names), re.I)
        yield from (path for path in sorted((game / folder).glob("*")) if path.is_file() and pattern.fullmatch(path.name))


def legacy_progress(game, paths):
    progress = empty(game)
    candidates = {}
    for path in paths:
        if path.suffix != ".json" or "progress" not in path.name:
            continue
        data = read_json(path)
        if not isinstance(data, dict):
            raise ValueError(f"Invalid legacy tracking object: {path}")
        if path.name == "analysis-progress.json":
            progress["analysis"] = without_validation(data)
            progress["analysis"]["status"] = stage_status(data.get("status"))
            info = optional(game / "context/game-info.json", {})
            progress["analysis"]["detectedLocalizations"] = info.get("localization", {}).get("availableLanguages", [])
        else:
            target = data.get("targetLanguage") or ("zh-TW" if ".zh-tw." in path.name else "zh-CN")
            if target in TARGET_LANGUAGES:
                candidates.setdefault(target, []).append((path, data))
    for target, records in candidates.items():
        def rank(record):
            path, data = record
            return (data.get("sourceFingerprint") == progress["sourceFingerprint"],
                    data.get("lastUpdated") or "", path.parent.name == "translation", path.name)

        path, newest = max(records, key=rank)
        builds = [item for item in records if item[0].parent.name == "translation"
                  and item[1].get("sourceFingerprint") == newest.get("sourceFingerprint")]
        section = dict(max(builds, key=rank)[1]) if builds else {}
        if path.parent.name == "context":
            stage = newest.get("stages", {}).get("translation", {})
            section.update(stage)
            for key in ("sourceFingerprint", "gameVersion", "requestedMode", "selectedMode", "lastUpdated",
                        "errors", "warnings", "changes", "limitations", "lastCheckpoint"):
                if key in newest:
                    section[key] = newest[key]
            if "status" not in stage and not builds:
                section["status"] = newest.get("status")
            if section.get("status") == "blocked":
                section["blockingReason"] = next(iter(newest.get("warnings") or []), "reviewed-translations-required")
        else:
            section.update(newest)
        section["status"] = stage_status(section.get("status"))
        progress["translation"][target] = without_validation(section)
    return progress


def load_progress(game):
    saved = optional(game / "progress.json")
    return saved if saved is not None else legacy_progress(game, legacy_paths(game))


def load_validation(game):
    return optional(game / "validation.json", empty(game))


def write_changed(path, data, game):
    if optional(path) != data:
        write_json(path, data, game)


def enrich_reviews(game, progress, targets=TARGET_LANGUAGES):
    for target in targets:
        item = progress["translation"].get(target)
        if not item:
            continue
        path, legacy = review_paths(game, target)
        review, _ = saved_review(path, None, item.get("sourceFingerprint"), legacy=legacy)
        if "lastReviewedSource" in review:
            item["lastReviewedSource"] = review["lastReviewedSource"]


def migrate_validation_record(game, path, body, validation):
    data = body if isinstance(body, dict) else {}
    scope = "analysis" if path.parent.name == "context" else "translation"
    parts = path.stem.split(".")
    target = data.get("targetLanguage")
    if target not in TARGET_LANGUAGES:
        target = "zh-TW" if len(parts) > 2 and parts[1] == "zh-tw" else "zh-CN"
    if scope == "analysis":
        destination, name = validation, "analysis"
    else:
        destination, name = validation["translation"], target
    source = data.get("sourceFingerprint")
    artifact = data.get("artifactFingerprint")
    fingerprint_matches = (source == validation["sourceFingerprint"] and artifact
                           and artifact == artifact_fingerprint(game, scope, target))
    status = {"PASS": "passed", "WARNING": "passed", "FAIL": "failed",
              "passed": "passed", "failed": "failed"}.get(data.get("status"))
    if destination.get(name) and (destination[name]["status"] != "stale" or not (fingerprint_matches and status)):
        return
    destination[name] = {
        "status": status if fingerprint_matches and status else "stale",
        "sourceFingerprint": source, "artifactFingerprint": artifact,
        "release": data.get("release", validation["release"]),
        "validatedAt": data.get("validatedAt"),
        "checks": [],
        "errors": [str(item) for item in data.get("errors", ()) if item] if isinstance(data.get("errors"), list) else [],
        "warnings": [str(item) for item in data.get("warnings", ()) if item] if isinstance(data.get("warnings"), list) else [],
    }


def migrate_tracking(game, language, root=ROOT):
    """Called under the game lock. Verify all backups and outputs before retiring legacy files."""
    paths = [safe_target(path, game) for path in legacy_paths(game)]
    info_path = game / "context/game-info.json"
    info = optional(info_path, {})
    old_statuses = LEGACY_GAME_STATUS & info.keys()
    if not paths and not old_statuses:
        return
    progress = load_progress(game)
    validation = load_validation(game)
    legacy = legacy_progress(game, paths)
    if not progress["analysis"]:
        progress["analysis"] = legacy["analysis"]
    for target, item in legacy["translation"].items():
        progress["translation"].setdefault(target, item)
    reports = validation.setdefault("legacyReports", {})
    for path in paths:
        if "validation" in path.name:
            body = (
                read_json(path) if path.suffix == ".json" else path.read_text(encoding="utf-8-sig")
            )
            reports[path.relative_to(game).as_posix()] = body
            migrate_validation_record(game, path, body, validation)
    enrich_reviews(game, progress)
    validate_json("progress", progress, root)
    validate_json("validation", validation, root)
    backups = [(path, backup_existing(path, game, workflow="tracking-migration",
                                      release_version=progress["version"])) for path in paths]
    if old_statuses:
        backup_existing(info_path, game, workflow="tracking-migration", release_version=progress["version"])
    for path, saved in backups:
        if path.name.startswith("processing-report") and saved is not None:
            progress.setdefault("legacyArchives", {})[path.relative_to(game).as_posix()] = (
                saved.relative_to(game.absolute()).as_posix()
            )
    write_changed(game / "progress.json", progress, game)
    write_changed(game / "validation.json", validation, game)
    if old_statuses:
        write_json(info_path, {key: value for key, value in info.items() if key not in old_statuses}, game)
    sync_validation(game, progress, root)
    render_reports(game, language, root)
    for path, saved in backups:
        if saved is None or digest(path) != digest(saved):
            raise ValueError(f"Legacy tracking changed during migration: {path}")
    for path, _ in backups:
        path.unlink()


def save_progress(game, info, scope, data, root=ROOT, *, target=None):
    progress = load_progress(game)
    new = identity(game, info)
    if (game / "progress.json").is_file() and any(
        progress[key] != new[key] for key in ("version", "release", "sourceFingerprint")
    ):
        for name in ("progress.json", "progress.md", "validation.json", "validation.md"):
            backup_existing(game / name, game, workflow="tracking-release", release_version=progress["version"])
    progress.update(new)
    section = without_validation(data)
    section.update(status=stage_status(section.get("status")), sourceFingerprint=new["sourceFingerprint"],
                   gameVersion=new["version"], release=new["release"])
    if scope == "analysis":
        section["detectedLocalizations"] = info.get("localization", {}).get("availableLanguages", [])
        progress["analysis"] = section
    else:
        progress["translation"][target] = section
        enrich_reviews(game, progress, (target,))
    validate_json("progress", progress, root)
    write_changed(game / "progress.json", progress, game)
    return progress


def artifact_fingerprint(game, scope, target=None):
    paths = [game / "context/script-analysis.json"]
    if scope == "analysis":
        paths.append(game / "context/game-info.json")
        paths.extend(game / "context" / name for name in ("glossary.json", "glossary.en.json"))
        paths.extend((game / "context/extracted-scripts").rglob("*.rpy"))
    else:
        directory = game / "translation"
        manifest_path = directory / localized("patch-manifest.json", target)
        if not manifest_path.is_file():
            manifest_path = directory / "patch-manifest.json"
        paths.extend((manifest_path, game / "context" / localized("glossary.json", target)))
        try:
            manifest = optional(manifest_path, {})
            if isinstance(manifest.get("path"), str):
                patch = safe_target(game / manifest["path"], game)
                paths.append(patch)
                paths.extend(safe_target(patch.parent / name, game) for name in manifest.get("companions", []))
            if isinstance(manifest.get("zipPath"), str):
                paths.append(safe_target(game / manifest["zipPath"], game))
        except (OSError, TypeError, ValueError, AttributeError):
            pass  # Validation surfaces invalid manifest contents.
    return stable_id([(path.relative_to(game).as_posix(), digest(path) if path.is_file() else None)
                      for path in sorted(set(paths))])


def current_section(section, progress):
    if (section and section.get("sourceFingerprint") == progress["sourceFingerprint"]
            and section.get("release", progress["release"]) == progress["release"]
            and section.get("gameVersion", progress["version"]) == progress["version"]):
        return section
    return {}


def source_changed(game, progress):
    from .source import attach_export, inventory, select, source_signature
    signature = progress["analysis"].get("sourceSignature")
    if not progress["release"] or not progress["analysis"]:
        return False
    info = optional(game / "context/game-info.json", {})
    try:
        entry = attach_export(game, select(game, progress["release"]), info.get("sourceExport"))
        return ((not signature or source_signature(entry) != signature)
                and inventory(entry)[1] != progress["sourceFingerprint"])
    except (OSError, ValueError):
        return True


def validation_view(game, progress, validation):
    changed = source_changed(game, progress)
    def check(record, scope, target=None):
        if not record:
            return {"status": "pending"}
        if (changed or not current_section(record, progress)
                or record.get("artifactFingerprint") != artifact_fingerprint(game, scope, target)
                or (game / "context/.analysis-pending").exists()):
            return {**record, "status": "stale"}
        return record

    return {"analysis": check(validation["analysis"], "analysis"),
            "translation": {target: check(validation["translation"].get(target), "translation", target)
                            for target in TARGET_LANGUAGES}}


def sync_validation(game, progress, root=ROOT):
    validation = load_validation(game)
    validation.update({key: progress[key] for key in identity(game, {})})
    views = validation_view(game, progress, validation)
    if validation["analysis"] and views["analysis"]["status"] == "stale":
        validation["analysis"]["status"] = "stale"
    for target, section in validation["translation"].items():
        if views["translation"][target]["status"] == "stale":
            section["status"] = "stale"
    validate_json("validation", validation, root)
    write_changed(game / "validation.json", validation, game)


def save_validation(game, info, scope, result, root=ROOT, *, target=None, checks=(), status=None):
    validation = load_validation(game)
    validation.update(identity(game, info))
    record = {
        "status": status or ("failed" if result["errors"] else "passed"),
        "checks": list(checks), "errors": result["errors"], "warnings": result["warnings"],
        "sourceFingerprint": info.get("sourceFingerprint"), "release": info.get("originalRoot"),
        "artifactFingerprint": artifact_fingerprint(game, scope, target),
    }
    old = validation["analysis"] if scope == "analysis" else validation["translation"].get(target, {})
    unchanged = record == {key: value for key, value in old.items() if key != "validatedAt"}
    record["validatedAt"] = old.get("validatedAt") if unchanged else now()
    if scope == "analysis":
        validation["analysis"] = record
    else:
        validation["translation"][target] = record
    validate_json("validation", validation, root)
    write_changed(game / "validation.json", validation, game)


def overall_status(analysis, translation, analysis_check, translation_check):
    work = [analysis.get("status", "pending"), translation.get("status", "pending")]
    checks = [analysis_check["status"], translation_check["status"]]
    if "failed" in work or "failed" in checks:
        return "failed"
    if "blocked" in work:
        return "blocked"
    if work == ["completed", "completed"] and checks == ["passed", "passed"]:
        return "completed"
    if work == ["pending", "pending"] and checks == ["pending", "pending"]:
        return "pending"
    return "in-progress"


def status_view(game, target, language, *, progress=None, checks=None):
    progress = progress if progress is not None else load_progress(game)
    if checks is None:
        checks = validation_view(game, progress, load_validation(game))
    analysis = current_section(progress["analysis"], progress) or {"status": "pending"}
    translation = current_section(progress["translation"].get(target), progress) or {"status": "pending"}
    target_check = checks["translation"][target]
    return {
        **{key: progress[key] for key in ("game", "version", "release", "sourceFingerprint")},
        "outputLanguage": language, "targetLanguage": target,
        "status": overall_status(analysis, translation, checks["analysis"], target_check),
        "analysis": analysis, "translation": translation,
        "validation": {"analysis": checks["analysis"], "translation": target_check},
    }


def render_reports(game, language, root=ROOT):
    progress = load_progress(game)
    validation = load_validation(game)
    checks = {"analysis": validation["analysis"] or {"status": "pending"},
              "translation": {target: validation["translation"].get(target) or {"status": "pending"}
                              for target in TARGET_LANGUAGES}}
    labels = messages(language, root)
    values = {"GAME_TITLE": progress["game"], "GAME_VERSION": progress["version"] or "—",
              "RELEASE": progress["release"] or "—",
              "SOURCE_LANGUAGE": progress["sourceLanguage"] or "—",
              "FINGERPRINT": progress["sourceFingerprint"] or "—"}
    progress_rows = []
    detail_rows = []
    for target in TARGET_LANGUAGES:
        view = status_view(game, target, language, progress=progress, checks=checks)
        item = view["translation"]
        coverage = item.get("summary", {})
        progress_rows.append(table_row(
            target, labels.get(item["status"], item["status"]), item.get("requestedMode") or "—",
            item.get("selectedMode") or "—", f'{coverage.get("completed", 0)} / {coverage.get("total", 0)}',
            labels.get(checks["translation"][target]["status"], checks["translation"][target]["status"]),
            labels.get(view["status"], view["status"]), item.get("lastUpdated") or item.get("startedAt") or "—",
        ))
        for issue in [item.get("blockingReason"), *item.get("errors", []), *item.get("warnings", [])]:
            if issue:
                detail_rows.append(f"- {target} · {labels.get(issue, issue)}")
    analysis = current_section(progress["analysis"], progress)
    detail_rows.extend(f"- {labels['analysis']} · {item}" for item in analysis.get("errors", []))
    detail_rows.extend(f"- {labels['trackingArchived']} · {name} ({path})"
                       for name, path in progress.get("legacyArchives", {}).items())
    groups = [(labels["analysis"], checks["analysis"]), *checks["translation"].items()]
    check_rows = [labels["trackingCheckTable"], "| --- | --- |", *(
        table_row(title, labels.get(check["status"], check["status"])) for title, check in groups
    ), ""]
    for title, check in groups:
        status = check["status"]
        check_rows.extend((f"## {title}", "", labels.get(status, status), ""))
        if check.get("validatedAt"):
            check_rows.extend((f"- {check['validatedAt']} · {check.get('artifactFingerprint') or '—'}", ""))
        if check.get("checks"):
            check_rows.extend((labels["trackingCheckTable"], "| --- | --- |", *(
                table_row(labels.get(row["check"], row["check"]), labels.get(row["result"], row["result"]))
                for row in check["checks"]
            ), ""))
        for severity in ("errors", "warnings"):
            if check.get(severity):
                check_rows.extend((f"**{labels['tracking' + severity.title()]}**", "", *(
                    f"- {item}" for item in check[severity]
                ), ""))
    for filename, body in validation.get("legacyReports", {}).items():
        check_rows.extend((f"<details><summary>{labels['trackingArchived']} · {filename}</summary>",
                           "", body.rstrip() if isinstance(body, str) else str(body), "", "</details>", ""))
    variants = analysis.get("detectedLocalizations", ())
    reports = {
        "progress": {
            **values, "ANALYSIS_STATUS": labels.get(analysis.get("status", "pending"), analysis.get("status", "pending")),
            "ANALYSIS_CHECK": labels.get(checks["analysis"]["status"], checks["analysis"]["status"]),
            "ANALYSIS_DATE": analysis.get("lastUpdated") or "—",
            "ANALYSIS_COVERAGE": "{completed} / {total}".format(
                completed=analysis.get("summary", {}).get("completed", 0),
                total=analysis.get("summary", {}).get("total", 0),
            ),
            "LOCALIZATIONS": ", ".join(variants) or labels["none"],
            "ROWS": "\n".join(progress_rows), "DETAILS": "\n".join(detail_rows) or labels["none"],
        },
        "validation": {**values, "CHECKS": "\n".join(check_rows).rstrip()},
    }
    for name, data in reports.items():
        path = game / f"{name}.md"
        rendered = document_text(name, language, data, root)
        if not path.is_file() or path.read_text(encoding="utf-8") != rendered:
            atomic_write(path, rendered, game)

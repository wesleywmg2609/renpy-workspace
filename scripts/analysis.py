"""Collect and reuse static source evidence for game analysis and localization."""

from pathlib import Path

from .common import (LANGUAGES, ROOT, TRANSLATION_LANGUAGE, atomic_write, backup_existing,
                     localized, now, read_json, safe_target, stable_id, template, validate_json,
                     version_for_fingerprint, write_json)
from .compiled import recover_dialogue_ids
from .extraction import readable_sources
from .localization import detect, source_script, translation_index
from .renpy import parse_source
from .routes import trace_named_flow
from .source import compare, walk

ANALYSIS_CACHE_VERSION = 30


def analysis_path(game):
    return game / "context" / "script-analysis.json"


def source_snapshot(game, name):
    directory = safe_target(game / "context/extracted-scripts", game)
    return safe_target(directory / name, directory)


def prune_source_snapshots(game, line_counts):
    directory = safe_target(game / "context/extracted-scripts", game)
    current = {Path(name) for name in line_counts}
    for parent, _, files in walk(directory):
        for name in files:
            path = parent / name
            if (path.suffix.lower() == ".rpy" and path.relative_to(directory) not in current
                    and not path.is_symlink()):
                safe_target(path, directory).unlink()


def pending_path(game):
    return game / "context/.analysis-pending"


def stored(path):
    return read_json(path) if path.is_file() else None


def legacy_glossary_language(glossary):
    language = glossary.get("language", glossary.get("outputLanguage", TRANSLATION_LANGUAGE))
    return LANGUAGES.get(language.lower()) if isinstance(language, str) else None


def progress_units(files, parsed, old=None):
    previous = {entry["source"]: entry for entry in (old or {}).get("units", [])}
    units = []
    for source, fingerprint in files.items():
        status = "completed" if source in parsed else "partial"
        before = previous.get(source)
        if before and before["sourceHash"] == fingerprint and before["status"] == "completed" and status == "completed":
            status = "reused"
        units.append({"id": stable_id(source), "source": source, "sourceHash": fingerprint,
                      "status": status, "reviewStatus": "UNVERIFIED",
                      "validationStatus": "PASS" if status in {"completed", "reused"} else "WARNING", "error": None})
    return units


def read_analysis_cache(path):
    try:
        value = stored(path)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def compatible_analysis(game, evidence, files, fingerprint):
    return (evidence and evidence.get("formatVersion") == ANALYSIS_CACHE_VERSION
            and evidence.get("sourceFingerprint") == fingerprint and evidence.get("inventory") == files
            and {"scripts", "controlFlow", "dialogueIdRecovery", "localizations", "limitations",
                 "lineCounts", "variables"} <= evidence.keys()
            and isinstance(evidence["scripts"], dict) and evidence["scripts"]
            and isinstance(evidence["lineCounts"], dict) and evidence["scripts"].keys() <= evidence["lineCounts"].keys()
            and all(isinstance(unit, dict) and {"choices", "dialogue", "variables", "unresolved"} <= unit.keys()
                    for unit in evidence["scripts"].values())
            and not pending_path(game).exists()
            and all(source_snapshot(game, name).is_file() for name in evidence["lineCounts"]))


def compatible_metadata(info, progress, entry, evidence, source_language, traditional, root):
    if not info or not progress:
        return False
    fingerprint = evidence["sourceFingerprint"]
    if (info.get("sourceFingerprint") != fingerprint or progress.get("sourceFingerprint") != fingerprint
            or info.get("originalRoot") != entry["selection"] or info.get("gameVersion") != entry["version"]
            or progress.get("gameVersion") != entry["version"] or info.get("engineVersion") != entry.get("engineVersion")
            or info.get("sourceExport") != entry.get("exportSelection")
            or (source_language is not None and info.get("sourceLanguage") != source_language)
            or (traditional is not None and info.get("traditionalChineseDecision") != traditional)
            or info.get("limitations") != evidence["limitations"]
            or info.get("analysisStatus") != ("partial" if evidence["limitations"] else "completed")
            or progress.get("status") != info["analysisStatus"] or progress.get("lastCheckpoint") != "static-analysis"
            or "writeups" in progress):
        return False
    try:
        validate_json("game-info", info, root)
        validate_json("analysis-progress", progress, root)
    except ValueError:
        return False
    files = evidence["inventory"]
    units = progress["units"]
    return (progress["summary"]["total"] == len(files) == len(units)
            and {unit["source"]: unit["sourceHash"] for unit in units} == files)


def ensure_glossary(game, info, language, root):
    context = game / "context"
    path = context / localized("glossary.json", language)
    if path.is_file():
        return
    glossary = stored(context / "glossary.json")
    if glossary is None or legacy_glossary_language(glossary) != language:
        glossary = template("glossary", root)
        glossary.update(gameId=info["gameId"], gameVersion=info["gameVersion"], entries=[])
    glossary["language"] = language
    validate_json("glossary", glossary, root)
    write_json(path, glossary, game)


def ensure_analysis(game, entry, files, fingerprint, source_language=None, root=ROOT, traditional=None,
                 *, glossary_language=TRANSLATION_LANGUAGE, workflow="analysis"):
    context = game / "context"
    path = analysis_path(game)
    progress_path = context / "analysis-progress.json"
    info_path = context / "game-info.json"
    previous = read_analysis_cache(path)
    old_info = read_analysis_cache(info_path)
    old_progress = read_analysis_cache(progress_path)
    changed = compare((previous or {}).get("inventory") or {}, files)
    if compatible_analysis(game, previous, files, fingerprint):
        if compatible_metadata(old_info, old_progress, entry, previous, source_language, traditional, root):
            ensure_glossary(game, old_info, glossary_language, root)
            prune_source_snapshots(game, previous["lineCounts"])
            return old_info, previous, changed, True
        analysis = previous
        reused = True
    else:
        source_texts, limitations, compiled, source_digests = readable_sources(entry, files)
        if not source_texts:
            raise ValueError("No accessible Ren'Py source. " + "; ".join(limitations))
        reused = False
        # The analysis and its extracted snapshots must be refreshed together after an interruption.
        atomic_write(pending_path(game), fingerprint, game)
        parsed = {}
        for name, text in source_texts.items():
            if source_script(name, text):
                batch_id = stable_id(ANALYSIS_CACHE_VERSION, name, text)
                batch = context / "analysis-cache" / f"{batch_id}.json"
                parsed[name] = read_analysis_cache(batch)
                if parsed[name] is None:
                    parsed[name] = parse_source(name, text)
                    validate_json("analysis-cache", parsed[name], root)
                    write_json(batch, parsed[name], game)
            snapshot = source_snapshot(game, name)
            if not snapshot.is_file() or snapshot.read_text(encoding="utf-8") != text:
                atomic_write(snapshot, text, game)
        if not parsed:
            raise ValueError("Found no readable base game scripts.")
        recovery = recover_dialogue_ids(parsed, compiled, source_digests)
        analysis = {"formatVersion": ANALYSIS_CACHE_VERSION, "sourceFingerprint": fingerprint, "inventory": files,
                    "scripts": parsed, "controlFlow": trace_named_flow(parsed),
                    "dialogueIdRecovery": recovery,
                    "localizations": translation_index(source_texts), "limitations": limitations,
                    "lineCounts": {name: len(text.splitlines()) for name, text in source_texts.items()},
                    "variables": {key: val for unit in parsed.values() for key, val in unit["variables"].items()}}
        validate_json("script-analysis", analysis, root)
        previous_version = version_for_fingerprint(
            (previous or {}).get("sourceFingerprint"), old_info, old_progress)
        backup_existing(path, game, workflow=workflow, release_version=previous_version)
    prior = (old_info or {}) if (old_info or {}).get("sourceFingerprint") == fingerprint else {}
    traditional = traditional or prior.get("traditionalChineseDecision")
    localization = detect(analysis["localizations"], analysis["scripts"], analysis["limitations"],
                          source_language or prior.get("sourceLanguage"), traditional)
    info = template("game-info", root)
    info.update(gameId=stable_id(game.name.casefold()), title=game.name, gameVersion=entry["version"],
                originalRoot=entry["selection"], sourceExport=entry.get("exportSelection"),
                engineVersion=entry.get("engineVersion"), traditionalChineseDecision=traditional,
                sourceLanguage=localization["sourceLanguage"],
                sourceFingerprint=fingerprint, localization=localization, lastUpdated=now(),
                limitations=analysis["limitations"],
                analysisStatus="partial" if analysis["limitations"] else "completed")
    ensure_glossary(game, info, glossary_language, root)
    units = progress_units(files, set(analysis["scripts"]) | {
        filename for item in analysis["localizations"].values() for filename in item["paths"]
    }, old_progress)
    progress = template("analysis-progress", root)
    progress.update(gameId=info["gameId"], gameVersion=entry["version"], sourceFingerprint=fingerprint,
                    status=info["analysisStatus"], lastCheckpoint="static-analysis", lastUpdated=now(), units=units,
                    validationStatus="WARNING" if analysis["limitations"] else "PASS")
    progress["summary"].update(total=len(units), completed=sum(unit["status"] in {"completed", "reused"} for unit in units),
                               pending=sum(unit["status"] == "partial" for unit in units))
    validate_json("game-info", info, root)
    if old_info and old_info.get("originalRoot") == entry["selection"] and prior:
        for key in ("translationStatus", "validationStatus", "processingStatus"):
            info[key] = old_info.get(key, info[key])
    else:
        backup_existing(info_path, game, workflow=workflow,
                        release_version=(old_info or {}).get("gameVersion"))
    validate_json("analysis-progress", progress, root)
    if not reused:
        write_json(path, analysis, game)
    write_json(info_path, info, game)
    write_json(progress_path, progress, game)
    prune_source_snapshots(game, analysis["lineCounts"])
    if not reused:
        pending_path(game).unlink()
    return info, analysis, changed, reused


def valid_ref(ref, analysis):
    return (isinstance(ref, dict) and ref.get("file") in analysis["scripts"]
            and type(ref.get("line")) is int and 1 <= ref["line"] <= analysis["lineCounts"][ref["file"]]
            and ("label" not in ref or isinstance(ref["label"], (str, type(None)))))

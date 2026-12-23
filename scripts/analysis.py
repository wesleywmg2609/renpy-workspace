"""Collect and reuse static source evidence for game analysis and localization."""

from pathlib import Path

from .common import (DEFAULT_TARGET_LANGUAGE, LANGUAGES, ROOT, atomic_write, backup_existing,
                     localized, now, read_json, safe_target, stable_id, template, validate_json,
                     version_for_fingerprint, write_json)
from .compiled import recover_dialogue_ids
from .extraction import readable_sources
from .localization import detect, source_script, translation_index
from .renpy import displayed_fallback_evidence, parse_source, replay_name_values
from .routes import trace_named_flow
from .source import compare, source_signature, walk
from .tracking import LEGACY_GAME_STATUS, load_progress, save_progress

ANALYSIS_CACHE_VERSION = 40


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
    language = glossary.get("language", glossary.get("outputLanguage", DEFAULT_TARGET_LANGUAGE))
    return LANGUAGES.get(language.lower()) if isinstance(language, str) else None


def progress_units(files, parsed):
    units = []
    for source, fingerprint in files.items():
        status = "completed" if source in parsed else "in-progress"
        units.append({"id": stable_id(source), "source": source, "sourceHash": fingerprint,
                      "status": status, "reviewStatus": "UNVERIFIED", "error": None})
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


def compatible_metadata(info, progress, entry, evidence, source_language, signature, root):
    if not info or not progress:
        return False
    fingerprint = evidence["sourceFingerprint"]
    if (info.get("sourceFingerprint") != fingerprint or progress.get("sourceFingerprint") != fingerprint
            or info.get("originalRoot") != entry["selection"] or info.get("gameVersion") != entry["version"]
            or progress.get("gameVersion") != entry["version"] or info.get("engineVersion") != entry.get("engineVersion")
            or info.get("sourceExport") != entry.get("exportSelection")
            or (source_language is not None and info.get("sourceLanguage") != source_language)
            or info.get("limitations") != evidence["limitations"]
            or progress.get("sourceSignature") != signature
            or progress.get("status") != ("in-progress" if evidence["limitations"] else "completed")
            or progress.get("lastCheckpoint") != "static-analysis"
            or bool(LEGACY_GAME_STATUS & info.keys())
            or "writeups" in progress):
        return False
    try:
        validate_json("game-info", info, root)
    except ValueError:
        return False
    files = evidence["inventory"]
    units = progress.get("units", [])
    return (progress.get("summary", {}).get("total") == len(files) == len(units)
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


def ensure_analysis(game, entry, files, fingerprint, source_language=None, root=ROOT,
                    *, workflow="analysis"):
    context = game / "context"
    path = analysis_path(game)
    info_path = context / "game-info.json"
    previous = read_analysis_cache(path)
    old_info = read_analysis_cache(info_path)
    old_progress = load_progress(game)["analysis"]
    signature = source_signature(entry)
    changed = compare((previous or {}).get("inventory") or {}, files)
    if compatible_analysis(game, previous, files, fingerprint):
        if compatible_metadata(old_info, old_progress, entry, previous, source_language, signature, root):
            prune_source_snapshots(game, previous["lineCounts"])
            return old_info, previous, changed, True
        analysis = previous
        reused = True
    else:
        save_progress(game, {
            "sourceFingerprint": fingerprint, "originalRoot": entry["selection"], "gameVersion": entry["version"],
            "sourceLanguage": source_language or (old_info or {}).get("sourceLanguage"),
        }, "analysis", {"status": "in-progress", "lastUpdated": now()}, root)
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
        base_sources = {name: source_texts[name] for name in parsed}
        fallback_strings, _ = displayed_fallback_evidence(base_sources)
        for name, strings in fallback_strings.items():
            parsed[name]["strings"] = sorted(set(parsed[name]["strings"]) | strings)
        for name, values in replay_name_values(base_sources).items():
            parsed[name]["strings"] = sorted(set(parsed[name]["strings"]) | {value for _, value in values})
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
    localization = detect(analysis["localizations"], analysis["scripts"], analysis["limitations"],
                          source_language or prior.get("sourceLanguage"))
    info = template("game-info", root)
    info.update(gameId=stable_id(game.name.casefold()), title=game.name, gameVersion=entry["version"],
                originalRoot=entry["selection"], sourceExport=entry.get("exportSelection"),
                engineVersion=entry.get("engineVersion"),
                sourceLanguage=localization["sourceLanguage"],
                sourceFingerprint=fingerprint, localization=localization, lastUpdated=now(),
                limitations=analysis["limitations"])
    units = progress_units(files, set(analysis["scripts"]) | {
        filename for item in analysis["localizations"].values() for filename in item["paths"]
    })
    status = "in-progress" if analysis["limitations"] else "completed"
    updated = now()
    progress = {"gameId": info["gameId"], "status": status, "lastUpdated": updated,
                "completedAt": updated if status == "completed" else None, "lastCheckpoint": "static-analysis",
                "units": units, "limitations": analysis["limitations"], "changes": changed,
                "sourceSignature": signature}
    progress["summary"] = {"total": len(units), "completed": sum(unit["status"] == "completed" for unit in units),
                           "pending": sum(unit["status"] == "in-progress" for unit in units),
                           "failed": 0, "reviewed": 0}
    validate_json("game-info", info, root)
    if old_info and (old_info.get("originalRoot") != entry["selection"] or not prior):
        backup_existing(info_path, game, workflow=workflow,
                        release_version=(old_info or {}).get("gameVersion"))
    if not reused:
        write_json(path, analysis, game)
    write_json(info_path, info, game)
    save_progress(game, info, "analysis", progress, root)
    prune_source_snapshots(game, analysis["lineCounts"])
    if not reused:
        pending_path(game).unlink()
    return info, analysis, changed, reused


def valid_ref(ref, analysis):
    return (isinstance(ref, dict) and ref.get("file") in analysis["scripts"]
            and type(ref.get("line")) is int and 1 <= ref["line"] <= analysis["lineCounts"][ref["file"]]
            and ("label" not in ref or isinstance(ref["label"], (str, type(None)))))

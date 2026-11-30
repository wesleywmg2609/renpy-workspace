"""Shared static analysis and evidence-backed writeups."""
import re

from .common import (ROOT, atomic_write, backup_existing, localized, read_json, stable_id,
                     template, validate_json, write_json)
from .documents import cite, document_text, messages, saved_review, table_row
from .extraction import readable_sources
from .localization import detect, source_script, translation_index
from .renpy import parse_source
from .routes import trace_named_flow
from .source import compare
from .walkthrough import now

WRITEUPS = ("characters", "story-summary", "relationships", "game-mechanics")
REVIEWED_KEYS = {
    "characters": {"CHARACTER_NAME", "ORIGINAL_NAME", "LOCALIZED_NAME", "CHARACTER_ROLE", "CONFIDENCE",
                   "PERSONALITY", "SPEAKING_STYLE", "COMMON_EXPRESSIONS", "RELATIONSHIPS",
                   "CHARACTER_DEVELOPMENT", "LOCALIZATION_NOTES", "UNRESOLVED_INFORMATION"},
    "story-summary": {"STORY_OVERVIEW", "CHAPTER_NUMBER", "CHAPTER_SUMMARY", "IMPORTANT_EVENTS",
                      "CHARACTER_DEVELOPMENT", "TRANSLATION_CONTEXT", "BRANCHING_OUTCOMES", "UNRESOLVED_INFORMATION"},
    "game-mechanics": {"MECHANICS_OVERVIEW", "RELATIONSHIP_SYSTEMS", "CHOICE_CONDITIONS",
                       "ROUTE_REQUIREMENTS", "UNLOCK_REQUIREMENTS", "EXCLUSIVE_OUTCOMES"},
    "relationships": {"RELATIONSHIP_DEVELOPMENT", "FORMS_OF_ADDRESS", "ROUTE_DEPENDENCIES"},
}
ANALYSIS_CACHE_VERSION = 5


def analysis_path(game):
    return game / "context" / "script-analysis.json"


def stored(path):
    return read_json(path) if path.is_file() else None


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


def run_analysis(game, entry, files, fingerprint, language, review=None, source_language=None, root=ROOT, traditional=None):
    context = game / "context"
    path = analysis_path(game)
    progress_path = context / "analysis-progress.json"
    info_path = context / "game-info.json"
    previous = stored(path)
    old_info = stored(info_path)
    old_progress = stored(progress_path)
    changed = compare((previous or {}).get("inventory", {}), files)
    cache_compatible = previous and previous.get("formatVersion") == ANALYSIS_CACHE_VERSION
    if cache_compatible and previous.get("sourceFingerprint") == fingerprint:
        analysis = previous
        reused = True
    else:
        source_texts, limitations = readable_sources(entry, files)
        if not source_texts:
            raise ValueError("No accessible Ren'Py source. " + "; ".join(limitations))
        reused = False
        parsed = {}
        for name, text in source_texts.items():
            if source_script(name, text):
                batch_id = stable_id(ANALYSIS_CACHE_VERSION, name, text)
                batch = context / "analysis-cache" / f"{batch_id}.json"
                parsed[name] = stored(batch)
                if parsed[name] is None:
                    parsed[name] = parse_source(name, text)
                    write_json(batch, parsed[name], game)
            atomic_write(context / "extracted-scripts" / name, text, game)
        if not parsed:
            raise ValueError("Found no readable base game scripts.")
        analysis = {"formatVersion": ANALYSIS_CACHE_VERSION, "sourceFingerprint": fingerprint, "inventory": files,
                    "scripts": parsed, "controlFlow": trace_named_flow(parsed),
                    "localizations": translation_index(source_texts), "limitations": limitations,
                    "lineCounts": {name: len(text.splitlines()) for name, text in source_texts.items()},
                    "variables": {key: val for unit in parsed.values() for key, val in unit["variables"].items()}}
        if previous:
            backup_existing(path, game)
    prior = (old_info or {}) if reused else {}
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
    glossary_path = context / "glossary.json"
    if not glossary_path.is_file():
        glossary = template("glossary", root)
        glossary.update(gameId=info["gameId"], gameVersion=entry["version"], entries=[])
        validate_json("glossary", glossary, root)
        write_json(glossary_path, glossary, game)
    units = progress_units(files, set(analysis["scripts"]) | {
        filename for item in analysis["localizations"].values() for filename in item["paths"]
    }, old_progress)
    progress = template("analysis-progress", root)
    progress.update(gameId=info["gameId"], gameVersion=entry["version"], sourceFingerprint=fingerprint,
                    status=info["analysisStatus"], lastCheckpoint="static-analysis", lastUpdated=now(), units=units,
                    validationStatus="WARNING" if analysis["limitations"] else "PASS")
    progress["summary"].update(total=len(units), completed=sum(unit["status"] in {"completed", "reused"} for unit in units),
                               pending=sum(unit["status"] == "partial" for unit in units))
    if reused and old_progress:
        progress["writeups"] = old_progress.get("writeups", {})
    validate_json("game-info", info, root)
    if old_info and (not reused or old_info["originalRoot"] != info["originalRoot"]):
        backup_existing(info_path, game)
    elif old_info:
        for key in ("translationStatus", "walkthroughStatus", "validationStatus", "processingStatus"):
            info[key] = old_info[key]
    write_json(path, analysis, game)
    write_json(info_path, info, game)
    review_path = context / localized("analysis-review.json", language)
    old_review, submitted = saved_review(review_path, review, fingerprint, language)
    merged = {**old_review, **submitted}
    for name in WRITEUPS:
        if name in submitted and name in old_review:
            merged[name] = {**old_review[name], **submitted[name]}
    if submitted or language not in progress["writeups"] or any(
            not (context / localized(name + ".md", language)).is_file() for name in WRITEUPS):
        complete = write_analysis_docs(game, info, analysis, language, merged, root)
        progress["writeups"][language] = "completed" if complete else "partial"
        if submitted:
            backup_existing(review_path, game)
            write_json(review_path, merged, game)
    progress["status"] = ("partial" if progress["writeups"].get(language) != "completed" or info["limitations"]
                          else "completed")
    progress["validationStatus"] = "PASS" if progress["status"] == "completed" else "WARNING"
    validate_json("analysis-progress", progress, root)
    write_json(progress_path, progress, game)
    return info, analysis, changed, reused


def valid_ref(ref, analysis):
    return (isinstance(ref, dict) and ref.get("file") in analysis["scripts"]
            and type(ref.get("line")) is int and 1 <= ref["line"] <= analysis["lineCounts"][ref["file"]]
            and ("label" not in ref or isinstance(ref["label"], (str, type(None)))))


def reviewed_fields(section, allowed, analysis):
    if not isinstance(section, dict):
        raise ValueError("Reviewed document sections must be an object.")
    values, references = {}, []
    for field, item in section.items():
        if field not in allowed or not isinstance(item, dict) or not isinstance(item.get("text"), str) or not item["text"].strip():
            raise ValueError(f"Unknown or malformed analysis field: {field}")
        refs = item.get("evidence", [])
        if not refs or not all(valid_ref(ref, analysis) for ref in refs):
            raise ValueError(f"Invalid or missing evidence for {field}.")
        values[field] = item["text"]
        references.extend(cite({**ref, "label": ref.get("label")}) for ref in refs)
    return values, references


def relationship_name(translated, original):
    if translated and original and translated != original:
        return f"{translated} ({original})"
    return translated or original or "—"


def write_analysis_docs(game, info, analysis, language, review, root):
    labels = messages(language, root)
    review = review or {}
    if review and (review.get("sourceFingerprint") != info["sourceFingerprint"] or review.get("outputLanguage") != language):
        raise ValueError("Analysis review language or source fingerprint does not match.")
    base = {"GAME_TITLE": info["title"], "GAME_VERSION": info["gameVersion"] or info["originalRoot"],
            "ANALYSIS_STATUS": labels["staticOnly"]}
    rendered = {}
    is_complete = review.get("reviewComplete") is True and not info["limitations"]
    for name in WRITEUPS:
        section = review.get(name, {})
        if not isinstance(section, dict):
            raise ValueError(f"Expected reviewed fields for {name}")
        fields = {key: value for key, value in section.items() if key != "rows"}
        values, refs = reviewed_fields(fields, REVIEWED_KEYS[name], analysis)
        is_complete = is_complete and REVIEWED_KEYS[name] <= fields.keys()
        if name == "relationships":
            rows = []
            for relation in section.get("rows", []):
                evidence = relation.get("evidence", [])
                if not evidence or not all(valid_ref(ref, analysis) for ref in evidence):
                    raise ValueError("Relationship rows require valid script evidence.")
                cites = [cite({**ref, "label": ref.get("label")}) for ref in evidence]
                character = relationship_name(relation.get("character"), relation.get("originalCharacter"))
                related = relationship_name(relation.get("relatedCharacter"), relation.get("originalRelatedCharacter"))
                rows.append(table_row(character, related, relation["relationship"],
                                      relation["confidence"], relation["summary"] + " · " + ", ".join(cites)))
                refs.extend(cites)
            is_complete = is_complete and ("rows" in section)
            values["RELATIONSHIP_ROWS"] = "\n".join(rows) or table_row("—", "—", "—", labels["unverified"],
                                                                      labels["missing"])
        if name == "game-mechanics":
            values["VARIABLE_ROWS"] = "\n".join(table_row(key, type(value).__name__, value, labels["unverified"])
                                                for key, value in analysis["variables"].items())
            edges = analysis.get("controlFlow", [])
            if edges and "ROUTE_REQUIREMENTS" not in values:
                values["ROUTE_REQUIREMENTS"] = "\n".join(
                    f'- {cite(edge["source"])} → {cite(edge["destination"])}'
                    for edge in edges if edge["destination"]) or labels["unverified"]
                refs.extend(cite(edge["source"]) for edge in edges)
            issues = [issue for script in analysis["scripts"].values() for issue in script["unresolved"]]
            issues.extend({"source": edge["source"], "expression": edge["target"]}
                          for edge in edges if edge["destination"] is None)
            values["UNRESOLVED_LOGIC"] = "\n".join(
                f'- {cite(issue["source"])} — {issue["expression"]}' for issue in issues) or labels["none"]
        if name == "characters" and "CHARACTER_NAME" not in values:
            characters = {key: item for script in analysis["scripts"].values() for key, item in script["characters"].items()}
            if characters:
                refs.extend(cite(character["source"]) for character in characters.values())
                values["CHARACTER_NAME"] = labels["characters"]
                values["ORIGINAL_NAME"] = "<br>".join(item["name"] for item in characters.values())
        if refs:
            values["SOURCE_REFERENCES"] = "\n".join("- " + ref for ref in dict.fromkeys(refs))
        rendered[name] = document_text(name, language, {**base, **values}, root)
    for name, text in rendered.items():
        path = game / "context" / localized(name + ".md", language)
        backup_existing(path, game)
        atomic_write(path, text, game)
    return is_complete

"""Generate standalone Ren'Py patches from reviewed, source-matched translations."""
import json
import re
from pathlib import PureWindowsPath

from .common import ROOT, atomic_write, backup_existing, localized, read_json, stable_id, template, validate_json, write_json
from .documents import messages, write_document
from .localization import translation_index
from .walkthrough import now

LANGUAGE_ID = re.compile(r"[A-Za-z_]\w*", re.ASCII)
LANGUAGE_MENU_LABELS = {"schinese": "简体中文", "tchinese": "繁體中文"}
TOKENS = re.compile(r"\[\[|\{\{|\[(?!\[)[^]\n]+\]|\{(?!\{)[^}\n]+\}|%(?:\([^)]+\))?[#0 +\-.\d]*[diouxXeEfFgGcrsa%]")


def source_strings(analysis):
    return {option["original"] for script in analysis["scripts"].values() for choice in script["choices"]
            for option in choice["options"]} | {text for script in analysis["scripts"].values()
                                               for text in script.get("strings", [])}


def assert_translation(original, translated):
    if type(translated) is not str or not translated.strip() or "\0" in translated:
        raise ValueError("A reviewed translation is empty or invalid.")
    original_tags = TOKENS.findall(original)
    translated_tags = TOKENS.findall(translated)
    if sorted(original_tags) != sorted(translated_tags):
        raise ValueError("Translation changes interpolation placeholders or Ren'Py text tags.")
    if original_tags == translated_tags:
        # Retain the source's exact tag order, including legacy nesting Ren'Py renders.
        open_text_tags(original_tags, preserve_source_order=True)
        return
    # Ren'Py allows styles such as italics to extend to the end of the string.
    if open_text_tags(original_tags) != open_text_tags(translated_tags):
        raise ValueError("Translation changes which text tags remain open at the end of the line.")


def open_text_tags(tokens, *, preserve_source_order=False):
    stack = []
    for token in tokens:
        match = re.fullmatch(r"\{(/?)(b|i|u|s|a|color|alpha|font|size|outlinecolor)(?:=[^{}]*)?\}", token)
        if not match:
            continue
        closing, name = match.groups()
        if closing:
            if not stack or (stack.pop() != name and not preserve_source_order):
                raise ValueError("Translation has mismatched text tags.")
        else:
            stack.append(name)
    return stack


def quote(text):
    return json.dumps(text, ensure_ascii=False)


def dialogue_lookup(analysis):
    units_by_id = {}
    units_by_line = {}
    for script in analysis["scripts"].values():
        for item in script["dialogue"]:
            for identity in {item["explicitId"], item.get("compiledId")} - {None}:
                units_by_id.setdefault(identity, []).append(item)
            source = item["source"]
            units_by_line.setdefault((source["file"], source["line"]), []).append(item)
    return units_by_id, units_by_line


def reviewed_dialogue(analysis, review, lookup=None):
    if not review:
        return
    units_by_id, units_by_line = lookup if lookup is not None else dialogue_lookup(analysis)
    for row in review:
        identity = row["id"]
        if not LANGUAGE_ID.fullmatch(identity):
            raise ValueError("Invalid Ren'Py translation identifier.")
        originals = row["original"]
        translated = row["translated"]
        if not isinstance(originals, list) or not originals or len(originals) != len(translated):
            raise ValueError(f"Original and translated block lengths differ: {identity}")
        identified = units_by_id.get(identity, [])
        if len(identified) == 1 and originals == [[identified[0]["speaker"], identified[0]["text"]]]:
            matched = identified
        else:
            source = row.get("templateSource")
            templates = [data["dialogue"][identity] for data in analysis["localizations"].values()
                         if identity in data["dialogue"] and not data["conflicts"]
                         and data["dialogue"][identity]["source"] == source]
            if len(templates) != 1 or templates[0].get("complex") or originals != [
                    [speaker, text] for speaker, text, _ in templates[0]["original"]]:
                raise ValueError(f"Cannot verify dialogue translation ID against compiled evidence or a readable template: {identity}")
            ref = row.get("source", {})
            first = units_by_line.get((ref.get("file"), ref.get("line")), [])
            if len(first) != 1:
                raise ValueError(f"Dialogue review needs an exact source location: {identity}")
            block_start = first[0]["source"]["line"]
            matched = [item for line in range(block_start, block_start + len(originals))
                       for item in units_by_line.get((ref["file"], line), [])]
            if originals != [[item["speaker"], item["text"]] for item in matched]:
                raise ValueError(f"Dialogue source no longer matches: {identity}")
        for item, text in zip(matched, translated, strict=True):
            assert_translation(item["text"], text)
        yield identity, list(zip(matched, translated, strict=True))


def registered_dialogue(identity, statements, existing):
    return identity in existing or any(item.get("compiledAlternate") in existing for item, _ in statements)


def render_patch(target, strings, analysis, review, language_menu_label=None):
    review_lines = ["# Generated by Visual Novel Workspace. Install manually."]
    if language_menu_label:
        review_lines.extend(("", "init 999 python:",
                             '    if isinstance(globals().get("language_titles"), dict):',
                             f"        language_titles[{quote(target)}] = {quote(language_menu_label)}"))
    if strings:
        review_lines.extend(("", f"translate {target} strings:"))
        for old, new in sorted(strings.items()):
            review_lines.extend((f"    old {quote(old)}", f"    new {quote(new)}", ""))
    for identity, statements in reviewed_dialogue(analysis, review):
        review_lines.extend(("", f"translate {target} {identity}:"))
        for item, text in statements:
            speaker = item["speaker"] + " " if item["speaker"] else ""
            transition = f' with {item["transition"]}' if item.get("transition") else ""
            interaction = "" if item.get("interact", True) else " nointeract"
            review_lines.extend((f'    # {speaker}{quote(item["text"])}{transition}{interaction}',
                                 f'    {speaker}{quote(text)}{transition}{interaction}'))
    return "\n".join(review_lines) + "\n"


def patch_path(game, target, *, recorded=None, root=ROOT):
    if not isinstance(target, str) or not LANGUAGE_ID.fullmatch(target):
        raise ValueError("Cannot confirm a compatible target language identifier.")
    directory = game / "translation" / "game" / "tl" / target
    if recorded is None:
        config_path = root / "config.json"
        config = read_json(config_path) if config_path.is_file() else {}
        if not isinstance(config, dict):
            raise ValueError("config.json must contain a JSON object.")
        pattern = config.get("translationFilename", "{game}_{language}.rpy")
        if not isinstance(pattern, str):
            raise ValueError("translationFilename must be a filename or a filename pattern.")
        game_name = re.sub(r"[^\w]+", "_", game.name.lower()).strip("_") or "game"
        name = pattern.replace("{game}", game_name).replace("{language}", target)
    else:
        prefix = directory.relative_to(game).as_posix() + "/"
        if not isinstance(recorded, str) or not recorded.startswith(prefix):
            raise ValueError("Invalid managed translation patch path.")
        name = recorded[len(prefix):]
    if not re.fullmatch(r"[\w-]+(?:\.[\w-]+)*\.rpy", name) or PureWindowsPath(name).is_reserved():
        raise ValueError("translationFilename must produce a valid .rpy filename without directories.")
    return directory / name


def patch_info(game):
    manifest = game / "translation" / "patch-manifest.json"
    return read_json(manifest) if manifest.is_file() else None


def create_patch(game, info, analysis, language, review=None, root=ROOT):
    decision = info["localization"]["translationDecision"]
    if decision.startswith("skip"):
        return "skipped", {}
    if decision in {"requires-confirmation", "blocked"}:
        return "blocked", {}
    records = review or {}
    if records and records.get("sourceFingerprint") != info["sourceFingerprint"]:
        raise ValueError("Translation review is for a different source fingerprint.")
    detected = info["localization"]["existingChinese"]
    target = detected["languageId"] if decision in {"complete-existing", "update-existing"} else info["localization"]["targetLanguage"]
    if not target or not LANGUAGE_ID.fullmatch(target):
        raise ValueError("Cannot confirm a compatible target language identifier.")
    language_menu_label = LANGUAGE_MENU_LABELS.get(target)
    index = analysis["localizations"].get(target, {"strings": {}, "dialogue": {}, "conflicts": []})
    if index["conflicts"]:
        raise ValueError("Selected localization already contains duplicate translation IDs or strings.")
    previous = patch_info(game)
    allowed_strings = source_strings(analysis)
    # Ren'Py registers old strings even where the original translation is empty.
    strings = {old: new for old, new in (previous or {}).get("strings", {}).items()
               if old in allowed_strings and old not in index["strings"] and previous["target"] == target}
    for old, new in records.get("strings", {}).items():
        if old not in allowed_strings or old in index["strings"]:
            raise ValueError("A reviewed string is absent from source or already registered by the game.")
        assert_translation(old, new)
        strings[old] = new
    preserved = {}
    lookup = dialogue_lookup(analysis) if (previous or {}).get("dialogue") or records.get("dialogue") else None
    if previous and previous["target"] == target:
        for record in previous.get("dialogue", []):
            try:
                identity, statements = next(reviewed_dialogue(analysis, [record], lookup))
            except ValueError:
                continue
            if not registered_dialogue(identity, statements, index["dialogue"]):
                preserved[identity] = record
    for record in records.get("dialogue", []):
        identity, statements = next(reviewed_dialogue(analysis, [record], lookup))
        if registered_dialogue(identity, statements, index["dialogue"]):
            raise ValueError(f"Translation block already registered by the game: {identity}")
        preserved[identity] = record
    if not strings and not preserved:
        return "blocked", {}
    script = render_patch(target, strings, analysis, preserved.values(), language_menu_label)
    if previous and previous["target"] != target:
        raise ValueError("The compatible language ID changed. Archive the earlier standalone patch before regenerating.")
    recorded = previous["path"] if previous else None
    if previous and not isinstance(recorded, str):
        raise ValueError("Invalid managed translation patch path.")
    path = patch_path(game, target, recorded=recorded, root=root)
    if path.is_file() and not previous:
        raise ValueError("Existing patch script has no managed manifest.")
    built = translation_index({"generated.rpy": script})[target]
    if built["conflicts"] or built["strings"] != strings or set(built["dialogue"]) != set(preserved):
        raise ValueError("Generated patch could not be parsed back safely.")
    dialogue = [item for script_data in analysis["scripts"].values() for item in script_data["dialogue"]]
    from .localization import actual_chinese, covered_dialogue
    checked_strings = set(strings) | {old for old, new in index["strings"].items() if actual_chinese(new)}
    translated_lines = { (item["source"]["file"], item["source"]["line"])
                         for _, statements in reviewed_dialogue(analysis, preserved.values()) for item, _ in statements}
    remaining_dialogue = [item for item in dialogue
                          if (item["source"]["file"], item["source"]["line"]) not in translated_lines]
    checked_dialogue = len(translated_lines) + covered_dialogue(index, remaining_dialogue)
    status = "completed" if (allowed_strings <= checked_strings and checked_dialogue == len(dialogue)
                             and not info["limitations"] and not any(
                             script_data["unresolved"] for script_data in analysis["scripts"].values())) else "partial"
    manifest = {"target": target, "path": path.relative_to(game).as_posix(), "sourceFingerprint": info["sourceFingerprint"],
                "status": status, "strings": strings, "dialogue": list(preserved.values())}
    if language_menu_label:
        manifest["languageMenuLabel"] = language_menu_label
    progress = template("translation-progress", root)
    progress.update(gameId=info["gameId"], gameVersion=info["gameVersion"], task="translation", status=status,
                    sourceFingerprint=info["sourceFingerprint"], lastUpdated=now(), lastCheckpoint="static-patch",
                    validationStatus="PASS")
    progress["summary"].update(total=len(allowed_strings) + len(dialogue), completed=len(allowed_strings & checked_strings)
                               + checked_dialogue, pending=len(allowed_strings - checked_strings) + len(dialogue)
                               - checked_dialogue, reviewed=len(strings) + len(preserved))
    validate_json("translation-progress", progress, root)
    script_matches = path.is_file() and path.read_text(encoding="utf-8") == script
    manifest_matches = previous == manifest
    progress_path = game / "translation" / "progress.json"
    reused = script_matches and manifest_matches and progress_path.is_file()
    if not script_matches:
        backup_existing(path, game)
        atomic_write(path, script, game)
    if not manifest_matches:
        write_json(game / "translation" / "patch-manifest.json", manifest, game)
    if not reused:
        write_json(progress_path, progress, game)
    labels = messages(language, root)
    removal = {
        "en": f"Remove the installed `{path.name}` and its generated cache.",
        "zh-CN": f"移除已安装的 `{path.name}` 及其生成的缓存。",
        "zh-TW": f"移除已安裝的 `{path.name}` 及其產生的快取。",
    }
    values = {"GAME_TITLE": info["title"], "GAME_VERSION": info["gameVersion"] or info["originalRoot"],
              "TRANSLATION_VERSION": "1.0.0", "TRANSLATION_STATUS": labels["done"] if status == "completed" else labels["unverified"],
              "LAST_UPDATED": now(), "TRANSLATION_COVERAGE": f'{progress["summary"]["completed"]} / {progress["summary"]["total"]}',
              "VALIDATION_STATUS": labels["staticOnly"], "KNOWN_ISSUES": labels["unverified"],
              "REMOVAL_INSTRUCTIONS": removal[language]}
    readme_path = game / "translation" / localized("README.md", language)
    if not reused or not readme_path.is_file():
        write_document(readme_path, "translation-readme", language, values, game, root)
    return ("reused" if reused and status == "completed" else status), strings

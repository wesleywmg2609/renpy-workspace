"""Match localized strings/dialogue to source, resolve translation modes, and convert Chinese variants."""
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import PurePosixPath

from .common import (DEFAULT_SOURCE_LANGUAGE, DEFAULT_TRANSLATION_MODE, OPPOSITE_CHINESE,
                     normalize_target_language, normalize_translation_mode)
from .renpy import SAY, STRING, dialogue_literal, literal

BLOCK = re.compile(r"^translate\s+(\w+)\s+(\w+):\s*$", re.M)
PAIR = re.compile(
    rf"^[ \t]*old[ \t]+({STRING})[ \t]*(?:#[^\r\n]*)?\r?\n"
    rf"^[ \t]*new[ \t]+({STRING})[ \t]*(?:#[^\r\n]*)?$",
    re.M,
)
HAN = re.compile(r"[\u3400-\u9fff]")
PUNCTUATION_DIALOGUE = re.compile(r"(?:\[[A-Za-z_]\w*(?:![A-Za-z]+)?\]|[.?!\s])+")
SOURCE_ELLIPSIS = re.compile(r"\.(?:[ \t]*\.){2}[ \t]*")
CHINESE_PUNCTUATION = str.maketrans("?!", "？！")
SIMPLIFIED = set("这们说过进见让对话选项关系开关发觉边还为与没个从里时点后书车门东买卖长听艺欢学乐")
TRADITIONAL = set("這們說過進見讓對話選項關係開關發覺邊還為與沒個從裡時點後書車門東買賣長聽藝歡學樂")
VARIANTS = {
    "schinese": "zh-CN", "zh_cn": "zh-CN", "simplified_chinese": "zh-CN",
    "tchinese": "zh-TW", "zh_tw": "zh-TW", "traditional_chinese": "zh-TW",
    "english": "en", "en": "en",
}
OPENCC_PROFILES = {
    "zh-CN": "tw2sp",
    "zh-TW": "s2twp",
}
RENPY_TOKENS = re.compile(
    r"(\[\[|\{\{|\[(?!\[)[^]\n]+\]|\{(?!\{)[^}\n]+\}"
    r"|%(?:\([^)]+\))?(?:[#0+\-.\d]*[diouxXeEfFgGcrsa%]| [+\-.\d]*[diouxXeEfFgG](?![A-Za-z])))"
)


def language_hint(text):
    compact = " ".join(item for item in text if isinstance(item, str))
    simplified = set(compact) & SIMPLIFIED
    traditional = set(compact) & TRADITIONAL
    if len(simplified) >= 2 and not traditional:
        return "zh-CN"
    if len(traditional) >= 2 and not simplified:
        return "zh-TW"
    if not HAN.search(compact) and len(re.findall(r"\b(?:the|you|and|are|what|with|that|your|this|she|will|have|how|would|said|for)\b", compact, re.I)) >= 3:
        return "en"
    return None


@lru_cache(maxsize=4)
def _opencc_converter(profile):
    from opencc import OpenCC
    return OpenCC(profile)


def opencc_profile(target_language):
    target = normalize_target_language(target_language)
    return OPENCC_PROFILES[target]


def convert_chinese_text(text, target_language):
    """Convert human-readable Chinese text while preserving Ren'Py tags, variables, and printf tokens."""
    if not isinstance(text, str) or not text:
        return text
    converter = _opencc_converter(opencc_profile(target_language))
    parts = RENPY_TOKENS.split(text)
    return "".join(part if index % 2 else converter.convert(part) for index, part in enumerate(parts))


def translation_index(texts):
    languages = defaultdict(lambda: {"paths": set(), "strings": {}, "dialogue": {}, "conflicts": []})
    for filename, text in texts.items():
        matches = list(BLOCK.finditer(text))
        for pos, match in enumerate(matches):
            language, identity = match.groups()
            if identity == "python":
                continue
            data = languages[language]
            data["paths"].add(filename)
            end = matches[pos + 1].start() if pos + 1 < len(matches) else len(text)
            candidate = text[match.end():end]
            block_lines = []
            for line in candidate.splitlines():
                if line.strip() and not line[0].isspace() and not line.startswith("#"):
                    break
                block_lines.append(line)
            body = "\n".join(block_lines)
            if identity == "strings":
                for pair in PAIR.finditer(body):
                    original, translated = (literal(value) for value in pair.groups())
                    if not original or not isinstance(translated, str):
                        continue
                    if original in data["strings"]:
                        data["conflicts"].append(f"duplicate old string in {filename}")
                    data["strings"][original] = translated
                continue
            if identity in data["dialogue"]:
                data["conflicts"].append(f"duplicate block {identity} in {filename}")
            original, translated, complex_body = [], [], False
            for line in body.splitlines():
                code = line.strip()
                comment = code.startswith("# ")
                parsed = SAY.fullmatch(code[2:] if comment else code)
                if parsed:
                    target = original if comment else translated
                    target.append([parsed[1], dialogue_literal(parsed[2]), parsed[3]])
                elif code == "nvl clear":
                    continue
                elif code and not code.startswith("#"):
                    complex_body = True
            data["dialogue"][identity] = {"original": original, "translated": translated,
                                          "source": filename, "complex": complex_body}
    return {lang: {**data, "paths": sorted(data["paths"])} for lang, data in languages.items()}


def actual_chinese(value):
    return isinstance(value, str) and bool(HAN.search(value))


def localized_dialogue_block(block):
    originals, translations = block["original"], block["translated"]
    if not originals or len(originals) != len(translations):
        return False
    for original, translated in zip(originals, translations, strict=True):
        source, target = original[1], translated[1]
        if actual_chinese(target):
            continue
        if not PUNCTUATION_DIALOGUE.fullmatch(source):
            return False
        # Convert visible punctuation while leaving Ren'Py interpolation intact.
        visible = re.split(r"(\[[^\[\]]+\])", source)
        expected = "".join(
            part if index % 2 else SOURCE_ELLIPSIS.sub("……", part).translate(CHINESE_PUNCTUATION)
            for index, part in enumerate(visible)
        )
        if expected == source or target != expected:
            return False
    return True


def covered_dialogue(data, dialogue):
    counts = defaultdict(int)
    explicit_ids = {unit["explicitId"] for unit in dialogue if unit["explicitId"]}
    for identity, block in data.get("dialogue", {}).items():
        before = block["original"]
        if localized_dialogue_block(block):
            for speaker, text, explicit in before:
                counts[speaker, text, explicit or (identity if identity in explicit_ids else None)] += 1
    result = 0
    for unit in dialogue:
        key = unit["speaker"], unit["text"], unit["explicitId"]
        if counts[key]:
            counts[key] -= 1
            result += 1
    return result


def detect(index, parsed, opaque, requested_source=None):
    """Detect all available localizations and their coverage independently of translation target or mode."""
    dialogue = [row for script in parsed.values() for row in script["dialogue"]]
    menu = {option["original"] for script in parsed.values() for choice in script["choices"]
            for option in choice["options"]}
    menu.update(text for script in parsed.values() for text in script.get("strings", []))
    originals = [row["text"] for row in dialogue] + sorted(menu)
    source = requested_source or language_hint(originals) or DEFAULT_SOURCE_LANGUAGE
    original_pairs = {(unit["speaker"], unit["text"]) for unit in dialogue}
    total_dialogue = len(dialogue)
    total_strings = len(menu)
    total = total_dialogue + total_strings

    detected_list = []
    chinese_candidates = {"zh-CN": [], "zh-TW": []}
    for lang in sorted(index):
        data = index[lang]
        sample = list(data["strings"].values()) + [
            row[1] for block in data["dialogue"].values() for row in block["translated"]]
        has_chinese = any(actual_chinese(value) for value in sample)
        variant = VARIANTS.get(lang.lower().replace("-", "_")) or language_hint(sample)
        covered = covered_dialogue(data, dialogue)
        strings_covered = (
            sum(actual_chinese(data["strings"].get(original)) for original in menu)
            if has_chinese else
            sum(isinstance(data["strings"].get(original), str) and bool(data["strings"].get(original).strip())
                for original in menu)
        )
        conflicts = list(data.get("conflicts", []))
        has_conflicts = bool(conflicts)
        stale = any((row[0], row[1]) not in original_pairs
                    for block in data["dialogue"].values() for row in block["original"])
        complete = bool(total and covered + strings_covered == total and not opaque and not has_conflicts)
        if complete:
            coverage = "complete"
        elif stale:
            coverage = "outdated"
        elif not covered and strings_covered:
            coverage = "interface-only"
        elif covered + strings_covered == 0 and not has_chinese:
            coverage = "absent"
        else:
            coverage = "incomplete"

        if has_conflicts or (covered + strings_covered == 0 and stale):
            compatibility = "incompatible"
        elif complete or (covered + strings_covered > 0 and not stale):
            compatibility = "compatible"
        elif stale:
            compatibility = "outdated"
        else:
            compatibility = "unknown"

        entry = {
            "languageId": lang,
            "variant": variant,
            "sourcePaths": data["paths"],
            "hasChineseContent": has_chinese,
            "dialogueCovered": covered,
            "dialogueTotal": total_dialogue,
            "stringsCovered": strings_covered,
            "stringsTotal": total_strings,
            "coverageStatus": coverage,
            "coveragePercentage": round(100 * (covered + strings_covered) / total, 2) if total and not opaque else None,
            "versionCompatibility": compatibility,
            "accessible": not bool(opaque),
            "hasConflicts": has_conflicts,
            "conflicts": conflicts,
        }
        detected_list.append(entry)
        if has_chinese and variant in chinese_candidates:
            chinese_candidates[variant].append(entry)

    chinese_variants = {}
    for variant, candidates in chinese_candidates.items():
        if not candidates:
            chinese_variants[variant] = None
            continue
        candidates.sort(
            key=lambda item: (not item["hasConflicts"], item["dialogueCovered"] + item["stringsCovered"], item["languageId"]),
            reverse=True,
        )
        chinese_variants[variant] = candidates[0]

    return {
        "sourceLanguage": source,
        "availableLanguages": sorted(index),
        "accessible": not bool(opaque),
        "detectedLocalizations": detected_list,
        "chineseVariants": chinese_variants,
    }


def usable_localization(entry):
    return (
        isinstance(entry, dict)
        and bool(entry.get("hasChineseContent"))
        and not entry.get("hasConflicts")
        and (entry.get("dialogueCovered", 0) > 0 or entry.get("stringsCovered", 0) > 0)
    )


def select_translation_mode(localization, target_language, requested_mode=DEFAULT_TRANSLATION_MODE):
    """Resolve the effective translation mode from detected localizations and requested mode."""
    target = normalize_target_language(target_language)
    mode = normalize_translation_mode(requested_mode)
    opposite = OPPOSITE_CHINESE[target]
    variants = localization.get("chineseVariants") or {}
    target_loc = variants.get(target)
    opposite_loc = variants.get(opposite)

    def explain_unusable(entry, expected_variant):
        if entry is None:
            return f"No existing {expected_variant} localization was detected."
        if entry.get("hasConflicts"):
            return f"Existing {expected_variant} localization ({entry.get('languageId')}) contains conflicting duplicate entries."
        return f"Existing {expected_variant} localization ({entry.get('languageId')}) has no compatible entries matching the current source."

    if mode == "export":
        if not usable_localization(target_loc):
            raise ValueError(f"Cannot export {target} localization: {explain_unusable(target_loc, target)}")
        return {
            "requestedMode": mode,
            "selectedMode": "export",
            "sourceLocalization": target_loc,
            "openccProfile": None,
            "reason": "exported-existing-localization",
        }

    if mode == "convert":
        if not usable_localization(opposite_loc):
            raise ValueError(f"Cannot convert to {target}: {explain_unusable(opposite_loc, opposite)}")
        return {
            "requestedMode": mode,
            "selectedMode": "convert",
            "sourceLocalization": opposite_loc,
            "openccProfile": opencc_profile(target),
            "reason": "converted-opposite-localization",
        }

    if mode == "generate":
        return {
            "requestedMode": mode,
            "selectedMode": "generate",
            "sourceLocalization": target_loc if usable_localization(target_loc) else None,
            "openccProfile": None,
            "reason": "generated-from-review",
        }

    # auto mode: 1) export target, 2) convert opposite, 3) generate
    if usable_localization(target_loc):
        return {
            "requestedMode": mode,
            "selectedMode": "export",
            "sourceLocalization": target_loc,
            "openccProfile": None,
            "reason": "exported-existing-localization",
        }
    if usable_localization(opposite_loc):
        return {
            "requestedMode": mode,
            "selectedMode": "convert",
            "sourceLocalization": opposite_loc,
            "openccProfile": opencc_profile(target),
            "reason": "converted-opposite-localization",
        }
    return {
        "requestedMode": mode,
        "selectedMode": "generate",
        "sourceLocalization": None,
        "openccProfile": None,
        "reason": "generated-from-review",
    }


def source_script(name, text):
    return PurePosixPath(name).parts[0].casefold() != "tl" and not BLOCK.search(text)

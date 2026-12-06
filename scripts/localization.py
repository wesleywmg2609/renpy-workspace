"""Match actual localized strings and verified dialogue blocks to accessible source."""
import re
from collections import defaultdict
from pathlib import PurePosixPath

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


def detect(index, parsed, opaque, requested_source=None, traditional=None):
    dialogue = [row for script in parsed.values() for row in script["dialogue"]]
    menu = {option["original"] for script in parsed.values() for choice in script["choices"]
            for option in choice["options"]}
    menu.update(text for script in parsed.values() for text in script.get("strings", []))
    originals = [row["text"] for row in dialogue] + sorted(menu)
    source = requested_source or language_hint(originals)
    candidates = []
    for lang, data in index.items():
        sample = list(data["strings"].values()) + [
            row[1] for block in data["dialogue"].values() for row in block["translated"]]
        if not any(actual_chinese(value) for value in sample):
            continue
        variant = VARIANTS.get(lang.lower(), language_hint(sample))
        covered = covered_dialogue(data, dialogue)
        strings = sum(actual_chinese(data["strings"].get(original)) for original in menu)
        candidates.append((lang, variant, covered, strings, data))
    candidates.sort(key=lambda row: (row[1] == "zh-CN", row[2] + row[3]), reverse=True)
    existing = {"detected": bool(candidates), "variant": None, "languageId": None, "sourcePaths": [],
                "coverageStatus": "absent", "coveragePercentage": None, "versionCompatibility": "unknown",
                "accessible": True}
    decision, reason = "generate", "no-chinese-content"
    if source == "zh-CN" and originals and not opaque:
        decision, reason = "skip-native", "native-simplified"
        existing.update(detected=True, variant="zh-CN", coverageStatus="native", versionCompatibility="compatible")
    elif candidates:
        lang, variant, covered, strings, data = candidates[0]
        total = len(dialogue) + len(menu)
        complete = bool(total and covered + strings == total and not opaque and not data["conflicts"])
        original_pairs = {(unit["speaker"], unit["text"]) for unit in dialogue}
        stale = any((row[0], row[1]) not in original_pairs
                    for block in data["dialogue"].values() for row in block["original"])
        coverage = ("complete" if complete else "outdated" if stale else "interface-only"
                    if not covered and data["strings"] else "incomplete")
        existing.update(detected=True, variant=variant, languageId=lang, sourcePaths=data["paths"],
                        coverageStatus=coverage, coveragePercentage=round(100 * (covered + strings) / total, 2)
                        if total and not opaque else None,
                        versionCompatibility="compatible" if complete else "outdated" if stale else "unknown")
        if opaque or data["conflicts"] or variant not in {"zh-CN", "zh-TW"}:
            decision, reason = "requires-confirmation", "uncertain-coverage"
        elif complete and variant == "zh-CN":
            decision, reason = "skip-existing", "complete-simplified"
        elif variant == "zh-TW":
            if complete and traditional == "reuse":
                decision, reason = "skip-existing", "verified-traditional-choice"
            elif traditional == "generate":
                decision, reason = "generate", "requested-simplified"
            else:
                decision, reason = "requires-confirmation", "traditional-chinese"
        elif stale:
            decision, reason = "update-existing", "outdated-localization"
        else:
            decision, reason = "complete-existing", "partial-localization"
    elif opaque:
        existing.update(detected=None, coverageStatus="inaccessible", accessible=False)
        decision, reason = "blocked", "inaccessible-scripts"
    return {"sourceLanguage": source, "targetLanguage": "schinese", "availableLanguages": sorted(index),
            "existingChinese": existing, "translationRequired": (False if decision.startswith("skip") else
                None if decision in {"blocked", "requires-confirmation"} else True),
            "translationDecision": decision, "decisionReason": reason}


def source_script(name, text):
    return PurePosixPath(name).parts[0].casefold() != "tl" and not BLOCK.search(text)

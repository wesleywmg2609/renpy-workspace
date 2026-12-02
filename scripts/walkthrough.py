"""Render and verify offline walkthroughs with shared assets and localized labels."""
import html
import json
import os
import re
from datetime import datetime, timezone
from html.parser import HTMLParser

from .common import (ROOT, atomic_write, localized, read_json, safe_target, template,
                     validate_json, write_json)
from .documents import PLACEHOLDER, messages

ASSETS = {"CSS_PATH": "assets/css/styles.css", "JS_PATH": "assets/js/app.js"}
CAPTION_VARIABLE = re.compile(r"\[[A-Za-z_]\w*(?:![A-Za-z]+)?\]")


def now():
    return datetime.now(timezone.utc).isoformat()


def canonical_path(game, language):
    return game / "walkthrough" / localized("choices.json", language)


def display_text(original, identifier, source, language, existing, patch, reviewed):
    if original is None:
        return None, "native-game-text"
    if source == language:
        return original, "native-game-text"
    if original in existing:
        return existing[original], "existing-game-localization"
    if original in patch:
        return patch[original], "generated-translation"
    if isinstance(reviewed.get(identifier), str) and reviewed[identifier].strip():
        return reviewed[identifier], "walkthrough-only"
    return None, "unknown"


def build_choices(info, analysis, language, labels, review=None, patch=None, root=ROOT):
    from .analysis import valid_ref
    from .localization import VARIANTS, language_hint, actual_chinese

    review, patch = review or {}, patch or {}
    if review and (review.get("sourceFingerprint") != info["sourceFingerprint"]
                   or review.get("outputLanguage") != language):
        raise ValueError("Walkthrough review language or source fingerprint does not match.")
    reviewed = review.get("choices", {})
    captions = review.get("captionEvidence", {})
    source_language = info["sourceLanguage"]
    index = analysis["localizations"]
    existing = {}
    for name, data in index.items():
        if data["conflicts"]:
            continue
        variant = VARIANTS.get(name.lower(), language_hint(data["strings"].values()))
        if variant == language:
            for original, value in data["strings"].items():
                if value.strip() and (language == "en" or actual_chinese(value)):
                    if original not in existing:
                        existing[original] = value
                    elif existing[original] != value:
                        existing[original] = None
    existing = {key: value for key, value in existing.items() if value is not None}
    unknown = False
    used_sources = set()
    choices = []
    for script in analysis["scripts"].values():
        for choice in script["choices"]:
            prompt, provenance = display_text(choice["prompt"], choice["id"], source_language,
                                               language, existing, patch, reviewed)
            if choice["prompt"] is not None:
                used_sources.add(provenance)
            options = []
            for option in choice["options"]:
                original = option["original"]
                caption = captions.get(option["id"])
                if caption is not None and CAPTION_VARIABLE.fullmatch(original):
                    resolved, source = caption.get("originalCaption"), caption.get("source")
                    if (not isinstance(resolved, str) or not resolved.strip() or not valid_ref(source, analysis)
                            or source["file"] != option["source"]["file"]):
                        raise ValueError("Reviewed option caption needs matching script evidence.")
                    original = resolved
                display, provenance = display_text(original, option["id"], source_language,
                                                  language, existing, patch, reviewed)
                used_sources.add(provenance)
                options.append({**option, "original": original, "displayText": display, "translationSource": provenance,
                                "recommendations": [], "consequences": [],
                                "flags": {"missable": False, "routeLocking": False}})
            unresolved = any(option["unresolved"] for option in options)
            unavailable = choice["availability"]["type"] == "unresolved"
            unknown = unknown or unresolved or unavailable
            choices.append({"id": choice["id"], "sequence": len(choices) + 1, "source": choice["source"],
                            "prompt": {"original": choice["prompt"], "displayText": prompt},
                            "availability": choice["availability"], "options": options,
                            "analysisStatus": "partial" if unresolved or unavailable else "completed"})
    by_id = {choice["id"]: choice for choice in choices}
    annotations = review.get("annotations", [])
    if annotations:
        options_by_id = {(choice["id"], option["id"]): option for choice in choices for option in choice["options"]}
    for addition in annotations:
        option = options_by_id.get((addition["choiceId"], addition["optionId"]))
        if not option or not addition.get("evidence") or not all(
                ref["file"] in analysis["scripts"] and 1 <= ref["line"] <= analysis["lineCounts"][ref["file"]]
                for ref in addition["evidence"]):
            raise ValueError("Route annotation has an unknown choice, option, or source reference.")
        for field in ("recommendations", "consequences", "flags"):
            if field in addition:
                option[field] = addition[field]
        option["evidence"] = addition["evidence"]
    chapters = []
    assigned = set()
    for chapter in review.get("chapters", []):
        ids = chapter["choiceIds"]
        if len(ids) != len(set(ids)) or assigned.intersection(ids) or any(key not in by_id for key in ids):
            raise ValueError("Duplicate or unknown chapter choice assignment.")
        chapters.append({"id": chapter["id"], "number": len(chapters) + 1, "title": chapter["title"],
                         "choices": [by_id[key] for key in ids]})
        assigned.update(ids)
    if remaining := [choice for choice in choices if choice["id"] not in assigned]:
        chapters.append({"id": "unassigned", "number": len(chapters) + 1, "title": labels["allScenes"], "choices": remaining})
    unresolved = [issue for script in analysis["scripts"].values() for issue in script["unresolved"]]
    unresolved.extend({"source": edge["source"], "expression": edge["target"]}
                      for edge in analysis.get("controlFlow", []) if edge["destination"] is None)
    unknown = unknown or "unknown" in used_sources or bool(unresolved or info["limitations"])
    return {
        "schemaVersion": "1.0.0", "game": {"id": info["gameId"], "title": info["title"],
                                         "version": info["gameVersion"] or info["originalRoot"], "engine": info["engine"]},
        "metadata": {"sourceLanguage": source_language, "outputLanguage": language,
                     "translationSource": next(iter(used_sources)) if len(used_sources) == 1 else
                     "mixed" if used_sources else "unknown",
                     "translationSyncStatus": "partial" if "unknown" in used_sources else "ready",
                     "generatedAt": now(), "analysisStatus": "partial" if unknown else "completed",
                     "templateVersion": (root / "templates/VERSION").read_text(encoding="utf-8").strip(),
                     "sourceFingerprint": info["sourceFingerprint"]},
        "chapters": chapters, "routes": review.get("routes", []), "achievements": review.get("achievements", []),
        "unresolvedConditions": unresolved, "initialVariables": analysis["variables"],
        "analysisLimitations": info["limitations"],
    }


def verify_data(data, language, root=ROOT):
    validate_json("choices", data, root)
    if data["metadata"]["outputLanguage"] != language:
        raise ValueError("Canonical walkthrough language does not match its filename.")
    seen = {}
    routes = {route["id"] for route in data["routes"]}
    if len(routes) != len(data["routes"]):
        raise ValueError("Duplicate route identifier.")
    for chapter in data["chapters"]:
        for key in [chapter["id"], *(choice["id"] for choice in chapter["choices"]),
                    *(option["id"] for choice in chapter["choices"] for option in choice["options"])]:
            if key in seen:
                raise ValueError(f"Duplicate walkthrough identifier: {key}")
            seen[key] = True
        for choice in chapter["choices"]:
            for option in choice["options"]:
                if any(rec["routeId"] not in routes for rec in option["recommendations"]):
                    raise ValueError("Recommendation references an unknown route.")


def safe_json(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False).translate(
        {ord("<"): r"\u003c", ord(">"): r"\u003e", ord("&"): r"\u0026",
         0x2028: r"\u2028", 0x2029: r"\u2029"})


class WalkthroughHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sections = {}
        self.links = {}
        self.language = None
        self.active = None

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "html":
            self.language = attrs.get("lang")
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.links.setdefault("CSS_PATH", []).append(attrs.get("href"))
        if tag == "script":
            if attrs.get("src"):
                self.links.setdefault("JS_PATH", []).append(attrs["src"])
            elif attrs.get("type") == "application/json" and attrs.get("id") in {"walkthrough-data", "walkthrough-labels"}:
                self.active = attrs["id"]
                if self.active in self.sections:
                    raise ValueError("Duplicate embedded JSON element.")
                self.sections[self.active] = ""
            else:
                raise ValueError("Unexpected inline script.")

    def handle_endtag(self, tag):
        if tag == "script":
            self.active = None

    def handle_data(self, data):
        if self.active:
            self.sections[self.active] += data


def verify_html(text, data, destination, root=ROOT):
    parsed = WalkthroughHTML()
    parsed.feed(text)
    language = data["metadata"]["outputLanguage"]
    if parsed.language != language or not destination.name.endswith(f".{language.lower()}.html"):
        raise ValueError("Walkthrough HTML language does not match data or filename.")
    if json.loads(parsed.sections.get("walkthrough-data", "null")) != data:
        raise ValueError("Embedded and canonical walkthrough data differ.")
    if json.loads(parsed.sections.get("walkthrough-labels", "null")) != messages(language, root):
        raise ValueError("Embedded walkthrough labels are missing or out of date.")
    for key, relative in ASSETS.items():
        link = os.path.relpath(root / relative, destination.parent).replace(os.sep, "/")
        if parsed.links.get(key) != [link] or not (root / relative).is_file():
            raise ValueError(f"Incorrect or missing shared asset: {relative}")


def render(data, destination, root=ROOT):
    language = data["metadata"]["outputLanguage"]
    verify_data(data, language, root)
    labels = messages(language, root)
    text = (root / "templates/walkthrough/index.html").read_text(encoding="utf-8")
    values = {key: os.path.relpath(root / path, destination.parent).replace(os.sep, "/")
              for key, path in ASSETS.items()}
    values.update(GAME_TITLE=data["game"]["title"], GAME_VERSION=data["game"]["version"],
                  WALKTHROUGH_LABEL=labels["walkthrough"], OUTPUT_LANGUAGE=language,
                  TEMPLATE_VERSION=data["metadata"]["templateVersion"])
    values = {key: html.escape(value) for key, value in values.items()}
    values.update({f"UI_{key.upper()}": html.escape(value) for key, value in labels.items()})
    values.update(EMBEDDED_GAME_DATA=safe_json(data), EMBEDDED_LABELS=safe_json(labels))
    try:
        text = PLACEHOLDER.sub(lambda match: values[match[1]], text)
    except KeyError as error:
        raise ValueError(f"Unknown HTML template placeholder: {error.args[0]}") from error
    verify_html(text, data, destination, root)
    return text


def generate(data, destination, base, root=ROOT, canonical=None):
    safe_target(destination, base)
    if canonical:
        safe_target(canonical, base)
    text = render(data, destination, root)
    if canonical:
        write_json(canonical, data, base)
    atomic_write(destination, text, base)
    return destination


def preview_data(language, root=ROOT):
    data = template("choices", root)
    if language == "en":
        return data

    translations = read_json(root / "templates/walkthrough/preview-translations.json")[language]
    data["metadata"].update(outputLanguage=language, translationSource="walkthrough-only",
                            translationSyncStatus="pending")

    def localize(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in {"title", "name", "description", "displayText", "text"} and isinstance(item, str):
                    value[key] = translations.get(item, item)
                elif key == "translationSource":
                    value[key] = "walkthrough-only"
                else:
                    localize(item)
        elif isinstance(value, list):
            for item in value:
                localize(item)

    localize(data)
    return data


def regenerate(game, language, root=ROOT):
    canonical = canonical_path(game, language)
    data = read_json(canonical)
    verify_data(data, language, root)
    data["metadata"]["templateVersion"] = (root / "templates/VERSION").read_text(encoding="utf-8").strip()
    return generate(data, canonical.with_name(localized("index.html", language)), game, root, canonical)

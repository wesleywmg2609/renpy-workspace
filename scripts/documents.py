"""Localized document and HTML string resources."""
import re

from .common import ROOT, read_json, atomic_write, safe_target

PLACEHOLDER = re.compile(r"\{\{([A-Z][A-Z_0-9]*)\}\}")


def messages(language, root=ROOT):
    return read_json(root / "templates" / "walkthrough" / "messages.json")[language]


def document_text(name, language, values, root=ROOT):
    directory = root / "templates" / "documentation"
    text = (directory / f"{name}.md").read_text(encoding="utf-8")
    if language != "en":
        labels = read_json(directory / f"{language.lower()}.json")
        text = "\n".join(labels.get(line, line) for line in text.splitlines()) + "\n"
    empty = messages(language, root)["unverified"]
    return PLACEHOLDER.sub(lambda match: str(values.get(match[1], empty)), text)


def processing_report_version(path, game, language, root=ROOT):
    path = safe_target(path, game)
    if not path.is_file():
        return None
    marker = "{{GAME_VERSION}}"
    template_text = document_text("processing-report", language, {"GAME_VERSION": marker}, root)
    heading = next((line for line in template_text.splitlines() if marker in line), "")
    if not heading:
        return None
    prefix, suffix = heading.split(marker, 1)
    with path.open(encoding="utf-8", errors="replace") as report:
        for line in report:
            line = line.rstrip("\n")
            if line.startswith(prefix) and line.endswith(suffix):
                return line[len(prefix):].removesuffix(suffix).strip() or None
    return None


def write_document(path, name, language, values, base, root=ROOT):
    atomic_write(path, document_text(name, language, values, root), base)


def cell(value):
    return str(value).replace("|", r"\|").replace("\r", "").replace("\n", "<br>")


def table_row(*values):
    return "| " + " | ".join(cell(value) for value in values) + " |"


def saved_review(path, incoming, fingerprint, language=None, *, legacy=()):
    def matches(review):
        return (review.get("sourceFingerprint") == fingerprint
                and (language is None or review.get("outputLanguage") == language))

    candidates = (path,) if path.is_file() else legacy
    previous = {}
    for candidate in candidates:
        if candidate.is_file():
            review = read_json(candidate)
            if matches(review):
                previous = review
                break
    if incoming is not None and not matches(incoming):
        raise ValueError("Review language or source fingerprint does not match.")
    return previous, incoming or {}

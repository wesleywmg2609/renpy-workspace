"""Localized document templates and labels."""
import re

from .common import DEFAULT_TARGET_LANGUAGE, ROOT, localized, read_json, atomic_write

PLACEHOLDER = re.compile(r"\{\{([A-Z][A-Z_0-9]*)\}\}")


def messages(language, root=ROOT):
    return read_json(root / "templates" / "documentation" / "messages.json")[language]


def document_text(name, language, values, root=ROOT):
    directory = root / "templates" / "documentation"
    text = (directory / f"{name}.md").read_text(encoding="utf-8")
    if language != "en":
        labels = read_json(directory / f"{language.lower()}.json")
        text = "\n".join(labels.get(line, line) for line in text.splitlines()) + "\n"
    empty = messages(language, root)["unverified"]
    return PLACEHOLDER.sub(lambda match: str(values.get(match[1], empty)), text)


def write_document(path, name, language, values, base, root=ROOT):
    atomic_write(path, document_text(name, language, values, root), base)


def cell(value):
    return str(value).replace("|", r"\|").replace("\r", "").replace("\n", "<br>")


def table_row(*values):
    return "| " + " | ".join(cell(value) for value in values) + " |"


def review_paths(game, target):
    directory = game / "translation"
    legacy = ()
    if target == DEFAULT_TARGET_LANGUAGE:
        legacy = (directory / localized("checkpoint.json", target),
                  directory / localized("translation-checkpoint.json", target),
                  game / "context" / localized("translation-review.json", target))
    return directory / localized("review.json", target), legacy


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

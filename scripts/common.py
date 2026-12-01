"""Shared paths, configuration, schemas and atomic writes."""
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANGUAGES = {"en": "en", "zh-cn": "zh-CN", "zh-tw": "zh-TW"}
TRANSLATION_LANGUAGE = "zh-CN"
SCHEMA_VERSION = "1.0.0"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_config(root=ROOT):
    path = root / "config.json"
    values = read_json(path) if path.is_file() else {}
    if not isinstance(values, dict):
        raise ValueError("config.json must contain a JSON object.")
    return values


def output_language(root=ROOT):
    values = load_config(root)
    supported = {**LANGUAGES, "eng": "en"}
    if "language" in values:
        settings = values["language"]
        if not isinstance(settings, dict):
            raise ValueError("language must be an object.")
        if settings.get("preserveOriginalText", True) is not True:
            raise ValueError("language.preserveOriginalText must be true. Walkthroughs require original choice text.")
        fallback = settings.get("fallback", "en")
        if not isinstance(fallback, str) or fallback.lower() not in supported:
            raise ValueError(f"Unsupported language.fallback. Supported languages: {', '.join(LANGUAGES.values())}, eng.")
        preferred = settings.get("preferred", fallback)
        if not isinstance(preferred, str) or not preferred.strip():
            raise ValueError("language.preferred must be a non-empty string.")
        return supported.get(preferred.lower(), supported[fallback.lower()])

    language = values.get("outputLanguage", "en")
    if not isinstance(language, str) or language.lower() not in supported:
        raise ValueError(f"Unsupported outputLanguage. Supported languages: {', '.join(LANGUAGES.values())}, eng.")
    return supported[language.lower()]


def localized(name, language):
    stem, extension = name.rsplit(".", 1)
    return f"{stem}.{LANGUAGES[language.lower()].lower()}.{extension}"


def game_directory(name, root=ROOT):
    if not name or name in {".", ".."} or re.search(r'[\\/:*?"<>|]', name):
        raise ValueError("Use the exact name of a directory directly under games.")
    games = root / "games"
    path = games / name
    if games.is_symlink() or games.is_junction() or path.is_symlink() or path.is_junction():
        raise ValueError("Game directories must be located inside the workspace.")
    if not path.is_dir():
        raise ValueError(f"Game directory not found: {name}")
    return path


def safe_target(path, base):
    base = base.absolute()
    path = path.absolute()
    parts = path.relative_to(base).parts
    if ".." in parts or not path.resolve().is_relative_to(base.resolve()):
        raise ValueError(f"Output is outside its assigned directory: {path}")
    target = base
    for part in ("", *parts):
        target = target / part
        if target.is_symlink() or target.is_junction():
            raise ValueError(f"Linked output path is unsupported: {target}")
        if part.casefold() in {"original", ".git"}:
            raise ValueError(f"Read-only output path: {target}")
    return path


def atomic_write(path, text, base, encoding="utf-8"):
    path = safe_target(path, base)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, staging = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="\n") as stream:
            stream.write(text)
        os.replace(staging, path)
    finally:
        Path(staging).unlink(missing_ok=True)


def write_json(path, value, base):
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", base)


def validate_json(name, value, root=ROOT):
    from jsonschema import Draft202012Validator

    schema = read_json(root / "schemas" / f"{name}.schema.json")
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(value), key=lambda error: error.json_path)
    if errors:
        raise ValueError("\n".join(f"{name}{error.json_path[1:]}: {error.message}" for error in errors))


def template(name, root=ROOT):
    return read_json(root / "templates" / "data" / f"{name}.json")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stable_id(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:20]


def backup_existing(path, base):
    """Keep a content-addressed snapshot before replacing versioned artifacts."""
    if path.is_file():
        safe_target(path, base)
        backup = base / "backups" / digest(path)[:24] / path.relative_to(base)
        if not backup.exists():
            atomic_write(backup, path.read_text(encoding="utf-8"), base)


@contextmanager
def game_lock(game):
    path = safe_target(game / ".processing.lock", game)
    with path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as error:
                raise ValueError(f"Another operation is writing game {game.name}. Retry when it finishes.") from error
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise ValueError(f"Another operation is writing game {game.name}. Retry when it finishes.") from error
            try:
                yield
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

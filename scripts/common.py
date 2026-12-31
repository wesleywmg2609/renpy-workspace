"""Shared paths, configuration, schemas and atomic writes."""
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANGUAGES = {"en": "en", "zh-cn": "zh-CN", "zh-tw": "zh-TW"}
SOURCE_LANGUAGES = ("en", "zh-CN", "zh-TW")
DEFAULT_SOURCE_LANGUAGE = "en"
TARGET_LANGUAGES = ("zh-CN", "zh-TW")
DEFAULT_TARGET_LANGUAGE = "zh-CN"
TRANSLATION_LANGUAGE = DEFAULT_TARGET_LANGUAGE
TRANSLATION_MODES = ("auto", "export", "convert", "generate")
DEFAULT_TRANSLATION_MODE = "auto"
DEFAULT_HANDOFF_EXAMPLES = 5
DEFAULT_DOCUMENTATION_LANGUAGE = "en"
DEFAULT_TRANSLATION_FILENAME = "{game}_{language}.rpy"
CLI_SETTINGS = {
    "source_language": ("analysis", "sourceLanguage", DEFAULT_SOURCE_LANGUAGE, SOURCE_LANGUAGES),
    "target_language": ("translation", "targetLanguage", DEFAULT_TARGET_LANGUAGE, TARGET_LANGUAGES),
    "mode": ("translation", "mode", DEFAULT_TRANSLATION_MODE, TRANSLATION_MODES),
    "examples": ("handoff", "examples", DEFAULT_HANDOFF_EXAMPLES, None),
}
TARGET_LANGUAGE_IDS = {"zh-CN": "schinese", "zh-TW": "tchinese"}
OPPOSITE_CHINESE = {"zh-CN": "zh-TW", "zh-TW": "zh-CN"}
TARGET_LANGUAGE_LABELS = {
    "en": {"zh-CN": "Simplified Chinese", "zh-TW": "Traditional Chinese"},
    "zh-CN": {"zh-CN": "简体中文", "zh-TW": "繁体中文"},
    "zh-TW": {"zh-CN": "簡體中文", "zh-TW": "繁體中文"},
}
TARGET_LANGUAGE_NATIVE_NAMES = {"zh-CN": "简体中文", "zh-TW": "繁體中文"}
SCHEMA_VERSION = "1.0.0"
ARTIFACT_PATHS = {
    "workspace-config": "config",
    "source-exclusions": "source-exclusions",
    "game-info": "context/game-info",
    "glossary": "context/glossary",
    "analysis-cache": "context/analysis-cache",
    "script-analysis": "context/script-analysis",
    "progress": "progress",
    "validation": "validation",
    "translation-patch-manifest": "translation/patch-manifest",
    "translation-readme": "translation/readme",
    "translation-review": "translation/review",
}


def now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


@dataclass(frozen=True)
class WorkspaceConfig:
    cli_defaults: dict
    documentation_language: str
    translation_filename: str


def valid_example_count(value):
    return type(value) is int and value >= 0


def reject_json_constant(value):
    raise ValueError(f"{value} is not a valid JSON value.")


def load_config(root=ROOT):
    path = root / "config.json"
    try:
        values = json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=reject_json_constant)
    except FileNotFoundError:
        values = {}
    except (ValueError, OSError) as error:
        raise ValueError(f"Cannot read {path}: {error}") from error
    if not isinstance(values, dict):
        raise ValueError("config.json must contain a JSON object.")

    defaults = {}
    for argument, (section, key, _, choices) in CLI_SETTINGS.items():
        settings = values.get(section, {})
        if not isinstance(settings, dict):
            raise ValueError(f"config.json: {section} must be an object.")
        if key not in settings:
            continue
        value = settings[key]
        valid = value in choices if choices is not None else valid_example_count(value)
        if not valid:
            accepted = ", ".join(choices) if choices is not None else "a non-negative integer"
            raise ValueError(f"config.json: {section}.{key} must be {accepted}. Got {value!r}.")
        defaults[argument] = value

    filename = values.get("translationFilename", DEFAULT_TRANSLATION_FILENAME)
    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("config.json: translationFilename must be a filename or a filename pattern.")
    return WorkspaceConfig(defaults, documentation_language(values), filename)


def cli_default(argument, config=None):
    """Return the effective default together with its origin for CLI help."""
    section, key, fallback, _ = CLI_SETTINGS[argument]
    if config is not None and argument in config.cli_defaults:
        return config.cli_defaults[argument], f"config.json: {section}.{key}"
    return fallback, f"built-in fallback, configurable via {section}.{key} in config.json"


def resolve_cli_defaults(values, config):
    return {
        key: cli_default(key, config)[0] if value is None and key in CLI_SETTINGS else value
        for key, value in values.items()
    }


def documentation_language(values):
    supported = {**LANGUAGES, "eng": "en"}
    if "language" in values:
        settings = values["language"]
        if not isinstance(settings, dict):
            raise ValueError("language must be an object.")
        fallback = settings.get("fallback", DEFAULT_DOCUMENTATION_LANGUAGE)
        if not isinstance(fallback, str) or fallback.lower() not in supported:
            raise ValueError(f"Unsupported language.fallback. Supported languages: {', '.join(LANGUAGES.values())}, eng.")
        preferred = settings.get("preferred", fallback)
        if not isinstance(preferred, str) or not preferred.strip():
            raise ValueError("language.preferred must be a non-empty string.")
        return supported.get(preferred.lower(), supported[fallback.lower()])

    language = values.get("outputLanguage", DEFAULT_DOCUMENTATION_LANGUAGE)
    if not isinstance(language, str) or language.lower() not in supported:
        raise ValueError(f"Unsupported outputLanguage. Supported languages: {', '.join(LANGUAGES.values())}, eng.")
    return supported[language.lower()]


def localized(name, language):
    stem, extension = name.rsplit(".", 1)
    return f"{stem}.{LANGUAGES[language.lower()].lower()}.{extension}"


def localized_target(name, target_language, doc_language):
    """Return a target-and-doc-language filename without collisions between zh-CN and zh-TW."""
    target = normalize_target_language(target_language)
    doc = LANGUAGES[doc_language.lower()].lower()
    stem, extension = name.rsplit(".", 1)
    if target == DEFAULT_TARGET_LANGUAGE:
        return f"{stem}.{doc}.{extension}"
    return f"{stem}.{target.lower()}.{doc}.{extension}"


def normalize_target_language(value):
    if value is None:
        return DEFAULT_TARGET_LANGUAGE
    if isinstance(value, str):
        canonical = LANGUAGES.get(value.lower())
        if canonical in TARGET_LANGUAGES:
            return canonical
    raise ValueError(f"Unsupported target language: {value}. Supported values: {', '.join(TARGET_LANGUAGES)}.")


def normalize_source_language(value):
    if value is None:
        return None
    if isinstance(value, str):
        canonical = LANGUAGES.get(value.lower())
        if canonical in SOURCE_LANGUAGES:
            return canonical
    raise ValueError(f"Unsupported source language: {value}. Supported values: {', '.join(SOURCE_LANGUAGES)}.")


def normalize_translation_mode(value):
    if value is None:
        return DEFAULT_TRANSLATION_MODE
    if isinstance(value, str) and value in TRANSLATION_MODES:
        return value
    raise ValueError(f"Unsupported translation mode: {value}. Supported values: {', '.join(TRANSLATION_MODES)}.")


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


def translation_companion_path(patch, name, game):
    if (any(part in ("", ".", "..") for part in name.split("/"))
            or re.search(r'[\\:*?"<>|\x00-\x1f]', name)):
        raise ValueError(f"Invalid translation companion path: {name}")
    return safe_target(patch.parent / name, game)


def atomic_write(path, text, base, encoding="utf-8"):
    path = safe_target(path, base)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, staging = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        if isinstance(text, bytes):
            with os.fdopen(fd, "wb") as stream:
                stream.write(text)
        else:
            with os.fdopen(fd, "w", encoding=encoding, newline="\n") as stream:
                stream.write(text)
        os.replace(staging, path)
    finally:
        Path(staging).unlink(missing_ok=True)


def write_json(path, value, base):
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", base)


def validate_json(name, value, root=ROOT):
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource
    from referencing.exceptions import NoSuchResource

    directory = (root / "schemas").resolve()
    path = directory / f"{ARTIFACT_PATHS[name]}.schema.json"

    def registered_schema(uri):
        for artifact in ARTIFACT_PATHS.values():
            candidate = directory / f"{artifact}.schema.json"
            if candidate.as_uri() == uri:
                return Resource.from_contents(read_json(candidate))
        raise NoSuchResource(ref=uri)

    schema = {"$id": path.as_uri(), **read_json(path)}
    validator = Draft202012Validator(schema, registry=Registry(retrieve=registered_schema))
    errors = sorted(validator.iter_errors(value), key=lambda error: error.json_path)
    if errors:
        raise ValueError("\n".join(f"{name}{error.json_path[1:]}: {error.message}" for error in errors))


def template(name, root=ROOT):
    return read_json(root / "templates" / "data" / f"{ARTIFACT_PATHS[name]}.example.json")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stable_id(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:20]


def version_for_fingerprint(fingerprint, *metadata):
    for item in metadata:
        if isinstance(item, dict) and fingerprint and item.get("sourceFingerprint") == fingerprint:
            if isinstance(item.get("gameVersion"), str) and item["gameVersion"]:
                return item["gameVersion"]
    return None


BACKUP_DIRECTORY = re.compile(r"\d{8}-\d{6}(?:-\d{6})?")


def matching_backup(backups, relative, checksum):
    """Return a candidate only after verifying the bytes that can be restored."""
    key = relative.as_posix()
    for snapshot in sorted(backups.iterdir(), reverse=True):
        if not BACKUP_DIRECTORY.fullmatch(snapshot.name):
            continue
        manifest = safe_target(snapshot / "manifest.json", backups)
        candidate = safe_target(snapshot / relative, backups)
        if not manifest.is_file() and not candidate.exists():
            continue  # An occupied name may be an empty directory or a file.
        try:
            files = read_json(manifest)["files"]
            if not isinstance(files, dict) or (candidate.exists() and key not in files):
                raise ValueError("Invalid file list.")
            recorded = files.get(key)
            if key in files and (not isinstance(recorded, str) or not re.fullmatch(r"[a-f0-9]{64}", recorded)):
                raise ValueError("Invalid SHA-256.")
            if recorded == checksum:
                if not candidate.is_file() or digest(candidate) != checksum:
                    raise ValueError("Saved bytes do not match the SHA-256.")
                return candidate
        except (KeyError, TypeError, ValueError, OSError) as error:
            raise ValueError(f"Backup integrity check failed for {snapshot}: {error}") from error

    # The legacy writer normalized newlines. Reuse only a byte-identical copy.
    legacy = safe_target(backups / checksum[:24] / relative, backups)
    if legacy.is_file() and digest(legacy) == checksum:
        return legacy
    return None


def backup_existing(path, base, *, workflow="unknown", release_version=None, language=None):
    """Verify a file-level snapshot before the caller replaces the active file."""
    path = safe_target(path, base)
    if not path.is_file():
        if path.exists():
            raise ValueError(f"Cannot back up a non-file artifact: {path}")
        return None
    relative = path.relative_to(base.absolute())
    if relative.parts[0].casefold() in {"backups", "manifest.json"}:
        raise ValueError(f"Cannot back up reserved path: {relative}")

    backups = safe_target(base / "backups", base)
    backups.mkdir(exist_ok=True)
    with game_lock(backups):
        checksum = digest(path)
        existing = matching_backup(backups, relative, checksum)
        if existing:
            if digest(path) != checksum:
                raise ValueError(f"Active file changed during backup: {path}")
            return existing

        created = datetime.now(timezone.utc)
        stamp = created.strftime("%Y%m%d-%H%M%S")
        occupied = [entry.name for entry in backups.glob(f"{stamp}*")
                    if BACKUP_DIRECTORY.fullmatch(entry.name)]
        snapshot = backups / stamp
        if occupied:
            last = max(occupied)
            sequence = int(last.removeprefix(stamp + "-")) + 1 if last != stamp else 1
            if sequence > 999999:
                raise ValueError(f"No backup directory name available for {stamp}.")
            snapshot = backups / f"{stamp}-{sequence:06d}"

        manifest = {
            "createdAt": created.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "game": base.name,
            "releaseVersion": release_version,
            "language": language,
            "workflow": workflow,
            "files": {relative.as_posix(): checksum},
        }
        with tempfile.TemporaryDirectory(prefix=".backup-", dir=backups) as temporary:
            staged = Path(temporary) / "snapshot"
            staged.mkdir()
            copy = staged / relative
            atomic_write(copy, path.read_bytes(), staged)
            write_json(staged / "manifest.json", manifest, staged)
            if digest(copy) != checksum or read_json(staged / "manifest.json") != manifest:
                raise ValueError(f"Backup integrity check failed for {path}.")
            if digest(path) != checksum:
                raise ValueError(f"Active file changed during backup: {path}")
            if snapshot.exists() or snapshot.is_symlink():
                raise FileExistsError(f"Backup destination already exists: {snapshot}")
            staged.rename(snapshot)
        return snapshot / relative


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

"""Explicit, release-specific omissions from the original game inventory."""
from pathlib import PurePosixPath, PureWindowsPath

from .common import backup_existing, digest, read_json, safe_target, write_json


SCRIPT_SUFFIXES = {".rpy", ".rpyc", ".rpa"}
FILENAME = "source-exclusions.json"
LEGACY_FILENAME = "test-patches.json"
PATCH_REASON = "installed-translation-patch"


def relative_path(value):
    if not isinstance(value, str) or not value:
        raise ValueError("Expected a non-empty, relative path using forward slashes.")
    parts = value.split("/")
    if (any(not part or part in {".", ".."} or part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
            for part in parts)
            or any(char in '\\:*?"<>|\0' or ord(char) < 32 for char in value)):
        raise ValueError(f"Unsafe relative path: {value!r}")
    return PurePosixPath(value)


def parse_releases(data, *, legacy=False):
    if not isinstance(data, dict):
        raise ValueError("Expected an object keyed by release.")
    if not legacy:
        if type(data.get("schemaVersion")) is not int or data["schemaVersion"] != 1:
            raise ValueError("schemaVersion must be 1.")
        data = data.get("releases")
        if not isinstance(data, dict):
            raise ValueError("releases must be an object.")
    releases = {}
    for release, settings in data.items():
        if release != ".":
            relative_path(release)
        records = settings
        if not legacy:
            records = settings.get("exclusions") if isinstance(settings, dict) else None
        if not isinstance(records, list):
            raise ValueError(f"Exclusions for {release!r} must be a list.")
        entries = {}
        for record in records:
            if legacy:
                record = {"path": record, "reason": PATCH_REASON}
            if not isinstance(record, dict) or not isinstance(reason := record.get("reason"), str) or not reason.strip():
                raise ValueError(f"Each exclusion for {release!r} needs a path and a non-empty reason.")
            path = relative_path(record.get("path"))
            if path.suffix.lower() not in SCRIPT_SUFFIXES:
                raise ValueError(f"Expected a .rpy, .rpyc or .rpa path relative to game/: {path}")
            if legacy and (len(path.parts) < 3 or path.parts[0] != "tl" or path.suffix.lower() != ".rpy"):
                raise ValueError(f"Legacy test patches must be .rpy files under game/tl/: {path}")
            entries.setdefault(path.as_posix().casefold(), record)
        if entries:
            releases[release] = entries
    return releases


def read_exclusions(path, *, legacy=False):
    if not path.is_file():
        if path.exists():
            raise ValueError(f"{path.name}: expected a JSON file.")
        return {}
    try:
        return parse_releases(read_json(path), legacy=legacy)
    except ValueError as error:
        raise ValueError(f"{path.name}: {error}") from error


def load_source_exclusions(game):
    """Read both formats without writing. Explicit records take precedence over legacy reasons."""
    releases = read_exclusions(safe_target(game / LEGACY_FILENAME, game), legacy=True)
    for release, entries in read_exclusions(safe_target(game / FILENAME, game)).items():
        releases.setdefault(release, {}).update(entries)
    return releases


def excluded_scripts(releases, selection):
    paths = set(releases.get(selection, {}))
    paths.update(name + "c" for name in tuple(paths) if name.endswith(".rpy"))
    return paths


def migrate_source_exclusions(game):
    """Call under the game lock. Verify the new config and the legacy backup before removal."""
    source = safe_target(game / LEGACY_FILENAME, game)
    if not source.is_file():
        return False
    checksum = digest(source)
    releases = load_source_exclusions(game)
    destination = safe_target(game / FILENAME, game)
    backup = backup_existing(source, game, workflow="source-exclusions-migration")
    if backup is None or digest(backup) != checksum:
        raise ValueError("Legacy source exclusion backup could not be verified.")
    if releases and read_exclusions(destination) != releases:
        payload = read_json(destination) if destination.is_file() else {"schemaVersion": 1, "releases": {}}
        for release, entries in releases.items():
            payload["releases"].setdefault(release, {})["exclusions"] = list(entries.values())
        backup_existing(destination, game, workflow="source-exclusions-migration")
        write_json(destination, payload, game)
    if read_exclusions(destination) != releases:
        raise ValueError("Migrated source exclusions could not be verified.")
    if digest(source) != checksum:
        raise ValueError("Legacy source exclusions changed during migration.")
    source.unlink()
    return True

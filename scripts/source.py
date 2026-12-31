"""Read-only Ren'Py discovery and script inventory."""
import os
import re
from pathlib import Path

from .common import digest, read_json, safe_target, stable_id
from .source_exclusions import SCRIPT_SUFFIXES, excluded_scripts, load_source_exclusions

VERSION = re.compile(r"""^\s*define\s+config\.version\s*=\s*(["'])([^"']+)\1\s*(?:\#.*)?$""", re.M)
IMPORT_RECEIPT = ".workspace-import.json"
VERSION_FOLDER = re.compile(
    r"(?:v?\d+(?:\.\d+)*(?:[a-z][a-z0-9]*)?(?:[-.](?:alpha|beta|rc)[\d.]*)?"
    r"|(?:ch|ep)\.\d+(?:_(?:ch|ep)\.\d+)*)", re.I,
)
SOURCE_EXPORT_PREFIX = "@source-export:"
ENGINE_VERSION = re.compile(r"""(?m)^\s*version_tuple\s*=\s*\(\s*(\d+(?:\s*,\s*\d+){1,3})\s*,?\s*\)""")


def engine_version(directory):
    for filename in ("vc_version.py", "__init__.py"):
        path = directory / "renpy" / filename
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= 1024 * 1024:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            if match := ENGINE_VERSION.search(text):
                return ".".join(item.strip() for item in match[1].split(","))
    return None


def walk(path):
    for directory, dirs, files in os.walk(path, followlinks=False):
        current = Path(directory)
        dirs[:] = sorted(name for name in dirs
                         if not (current / name).is_symlink() and not (current / name).is_junction())
        yield current, dirs, sorted(files)


def script_paths(directory):
    for parent, _, files in walk(directory):
        for name in files:
            path = parent / name
            if path.suffix.lower() in SCRIPT_SUFFIXES and not path.is_symlink():
                yield path


def discover(game, *, exclusions=None):
    original = game / "original"
    if original.is_symlink() or original.is_junction() or not original.is_dir():
        raise ValueError(f"Add a local game under {original}")
    if exclusions is None:
        exclusions = load_source_exclusions(game)
    return discover_releases(original, exclusions=exclusions)


def discover_releases(base, *, imported_metadata=True, exclusions=None):
    results = []
    for directory, dirs, _ in walk(base):
        if "game" not in dirs:
            continue
        scripts = list(script_paths(directory / "game"))
        if "renpy" not in dirs and not scripts:
            continue
        dirs[:] = []
        selection = directory.relative_to(base).as_posix()
        omitted = excluded_scripts(exclusions or {}, selection)
        visible = (path for path in scripts if path.relative_to(directory / "game").as_posix().casefold() not in omitted)
        versions = options_values(directory, visible, VERSION)
        version = next(iter(versions)) if len(versions) == 1 else None
        conflicts = sorted(versions) if len(versions) > 1 else []
        if imported_metadata and selection == directory.name and VERSION_FOLDER.fullmatch(selection):
            version, conflicts = selection, []
        receipt = directory / IMPORT_RECEIPT
        if imported_metadata and receipt.is_file() and not receipt.is_symlink():
            try:
                recorded = read_json(receipt)
                if (isinstance(recorded, dict) and recorded.get("release") == directory.name
                        and isinstance(recorded.get("version"), str) and recorded["version"].strip()):
                    version, conflicts = recorded["version"], []
            except (ValueError, OSError):
                pass
        results.append({"path": directory, "version": version, "engine": "renpy",
                        "selection": selection, "engineVersion": engine_version(directory),
                        "versionConflict": conflicts})
    return results


def options_values(directory, scripts, pattern, value_group=2):
    values = set()
    for path in scripts:
        if path.name.lower() == "options.rpy" and "tl" not in path.relative_to(directory / "game").parts:
            values.update(match[value_group] for match in pattern.finditer(
                path.read_text(encoding="utf-8-sig", errors="replace")))
    return values


def select(game, selection=None):
    exclusions = load_source_exclusions(game)
    entries = discover(game, exclusions=exclusions)
    if selection:
        matches = [entry for entry in entries if selection in (entry["version"], entry["selection"])]
    else:
        matches = entries
    if len(matches) != 1:
        candidates = ", ".join(f"{entry['selection']} ({entry['version'] or 'unknown'})" for entry in entries)
        raise ValueError(f"Select one Ren'Py version with --version. Candidates: {candidates or 'none'}")
    entry = matches[0]
    if entry["version"] is None and not selection:
        raise ValueError(f"Version metadata unavailable. Confirm with --version {entry['selection']}")
    return {**entry, "excludedSourcePaths": excluded_scripts(exclusions, entry["selection"])}


def attach_export(game, entry, source_export):
    if source_export is None:
        return entry
    directory = game / source_export
    if not Path(source_export).is_absolute() and directory.is_relative_to(game / "context" / "source-exports"):
        safe_target(directory, game)
        if directory.is_dir():
            return {**entry, "export": directory, "exportSelection": directory.relative_to(game).as_posix()}
    raise ValueError("Source exports must be real directories under the game's context/source-exports.")


def inventory_paths(entry):
    directory = entry["path"] / "game"
    excluded = entry.get("excludedSourcePaths", ())
    entries = {name: path for path in script_paths(directory)
               if (name := path.relative_to(directory).as_posix()).casefold() not in excluded}
    if entry.get("export"):
        export = entry["export"]
        entries.update({SOURCE_EXPORT_PREFIX + path.relative_to(export).as_posix(): path
                        for path in script_paths(export) if path.suffix.lower() == ".rpy"})
    if not entries:
        raise ValueError("No readable Ren'Py script files or supported archive candidates found.")
    return entries


def source_signature(entry, paths=None):
    paths = paths if paths is not None else inventory_paths(entry)
    return stable_id([(name, stat.st_size, stat.st_mtime_ns)
                      for name, path in sorted(paths.items()) for stat in [path.stat()]])


def inventory(entry):
    entries = {name: digest(path) for name, path in inventory_paths(entry).items()}
    return entries, stable_id(sorted(entries.items()))


def compare(old, new):
    return {"added": sorted(new.keys() - old.keys()), "removed": sorted(old.keys() - new.keys()),
            "changed": sorted(key for key in old.keys() & new.keys() if old[key] != new[key]),
            "unchanged": sorted(key for key in old.keys() & new.keys() if old[key] == new[key])}

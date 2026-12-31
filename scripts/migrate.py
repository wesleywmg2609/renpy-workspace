"""Normalize one legacy release directory and its active workspace records."""
from .common import atomic_write, backup_existing, game_lock, read_json, safe_target, write_json
from .import_game import RELEASE, portable_name
from .source import IMPORT_RECEIPT, discover
from .source_exclusions import FILENAME, LEGACY_FILENAME
from .tracking import render_reports


def update_record(record, old, version, *, active=False):
    if not isinstance(record, dict):
        return
    if any(record.get(key) not in (None, old) for key in ("release", "originalRoot")):
        return
    if record.get("release") == old:
        record["release"] = version
        active = True
    if record.get("originalRoot") == old:
        record["originalRoot"] = version
        active = True
    if active:
        for key in ("gameVersion", "version"):
            if key in record:
                record[key] = version
    for key in ("analysis", "translation", "targets", "zh-CN", "zh-TW"):
        update_record(record.get(key), old, version, active=active)


def migrate_release(game, selection, version, language, root):
    if (selection is None) != (version is None):
        raise ValueError("Provide both RELEASE and VERSION or omit both for automatic migration.")
    with game_lock(game):
        entries = discover(game)
        automatic = selection is None
        if automatic:
            if len(entries) != 1:
                raise ValueError("Automatic migration requires exactly one release. Provide RELEASE and VERSION.")
            selection = entries[0]["selection"]
        entry = next((item for item in entries if item["selection"] == selection), None)
        if entry is None or selection == ".":
            raise ValueError("Select a legacy release folder by its exact path under original/.")
        source = entry["path"]
        original = game / "original"
        receipt = source / IMPORT_RECEIPT
        if receipt.is_symlink() or receipt.is_junction():
            raise ValueError("Linked workspace import metadata is unsupported.")
        has_receipt = receipt.exists()
        if has_receipt and not receipt.is_file():
            raise ValueError("Expected workspace import metadata to be a file.")
        recorded = read_json(receipt) if has_receipt else None
        if automatic:
            package = RELEASE.fullmatch(source.name)
            version = entry["version"]
            if version is None and isinstance(recorded, dict):
                version = recorded.get("version")
            if version is None and package:
                version = package["version"]
            if not isinstance(version, str) or not version:
                raise ValueError("Could not infer the version. Provide RELEASE and VERSION.")
        version = portable_name(version)
        destination = original / version
        metadata = {"release": version, "version": version}
        if has_receipt and recorded != metadata:
            raise ValueError("Existing workspace import metadata conflicts with the requested destination.")
        if entry["versionConflict"] or entry["version"] not in (None, version):
            raise ValueError("The requested version conflicts with the release metadata.")
        if automatic and selection == version and entry["version"] == version:
            return {"game": game.name, "source": selection, "version": version,
                    "status": "unchanged", "updated": []}
        if (any(path.name.casefold() == version.casefold() for path in original.iterdir())
                or any(item is not entry and (item["version"] or "").casefold() == version.casefold()
                       for item in entries)):
            raise ValueError(f"Release destination or version already exists: {version}")

        changes = {}
        for name in ("context/game-info.json", "progress.json", "validation.json", FILENAME, LEGACY_FILENAME):
            path = safe_target(game / name, game)
            if not path.is_file():
                continue
            data = read_json(path)
            if name in (FILENAME, LEGACY_FILENAME):
                releases = data["releases"] if name == FILENAME else data
                if selection in releases:
                    if version in releases:
                        raise ValueError(f"{name} already has an entry for {version}.")
                    releases[version] = releases.pop(selection)
            else:
                update_record(data, selection, version)
            if data != read_json(path):
                changes[path] = data

        reports = []
        if any(path.name in {"progress.json", "validation.json"} for path in changes):
            reports = [safe_target(game / name, game) for name in ("progress.md", "validation.md")]
        backups = {
            path: backup_existing(path, game, workflow="migrate", release_version=version)
            for path in [*changes, *reports]
        }
        source.rename(destination)
        written = []
        try:
            if not has_receipt:
                write_json(destination / IMPORT_RECEIPT, metadata, destination)
            for path, data in changes.items():
                write_json(path, data, game)
                written.append(path)
            if reports:
                written.extend(reports)
                render_reports(game, language, root)
        except BaseException:
            if not has_receipt:
                (destination / IMPORT_RECEIPT).unlink(missing_ok=True)
            destination.rename(source)
            for path in written:
                if backup := backups[path]:
                    atomic_write(path, backup.read_bytes(), game)
                else:
                    path.unlink(missing_ok=True)
            raise
        return {"game": game.name, "source": selection, "version": version, "status": "migrated",
                "updated": [path.relative_to(game).as_posix() for path in [*changes, *reports]]}

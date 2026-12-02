"""Import one explicitly selected local release without executing its contents."""
import errno
import re
import shutil
import stat
import tempfile
from pathlib import Path, PureWindowsPath
from zipfile import BadZipFile, ZipFile

from .common import ROOT, game_lock, safe_target, write_json
from .source import IMPORT_RECEIPT, discover, discover_releases, options_values, script_paths

NAME = re.compile(
    r"""^\s*define\s+config\.name\s*=\s*(?P<local>_\(\s*)?(["'])(?P<value>[^"'\\]+)\2"""
    r"""(?(local)\s*\))\s*(?:\#.*)?$""",
    re.M,
)
RELEASE = re.compile(
    r"(?P<name>.+?)[ _-]+v?(?P<version>\d+(?:\.\d+)*(?:[a-z][a-z0-9]*)?"
    r"(?:[-.](?:alpha|beta|rc)[\d.]*)?)(?:[-_](?:pc|win|windows|linux|mac|osx|steam|itch))?$",
    re.I,
)


def portable_name(value):
    if (not value or value in {".", ".."} or value[-1] in " ." or len(value.encode("utf-8")) > 255
            or re.search(r'[\\/:*?"<>|\x00-\x1f]', value) or PureWindowsPath(value).is_reserved()):
        raise ValueError(f"Invalid destination name: {value!r}")
    return value


def extract_zip(source, destination):
    # Preflight all entries, including implicit directories, before writing any files.
    with ZipFile(source) as archive:
        paths = {}
        explicit = set()
        for info in archive.infolist():
            name = info.orig_filename
            parts = name.removesuffix("/").split("/")
            for part in parts:
                portable_name(part)
            mode = stat.S_IFMT(info.external_attr >> 16)
            if mode not in (0, stat.S_IFDIR if info.is_dir() else stat.S_IFREG):
                raise ValueError(f"Unsupported ZIP entry (link or special file): {name!r}")
            key = tuple(part.casefold() for part in parts)
            if key in explicit:
                raise ValueError(f"Duplicate ZIP entry: {name!r}")
            explicit.add(key)
            for index in range(1, len(parts) + 1):
                entry = (parts[:index], index < len(parts) or info.is_dir())
                if paths.setdefault(key[:index], entry) != entry:
                    raise ValueError(f"Conflicting ZIP paths: {name!r}")

        for info in archive.infolist():
            path = destination.joinpath(*info.filename.removesuffix("/").split("/"))
            if info.is_dir():
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as zipped, path.open("xb") as output:
                    shutil.copyfileobj(zipped, output)
                if info.create_system == 3:
                    path.chmod(path.stat().st_mode | (info.external_attr >> 16 & 0o111))


def check_tree(directory):
    def visit(parent):
        names = set()
        for path in sorted(parent.iterdir()):
            portable_name(path.name)
            if path.name.casefold() in names:
                raise ValueError(f"Conflicting source paths: {path}")
            names.add(path.name.casefold())
            mode = path.lstat().st_mode
            if path.is_junction() or not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise ValueError(f"Unsupported source entry (link or special file): {path}")
            if stat.S_ISDIR(mode):
                visit(path)
    visit(directory)


def identity(label, override, metadata, filenames, warnings):
    if override is not None:
        if metadata and metadata != {override}:
            warnings.append(f"Using --{label} {override!r} instead of metadata {sorted(metadata)}.")
        return portable_name(override)
    if len(metadata) == 1:
        value = next(iter(metadata))
    elif not metadata and len(filenames) == 1:
        value = next(iter(filenames))
    else:
        candidates = sorted(metadata or filenames)
        raise ValueError(f"Cannot determine the game {label}: {candidates or 'no reliable metadata'}. "
                         f"Supply --{label} VALUE.")
    try:
        return portable_name(value)
    except ValueError as error:
        raise ValueError(f"{error}. Supply --{label} VALUE.") from error


def import_release(path, *, root=ROOT, name=None, version=None, move=False):
    supplied = Path(path).expanduser().absolute()
    if supplied.is_symlink() or supplied.is_junction():
        raise ValueError("Use the real path of the source ZIP or directory.")
    source = supplied.resolve(strict=True)
    zipped = source.is_file() and source.suffix.lower() == ".zip"
    if not zipped and not source.is_dir():
        raise ValueError("Use a local ZIP archive or an extracted Ren'Py directory.")
    if move and zipped:
        raise ValueError("--move is available for extracted directories only.")
    stage_parent = safe_target(root / "temp", root)
    games = safe_target(root / "games", root)
    if (source.is_relative_to(stage_parent) or stage_parent.is_relative_to(source)
            or games.is_relative_to(source) or (move and source.is_relative_to(games))):
        raise ValueError("Choose a source outside the workspace's staging area and, for --move, its game library.")

    stage_parent.mkdir(exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="game-import-", dir=stage_parent))
    keep_stage = False
    warnings = []
    try:
        unpacked = stage / "archive"
        if zipped:
            unpacked.mkdir()
            try:
                extract_zip(source, unpacked)
            except (BadZipFile, RuntimeError, NotImplementedError) as error:
                raise ValueError(f"Cannot extract ZIP: {error}") from error
        base = unpacked if zipped else source
        if not zipped:
            check_tree(base)
        entries = discover_releases(base, imported_metadata=False)
        if len(entries) != 1:
            candidates = ", ".join(entry["selection"] for entry in entries)
            raise ValueError(f"Expected one Ren'Py release, found {len(entries)}. "
                             f"Select a source containing a single release. {candidates}".rstrip())
        entry = entries[0]
        release = entry["path"]
        if not any(script_paths(release / "game")):
            raise ValueError("The Ren'Py directory has no game scripts or archives.")
        receipt = release / IMPORT_RECEIPT
        if any(child.name.casefold() == receipt.name for child in release.iterdir()):
            raise ValueError(f"The source already contains the workspace's reserved {receipt.name} file.")

        package_names = list(release.relative_to(base).parts)
        package_names.append(source.stem if zipped else source.name)
        tags = [match for value in package_names if (match := RELEASE.fullmatch(value))]
        names = options_values(release, script_paths(release / "game"), NAME, "value")
        versions = set(entry["versionConflict"] or ([entry["version"]] if entry["version"] else []))
        game_name = identity("name", name, names, {tag["name"] for tag in tags}, warnings)
        release_version = identity("version", version, versions, {tag["version"] for tag in tags}, warnings)
        release_name = portable_name(f"{game_name}-{release_version}")
        games.mkdir(exist_ok=True)
        game = safe_target(games / game_name, root)
        if game_name.startswith("."):
            raise ValueError("Game names must not start with a dot. Supply --name VALUE.")
        for existing in games.iterdir():
            if existing.name.casefold() == game_name.casefold() and existing.name != game_name:
                raise ValueError(f"Game directory already exists as {existing.name!r}. Use --name {existing.name!r}.")
        game.mkdir(exist_ok=True)

        with game_lock(game):
            original = game / "original"
            if original.is_symlink() or original.is_junction():
                raise ValueError(f"Linked original directory is unsupported: {original}")
            original.mkdir(exist_ok=True)
            destination = original / release_name
            if (any(child.name.casefold() == release_name.casefold() for child in original.iterdir())
                    or any(item["version"] == release_version for item in discover(game))):
                raise ValueError(f"Release {release_version!r} already exists for {game_name!r}.")
            payload = release if zipped else stage / "release"
            moved = False
            try:
                if not zipped:
                    if move:
                        write_json(stage / "recovery.json", {"source": str(release)}, stage)
                        try:
                            release.rename(payload)
                        except OSError as error:
                            if error.errno != errno.EXDEV and getattr(error, "winerror", None) != 17:
                                raise
                        else:
                            moved = True
                    if not moved:
                        shutil.copytree(release, payload)
                write_json(payload / IMPORT_RECEIPT, {"release": release_name, "version": release_version}, stage)
                if destination.exists() or destination.is_symlink():
                    raise ValueError(f"Release destination already exists: {destination}")
                payload.rename(destination)
            except BaseException:
                # A same-volume move may be interrupted between rename and updating moved.
                if move and payload.is_dir() and not release.exists() and not zipped:
                    keep_stage = True
                    try:
                        (payload / IMPORT_RECEIPT).unlink(missing_ok=True)
                        payload.rename(release)
                    except OSError as error:
                        raise OSError(f"Could not restore the source. Recover the release at {payload}.") from error
                    keep_stage = False
                raise

        if move and not moved:
            try:
                shutil.rmtree(release)
            except OSError as error:
                warnings.append(f"Imported successfully, but source cleanup did not complete: {error}")
        return {"name": game_name, "version": release_version, "source": str(source),
                "destination": str(destination), "status": "imported", "warnings": warnings}
    finally:
        if not keep_stage:
            try:
                shutil.rmtree(stage)
            except OSError as error:
                warnings.append(f"Could not remove staging directory {stage}: {error}")

"""Command line for the local Ren'Py Workspace."""
import argparse
import json
import sys

from .analysis import analysis_path, read_analysis_cache
from .common import (CLI_SETTINGS, ROOT, cli_default, game_directory, game_lock, load_config,
                     localized_target, read_json, resolve_cli_defaults, template, valid_example_count)
from .decompile import export_decompiled
from .import_game import import_release
from .source import attach_export, compare, discover, inventory, select
from .translation import build_handoff, patch_progress
from .validation import SCOPES
from .workflow import process, validate_outputs


def _example_count(value):
    try:
        count = int(value)
    except ValueError:
        count = None
    if not valid_example_count(count):
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return count


def _add_configurable_argument(cmd, name, description, config):
    default, origin = cli_default(name, config)
    choices = CLI_SETTINGS[name][3]
    cmd.add_argument(
        "--" + name.replace("_", "-"),
        choices=choices,
        type=_example_count if name == "examples" else None,
        help=f"{description} Default: {default} ({origin}).",
    )


def _add_source_arguments(cmd, config):
    cmd.add_argument(
        "game",
        help="Game directory name directly under games/.",
    )
    cmd.add_argument(
        "--version",
        help="Release version metadata or path relative to original/. Automatically selected if only one release exists.",
    )
    _add_configurable_argument(cmd, "source_language", "Source script language.", config)
    cmd.add_argument(
        "--source-export",
        help="Game-relative path under context/source-exports/ for a trusted source export. Defaults to original readable scripts or a compatible recorded source export.",
    )
    return cmd


def _add_translation_arguments(cmd, config):
    _add_configurable_argument(cmd, "target_language", "Target Chinese variant for translation outputs.", config)
    _add_configurable_argument(
        cmd, "mode",
        "Translation workflow mode. Auto selects export, OpenCC conversion, or generation from a review.",
        config,
    )
    cmd.add_argument(
        "--translation-review",
        type=read_input,
        help="Path to a translation review JSON file for generate mode. Defaults to an existing compatible review if available.",
    )
    return cmd


def arguments(argv=None, *, config=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    analysis_cmd = commands.add_parser("analysis", help="Run source analysis and localization detection for a local game.")
    _add_source_arguments(analysis_cmd, config)

    comparison = commands.add_parser("compare", help="Compare a candidate release with the recorded source inventory.")
    comparison.add_argument("game", help="Game directory name directly under games/.")
    comparison.add_argument("--version", required=True, help="Candidate release version or path relative to original/.")
    comparison.add_argument("--source-export", help="Game-relative path under context/source-exports/ for a trusted source export.")

    decompiler = commands.add_parser("decompile", help="Decompile compiled RPYC2 scripts into context/source-exports.")
    decompiler.add_argument("game", help="Game directory name directly under games/.")
    decompiler.add_argument("--version", help="Release version metadata or path relative to original/. Automatically selected if only one release exists.")
    decompiler.add_argument("--all", action="store_true", dest="include_all",
                            help="Decompile all .rpyc files instead of only compiled-only scripts.")
    decompiler.add_argument("--output", help="Game-relative output directory under context/source-exports/.")

    handoff = commands.add_parser("handoff", help="Export a read-only translation context pack for a scene.")
    handoff.add_argument("game", help="Game directory name directly under games/.")
    _add_configurable_argument(
        handoff, "target_language", "Target Chinese variant for glossary, review checkpoint, and coverage.", config,
    )
    handoff.add_argument("--file", dest="file_path", help="Script path relative to game/ (defaults to lastReviewedSource).")
    handoff.add_argument("--start", type=int, help="Start line number (inclusive).")
    handoff.add_argument("--end", type=int, help="End line number (inclusive).")
    _add_configurable_argument(handoff, "examples", "Recent reviewed examples per speaker.", config)

    importer = commands.add_parser("import", help="Import a local Ren'Py ZIP or extracted directory.")
    importer.add_argument("path", help="Absolute or relative path to the local release.")
    importer.add_argument("--name", help="Override the game directory name.")
    importer.add_argument("--version", help="Override the release version.")
    importer.add_argument("--move", action="store_true", help="Move an extracted release instead of copying it.")

    commands.add_parser("list", help="List local game directories.")

    process_cmd = commands.add_parser("process", help="Run end-to-end analysis, translation, and validation for a local game.")
    _add_source_arguments(process_cmd, config)
    _add_translation_arguments(process_cmd, config)

    status_cmd = commands.add_parser("status", help="Show processing and translation progress for a local game.")
    status_cmd.add_argument("game", help="Game directory name directly under games/.")
    _add_configurable_argument(status_cmd, "target_language", "Target Chinese variant to inspect.", config)

    translation_cmd = commands.add_parser("translation", help="Run translation workflow for a local game.")
    _add_source_arguments(translation_cmd, config)
    _add_translation_arguments(translation_cmd, config)

    update_cmd = commands.add_parser("update", help="Update analysis, translation, and changelog for a local game release.")
    _add_source_arguments(update_cmd, config)
    _add_translation_arguments(update_cmd, config)

    validate = commands.add_parser("validate", help="Validate existing output without regenerating it.")
    validate.add_argument("game", help="Game directory name directly under games/.")
    validate.add_argument("scope", nargs="?", choices=("all", *SCOPES), default="all",
                          help="Validation scope (all, analysis, translation). Default: all.")
    _add_configurable_argument(validate, "target_language", "Target Chinese variant for translation validation.", config)

    versions_cmd = commands.add_parser("versions", help="Show available local releases for a game.")
    versions_cmd.add_argument("game", help="Game directory name directly under games/.")
    return parser.parse_args(argv)


def read_input(filename):
    from pathlib import Path
    try:
        value = read_json(Path(filename))
        if not isinstance(value, dict):
            raise ValueError("Review JSON must contain an object.")
        return value
    except (OSError, ValueError) as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def local_games(root):
    return sorted(path for path in (root / "games").iterdir()
                  if path.is_dir()
                  and not (path.is_symlink() or path.is_junction()))


def run(options, root=ROOT, *, config=None):
    if config is None:
        config = load_config(root)
    options = argparse.Namespace(**resolve_cli_defaults(vars(options), config))
    command = options.command
    if command == "import":
        return import_release(options.path, root=root, name=options.name,
                              version=options.version, move=options.move)
    if command == "list":
        return [path.name for path in local_games(root)]
    if command == "versions":
        return [{key: value for key, value in entry.items() if key != "path"}
                for entry in discover(game_directory(options.game, root))]
    language = config.documentation_language
    game = game_directory(options.game, root)
    if command == "compare":
        baseline_path = analysis_path(game)
        baseline = read_json(baseline_path)["inventory"] if baseline_path.is_file() else {}
        candidate = attach_export(game, select(game, options.version), options.source_export)
        files, fingerprint = inventory(candidate)
        return {"version": candidate["version"], "sourceFingerprint": fingerprint, **compare(baseline, files)}
    if command == "handoff":
        return build_handoff(game, target_language=options.target_language,
                             file_path=options.file_path, start=options.start,
                             end=options.end, examples=options.examples)
    if command == "status":
        target_language = options.target_language
        path = game / "context" / localized_target("processing-progress.json", target_language, language)
        translation_status = None
        try:
            translation_status = patch_progress(game, target_language)
        except FileNotFoundError:
            pass
        if not path.is_file():
            result = {"status": "pending", "outputLanguage": language, "targetLanguage": target_language}
            if translation_status is not None:
                result["translationProgress"] = translation_status
            return result
        progress = read_json(path)
        supported_stages = template("processing-progress", root)["stages"]
        progress["stages"] = {key: stage for key, stage in progress["stages"].items()
                              if key in supported_stages}
        for field in ("currentStage", "lastCheckpoint"):
            if progress.get(field) not in supported_stages:
                progress[field] = None
        progress.setdefault("targetLanguage", target_language)
        if translation_status is not None:
            progress["translationProgress"] = translation_status
        return progress
    with game_lock(game):
        return run_game_command(command, options, game, language, root, config.translation_filename)


def run_game_command(command, options, game, language, root, translation_filename):
    if command == "validate":
        scopes = SCOPES if options.scope == "all" else (options.scope,)
        return validate_outputs(game, language, scopes, root, target_language=options.target_language)
    entry = select(game, options.version)
    if command == "decompile":
        files, _ = inventory(entry)
        return export_decompiled(game, entry, files, include_all=options.include_all, output=options.output)
    exported = options.source_export
    info_path = game / "context/game-info.json"
    if exported is None:
        prior = read_analysis_cache(info_path) or {}
        if prior.get("originalRoot") == entry["selection"]:
            exported = prior.get("sourceExport")
    entry = attach_export(game, entry, exported)
    if command == "analysis":
        return process(game, entry, language, command, source_language=options.source_language, root=root)
    return process(
        game, entry, language, command,
        source_language=options.source_language,
        target_language=options.target_language,
        mode=options.mode,
        translation_review=options.translation_review,
        translation_filename=translation_filename,
        root=root,
    )


def main(argv=None):
    options = None
    try:
        config = load_config()
        options = arguments(argv, config=config)
        result = run(options, config=config)
    except ModuleNotFoundError as error:
        print(f"{error}. Install dependencies with python -m pip install -r requirements.txt.", file=sys.stderr)
        return 2
    except (ValueError, OSError, TypeError, KeyError) as error:
        if options is not None and options.command == "import":
            print(json.dumps({"source": options.path, "status": "failed", "errors": [str(error)]},
                             ensure_ascii=True, indent=2), file=sys.stderr)
        else:
            print(error, file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True, indent=2))
    if isinstance(result, dict) and result.get("status") in {"failed", "blocked"}:
        return 1
    if isinstance(result, list) and any(isinstance(item, dict) and item.get("status") == "FAIL" for item in result):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

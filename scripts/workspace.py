"""Command line for the local Ren'Py Workspace."""
import argparse
import json
import sys

from .analysis import analysis_path, read_analysis_cache
from .common import LANGUAGES, ROOT, game_directory, game_lock, localized, output_language, read_json
from .import_game import import_release
from .source import attach_export, compare, discover, inventory, select
from .walkthrough import generate, preview_data, regenerate
from .workflow import process, validate_outputs


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    importer = commands.add_parser("import", help="Import a local Ren'Py ZIP or extracted directory.")
    importer.add_argument("path", help="Absolute or relative path to the local release.")
    importer.add_argument("--name", help="Override the game directory name.")
    importer.add_argument("--version", help="Override the release version.")
    importer.add_argument("--move", action="store_true", help="Move an extracted release instead of copying it.")
    for name in ("analysis", "translation", "walkthrough", "process", "update"):
        cmd = commands.add_parser(name, help=f"Run {name} for a requested local game.")
        cmd.add_argument("game")
        cmd.add_argument("--version", help="Version metadata or path relative to original.")
        cmd.add_argument("--source-language", choices=tuple(LANGUAGES.values()))
        cmd.add_argument("--source-export", help="Game-relative path under context/source-exports for a trusted source export.")
        cmd.add_argument("--traditional-chinese", choices=("reuse", "generate"),
                         help="Reuse verified Traditional Chinese or generate a Simplified Chinese patch.")
        if name in {"translation", "process", "update"}:
            cmd.add_argument("--translation-review", type=read_input)
        if name in {"walkthrough", "process", "update"}:
            cmd.add_argument("--walkthrough-review", type=read_input)
    for name in ("status", "versions"):
        commands.add_parser(name, help=f"Show {name} for a local game.").add_argument("game")
    comparison = commands.add_parser("compare", help="Compare a candidate release with the recorded source inventory.")
    comparison.add_argument("game")
    comparison.add_argument("--version", required=True)
    comparison.add_argument("--source-export")
    commands.add_parser("list", help="List local game directories.")
    commands.add_parser("preview", help="Generate the offline preview in the configured language.")
    validate = commands.add_parser("validate", help="Validate existing output without regenerating it.")
    validate.add_argument("game")
    validate.add_argument("scope", nargs="?", choices=("all", "analysis", "translation", "walkthrough"), default="all")
    regen = commands.add_parser("regenerate", help="Rebuild HTML from existing canonical walkthrough data.")
    target = regen.add_mutually_exclusive_group(required=True)
    target.add_argument("game", nargs="?")
    target.add_argument("--all", action="store_true")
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


def run(options, root=ROOT):
    command = options.command
    if command == "import":
        return import_release(options.path, root=root, name=options.name,
                              version=options.version, move=options.move)
    if command == "list":
        return [path.name for path in local_games(root)]
    if command == "versions":
        return [{key: value for key, value in entry.items() if key != "path"}
                for entry in discover(game_directory(options.game, root))]
    language = output_language(root)
    if command == "preview":
        directory = root / "templates" / "walkthrough"
        preview = preview_data(language, root)
        preview["metadata"]["templateVersion"] = (root / "templates" / "VERSION").read_text(encoding="utf-8").strip()
        return {"path": str(generate(preview, directory / localized("preview.html", language), root, root))}
    if command == "regenerate" and options.all:
        outputs = []
        for game in local_games(root):
            for variant in LANGUAGES.values():
                if (game / "walkthrough" / localized("choices.json", variant)).is_file():
                    with game_lock(game):
                        outputs.append(str(regenerate(game, variant, root)))
        return outputs
    game = game_directory(options.game, root)
    if command == "compare":
        baseline_path = analysis_path(game)
        baseline = read_json(baseline_path)["inventory"] if baseline_path.is_file() else {}
        candidate = attach_export(game, select(game, options.version), options.source_export)
        files, fingerprint = inventory(candidate)
        return {"version": candidate["version"], "sourceFingerprint": fingerprint, **compare(baseline, files)}
    if command == "status":
        path = game / "context" / localized("processing-progress.json", language)
        return read_json(path) if path.is_file() else {"status": "pending", "outputLanguage": language}
    with game_lock(game):
        return run_game_command(command, options, game, language, root)


def run_game_command(command, options, game, language, root):
    if command == "regenerate":
        return {"path": str(regenerate(game, language, root))}
    if command == "validate":
        scopes = ("analysis", "translation", "walkthrough") if options.scope == "all" else (options.scope,)
        return validate_outputs(game, language, scopes, root)
    entry = select(game, options.version)
    exported = options.source_export
    info_path = game / "context/game-info.json"
    if exported is None:
        prior = read_analysis_cache(info_path) or {}
        if prior.get("originalRoot") == entry["selection"]:
            exported = prior.get("sourceExport")
    entry = attach_export(game, entry, exported)
    return process(game, entry, language, command, source_language=options.source_language,
                   translation_review=getattr(options, "translation_review", None),
                   walkthrough_review=getattr(options, "walkthrough_review", None), root=root,
                   traditional=options.traditional_chinese)


def main(argv=None):
    options = arguments(argv)
    try:
        result = run(options)
    except ModuleNotFoundError as error:
        print(f"{error}. Install dependencies with python -m pip install -r requirements.txt.", file=sys.stderr)
        return 2
    except (ValueError, OSError, TypeError, KeyError) as error:
        if options.command == "import":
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

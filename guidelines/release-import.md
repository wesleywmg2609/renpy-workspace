# Local release imports

Import one explicitly selected local ZIP or extracted directory from the repository root.

```powershell
python -m scripts.workspace import "D:\Downloads\Eternum-1.0-pc.zip" --name Eternum --version 1.0
```

New imports use `games/<GameName>/original/<version>/`. This example creates `games/Eternum/original/1.0/`. Omit `--name` and `--version` when the importer can reliably detect both values. Use `--move` only when explicitly requested for an extracted directory.

Recognized version names directly under `original/` identify imported releases without a receipt. Other folders can be selected by source metadata or their exact path relative to `original/`. Run `python -m scripts.workspace versions Eternum` to see both. The importer rejects duplicate versions and occupied destination paths.

## Migrate a legacy release folder

When a game has exactly one discoverable release, run `python -m scripts.workspace migrate GAME`. The command uses the discovered version, an existing import receipt, or a recognized package folder name. A release already recorded under its version folder is left in place.

If the game has multiple releases or the version cannot be inferred, supply the exact release path shown by `versions` and its confirmed version.

```powershell
python -m scripts.workspace migrate StudioHearts StudioHearts-v0.5.3-pc 0.5.3
```

The command renames the legacy release and updates active analysis, tracking, and source exclusion references. It backs up records before changing them and refreshes the tracking reports. Existing patches, archives, and historical backups are preserved. Static validation may need refreshing because the analysis metadata changed. Existing matching receipts are supported for compatibility. Imports and migrations create no receipts. The command rejects conflicting metadata and occupied destinations.

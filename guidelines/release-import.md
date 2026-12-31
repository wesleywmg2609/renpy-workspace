# Local release imports

Import one explicitly selected local ZIP or extracted directory from the repository root.

```powershell
python -m scripts.workspace import "D:\Downloads\Eternum-1.0-pc.zip" --name Eternum --version 1.0
```

New imports use `games/<GameName>/original/<version>/`. This example creates `games/Eternum/original/1.0/`. Omit `--name` and `--version` when the importer can reliably detect both values. Use `--move` only when explicitly requested for an extracted directory.

Existing releases can be selected by version metadata or their exact path relative to `original/`. Run `python -m scripts.workspace versions Eternum` to see both. Keep any existing folder names so that release-specific records still point to the same paths. The importer rejects duplicate versions and occupied destination paths.

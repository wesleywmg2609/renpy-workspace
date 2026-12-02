"""Stage only the public files needed by GitHub Pages and the local HTTP preview."""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_FILES = (
    "index.html",
    "app.mjs",
    "catalogue.mjs",
    "catalogue.css",
    "config.mjs",
    "drive.mjs",
    "assets/css/styles.css",
)


def prepare(destination, root=ROOT):
    destination.mkdir(parents=True)
    for relative in PUBLIC_FILES:
        source = root / (relative if relative.startswith("assets/") else f"website/{relative}")
        if not source.is_file() or source.resolve() != source.absolute():
            raise ValueError(f"Expected a regular public file: {source}")
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python .github/prepare_pages.py DESTINATION")
    prepare(Path(sys.argv[1]))

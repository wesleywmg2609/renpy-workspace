"""Stage only the public files needed by GitHub Pages and the local HTTP preview."""
import sys
from hashlib import sha256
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
    files = {}
    for relative in PUBLIC_FILES:
        source = root / (relative if relative.startswith("assets/") else f"website/{relative}")
        if not source.is_file() or source.resolve() != source.absolute():
            raise ValueError(f"Expected a regular public file: {source}")
        files[relative] = source.read_bytes()

    # Version the entire dependency chain so a new page cannot mix cached asset releases.
    bundle = b"".join(sha256(content).digest() for content in files.values())
    revision = sha256(bundle).hexdigest()[:16].encode("ascii")
    for relative, content in files.items():
        if relative == "index.html" or relative.endswith(".mjs"):
            for asset in files:
                path = f'"./{asset}"'.encode("utf-8")
                content = content.replace(path, path[:-1] + b"?v=" + revision + b'"')
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python .github/prepare_pages.py DESTINATION")
    prepare(Path(sys.argv[1]))

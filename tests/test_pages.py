import runpy
import shutil
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

from scripts.common import ROOT


class EntryPoints(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = []

    def handle_starttag(self, tag, attrs):
        if tag in {"link", "script"}:
            self.assets.append(dict(attrs)["href" if tag == "link" else "src"])


class PagesTests(unittest.TestCase):
    def test_staging_isolates_public_files_and_relative_entry_points(self):
        prepare = runpy.run_path(str(ROOT / ".github/prepare_pages.py"))["prepare"]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in ("website", "assets"):
                shutil.copytree(ROOT / name, root / name)
            for relative in ("website/private.json", "website/patch.zip", "config.json",
                             "games/Game/original/secret.rpy", "games/Game/context/game-info.json",
                             "games/Game/translation/review.zh-cn.json", "games/Game/backups/20261201-143000/manifest.json",
                             "assets/css/secret.css"):
                private = root / relative
                private.parent.mkdir(exist_ok=True, parents=True)
                private.write_text("private", encoding="utf-8")

            output = root / "published"
            prepare(output, root)
            self.assertEqual({file.relative_to(output).as_posix() for file in output.rglob("*") if file.is_file()},
                             {"index.html", "app.mjs", "catalogue.mjs", "catalogue.css", "config.mjs",
                              "drive.mjs", "assets/css/styles.css"})
            parser = EntryPoints()
            parser.feed((output / "index.html").read_text(encoding="utf-8"))
            base = "https://user.github.io/repository/"
            for asset in parser.assets:
                url = urljoin(base, asset)
                self.assertTrue(url.startswith(base), url)
                self.assertTrue((output / url.removeprefix(base)).is_file(), url)

            with self.assertRaises(FileExistsError):
                prepare(output, root)

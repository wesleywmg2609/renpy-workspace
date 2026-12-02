import re
import runpy
import shutil
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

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
            imports = []
            for module in ("app.mjs", "catalogue.mjs"):
                imports.extend(re.findall(r'from "(\./[^"]+)"', (output / module).read_text(encoding="utf-8")))
            self.assertEqual(len(imports), 4)
            revisions = set()
            self.assertEqual(len(parser.assets), 3)
            for asset in parser.assets + imports:
                url = urljoin(base, asset)
                self.assertTrue(url.startswith(base), url)
                path = urlsplit(url.removeprefix(base))
                self.assertTrue((output / path.path).is_file(), url)
                revision, = parse_qs(path.query)["v"]
                self.assertRegex(revision, r"^[a-f0-9]{16}$")
                revisions.add(revision)
            self.assertEqual(len(revisions), 1)

            with self.assertRaises(FileExistsError):
                prepare(output, root)

            with (root / "website/catalogue.mjs").open("a", encoding="utf-8") as module:
                module.write("\n// New catalogue code\n")
            next_output = root / "next"
            prepare(next_output, root)
            next_parser = EntryPoints()
            next_parser.feed((next_output / "index.html").read_text(encoding="utf-8"))
            self.assertEqual([urlsplit(asset).path for asset in parser.assets],
                             [urlsplit(asset).path for asset in next_parser.assets])
            for asset in next_parser.assets:
                self.assertNotIn(parse_qs(urlsplit(asset).query)["v"][0], revisions)

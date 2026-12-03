"""Coverage checks for galleries with literal image unlocks and replay labels."""

import re
from collections import defaultdict
from pathlib import PurePosixPath

from .analysis import source_snapshot
from .renpy import STRING, block_end, literal, script_lines


REPLAY_TABLE = re.compile(r"define\s+replays\s*=\s*\[")
REPLAY_ROW = re.compile(
    rf"\[\s*({STRING})\s*,\s*{STRING}\s*,\s*({STRING})\s*,\s*_\(\s*({STRING})\s*\)\s*,"
)
IMAGE_DISPLAY = re.compile(r"(?:scene|show)\s+(?!screen\b|text\b)(.+)")
IMAGE_CLAUSE = re.compile(r"\s+(?:as|at|behind|onlayer|with|zorder)\s+")
QUOTED_TEXT = re.compile(rf"^(?:[A-Za-z_]\w*\s+)?{STRING}")


def check_reviewed_replays(game, analysis, checkpoint, covered_strings, covered_lines):
    """Require the gallery versions of replay scenes reached in reviewed story source."""
    scripts = analysis["scripts"]
    rows_by_file = {}

    def rows(filename):
        if filename not in rows_by_file:
            rows_by_file[filename] = script_lines(source_snapshot(game, filename).read_text(encoding="utf-8"))
        return rows_by_file[filename]

    entries = defaultdict(set)
    for filename in scripts:
        if PurePosixPath(filename).name != "gallery.rpy":
            continue
        gallery = rows(filename)
        for index, (_, _, code) in enumerate(gallery):
            if REPLAY_TABLE.fullmatch(code):
                for _, _, line in gallery[index + 1:block_end(gallery, index)]:
                    if match := REPLAY_ROW.match(line):
                        image, label, title = map(literal, match.groups())
                        entries[" ".join(image.split())].add((label, title))
    if not entries:
        return

    reviewed_ends = defaultdict(int)
    for filename, line in covered_lines:
        reviewed_ends[filename] = max(reviewed_ends[filename], line)
    reviewed_ends[checkpoint["file"]] = checkpoint["line"]
    reached = set()
    for filename, end in reviewed_ends.items():
        if PurePosixPath(filename).name == "gallery_replay.rpy":
            continue
        for line, _, code in rows(filename):
            if line > end:
                break
            if match := IMAGE_DISPLAY.match(code):
                image = " ".join(IMAGE_CLAUSE.split(match[1], maxsplit=1)[0].split())
                reached.update(entries.get(image, ()))
    if not reached:
        return

    locations = defaultdict(list)
    for filename, script in scripts.items():
        labels = script["labels"]
        for index, label in enumerate(labels):
            end = labels[index + 1]["source"]["line"] if index + 1 < len(labels) else analysis["lineCounts"][filename] + 1
            locations[label["name"]].append((filename, label["source"]["line"], end))

    missing = set()
    for label, title in sorted(reached):
        if title not in covered_strings:
            missing.add(f"{label}: {title} (gallery title)")
        pending = [label]
        visited = set()
        while pending:
            current = pending.pop()
            if current in visited:
                continue
            visited.add(current)
            candidates = locations[current]
            if len(candidates) != 1:
                missing.add(f"{label}: cannot verify replay label {current}")
                continue
            filename, start, end = candidates[0]
            script = scripts[filename]
            dialogue = {row["source"]["line"] for row in script["dialogue"] if start < row["source"]["line"] < end}
            choices = {option["source"]["line"]: option["original"] for choice in script["choices"]
                       for option in choice["options"] if start < option["source"]["line"] < end}
            missing.update(f"{label}: {filename}:{line} (dialogue)" for line in dialogue
                           if (filename, line) not in covered_lines)
            missing.update(f"{label}: {filename}:{line}: {text} (choice)" for line, text in choices.items()
                           if text not in covered_strings)
            missing.update(f"{label}: {filename}:{line} (unindexed replay text)"
                           for line, _, code in rows(filename) if start < line < end and QUOTED_TEXT.match(code)
                           and line not in dialogue and line not in choices)
            # Replay files can split a scene across local labels and rejoin after a choice.
            if PurePosixPath(filename).name == "gallery_replay.rpy":
                pending.extend(edge["target"] for edge in script["flow"]
                               if start < edge["source"]["line"] < end
                               and any(destination[0] == filename for destination in locations.get(edge["target"], ())))
    if missing:
        raise ValueError("Unreviewed gallery replay text before the translation checkpoint:\n" + "\n".join(sorted(missing)))

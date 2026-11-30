"""Conservative extraction of readable source and standard RPA-3.0 script members."""
import io
import pickle
import pickletools
import re
import zlib
from pathlib import Path, PurePosixPath

from .source import SOURCE_EXPORT_PREFIX

MAX_INDEX = 32 * 1024 * 1024
MAX_SCRIPT = 32 * 1024 * 1024
DATA_OPS = set("""PROTO FRAME STOP MARK NONE BININT BININT1 BININT2 INT LONG LONG1 LONG4
EMPTY_DICT DICT SETITEM SETITEMS EMPTY_LIST LIST APPEND APPENDS EMPTY_TUPLE
TUPLE TUPLE1 TUPLE2 TUPLE3 STRING BINSTRING SHORT_BINSTRING UNICODE BINUNICODE
SHORT_BINUNICODE BINUNICODE8 BINBYTES SHORT_BINBYTES BINPUT LONG_BINPUT PUT
BINGET LONG_BINGET GET MEMOIZE""".split())


class DataUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        raise pickle.UnpicklingError("Archive index refers to a Python class")

    def persistent_load(self, key):
        raise pickle.UnpicklingError("Archive index uses a persistent object")


def archive_scripts(path):
    with path.open("rb") as stream:
        header = stream.readline(128)
        match = re.fullmatch(rb"RPA-3\.0 ([0-9a-fA-F]{16}) ([0-9a-fA-F]{8})\r?\n", header)
        if not match:
            raise ValueError("Unsupported archive header")
        offset, key = (int(part, 16) for part in match.groups())
        if not len(header) <= offset < path.stat().st_size:
            raise ValueError("Invalid archive index offset")
        stream.seek(offset)
        decompressor = zlib.decompressobj()
        payload = decompressor.decompress(stream.read(MAX_INDEX + 1), MAX_INDEX + 1)
        if not decompressor.eof or len(payload) > MAX_INDEX or decompressor.unused_data:
            raise ValueError("Invalid or oversized archive index")
        for opcode, _, _ in pickletools.genops(payload):
            if opcode.name not in DATA_OPS:
                raise ValueError(f"Unsupported archive index opcode: {opcode.name}")
        data = DataUnpickler(io.BytesIO(payload), encoding="bytes").load()
        if type(data) is not dict:
            raise ValueError("Invalid archive index")
        for raw_name, spans in data.items():
            if not isinstance(raw_name, (str, bytes)):
                raise ValueError("Invalid archive member name")
            name = raw_name.decode("utf-8") if isinstance(raw_name, bytes) else raw_name
            relative = PurePosixPath(name)
            if relative.suffix.lower() not in {".rpy", ".rpyc"}:
                continue
            if relative.is_absolute() or ".." in relative.parts or any(char in name for char in "\\:\0"):
                raise ValueError(f"Unsafe archive member path: {name}")
            if relative.suffix.lower() == ".rpyc":
                yield relative.as_posix(), None
                continue
            if type(spans) not in (list, tuple) or not spans or len(spans) > 1024:
                raise ValueError(f"Invalid archive member ranges: {name}")
            parts = []
            size = 0
            for span in spans:
                if type(span) not in (tuple, list) or len(span) not in (2, 3):
                    raise ValueError("Invalid archive member range")
                start, length = (value ^ key for value in span[:2])
                prefix = span[2] if len(span) == 3 else b""
                if isinstance(prefix, str):
                    prefix = prefix.encode("latin-1")
                if not isinstance(prefix, bytes) or start < len(header) or length < 0 or start + length > offset:
                    raise ValueError("Archive member points outside its data region")
                size += length + len(prefix)
                if size > MAX_SCRIPT:
                    raise ValueError(f"Oversized script: {name}")
                stream.seek(start)
                parts.extend((prefix, stream.read(length)))
            yield relative.as_posix(), b"".join(parts).decode("utf-8-sig")


def readable_sources(entry, inventory):
    root = entry["path"] / "game"
    texts = {}
    limitations = []
    compiled = set()
    for name in inventory:
        from_export = name.startswith(SOURCE_EXPORT_PREFIX)
        relative = name.removeprefix(SOURCE_EXPORT_PREFIX)
        path = (entry["export"] if from_export else root) / relative
        if path.suffix.lower() == ".rpy":
            try:
                if path.stat().st_size > MAX_SCRIPT:
                    raise ValueError("Script exceeds size limit")
                text = path.read_text(encoding="utf-8-sig")
                if from_export and relative in texts and texts[relative] != text:
                    limitations.append(f"{relative}: source export differs from the readable original")
                else:
                    texts[relative] = text
            except (OSError, ValueError) as error:
                limitations.append(f"{name}: {error}")
        elif path.suffix.lower() == ".rpyc":
            compiled.add(name)
    for name in inventory:
        if name.startswith(SOURCE_EXPORT_PREFIX) or Path(name).suffix.lower() != ".rpa":
            continue
        try:
            archived = dict(archive_scripts(root / name))
        except (OSError, ValueError, EOFError, TypeError, AttributeError, OverflowError,
                pickle.UnpicklingError, zlib.error) as error:
            limitations.append(f"{name}: {error}")
            continue
        for member, text in archived.items():
            if text is None:
                compiled.add(member)
            elif member not in texts:
                texts[member] = text
            elif member not in inventory and texts[member] != text:
                limitations.append(f"{name}: conflicting archived script {member}")
    for name in sorted(compiled):
        if str(PurePosixPath(name).with_suffix(".rpy")) not in texts:
            limitations.append(f"{name}: compiled-only script requires a trusted source export")
    return texts, limitations

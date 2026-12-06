"""Conservative extraction of readable source and standard RPA-3.0 script members."""
import ast
import io
import pickle
import pickletools
import re
import zlib
from hashlib import md5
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


def archive_scripts(path, *, binary=False):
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
            compiled = relative.suffix.lower() == ".rpyc"
            body = None
            if binary or not compiled:
                try:
                    body = script_body(stream, spans, key, len(header), offset)
                except (ValueError, TypeError, OSError):
                    if not compiled:
                        raise
            yield relative.as_posix(), body if binary or compiled else body.decode("utf-8-sig")


def script_body(stream, spans, key, header_size, index_offset):
    if type(spans) not in (list, tuple) or not spans or len(spans) > 1024:
        raise ValueError("Invalid archive member ranges")
    parts = []
    size = 0
    for span in spans:
        if type(span) not in (tuple, list) or len(span) not in (2, 3):
            raise ValueError("Invalid archive member range")
        start, length = (value ^ key for value in span[:2])
        prefix = span[2] if len(span) == 3 else b""
        if isinstance(prefix, str):
            prefix = prefix.encode("latin-1")
        if not isinstance(prefix, bytes) or start < header_size or length < 0 or start + length > index_offset:
            raise ValueError("Archive member points outside its data region")
        size += length + len(prefix)
        if size > MAX_SCRIPT:
            raise ValueError("Oversized script")
        stream.seek(start)
        parts.extend((prefix, stream.read(length)))
    return b"".join(parts)


RPYC_MAGIC_PATTERN = re.compile(r"""^\s*RPYC_MAGIC\s*=\s*(b(?:"[^"\n]*"|'[^'\n]*'))""", re.M)


def rpyc_magic(entry):
    """Read optional Ren'Py 8.4+ RPYC_MAGIC suffix from renpy/script.py without executing code."""
    script_py = entry["path"] / "renpy" / "script.py"
    if not script_py.is_file() or script_py.is_symlink():
        return b""
    try:
        match = RPYC_MAGIC_PATTERN.search(script_py.read_text(encoding="utf-8", errors="ignore"))
        if match:
            value = ast.literal_eval(match.group(1))
            if isinstance(value, bytes):
                return value
    except (OSError, SyntaxError, ValueError):
        pass
    return b""


def readable_sources(entry, inventory):
    root = entry["path"] / "game"
    magic = rpyc_magic(entry)
    texts = {}
    digests = {}
    compiled_data = {}
    loose_scripts = set()
    conflicting_compiled = set()
    limitations = []
    compiled = set()
    for name in inventory:
        from_export = name.startswith(SOURCE_EXPORT_PREFIX)
        relative = name.removeprefix(SOURCE_EXPORT_PREFIX)
        path = (entry["export"] if from_export else root) / relative
        if path.suffix.lower() == ".rpy":
            if not from_export:
                loose_scripts.add(relative)
            try:
                if path.stat().st_size > MAX_SCRIPT:
                    raise ValueError("Script exceeds size limit")
                body = path.read_bytes()
                text = body.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
                if from_export and relative in texts and texts[relative] != text:
                    limitations.append(f"{relative}: source export differs from the readable original")
                elif relative not in texts or not from_export:
                    texts[relative] = text
                    digests[relative] = md5(body + magic).digest()
            except (OSError, ValueError) as error:
                limitations.append(f"{name}: {error}")
        elif path.suffix.lower() == ".rpyc":
            compiled.add(name)
            source = PurePosixPath(relative).with_suffix(".rpy").as_posix()
            loose_scripts.add(source)
            try:
                if path.stat().st_size <= MAX_SCRIPT:
                    compiled_data[source] = path.read_bytes()
            except OSError:
                pass
    for name in inventory:
        if name.startswith(SOURCE_EXPORT_PREFIX) or Path(name).suffix.lower() != ".rpa":
            continue
        try:
            archived = {}
            for member, body in archive_scripts(root / name, binary=True):
                archived[member] = (body if PurePosixPath(member).suffix.lower() == ".rpyc"
                                    else (body.decode("utf-8-sig"), md5(body + magic).digest()))
        except (OSError, ValueError, EOFError, TypeError, AttributeError, OverflowError,
                pickle.UnpicklingError, zlib.error) as error:
            limitations.append(f"{name}: {error}")
            continue
        for member, body in archived.items():
            if not isinstance(body, tuple):
                compiled.add(member)
                source = PurePosixPath(member).with_suffix(".rpy").as_posix()
                if source not in loose_scripts:
                    if source in compiled_data and compiled_data[source] != body:
                        conflicting_compiled.add(source)
                    elif body is not None:
                        compiled_data[source] = body
            elif member not in texts:
                texts[member], digests[member] = body
            elif member not in inventory and texts[member] != body[0]:
                limitations.append(f"{name}: conflicting archived script {member}")
    decompiled_only = set()
    for name in sorted(compiled):
        source = PurePosixPath(name).with_suffix(".rpy").as_posix()
        if source not in texts:
            body = compiled_data.get(source)
            if body is not None and source not in conflicting_compiled:
                from .decompile import decompile_rpyc
                try:
                    text = decompile_rpyc(body)
                except (ValueError, EOFError, TypeError, AttributeError, IndexError, OverflowError,
                        RecursionError, pickle.UnpicklingError, zlib.error):
                    limitations.append(f"{name}: compiled-only script requires a trusted source export")
                else:
                    texts[source] = text
                    digests[source] = md5(text.encode("utf-8")).digest()
                    decompiled_only.add(source)
            else:
                limitations.append(f"{name}: compiled-only script requires a trusted source export")
    return texts, limitations, {name: body for name, body in compiled_data.items()
                                if name in digests and name not in conflicting_compiled and name not in decompiled_only}, digests

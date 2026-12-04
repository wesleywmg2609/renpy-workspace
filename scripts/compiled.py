"""Read verified dialogue identities from Ren'Py's statically transformed script data."""

import io
import pickle
import pickletools
import re
import struct
import zlib
from collections import Counter

from .extraction import DATA_OPS, MAX_SCRIPT

HEADER = b"RENPY RPC2"
MAX_AST = 64 * 1024 * 1024
IDENTIFIER = re.compile(r"[A-Za-z_]\w*", re.ASCII)
AST_OPS = DATA_OPS | set("""
    GLOBAL STACK_GLOBAL NEWOBJ REDUCE BUILD NEWTRUE NEWFALSE FLOAT BINFLOAT
    EMPTY_SET ADDITEMS FROZENSET BINBYTES8
""".split())


class InertObject(dict):
    """A local data holder for all serialized classes and reducer functions."""

    __slots__ = ("state", "items_list", "constructor_args")

    def __new__(cls, *args):
        instance = super().__new__(cls)
        instance.constructor_args = args
        return instance

    def __init__(self, *args):
        pass

    def __setstate__(self, state):
        self.state = state

    def append(self, value):
        self.extend((value,))

    def extend(self, values):
        if not hasattr(self, "items_list"):
            self.items_list = []
        self.items_list.extend(values)


class ScriptUnpickler(pickle.Unpickler):
    def __init__(self, stream):
        super().__init__(stream, fix_imports=False, encoding="bytes")
        self.symbols = {}

    def find_class(self, module, name):
        key = module, name
        if key not in self.symbols:
            self.symbols[key] = type("SerializedSymbol", (InertObject,), {"symbol": key, "__slots__": ()})
        return self.symbols[key]

    def persistent_load(self, key):
        raise pickle.UnpicklingError("Compiled script uses a persistent object")


def transformed_ast(compiled, digest):
    if not compiled.startswith(HEADER) or len(compiled) > MAX_SCRIPT:
        raise ValueError("Unsupported compiled script format")
    if compiled[-16:] != digest:
        raise ValueError("Compiled script checksum differs from readable source")
    position = len(HEADER)
    slots = {}
    while position + 12 <= min(1024, len(compiled) - 16):
        slot, offset, size = struct.unpack_from("<III", compiled, position)
        position += 12
        if slot == 0:
            break
        if slot in slots:
            raise ValueError("Duplicate compiled script slot")
        slots[slot] = offset, size
    else:
        raise ValueError("Invalid compiled script header")
    offset, size = slots.get(2, (0, 0))
    if not size or offset < position or offset + size > len(compiled) - 16:
        raise ValueError("No valid statically transformed script slot")
    inflater = zlib.decompressobj()
    payload = inflater.decompress(compiled[offset:offset + size], MAX_AST + 1)
    if len(payload) > MAX_AST or not inflater.eof or inflater.unused_data:
        raise ValueError("Invalid or oversized compiled script data")
    for opcode, _, _ in pickletools.genops(payload):
        if opcode.name not in AST_OPS:
            raise ValueError(f"Unsupported compiled script opcode: {opcode.name}")
    stream = io.BytesIO(payload)
    result = ScriptUnpickler(stream).load()
    if (stream.read(1) or type(result) is not tuple or len(result) != 2
            or type(result[0]) is not dict or type(result[1]) is not list):
        raise ValueError("Unsupported compiled script structure")
    return result[1]


def compiled_dialogue(compiled, digest):
    """Return default block identities and the simple Say statements they can verify."""
    pending = [transformed_ast(compiled, digest)]
    seen = set()
    while pending:
        item = pending.pop()
        if not isinstance(item, (InertObject, dict, list, tuple, set, frozenset)) or id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, InertObject):
            raw_state = getattr(item, "state", None)
            kind = type(item).symbol
            if kind in {("renpy.ast", "Translate"), ("renpy.ast", "TranslateSay")}:
                state = node_state(item)
                if state and "language" in state and state["language"] is None:
                    say = state
                    if kind[1] == "Translate":
                        block = state.get("block")
                        say = (node_state(block[0]) if type(block) is list and len(block) == 1
                               and isinstance(block[0], InertObject)
                               and type(block[0]).symbol == ("renpy.ast", "Say") else None)
                    yield state.get("identifier"), state.get("alternate"), say
            pending.append(raw_state)
            pending.extend(getattr(item, "items_list", ()))
        if isinstance(item, dict):
            pending.extend(item.values())
        else:
            pending.extend(item)


def node_state(item):
    state = getattr(item, "state", None)
    if type(state) is dict:
        return state
    if (type(state) is tuple and len(state) == 2 and (state[0] is None or type(state[0]) is dict)
            and type(state[1]) is dict):
        return {**(state[0] or {}), **state[1]} if state[0] else state[1]
    return None


def matches_say_arguments(arguments, unit):
    if "multiple" in unit:
        name, expressions = "multiple", (unit["multiple"],)
    elif "what_style" in unit:
        style = unit["what_style"]
        name, expressions = "what_style", (repr(style), f'"{style}"')
    else:
        return arguments is None
    if not isinstance(arguments, InertObject) or type(arguments).symbol != ("renpy.parameter", "ArgumentInfo"):
        return False
    state = node_state(arguments)
    if not state or state.get("starred_indexes") or state.get("doublestarred_indexes"):
        return False
    entries = state.get("arguments")
    if not isinstance(entries, (tuple, list)) or len(entries) != 1:
        return False
    entry = entries[0]
    if not isinstance(entry, (tuple, list)) or len(entry) != 2:
        return False
    argument, expr = entry
    return (argument == name and isinstance(expr, InertObject)
            and type(expr).symbol == ("renpy.ast", "PyExpr")
            and bool(expr.constructor_args) and expr.constructor_args[0] in expressions)


def recover_dialogue_ids(scripts, compiled, source_digests):
    counts = Counter()
    candidates = []
    unavailable = {}
    for filename, script in scripts.items():
        if filename not in compiled:
            continue
        units = {unit["source"]["line"]: unit for unit in script["dialogue"]}
        try:
            records = list(compiled_dialogue(compiled[filename], source_digests[filename]))
        except (ValueError, EOFError, TypeError, AttributeError, IndexError, OverflowError, RecursionError,
                pickle.UnpicklingError, zlib.error) as error:
            unavailable[filename] = str(error)
            continue
        for identifier, alternate, say in records:
            counts.update({value for value in (identifier, alternate)
                           if isinstance(value, str) and IDENTIFIER.fullmatch(value)})
            if (not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier)
                    or type(say) is not dict or type(say.get("linenumber")) is not int):
                continue
            origin = say.get("filename")
            if not isinstance(origin, str) or origin.replace("\\", "/") not in {filename, f"game/{filename}"}:
                continue
            unit = units.get(say["linenumber"])
            if (unit and say.get("interact", True) is unit.get("interact", True)
                    and (say.get("with_") is not None) == bool(unit.get("transition"))
                    and not any(say.get(key) for key in ("attributes", "temporary_attributes"))
                    and matches_say_arguments(say.get("arguments"), unit)
                    and (unit["speaker"], unit["text"]) == (say.get("who"), say.get("what"))
                    and unit["explicitId"] in (None, identifier)):
                candidates.append((unit, identifier, alternate))
    recovered = 0
    sightings = Counter((unit["source"]["file"], unit["source"]["line"]) for unit, _, _ in candidates)
    for unit, identifier, alternate in candidates:
        if counts[identifier] != 1 or sightings[unit["source"]["file"], unit["source"]["line"]] != 1:
            continue
        unit["compiledId"] = identifier
        if isinstance(alternate, str) and alternate != identifier and counts[alternate] == 1:
            unit["compiledAlternate"] = alternate
        recovered += 1
    return {"matched": recovered, "unavailable": unavailable}

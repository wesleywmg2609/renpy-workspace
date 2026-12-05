"""Safe static decompilation of Ren'Py RPYC2 script ASTs without executing game code."""

import io
import pickle
import pickletools
import struct
import textwrap
import zlib
from pathlib import Path, PurePosixPath

from .common import atomic_write, safe_target
from .compiled import AST_OPS, HEADER, MAX_AST, InertObject, ScriptUnpickler, node_state
from .extraction import MAX_SCRIPT

INDENT = "    "
SL_DISPLAYABLE_FALLBACKS = {
    ("renpy.display.behavior", "Button"): "button",
    ("renpy.display.behavior", "Input"): "input",
    ("renpy.display.behavior", "Key"): "key",
    ("renpy.display.behavior", "MouseArea"): "mousearea",
    ("renpy.display.behavior", "Timer"): "timer",
    ("renpy.display.dragdrop", "Drag"): "drag",
    ("renpy.display.dragdrop", "DragGroup"): "draggroup",
    ("renpy.display.image", "DynamicImage"): "add",
    ("renpy.display.imagelike", "Bar"): "bar",
    ("renpy.display.imagelike", "Frame"): "frame",
    ("renpy.display.imagelike", "Solid"): "solid",
    ("renpy.display.layout", "Fixed"): "fixed",
    ("renpy.display.layout", "Grid"): "grid",
    ("renpy.display.layout", "MultiBox"): "vbox",
    ("renpy.display.layout", "Null"): "null",
    ("renpy.display.layout", "Side"): "side",
    ("renpy.display.layout", "Window"): "window",
    ("renpy.display.viewport", "Viewport"): "viewport",
    ("renpy.text.text", "Text"): "text",
    ("renpy.ui", "_add"): "add",
    ("renpy.ui", "_hbox"): "hbox",
    ("renpy.ui", "_imagebutton"): "imagebutton",
    ("renpy.ui", "_label"): "label",
    ("renpy.ui", "_textbutton"): "textbutton",
    ("renpy.ui", "_vbox"): "vbox",
    ("renpy.ui", "_vbar"): "vbar",
}


def read_rpyc_slots(compiled):
    """Parse an RPYC2 header and return a mapping of slot_id -> (offset, size)."""
    if not isinstance(compiled, (bytes, bytearray)) or not compiled.startswith(HEADER) or len(compiled) > MAX_SCRIPT:
        raise ValueError("Unsupported compiled script format")
    position = len(HEADER)
    slots = {}
    while position + 12 <= min(1024, len(compiled)):
        slot, offset, size = struct.unpack_from("<III", compiled, position)
        position += 12
        if slot == 0:
            break
        if slot in slots:
            raise ValueError("Duplicate compiled script slot")
        slots[slot] = (offset, size)
    else:
        raise ValueError("Invalid compiled script header")
    if not slots:
        raise ValueError("Compiled script contains no AST slots")
    return slots, position


def load_rpyc_ast(compiled, preferred_slots=(1, 2)):
    """Safely unpickle a Ren'Py RPYC2 AST slot using the restricted ScriptUnpickler."""
    slots, header_end = read_rpyc_slots(compiled)
    chosen = None
    for slot_id in preferred_slots:
        if slot_id in slots and slots[slot_id][1] > 0:
            chosen = slots[slot_id]
            break
    if chosen is None:
        raise ValueError("No valid AST slot found in compiled script")
    offset, size = chosen
    if offset < header_end or offset + size > len(compiled):
        raise ValueError("Compiled script slot points outside file bounds")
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
    return result[0], result[1]


def symbol_of(obj):
    if isinstance(obj, InertObject):
        return type(obj).symbol
    return None


def py_expr(value):
    """Extract source text from a PyExpr, PyCode, or plain string."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, InertObject):
        sym = type(value).symbol
        if sym in {("renpy.ast", "PyExpr"), ("renpy.astsupport", "PyExpr")}:
            if value.constructor_args and isinstance(value.constructor_args[0], str):
                return value.constructor_args[0]
        if sym == ("renpy.ast", "PyCode"):
            return py_code_source(value)
        state = node_state(value)
        if isinstance(state, dict) and isinstance(state.get("source"), str):
            return state["source"]
        if value.constructor_args and isinstance(value.constructor_args[0], str):
            return value.constructor_args[0]
    return str(value)


def py_code_source(obj):
    """Extract Python source text from a renpy.ast.PyCode InertObject."""
    if obj is None:
        return ""
    if isinstance(obj, str):
        return obj
    if not isinstance(obj, InertObject):
        return str(obj)
    raw = getattr(obj, "state", None)
    if isinstance(raw, tuple) and len(raw) >= 2 and isinstance(raw[1], str):
        return raw[1]
    state = node_state(obj)
    if isinstance(state, dict) and isinstance(state.get("source"), str):
        return state["source"]
    if obj.constructor_args and isinstance(obj.constructor_args[0], str):
        return obj.constructor_args[0]
    return ""


def quote_rpy(text):
    """Escape a string as a Ren'Py double-quoted literal."""
    if text is None:
        return '""'
    escaped = (text.replace("\\", "\\\\")
                   .replace('"', '\\"')
                   .replace("\r", "\\r")
                   .replace("\n", "\\n")
                   .replace("\t", "\\t"))
    return f'"{escaped}"'


def format_arguments(arg_info):
    """Format a renpy.parameter.ArgumentInfo node as '(a, b=1, *c, **d)'."""
    if arg_info is None:
        return ""
    state = node_state(arg_info)
    if not isinstance(state, dict):
        return ""
    entries = state.get("arguments") or ()
    starred = set(state.get("starred_indexes") or ())
    doublestarred = set(state.get("doublestarred_indexes") or ())
    parts = []
    for idx, entry in enumerate(entries):
        if not isinstance(entry, (tuple, list)) or len(entry) != 2:
            continue
        name, expr = entry
        text = py_expr(expr) or ""
        if idx in doublestarred:
            parts.append(f"**{text}")
        elif idx in starred:
            parts.append(f"*{text}")
        elif name:
            parts.append(f"{name}={text}")
        else:
            parts.append(text)
    if not parts and not state.get("arguments"):
        return ""
    return f"({', '.join(parts)})"


def format_parameters(param_info):
    """Format a renpy.parameter.ParameterInfo or Signature node."""
    if param_info is None:
        return ""
    state = node_state(param_info)
    if not isinstance(state, dict):
        return ""
    params = state.get("parameters")
    if isinstance(params, dict):
        parts = []
        for name, param in params.items():
            pstate = node_state(param) if isinstance(param, InertObject) else None
            if isinstance(pstate, dict):
                kind = pstate.get("kind")
                default = pstate.get("default")
                prefix = "*" if kind == 2 else "**" if kind == 4 else ""
                if default is not None and not prefix:
                    parts.append(f"{name}={py_expr(default)}")
                else:
                    parts.append(f"{prefix}{name}")
            else:
                parts.append(str(name))
        return f"({', '.join(parts)})"
    if isinstance(params, (list, tuple)):
        parts = []
        extrapos = state.get("extrapos")
        extrakw = state.get("extrakw")
        for item in params:
            if isinstance(item, (tuple, list)) and len(item) == 2:
                name, default = item
                parts.append(f"{name}={py_expr(default)}" if default is not None else str(name))
        if extrapos:
            parts.append(f"*{extrapos}")
        if extrakw:
            parts.append(f"**{extrakw}")
        return f"({', '.join(parts)})" if parts else ""
    return ""


def format_imspec(imspec):
    """Format a Ren'Py imspec tuple for scene/show/hide statements."""
    if not isinstance(imspec, (tuple, list)) or not imspec:
        return ""
    name = imspec[0]
    expression = imspec[1] if len(imspec) > 1 else None
    tag = imspec[2] if len(imspec) > 2 else None
    at_list = imspec[3] if len(imspec) > 3 else None
    layer = imspec[4] if len(imspec) > 4 else None
    zorder = imspec[5] if len(imspec) > 5 else None
    behind = imspec[6] if len(imspec) > 6 else None

    parts = []
    if expression is not None:
        parts.append(f"expression {py_expr(expression)}")
    elif isinstance(name, (tuple, list)):
        parts.append(" ".join(str(part) for part in name))
    elif name:
        parts.append(str(name))
    if tag:
        parts.append(f"as {tag}")
    if behind:
        parts.append(f"behind {', '.join(str(b) for b in behind)}")
    if layer:
        parts.append(f"onlayer {layer}")
    if zorder is not None:
        parts.append(f"zorder {py_expr(zorder)}")
    if at_list:
        parts.append(f"at {', '.join(py_expr(a) for a in at_list)}")
    return " ".join(part for part in parts if part)


def format_python_lines(source, indent):
    """Dedent a Python code block and re-indent it under a Ren'Py block."""
    cleaned = source.replace("\r\n", "\n").replace("\r", "\n")
    lines = cleaned.split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return [f"{indent}pass"]
    dedented = textwrap.dedent("\n".join(lines))
    return [f"{indent}{line}" if line.strip() else "" for line in dedented.split("\n")]


class RpycDecompiler:
    """Emit readable Ren'Py script lines from a safely unpickled RPYC2 AST."""

    def __init__(self):
        self.lines = []

    def emit(self, line=""):
        self.lines.append(line)

    def decompile(self, stmts):
        nodes = list(stmts)
        # Ren'Py appends a synthetic top-level Return() at the end of compiled scripts.
        if nodes and symbol_of(nodes[-1]) == ("renpy.ast", "Return"):
            state = node_state(nodes[-1]) or {}
            if state.get("expression") is None:
                nodes.pop()
        self.emit_block(nodes, 0, allow_empty=True)
        text = "\n".join(self.lines).rstrip("\n")
        return f"{text}\n" if text else ""

    def emit_block(self, stmts, level, *, allow_empty=False):
        if not stmts:
            if not allow_empty:
                self.emit(f"{INDENT * level}pass")
            return
        for node in stmts:
            self.emit_node(node, level)

    def emit_node(self, node, level):
        pad = INDENT * level
        sym = symbol_of(node)
        state = node_state(node) or {}
        if not sym:
            return
        kind = sym[1]

        if kind == "Init":
            self.emit_init(state, level)
        elif kind == "EarlyPython":
            self.emit_python(state, level, early=True)
        elif kind == "Python":
            self.emit_python(state, level, early=False)
        elif kind == "Define":
            self.emit_define(state, level, keyword="define")
        elif kind == "Default":
            self.emit_define(state, level, keyword="default")
        elif kind == "Label":
            self.emit_label(state, level)
        elif kind in {"Say", "TranslateSay"}:
            self.emit_say(state, level)
        elif kind == "Menu":
            self.emit_menu(state, level)
        elif kind == "If":
            self.emit_if(state, level)
        elif kind == "While":
            self.emit(f"{pad}while {py_expr(state.get('condition'))}:")
            self.emit_block(state.get("block") or [], level + 1)
        elif kind == "Jump":
            expr_kw = "expression " if state.get("expression") else ""
            self.emit(f"{pad}jump {expr_kw}{py_expr(state.get('target'))}")
        elif kind == "Call":
            self.emit_call(state, level)
        elif kind == "Return":
            expr = state.get("expression")
            self.emit(f"{pad}return {py_expr(expr)}" if expr is not None else f"{pad}return")
        elif kind == "Pass":
            self.emit(f"{pad}pass")
        elif kind == "With":
            expr = state.get("expr")
            if expr is not None and expr != "None":
                self.emit(f"{pad}with {py_expr(expr)}")
        elif kind == "Scene":
            self.emit_scene(state, level)
        elif kind == "Show":
            self.emit_show(state, level)
        elif kind == "Hide":
            spec = format_imspec(state.get("imspec"))
            self.emit(f"{pad}hide {spec}".rstrip())
        elif kind == "Image":
            self.emit_image(state, level)
        elif kind == "Transform":
            self.emit_transform(state, level)
        elif kind == "Style":
            self.emit_style(state, level)
        elif kind == "Screen":
            self.emit_screen(state.get("screen"), level)
        elif kind == "UserStatement":
            self.emit_user_statement(state, level)
        elif kind == "Translate":
            self.emit_translate(state, level)
        elif kind == "TranslateString":
            self.emit_translate_string(state, level)
        elif kind in {"TranslateBlock", "TranslateEarlyBlock"}:
            lang = state.get("language") or "None"
            kw = "python" if kind == "TranslateBlock" else "python early"
            self.emit(f"{pad}translate {lang} {kw}:")
            self.emit_block(state.get("block") or [], level + 1)
        elif kind == "TranslatePython":
            lang = state.get("language") or "None"
            self.emit(f"{pad}translate {lang} python:")
            for line in format_python_lines(py_code_source(state.get("code")), INDENT * (level + 1)):
                self.emit(line)
        elif kind == "EndTranslate":
            return
        elif kind == "RPY":
            rest = state.get("rest") or ()
            self.emit(f"{pad}rpy {' '.join(str(x) for x in rest)}".rstrip())
        elif kind == "Testcase":
            self.emit(f"{pad}testcase {state.get('label', 'unnamed')}:")
            self.emit_block(state.get("block") or [], level + 1)
        else:
            self.emit(f"{pad}# unsupported AST node: {sym[0]}.{sym[1]}")

    def emit_init(self, state, level):
        pad = INDENT * level
        priority = state.get("priority", 0)
        block = state.get("block") or []
        if len(block) == 1:
            child = block[0]
            child_sym = symbol_of(child)
            child_state = node_state(child) or {}
            if child_sym == ("renpy.ast", "Python"):
                self.emit_python(child_state, level, init_priority=priority)
                return
            if priority == 0 and child_sym in {
                ("renpy.ast", "Define"), ("renpy.ast", "Default"), ("renpy.ast", "Image"),
                ("renpy.ast", "Transform"), ("renpy.ast", "Style"), ("renpy.ast", "Screen"),
            }:
                self.emit_node(child, level)
                return
        header = f"init {priority}:" if priority else "init:"
        self.emit(f"{pad}{header}")
        self.emit_block(block, level + 1)

    def emit_python(self, state, level, *, early=False, init_priority=None):
        pad = INDENT * level
        parts = []
        if init_priority is not None:
            parts.append("init")
            if init_priority:
                parts.append(str(init_priority))
        parts.append("python")
        if early:
            parts.append("early")
        if state.get("hide"):
            parts.append("hide")
        store = state.get("store")
        if store and store != "store":
            clean_store = store.removeprefix("store.")
            parts.extend(("in", clean_store))
        self.emit(f"{pad}{' '.join(parts)}:")
        source = py_code_source(state.get("code"))
        for line in format_python_lines(source, INDENT * (level + 1)):
            self.emit(line)

    def emit_define(self, state, level, *, keyword):
        pad = INDENT * level
        store = state.get("store")
        varname = state.get("varname", "")
        if store and store != "store":
            varname = f"{store.removeprefix('store.')}.{varname}"
        index = state.get("index")
        if index is not None:
            varname = f"{varname}[{py_expr(index)}]"
        operator = state.get("operator") or "="
        code = py_code_source(state.get("code")).strip()
        self.emit(f"{pad}{keyword} {varname} {operator} {code}")

    def emit_label(self, state, level):
        pad = INDENT * level
        name = state.get("name") or state.get("_name") or "unnamed"
        params = format_parameters(state.get("parameters"))
        hide = " hide" if state.get("hide") else ""
        self.emit(f"{pad}label {name}{params}{hide}:")
        self.emit_block(state.get("block") or [], level + 1)

    def emit_say(self, state, level):
        pad = INDENT * level
        parts = []
        who = state.get("who")
        if who:
            parts.append(str(who))
        attrs = state.get("attributes")
        if attrs:
            parts.extend(str(a) for a in attrs)
        temp_attrs = state.get("temporary_attributes")
        if temp_attrs:
            parts.append("@")
            parts.extend(str(a) for a in temp_attrs)
        parts.append(quote_rpy(state.get("what", "")))
        args = format_arguments(state.get("arguments"))
        if args:
            parts.append(args)
        identifier = state.get("identifier")
        if identifier and state.get("explicit_identifier"):
            parts.extend(("id", str(identifier)))
        with_ = state.get("with_")
        if with_ is not None:
            parts.extend(("with", py_expr(with_)))
        if state.get("interact") is False:
            parts.append("nointeract")
        self.emit(f"{pad}{' '.join(parts)}")

    def emit_menu(self, state, level):
        pad = INDENT * level
        args = format_arguments(state.get("arguments"))
        self.emit(f"{pad}menu{args}:")
        menu_set = state.get("set")
        if menu_set is not None:
            self.emit(f"{INDENT * (level + 1)}set {py_expr(menu_set)}")
        with_ = state.get("with_")
        if with_ is not None:
            self.emit(f"{INDENT * (level + 1)}with {py_expr(with_)}")
        items = state.get("items") or []
        item_args = state.get("item_arguments") or [None] * len(items)
        for idx, item in enumerate(items):
            if not isinstance(item, (tuple, list)) or len(item) != 3:
                continue
            label, condition, block = item
            item_pad = INDENT * (level + 1)
            if block is None:
                self.emit(f"{item_pad}{quote_rpy(label)}")
                continue
            extra_args = format_arguments(item_args[idx]) if idx < len(item_args) else ""
            cond = ""
            if condition is not None and py_expr(condition) != "True":
                cond = f" if {py_expr(condition)}"
            self.emit(f"{item_pad}{quote_rpy(label)}{extra_args}{cond}:")
            self.emit_block(block, level + 2)

    def emit_if(self, state, level):
        pad = INDENT * level
        entries = state.get("entries") or []
        for idx, entry in enumerate(entries):
            if not isinstance(entry, (tuple, list)) or len(entry) != 2:
                continue
            condition, block = entry
            cond_text = py_expr(condition)
            if idx == 0:
                self.emit(f"{pad}if {cond_text}:")
            elif idx == len(entries) - 1 and cond_text == "True":
                self.emit(f"{pad}else:")
            else:
                self.emit(f"{pad}elif {cond_text}:")
            self.emit_block(block or [], level + 1)

    def emit_call(self, state, level):
        pad = INDENT * level
        expr_kw = "expression " if state.get("expression") else ""
        label = py_expr(state.get("label"))
        args = format_arguments(state.get("arguments"))
        if expr_kw and args:
            self.emit(f"{pad}call {expr_kw}{label} pass {args}")
        else:
            self.emit(f"{pad}call {expr_kw}{label}{args}")

    def emit_scene(self, state, level):
        pad = INDENT * level
        spec = format_imspec(state.get("imspec"))
        layer = state.get("layer")
        if spec:
            line = f"{pad}scene {spec}"
        elif layer and layer != "master":
            line = f"{pad}scene onlayer {layer}"
        else:
            line = f"{pad}scene"
        if state.get("atl") is not None:
            self.emit(f"{line}:")
            self.emit_atl(state.get("atl"), level + 1)
        else:
            self.emit(line)

    def emit_show(self, state, level):
        pad = INDENT * level
        spec = format_imspec(state.get("imspec"))
        if state.get("atl") is not None:
            self.emit(f"{pad}show {spec}:")
            self.emit_atl(state.get("atl"), level + 1)
        else:
            self.emit(f"{pad}show {spec}".rstrip())

    def emit_image(self, state, level):
        pad = INDENT * level
        imgname = state.get("imgname")
        name = " ".join(str(part) for part in imgname) if isinstance(imgname, (tuple, list)) else str(imgname)
        if state.get("atl") is not None:
            self.emit(f"{pad}image {name}:")
            self.emit_atl(state.get("atl"), level + 1)
        elif state.get("code") is not None:
            self.emit(f"{pad}image {name} = {py_code_source(state.get('code')).strip()}")
        else:
            self.emit(f"{pad}image {name}")

    def emit_transform(self, state, level):
        pad = INDENT * level
        name = state.get("varname", "unnamed")
        params = format_parameters(state.get("parameters"))
        self.emit(f"{pad}transform {name}{params}:")
        self.emit_atl(state.get("atl"), level + 1)

    def emit_atl(self, atl, level):
        pad = INDENT * level
        if atl is None:
            self.emit(f"{pad}pass")
            return
        state = node_state(atl) or {}
        stmts = state.get("statements") or []
        if not stmts:
            self.emit(f"{pad}pass")
            return
        emitted = False
        for stmt in stmts:
            sym = symbol_of(stmt)
            st = node_state(stmt) or {}
            if not sym:
                continue
            kind = sym[1]
            if kind == "RawMultipurpose":
                parts = []
                warper = st.get("warper")
                duration = st.get("duration")
                if warper:
                    parts.append(str(warper))
                if duration is not None and py_expr(duration) != "0":
                    parts.append(py_expr(duration))
                for prop_name, prop_expr in st.get("properties") or ():
                    parts.append(f"{prop_name} {py_expr(prop_expr)}")
                for expr, with_expr in st.get("expressions") or ():
                    parts.append(py_expr(expr))
                    if with_expr is not None:
                        parts.append(f"with {py_expr(with_expr)}")
                if parts:
                    self.emit(f"{pad}{' '.join(parts)}")
                    emitted = True
            elif kind == "RawRepeat":
                repeats = st.get("repeats")
                self.emit(f"{pad}repeat {py_expr(repeats)}" if repeats is not None else f"{pad}repeat")
                emitted = True
            elif kind == "RawTime":
                self.emit(f"{pad}time {py_expr(st.get('time'))}")
                emitted = True
            elif kind == "RawOn":
                for names, block in (st.get("handlers") or {}).items():
                    label = ", ".join(names) if isinstance(names, (tuple, list)) else str(names)
                    self.emit(f"{pad}on {label}:")
                    self.emit_atl(block, level + 1)
                    emitted = True
        if not emitted:
            self.emit(f"{pad}pass")

    def emit_style(self, state, level):
        pad = INDENT * level
        name = state.get("style_name", "default")
        parent = state.get("parent")
        header = f"style {name} is {parent}:" if parent else f"style {name}:"
        props = state.get("properties") or {}
        clear = state.get("clear")
        delattr_list = state.get("delattr") or []
        variant = state.get("variant")
        if not props and not clear and not delattr_list and variant is None:
            self.emit(f"{pad}{header.rstrip(':')}")
            return
        self.emit(f"{pad}{header}")
        inner = INDENT * (level + 1)
        if clear:
            self.emit(f"{inner}clear")
        if variant is not None:
            self.emit(f"{inner}variant {py_expr(variant)}")
        for attr in delattr_list:
            self.emit(f"{inner}delattr {attr}")
        for key, value in props.items():
            self.emit(f"{inner}{key} {py_expr(value)}")

    def emit_user_statement(self, state, level):
        pad = INDENT * level
        line = state.get("line") or ""
        block = state.get("block") or []
        if block:
            self.emit(f"{pad}{line}")
            for item in block:
                if isinstance(item, (tuple, list)) and len(item) >= 3:
                    self.emit(f"{INDENT * (level + 1)}{item[2]}")
        elif line:
            self.emit(f"{pad}{line}")

    def emit_translate(self, state, level):
        pad = INDENT * level
        lang = state.get("language") or "None"
        ident = state.get("identifier") or "unnamed"
        self.emit(f"{pad}translate {lang} {ident}:")
        self.emit_block(state.get("block") or [], level + 1)

    def emit_translate_string(self, state, level):
        pad = INDENT * level
        lang = state.get("language") or "None"
        self.emit(f"{pad}translate {lang} strings:")
        self.emit(f"{INDENT * (level + 1)}old {quote_rpy(state.get('old', ''))}")
        self.emit(f"{INDENT * (level + 1)}new {quote_rpy(state.get('new', ''))}")

    def emit_screen(self, screen, level):
        if screen is None:
            return
        pad = INDENT * level
        state = node_state(screen) or {}
        name = state.get("name", "unnamed")
        params = format_parameters(state.get("parameters"))
        self.emit(f"{pad}screen {name}{params}:")
        inner = INDENT * (level + 1)
        has_body = False
        for key in ("tag", "modal", "zorder", "layer", "variant", "sensitive", "roll_forward", "predict"):
            val = state.get(key)
            if val is not None and val != "screens":
                if key == "tag":
                    self.emit(f"{inner}tag {val}")
                else:
                    self.emit(f"{inner}{key} {py_expr(val)}")
                has_body = True
        for key, expr in state.get("keyword") or ():
            self.emit(f"{inner}{key} {py_expr(expr)}")
            has_body = True
        children = state.get("children") or []
        if children:
            for child in children:
                self.emit_sl(child, level + 1)
            has_body = True
        if not has_body:
            self.emit(f"{inner}pass")

    def emit_sl(self, node, level):
        pad = INDENT * level
        sym = symbol_of(node)
        state = node_state(node) or {}
        if not sym:
            return
        kind = sym[1]
        if kind == "SLDisplayable":
            name = state.get("name")
            if not name:
                disp = state.get("displayable")
                name = SL_DISPLAYABLE_FALLBACKS.get(symbol_of(disp), "add")
            pos = [py_expr(arg) for arg in state.get("positional") or ()]
            header = f"{name} {' '.join(pos)}" if pos else name
            keywords = state.get("keyword") or ()
            children = state.get("children") or ()
            if keywords or children:
                self.emit(f"{pad}{header}:")
                for key, expr in keywords:
                    self.emit(f"{INDENT * (level + 1)}{key} {py_expr(expr)}")
                for child in children:
                    self.emit_sl(child, level + 1)
            else:
                self.emit(f"{pad}{header}")
        elif kind in {"SLIf", "SLShowIf"}:
            prefix = "showif" if kind == "SLShowIf" else "if"
            entries = state.get("entries") or []
            for idx, entry in enumerate(entries):
                if not isinstance(entry, (tuple, list)) or len(entry) != 2:
                    continue
                cond, block = entry
                if idx == 0:
                    self.emit(f"{pad}{prefix} {py_expr(cond)}:")
                elif cond is None:
                    self.emit(f"{pad}else:")
                else:
                    self.emit(f"{pad}elif {py_expr(cond)}:")
                self.emit_sl_block(block, level + 1)
        elif kind == "SLFor":
            var = state.get("variable", "_")
            expr = py_expr(state.get("expression"))
            self.emit(f"{pad}for {var} in {expr}:")
            for child in state.get("children") or ():
                self.emit_sl(child, level + 1)
        elif kind == "SLPython":
            self.emit(f"{pad}python:")
            for line in format_python_lines(py_code_source(state.get("code")), INDENT * (level + 1)):
                self.emit(line)
        elif kind == "SLDefault":
            self.emit(f"{pad}default {state.get('variable')} = {py_expr(state.get('expression'))}")
        elif kind == "SLUse":
            target = state.get("target")
            args = format_arguments(state.get("args"))
            block = state.get("block")
            if block is not None:
                self.emit(f"{pad}use {target}{args}:")
                self.emit_sl_block(block, level + 1)
            else:
                self.emit(f"{pad}use {target}{args}")
        elif kind == "SLBlock":
            self.emit_sl_block(node, level)
        elif kind == "SLTransclude":
            self.emit(f"{pad}transclude")
        elif kind == "SLContinue":
            self.emit(f"{pad}continue")
        elif kind == "SLBreak":
            self.emit(f"{pad}break")
        elif kind == "SLPass":
            self.emit(f"{pad}pass")
        else:
            self.emit(f"{pad}# unsupported SL node: {sym[0]}.{sym[1]}")

    def emit_sl_block(self, block, level):
        if block is None:
            self.emit(f"{INDENT * level}pass")
            return
        state = node_state(block) or {}
        keywords = state.get("keyword") or ()
        children = state.get("children") or ()
        if not keywords and not children:
            self.emit(f"{INDENT * level}pass")
            return
        for key, expr in keywords:
            self.emit(f"{INDENT * level}{key} {py_expr(expr)}")
        for child in children:
            self.emit_sl(child, level)


def decompile_rpyc(compiled):
    """Safely decompile RPYC2 bytes into readable Ren'Py script source."""
    _, stmts = load_rpyc_ast(compiled)
    return RpycDecompiler().decompile(stmts)


def export_decompiled(game, entry, inventory, *, include_all=False, output=None):
    """Decompile compiled scripts from a release into context/source-exports/ without touching original/."""
    from .extraction import archive_scripts

    root = entry["path"] / "game"
    export_root = safe_target(game / "context/source-exports", game)
    if output:
        target_dir = safe_target(game / output, export_root)
    else:
        target_dir = safe_target(export_root / entry["selection"], export_root)

    existing_rpy = set()
    compiled_blobs = {}
    for name in inventory:
        path = root / name
        suffix = path.suffix.lower()
        if suffix == ".rpy":
            existing_rpy.add(name)
        elif suffix == ".rpyc":
            source = PurePosixPath(name).with_suffix(".rpy").as_posix()
            if path.stat().st_size <= MAX_SCRIPT:
                compiled_blobs[source] = path.read_bytes()
        elif suffix == ".rpa":
            for member, body in archive_scripts(path, binary=True):
                if PurePosixPath(member).suffix.lower() == ".rpy":
                    existing_rpy.add(member)
                elif PurePosixPath(member).suffix.lower() == ".rpyc" and body is not None:
                    source = PurePosixPath(member).with_suffix(".rpy").as_posix()
                    compiled_blobs.setdefault(source, body)

    decompiled = []
    skipped = []
    failed = {}
    for source, blob in sorted(compiled_blobs.items()):
        if not include_all and source in existing_rpy:
            skipped.append(source)
            continue
        try:
            text = decompile_rpyc(blob)
        except (ValueError, EOFError, TypeError, AttributeError, IndexError, OverflowError,
                RecursionError, pickle.UnpicklingError, zlib.error) as error:
            failed[source] = str(error)
            continue
        destination = safe_target(target_dir / source, target_dir)
        atomic_write(destination, text, game)
        decompiled.append(source)

    rel_output = target_dir.relative_to(game).as_posix()
    return {
        "status": "partial" if failed else "completed",
        "version": entry["selection"],
        "output": rel_output,
        "decompiled": decompiled,
        "skipped": skipped,
        "failed": failed,
    }

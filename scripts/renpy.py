"""Static Ren'Py analysis. Unsupported syntax is carried forward as uncertainty."""
import ast
import io
import re
import tokenize
from collections import Counter

from .common import stable_id

# Use a Python literal for the quote-aware pattern without evaluating game code.
STRING = r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')"""
OPTION = re.compile(rf"({STRING})(?:\s+if\s+(.+?))?\s*:")
NUMBER = r"(?:\d+(?:\.\d*)?|\.\d+)"
TRANSITION = rf"[A-Za-z_]\w*(?:\s*\(\s*{NUMBER}(?:\s*,\s*{NUMBER})*\s*\))?"
SAY = re.compile(
    rf"(?:([A-Za-z_]\w*|{STRING})\s+)?({STRING})(?:\s+id\s+(\w+))?"
    rf"(?:\s*\(\s*(?:multiple\s*=\s*(?P<multiple>[2-9][0-9]*|1[0-9]+)"
    rf"|what_style\s*=\s*(?P<what_style>'[A-Za-z_]\w*'|\"[A-Za-z_]\w*\"))\s*\))?"
    rf"(?:\s*with\s+({TRANSITION}))?(?:\s+(nointeract))?"
)
ASSIGN = re.compile(r"\$\s*([A-Za-z_]\w*)\s*(\+=|-=|=)\s*(.+)")
BRANCH = re.compile(r"(if|elif)\s+(.+):")
FLOW = re.compile(r"(jump|call)\s+([A-Za-z_.]\w*(?:\.\w+)*)")
OPS = {ast.Eq: "eq", ast.NotEq: "ne", ast.Lt: "lt", ast.LtE: "le", ast.Gt: "gt", ast.GtE: "ge"}


def literal(text):
    try:
        return ast.literal_eval(text)
    except (SyntaxError, ValueError, RecursionError):
        return None


def dialogue_literal(text):
    # The Ren'Py lexer collapses literal spaces before expanding escapes.
    text = re.sub(r" {2,}", " ", text)
    # Ren'Py doubles \% for interpolation and unescapes non-Python escapes (e.g. \ , \., \,, \$, \“).
    unescaped = re.sub(
        r"\\(%|[^\\\"'ntrabfvuUx0-7])|\\.",
        lambda m: "%%" if m[1] == "%" else (m[1] if m[1] is not None else m[0]),
        text,
    )
    return literal(unescaped)


def condition(text):
    try:
        def convert(node):
            if isinstance(node, ast.Constant) and type(node.value) in (bool, int, float, str):
                return {"type": "literal", "value": node.value}
            if isinstance(node, ast.Name):
                return {"type": "variable", "name": node.id}
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
                return {"type": "not", "operand": convert(node.operand)}
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant):
                value = node.operand.value
                if type(value) in (int, float):
                    return {"type": "literal", "value": -value}
            if isinstance(node, ast.BoolOp):
                return {"type": "all" if isinstance(node.op, ast.And) else "any",
                        "operands": [convert(value) for value in node.values]}
            if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in OPS:
                return {"type": "compare", "operator": OPS[type(node.ops[0])],
                        "left": convert(node.left), "right": convert(node.comparators[0])}
            raise ValueError("unsupported condition")
        return convert(ast.parse(text, mode="eval").body)
    except (SyntaxError, ValueError, RecursionError):
        return {"type": "unresolved", "expression": text}


def all_conditions(items):
    if not items:
        return {"type": "always"}
    return items[0] if len(items) == 1 else {"type": "all", "operands": items}


def script_lines(text):
    return [(n, len(line.expandtabs(8)) - len(line.expandtabs(8).lstrip()), line.strip())
            for n, line in enumerate(text.splitlines(), 1) if line.strip() and not line.lstrip().startswith("#")]


def block_end(rows, index):
    indent = rows[index][1]
    return next((j for j in range(index + 1, len(rows)) if rows[j][1] <= indent), len(rows))


REPLAY_ACTION = re.compile(
    rf"^[ \t]*(?:action|\$|textbutton[ \t]+{STRING}[ \t]+action)[ \t]+"
    r"(?=[^\n]*\bReplay\s*\(|\[\s*\n)", re.M,
)
PERSISTENT_DEFAULT = re.compile(
    rf"^[ \t]*default[ \t]+persistent\.(\w+)[ \t]*=[ \t]*"
    rf"(?:(?:_|__)\(\s*({STRING})\s*\)|({STRING}))[ \t]*(?:\#.*)?\r?$", re.M,
)
PERSISTENT_INPUT = re.compile(r"""\bVariableInputValue\(\s*["']persistent\.(\w+)["']""")
MARKED_PRESET = re.compile(
    rf"^[ \t]*\$\s*(\w+)\s*=\s*__?\(\s*({STRING})\s*\)[ \t]*(?:\#.*)?\r?$", re.M,
)
COMPARED_PRESET = re.compile(rf"^[ \t]*(?:if|elif)\s+(\w+)\s*==\s*({STRING})\s*:", re.M)


def replay_scope_fields(sources):
    """Find scope keys supplied from persistent values or named Characters."""
    fields = set()
    for text in sources.values():
        if "Replay" not in text:
            continue
        for action in REPLAY_ACTION.finditer(text):
            remaining = text[action.end():]
            try:
                tokens = tokenize.generate_tokens(io.StringIO(remaining).readline)
                parts = []
                for token in tokens:
                    if token.type == tokenize.NEWLINE:
                        break
                    parts.append((token.type, token.string))
                expression = ast.parse(tokenize.untokenize(parts).strip(), mode="eval").body
            except (SyntaxError, tokenize.TokenError):
                continue
            for call in ast.walk(expression):
                if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name) or call.func.id != "Replay":
                    continue
                for keyword in call.keywords:
                    if keyword.arg != "scope" or not isinstance(keyword.value, ast.Dict):
                        continue
                    for key, character in zip(keyword.value.keys, keyword.value.values):
                        match key, character:
                            case (ast.Constant(value=str(alias)), ast.Attribute(value=ast.Name(id="persistent"), attr=field)):
                                fields.add((alias, field, False))
                        if not (isinstance(character, ast.Call) and isinstance(character.func, ast.Name)
                                and character.func.id == "Character"):
                            continue
                        name = character.args[0] if character.args else next(
                            (arg.value for arg in character.keywords if arg.arg == "name"), None,
                        )
                        match key, name:
                            case (ast.Constant(value=str(alias)), ast.Attribute(value=ast.Name(id="persistent"), attr=field)):
                                fields.add((alias, field, True))
    return fields


def replay_name_values(sources):
    """Find literal character names and editable replay defaults and presets."""
    editable = {field for text in sources.values() for field in PERSISTENT_INPUT.findall(text)}
    names = set()
    aliases = {}
    for alias, field, is_character in replay_scope_fields(sources):
        if is_character or field in editable:
            names.add(field)
        if not is_character and field in editable:
            aliases.setdefault(alias, set()).add(field)
    presets = {}
    for text in sources.values():
        for pattern in (MARKED_PRESET, COMPARED_PRESET):
            for alias, value in pattern.findall(text):
                if alias in aliases and isinstance(value := literal(value), str) and value.strip():
                    for field in aliases[alias]:
                        presets.setdefault(field, set()).add(value)
    return {
        filename: defaults for filename, text in sources.items()
        if (defaults := {
            (field, preset) for field, marked, raw in PERSISTENT_DEFAULT.findall(text)
            if field in names and isinstance(default := literal(marked or raw), str) and default.strip()
            for preset in {default} | presets.get(field, set())
        })
    }


def replay_text_defaults(sources):
    """Pair editable replay text fields with their literal defaults and scope keys."""
    inputs = {field for text in sources.values() for field in PERSISTENT_INPUT.findall(text)}
    defaults = {}
    for text in sources.values():
        for field, marked, raw in PERSISTENT_DEFAULT.findall(text):
            if isinstance(value := literal(marked or raw), str) and value:
                defaults.setdefault(field, set()).add(value)
    rules = []
    for alias, field, is_character in sorted(replay_scope_fields(sources)):
        if field in inputs and len(values := defaults.get(field, ())) == 1:
            rules.append((alias, field, next(iter(values)), is_character))
    return rules


LABEL_CALL = re.compile(r"^call\s+(\w+)\s*(\(.*\))(?:\s+from\s+\w+)?$")
CHARACTER_ASSIGNMENT = re.compile(r"^(?:\$|define)\s+(\w+)\s*=\s*(Character\(.*)$")


def character_name_suffixes(rows):
    """Find literal suffixes appended to dynamic speaker names."""
    suffixes = set()
    for _, _, line in rows:
        if not (assignment := CHARACTER_ASSIGNMENT.match(line)):
            continue
        try:
            call = ast.parse(assignment[2], mode="eval").body
        except SyntaxError:
            continue
        match call:
            case ast.Call(args=[ast.BinOp(left=ast.Name() | ast.Attribute(), op=ast.Add(),
                                         right=ast.Constant(value=str(suffix))), *_]):
                if any(char.isalpha() for char in suffix):
                    suffixes.add((assignment[1], suffix))
    return suffixes


def unwrapped_label_text(rows):
    """Find literal call arguments whose slot is explicitly marked at another call site."""
    marked = set()
    raw = []
    for _, _, line in rows:
        if not (match := LABEL_CALL.fullmatch(line)):
            continue
        try:
            call = ast.parse(match[1] + match[2], mode="eval").body
        except SyntaxError:
            continue
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
            continue
        for index, arg in enumerate(call.args):
            slot = (call.func.id, index)
            if (isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name)
                    and arg.func.id in {"_", "__"} and arg.args
                    and isinstance(arg.args[0], ast.Constant) and isinstance(arg.args[0].value, str)
                    and arg.args[0].value.strip()):
                marked.add(slot)
            elif isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                if not re.search(r"[{\[\n]", arg.value) and any(char.isalpha() for char in arg.value):
                    raw.append((slot, arg.value))
    return {value for slot, value in raw if slot in marked}


SCREEN_PARAMETERS = re.compile(r"^screen\s+(\w+)\s*(\(.*\))\s*:$")
TEXT_VALUE = re.compile(rf"^text\s+({STRING}|[A-Za-z_]\w*)(?=\s|:|$)")
TEXT_PARAMETER = re.compile(r"(?<!\[)\[([A-Za-z_]\w*)(?:![^\]\n]+)?\]")
TAG_WRAPPED_PARAMETER = re.compile(rf"^text\s+({STRING})\s*\+\s*(\w+)\s*\+\s*({STRING})(?=\s|:|$)")
TEXT_TAGS_ONLY = re.compile(r"(?:\{[^{}\n]+\})+")
SHOW_SCREEN = re.compile(r"^show\s+screen\s+(\w+)\s*\(")


def displayed_screen_parameters(rows):
    """Identify screen parameters displayed directly by text or text interpolation."""
    screens = {}
    for index, (_, _, line) in enumerate(rows):
        if not (match := SCREEN_PARAMETERS.fullmatch(line)):
            continue
        try:
            args = ast.parse(f"def {match[1]}{match[2]}: pass").body[0].args
        except SyntaxError:
            continue
        displayed = set()
        for _, _, child in rows[index + 1:block_end(rows, index)]:
            if (wrapped := TAG_WRAPPED_PARAMETER.match(child)) and all(
                TEXT_TAGS_ONLY.fullmatch(literal(wrapped[side]) or "") for side in (1, 3)
            ):
                displayed.add(wrapped[2])
            if value := TEXT_VALUE.match(child):
                expression = value[1]
                if expression.isidentifier():
                    displayed.add(expression)
                elif isinstance(text := literal(expression), str):
                    displayed.update(TEXT_PARAMETER.findall(text))
        screens[match[1]] = [
            position for position, arg in enumerate(args.posonlyargs + args.args) if arg.arg in displayed
        ]
    return screens


def displayed_screen_literals(rows_by_source, screens):
    """Find raw screen text arguments in slots with other explicitly marked calls."""
    marked = set()
    raw = []
    for filename, rows in rows_by_source.items():
        for _, _, line in rows:
            if not (match := SHOW_SCREEN.match(line)) or not (positions := screens.get(match[1])):
                continue
            call_text = re.sub(rf"\s+with\s+{TRANSITION}$", "", line[match.start(1):])
            try:
                call = ast.parse(call_text, mode="eval").body
            except SyntaxError:
                continue
            if not isinstance(call, ast.Call) or any(isinstance(arg, ast.Starred) for arg in call.args):
                continue
            for position in positions:
                if position >= len(call.args):
                    continue
                destination = (match[1], position, "")
                match call.args[position]:
                    case ast.Call(func=ast.Name(id="_" | "__"), args=[ast.Constant(value=str()), *_]):
                        marked.add(destination)
                    case ast.Constant(value=str(value)) if any(char.isalpha() for char in value):
                        raw.append((filename, destination, value))
    return ((filename, destination, value) for filename, destination, value in raw if destination in marked)


def fallback_label(branch):
    """Match a lookup with translated branches and a raw default from the same key."""
    parameter = label = None
    matched = set()
    while isinstance(branch, ast.If):
        match branch.test, branch.body[0]:
            case (ast.Compare(left=ast.Name(id=key), ops=[ast.Eq()], comparators=[ast.Constant(value=str(value))]),
                  ast.Assign(targets=[ast.Name(id=name)],
                             value=ast.Call(func=ast.Name(id=marker), args=[ast.Constant(value=str()), *_]))):
                if marker not in {"_", "__"} or parameter not in {None, key} or label not in {None, name}:
                    return None
                parameter, label = key, name
                matched.add(value)
            case _:
                return None
        if len(branch.orelse) != 1:
            return None
        branch = branch.orelse[0]
    match branch:
        case ast.Assign(targets=[ast.Name(id=name)], value=ast.Name(id=key)) if (name, key) == (label, parameter):
            return parameter, label, matched
    return None


def display_label_separator(expression, label):
    """Find the separator immediately before a fallback label at the end of a value."""
    match expression:
        case ast.Name(id=name) if name == label:
            return ""
        case ast.BinOp(left=ast.BinOp(op=ast.Add(), right=ast.Constant(value=str(separator))),
                       op=ast.Add(), right=ast.Name(id=name)) if name == label and separator:
            return separator
        case ast.Call(func=ast.Name(id="str"), args=[value], keywords=[]):
            return display_label_separator(value, label)
    return None


def python_functions(rows, required_text):
    """Read matching Python function blocks in a Ren'Py script without executing them."""
    for index, (_, indent, line) in enumerate(rows):
        if not line.startswith("def "):
            continue
        body = "\n".join(" " * (level - indent) + code for _, level, code in rows[index:block_end(rows, index)])
        if required_text not in body:
            continue
        try:
            yield ast.parse(body).body[0]
        except SyntaxError:
            continue


def displayed_fallback_slots(rows, screens):
    """Find positional helper arguments that reach a named screen as a fallback label."""
    for function in python_functions(rows, "renpy.show_screen("):
        parameters = [arg.arg for arg in function.args.posonlyargs + function.args.args]
        for offset, statement in enumerate(function.body):
            if not isinstance(statement, ast.If) or not (fallback := fallback_label(statement)):
                continue
            parameter, label, handled = fallback
            subsequent = [node for item in function.body[offset + 1:] for node in ast.walk(item)]
            if parameter not in parameters or any(
                isinstance(node, ast.Name) and node.id == label and isinstance(node.ctx, ast.Store)
                for node in subsequent
            ):
                continue
            destinations = set()
            for node in subsequent:
                match node:
                    case ast.Call(func=ast.Attribute(value=ast.Name(id="renpy"), attr="show_screen"),
                                  args=[ast.Constant(value=str(screen)), *arguments]):
                        for position in screens.get(screen, ()):
                            if position < len(arguments):
                                separator = display_label_separator(arguments[position], label)
                                if separator is not None:
                                    destinations.add((screen, position, separator))
            if destinations:
                yield function.name, parameters.index(parameter), handled, destinations


def displayed_fallback_evidence(sources):
    """Resolve literal fallback labels across original scripts using only static evidence."""
    rows_by_source = {name: script_lines(text) for name, text in sources.items()}
    screens = {}
    for rows in rows_by_source.values():
        screens.update(displayed_screen_parameters(rows))
    slots = {}
    for rows in rows_by_source.values():
        for name, index, handled, destinations in displayed_fallback_slots(rows, screens):
            slots.setdefault(name, {})[index] = handled, destinations
    result = {}
    screen_labels = {}
    for filename, destination, value in displayed_screen_literals(rows_by_source, screens):
        result.setdefault(filename, set()).add(value)
        screen_labels.setdefault(destination, set()).add(value)
    for filename, rows in rows_by_source.items():
        for _, _, line in rows:
            if not (match := re.match(r"^\$\s*(\w+)\s*\(", line)) or match[1] not in slots:
                continue
            try:
                call = ast.parse(line[1:].strip(), mode="eval").body
            except SyntaxError:
                continue
            if not isinstance(call, ast.Call) or any(isinstance(arg, ast.Starred) for arg in call.args):
                continue
            for index, (handled, destinations) in slots[match[1]].items():
                if index < len(call.args):
                    match call.args[index]:
                        case ast.Constant(value=str(value)) if value not in handled and any(c.isalpha() for c in value):
                            result.setdefault(filename, set()).add(value)
                            for destination in destinations:
                                screen_labels.setdefault(destination, set()).add(value)
    return result, screen_labels


def parse_source(filename, text):
    result = {"choices": [], "dialogue": [], "characters": {}, "variables": {},
              "flow": [], "unresolved": [], "labels": [], "strings": [], "assignments": []}
    rows = script_lines(text)
    translatable = re.compile(rf"(?<!\w)__?\(\s*({STRING})\s*(?:,\s*{STRING}\s*)?\)")
    input_prompt = re.compile(rf"(?<![\w.])renpy\.input\(\s*({STRING})\s*(?=[,)])")
    screen_label = re.compile(rf"^(?:textbutton|label)\s+\(?\s*({STRING})\s*\)?(?=[:\s]|$)")
    concat_text = re.compile(rf"^text\s+({STRING})\s*\+")
    concat_mid = re.compile(rf"\+\s*({STRING})\s*\+")
    concat_suffix = re.compile(rf"^text\s+.*\+\s*({STRING})\s*(?:$|:|[a-z_]+\s)")
    screen_text = re.compile(rf"^text\s+({STRING})(?!\s*\+)(?::|\s|$)")
    tooltip_def = re.compile(r"^(?:default|\$)\s+([A-Za-z_]\w*)\s*=\s*Tooltip\(")
    tooltip_action = re.compile(rf"\b([A-Za-z_]\w*)\.[Aa]ction\(\s*(?:value\s*=\s*)?({STRING})\s*,?\s*\)")
    show_text = re.compile(rf"^show\s+text\s+({STRING})(?:\s|$|:)")
    text_tags = re.compile(r"\{[^{}\n]+\}")
    interp_tags = re.compile(r"\[[^\]\n]+\]")
    tagged_text = re.compile(r'("(?:\\.|[^"\\])*\{color=[^}]+\}(?:\\.|[^"\\])*")')
    strings = {value for _, _, line in rows for pattern in (translatable, input_prompt, screen_label, tagged_text)
               for match in pattern.finditer(line) if isinstance(value := literal(match[1]), str) and value}
    strings.update(unwrapped_label_text(rows))
    strings.update(suffix for _, suffix in character_name_suffixes(rows))
    for idx, (_, _, line) in enumerate(rows):
        for pattern in (concat_text, concat_suffix, show_text):
            if (match := pattern.match(line)) and isinstance(value := literal(match[1]), str):
                plain = text_tags.sub("", value)
                if any(char.isalpha() for char in plain):
                    strings.add(plain)
        if line.startswith("text "):
            for match in concat_mid.finditer(line):
                if isinstance(value := literal(match[1]), str) and "{" in value:
                    tail = value.rsplit("}", 1)[-1]
                    if any(char.isalpha() for char in tail):
                        strings.add(tail)
        if line.startswith("screen "):
            screen_body = rows[idx + 1:block_end(rows, idx)]
            tooltip_vars = {match[1] for _, _, child in screen_body if (match := tooltip_def.match(child))}
            for _, _, child in screen_body:
                if (match := screen_text.match(child)) and isinstance(value := literal(match[1]), str):
                    plain = interp_tags.sub("", text_tags.sub("", value))
                    if any(char.isalpha() for char in plain):
                        strings.add(value)
                if tooltip_vars:
                    for match in tooltip_action.finditer(child):
                        if match[1] in tooltip_vars and isinstance(value := literal(match[2]), str):
                            plain = interp_tags.sub("", text_tags.sub("", value))
                            if any(char.isalpha() for char in plain):
                                strings.add(value)
    caption_lines = set()
    helper_wrapped = Counter()
    helper_unwrapped = Counter()
    helper_literals = []
    for _, _, line in rows:
        if not line.startswith("$ "):
            continue
        try:
            call = ast.parse(line[2:].strip(), mode="eval").body
        except SyntaxError:
            continue
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)):
            continue
        fn = call.func.id
        for arg_idx, arg in enumerate(call.args):
            if (isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name)
                    and arg.func.id in {"_", "__"} and arg.args
                    and isinstance(arg.args[0], ast.Constant) and isinstance(arg.args[0].value, str)):
                helper_wrapped[(fn, arg_idx)] += 1
            elif isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                helper_unwrapped[(fn, arg_idx)] += 1
                plain = interp_tags.sub("", text_tags.sub("", arg.value))
                if any(char.isalpha() for char in plain):
                    helper_literals.append((fn, arg_idx, arg.value))
    for fn, arg_idx, value in helper_literals:
        if helper_wrapped[(fn, arg_idx)] > helper_unwrapped[(fn, arg_idx)]:
            strings.add(value)
    menu_say_lines = set()
    label = None
    global_label = None
    label_indent = -1
    occurrence = Counter()
    i = 0
    guards = []
    prior = {}
    while i < len(rows):
        line, indent, code = rows[i]
        i += 1
        guards = [(level, guard) for level, guard in guards if level < indent]
        prior = {level: seen for level, seen in prior.items() if level <= indent}
        if indent <= label_indent:
            label = None
            label_indent = -1
        source = {"file": filename, "line": line, "label": label}
        if not label and code.startswith("screen ") and code.endswith(":"):
            i = block_end(rows, i - 1)
            continue
        match = re.fullmatch(r"label\s+([\w.]+)(?:\([^)]*\))?:", code)
        if match:
            label, label_indent = match[1], indent
            # An empty label can mark the next statement at the same depth.
            if i < len(rows) and rows[i][1] == indent:
                label_indent -= 1
            if label.startswith(".") and global_label:
                label = global_label + label
            elif not label.startswith("."):
                global_label = label
            result["labels"].append({"name": label, "source": {**source, "label": label}})
            continue
        match = re.fullmatch(rf"define\s+(\w+)\s*=\s*Character\(\s*({STRING}).*\)", code)
        if match:
            name = literal(match[2])
            result["characters"][match[1]] = {"name": name, "source": source}
            if isinstance(name, str) and name.strip():
                strings.add(name)
        match = re.fullmatch(r"default\s+(\w+)\s*=\s*(.+)", code)
        if match:
            value = literal(match[2])
            if type(value) in (bool, int, float, str) or match[2] == "None":
                result["variables"][match[1]] = value
            else:
                result["unresolved"].append({"source": source, "expression": code})
        if not label:
            continue
        branch = BRANCH.fullmatch(code)
        if branch or code == "else:":
            if branch and branch[1] == "if":
                prior[indent] = []
            previous = prior.get(indent, [])
            active = [{"type": "not", "operand": guard} for guard in previous]
            if branch:
                guard = condition(branch[2])
                active.append(guard)
                prior[indent] = [*previous, guard]
                if guard["type"] == "unresolved":
                    result["unresolved"].append({"source": source, "expression": branch[2]})
            guards.append((indent, all_conditions(active)))
            continue
        prior.pop(indent, None)
        if code.startswith(("python:", "python ", "$ renpy.", "while ", "call screen ", "jump expression", "call expression")):
            result["unresolved"].append({"source": source, "expression": code})
            if code.endswith(":") and not code.startswith("while "):
                i = block_end(rows, i - 1)
            continue
        if re.fullmatch(r"menu(?:\s+[\w.]+)?(?:\s*\(.*\))?\s*:", code):
            end = block_end(rows, i - 1)
            option_indent = rows[i][1] if i < end else indent
            options = []
            prompt = None
            for j in range(i, end):
                opt_line, opt_indent, opt_code = rows[j]
                if opt_indent != option_indent:
                    continue
                option = OPTION.fullmatch(opt_code)
                if not option:
                    say = SAY.fullmatch(opt_code)
                    if say:
                        prompt = dialogue_literal(say[2])
                        if say[1] is not None:
                            menu_say_lines.add(opt_line)
                        elif not any(say.groups()[2:]) and isinstance(prompt, str):
                            strings.add(prompt)
                            caption_lines.add(opt_line)
                    continue
                original = literal(option[1])
                if not isinstance(original, str):
                    continue
                effects, unresolved = [], []
                stop = block_end(rows, j)
                body = rows[j + 1:stop]
                direct_indent = body[0][1] if body else opt_indent
                for effect_line, effect_indent, statement in body:
                    if effect_indent != direct_indent:
                        continue
                    assignment, flow = ASSIGN.fullmatch(statement), FLOW.fullmatch(statement)
                    if assignment and type(literal(assignment[3])) in (bool, int, float, str):
                        effects.append({"type": "variable-change", "variable": assignment[1],
                                        "operation": {"=": "set", "+=": "add", "-=": "subtract"}[assignment[2]],
                                        "value": literal(assignment[3])})
                    elif flow:
                        effects.append({"type": flow[1], "target": flow[2], "source": {**source, "line": effect_line}})
                    elif statement != "pass":
                        unresolved.append({"source": {**source, "line": effect_line}, "expression": statement})
                    if (flow and flow[1] == "jump") or statement == "return":
                        break
                availability = condition(option[2]) if option[2] else {"type": "always"}
                if availability["type"] == "unresolved":
                    unresolved.append({"source": {**source, "line": opt_line}, "expression": option[2]})
                result["unresolved"].extend(unresolved)
                options.append({"original": original, "availability": availability, "effects": effects,
                                "source": {**source, "line": opt_line}, "unresolved": unresolved})
            if options:
                identity = (filename, label, code, tuple(opt["original"] for opt in options))
                occurrence[identity] += 1
                choice_id = stable_id(*identity, occurrence[identity])
                seen = Counter()
                for option in options:
                    seen[option["original"]] += 1
                    option["id"] = stable_id(choice_id, option["original"], seen[option["original"]])
                result["choices"].append({"id": choice_id, "source": source, "prompt": prompt,
                                          "availability": all_conditions([item for _, item in guards]),
                                          "options": options})
            continue
        if line in caption_lines:
            continue
        if OPTION.fullmatch(code):
            guards.append((indent, {"type": "unresolved", "expression": "parent menu option"}))
            continue
        say, flow = SAY.fullmatch(code), FLOW.fullmatch(code)
        if say and isinstance(value := dialogue_literal(say[2]), str):
            if say[1] and say[1][0] in {'"', "'"} and isinstance(speaker_text := literal(say[1]), str):
                strings.add(speaker_text)
            unit = {"speaker": say[1], "text": value, "explicitId": say[3], "source": source}
            if say["multiple"]:
                unit["multiple"] = say["multiple"]
            if say["what_style"]:
                unit["what_style"] = say["what_style"][1:-1]
            if say[6]:
                unit["transition"] = say[6]
            if say[7] or line in menu_say_lines:
                unit["interact"] = False
            result["dialogue"].append(unit)
        elif flow:
            result["flow"].append({"type": flow[1], "target": flow[2], "source": source,
                                   "availability": all_conditions([item for _, item in guards])})
        elif assignment := ASSIGN.fullmatch(code):
            value = literal(assignment[3])
            if type(value) in (bool, int, float, str) or assignment[3] == "None":
                result["assignments"].append({"variable": assignment[1], "operator": assignment[2],
                                              "value": value, "source": source,
                                              "availability": all_conditions([item for _, item in guards])})
            else:
                result["unresolved"].append({"source": source, "expression": code})
    result["strings"] = sorted(strings)
    return result

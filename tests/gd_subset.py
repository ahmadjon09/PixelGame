"""A syntax-level GDScript subset translator, used by the port parity tests.

Why this exists
---------------
The shipping engine is Godot, and Godot cannot be downloaded here (B-01). A port of the
game's logic into GDScript therefore cannot be *run by Godot*. The first version of the
`Vec2i` parity test (P1-02) compared `vec.py` against a **hand-written Python
transcription** of the GDScript, and a mutation proved it worthless: reintroducing the
real historical bug into the `.gd` failed only one string-containment check out of 91
assertions.

This module translates the **actual text of the `.gd` file** into Python by mechanical,
syntax-level rules — no hand copying, no re-derivation of the algorithm — and then
executes it. Behaviour can be compared against the Python original over thousands of
random operations.

What that proves
----------------
That the arithmetic and control flow written in the `.gd` file compute the same numbers
as the `.py` file. Flip a comparison, change a constant, drop an assignment, and the
translated code computes something different and the comparison fails.

What that does NOT prove
------------------------
* That Godot parses or runs the file. It has never been executed by Godot.
* That this is a complete GDScript implementation. It handles exactly the syntax used in
  the files it is pointed at, and **raises** on anything else, so an unhandled construct
  fails loudly instead of being silently skipped.
* That float semantics match. GDScript's `/` on two ints truncates, Python's does not, so
  `/` is rewritten to `//` and the ports are required to be integer-only (checked
  separately).
"""

from __future__ import annotations

import re
from pathlib import Path

__all__ = [
    "GsSubsetError",
    "GODOT_RUNTIME",
    "clear_errors",
    "errors",
    "load",
    "load_source",
    "translate",
]


class GsSubsetError(RuntimeError):
    """Raised when the `.gd` file uses syntax this translator does not implement."""


_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"

#: The pieces of the GDScript runtime that ported classes call. They are provided for
#: translation only; `push_error` is recorded so a test can assert a refusal happened
#: without a Godot editor. Nothing else from Godot is stubbed, deliberately: an
#: unimplemented call must raise `NameError` rather than quietly return `None`.
_ERRORS: list[str] = []

GODOT_RUNTIME: dict[str, object] = {
    "push_error": lambda message: _ERRORS.append(str(message)),
    "push_warning": lambda message: _ERRORS.append(str(message)),
    "maxi": max,
    "mini": min,
    "absi": abs,
    "clampi": lambda value, low, high: max(low, min(high, value)),
    "signi": lambda value: (value > 0) - (value < 0),
}


def errors() -> list[str]:
    """Every `push_error` message recorded since the last `clear_errors`."""
    return list(_ERRORS)


def clear_errors() -> None:
    _ERRORS.clear()


# -- lexing helpers ----------------------------------------------------------


def _strip_comment(line: str) -> str:
    """Remove a `#` comment, respecting single and double quoted strings."""
    out: list[str] = []
    quote = ""
    i = 0
    while i < len(line):
        ch = line[i]
        if quote:
            out.append(ch)
            if ch == quote and line[i - 1] != "\\":
                quote = ""
        elif ch in "\"'":
            quote = ch
            out.append(ch)
        elif ch == "#":
            break
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _join_continuations(lines: list[str]) -> list[str]:
    """Join lines whose brackets are still open (multi-line parameter and call lists)."""
    joined: list[str] = []
    buff = ""
    lead = ""
    depth = 0
    for line in lines:
        stripped = line.strip()
        if not buff:
            if not stripped:
                joined.append("")
                continue
            # The first physical line keeps its indentation: it decides the block.
            lead = line[: len(line) - len(line.lstrip(" "))]
            buff = stripped
        else:
            buff = f"{buff} {stripped}"
        depth += sum(stripped.count(c) for c in "([{")
        depth -= sum(stripped.count(c) for c in ")]}")
        if depth <= 0:
            joined.append(lead + buff)
            buff = ""
            lead = ""
            depth = 0
    if buff:
        joined.append(lead + buff)
    return joined


def _split_top_level(text: str, sep: str = ",") -> list[str]:
    """Split on `sep` at bracket depth zero, respecting string literals."""
    parts: list[str] = []
    depth = 0
    current = ""
    quote = ""
    for ch in text:
        if quote:
            current += ch
            if ch == quote:
                quote = ""
            continue
        if ch in "\"'":
            quote = ch
            current += ch
        elif ch in "([{":
            depth += 1
            current += ch
        elif ch in ")]}":
            depth -= 1
            current += ch
        elif ch == sep and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += ch
    if current.strip():
        parts.append(current)
    return parts


def _segments(text: str) -> list[tuple[bool, str]]:
    """Split into `(is_string_literal, chunk)` pairs so literals are never rewritten."""
    segs: list[tuple[bool, str]] = []
    buf = ""
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in "\"'":
            if buf:
                segs.append((False, buf))
                buf = ""
            quote = ch
            lit = ch
            i += 1
            while i < len(text):
                lit += text[i]
                if text[i] == quote and text[i - 1] != "\\":
                    i += 1
                    break
                i += 1
            segs.append((True, lit))
            continue
        buf += ch
        i += 1
    if buf:
        segs.append((False, buf))
    return segs


# -- expression rewriting ----------------------------------------------------


def _rewrite_code(chunk: str, members: set[str], local: set[str]) -> str:
    """Apply every syntax rewrite to a chunk that contains no string literal."""
    chunk = re.sub(r"\btrue\b", "True", chunk)
    chunk = re.sub(r"\bfalse\b", "False", chunk)
    chunk = re.sub(r"\bnull\b", "None", chunk)
    chunk = re.sub(r"\bmaxi\(", "max(", chunk)
    chunk = re.sub(r"\bmini\(", "min(", chunk)
    # GDScript `/` on two ints truncates; Python's does not. The ports are integer-only,
    # so a plain `/` must become `//` to preserve the ported semantics.
    chunk = chunk.replace("/", "//")

    def _qualify(match: re.Match[str]) -> str:
        name = match.group(0)
        if name not in members or name in local:
            return name
        start = match.start()
        if start > 0 and chunk[start - 1] == ".":
            return name
        end = match.end()
        if end < len(chunk) and chunk[end] == "." and chunk[end + 1:end + 2] == "=":
            return name  # keyword-style argument, not a member read
        return f"self.{name}"

    return re.sub(_IDENT, _qualify, chunk)


def _expr(text: str, member_names: set[str], local_names: set[str]) -> str:
    """Translate an expression into Python, qualifying members it reads unqualified."""
    text = text.strip()
    if not text:
        return text
    out = "".join(
        chunk if is_lit else _rewrite_code(chunk, member_names, local_names)
        for is_lit, chunk in _segments(text)
    )
    # `self.self` cannot be produced by the rules above, but a double qualification
    # would be silent corruption, so fail loudly if it ever is.
    assert "self.self" not in out, f"translator qualified twice: {out}"
    return out


def _expr_implicit(text: str, member_names: set[str], local_names: set[str]) -> str:
    """Like `_expr`, but a statement whose leading bare call is a method call on `self`."""
    out = _expr(text, member_names, local_names)
    head = re.match(rf"^({_IDENT})\s*\(", out)
    if head and head.group(1) in member_names and head.group(1) not in local_names:
        out = "self." + out
    return out


# -- statement translation ---------------------------------------------------


def _translate_statement(
    stmt: str, members: set[str], local: set[str], in_static: bool = False
) -> str:
    """Translate one indented statement line.

    `in_static` matters: inside a `static func` there is no `self`, so a bare call to
    another static method must stay bare. Python would otherwise resolve a module-level
    helper of the same name, which computes the same thing by coincidence and would hide
    a divergence.
    """
    if in_static:
        members = {n for n in members if n.isupper()}

    m = re.match(rf"^var\s+({_IDENT})(?:\s*:\s*[^=]+)?\s*=\s*(.*)$", stmt)
    if m:
        name, value = m.group(1), m.group(2)
        local.add(name)  # later lines in this function must see it as local
        return f"{name} = {_expr(value, members, local | {name})}"

    m = re.match(rf"^({_IDENT})\s*:=\s*(.*)$", stmt)
    if m:
        name, value = m.group(1), m.group(2)
        local.add(name)
        return f"{name} = {_expr(value, members, local)}"

    m = re.match(rf"^({_IDENT})\s*(=|\+=|-=|\*=|/=)\s*(.*)$", stmt)
    if m:
        name, op, value = m.group(1), m.group(2), m.group(3)
        if op == "/=":
            raise GsSubsetError("`/=` would need truncation rewriting; write `//=` instead")
        right = _expr(value, members, local)
        if op != "=" or name in members:
            # In GDScript an unqualified write to a name that is already a member writes
            # the member; only a genuinely new name creates a local.
            left = _expr(name, members, local)
        else:
            local.add(name)
            left = name
        return f"{left} {op} {right}"

    if stmt.startswith("assert(") and stmt.endswith(")"):
        parts = _split_top_level(stmt[len("assert("):-1])
        cond = _expr(parts[0], members, local)
        msg = _expr(parts[1], members, local) if len(parts) > 1 else None
        return f"assert {cond}" + (f", {msg}" if msg else "")

    if stmt.startswith("return"):
        rest = stmt[len("return"):].strip()
        if not rest:
            return "return"
        if rest.startswith("{") and rest.endswith("}"):
            return "return {" + ", ".join(
                f"{k.strip()}: {_expr(v, members, local)}"
                for k, v in (p.split(":", 1) for p in _split_top_level(rest[1:-1]))
            ) + "}"
        return f"return {_expr_implicit(rest, members, local)}"

    for prefix in ("if ", "elif "):
        if stmt.startswith(prefix) and stmt.endswith(":"):
            return f"{prefix.strip()} {_expr(stmt[len(prefix):-1], members, local)}:"
    if stmt == "else:":
        return "else:"
    if stmt.startswith("for ") and stmt.endswith(":"):
        raise GsSubsetError("for loops are not implemented in this subset")

    return _expr_implicit(stmt, members, local)


# -- class translation -------------------------------------------------------


def _split_params(params: str) -> list[str]:
    return [
        part.split(":")[0].split("=")[0].strip()
        for part in _split_top_level(params)
        if part.split(":")[0].split("=")[0].strip()
    ]


def translate(source: str) -> str:
    """Translate a GDScript class into Python source defining a class of the same name."""
    raw = [_strip_comment(line.rstrip()) for line in source.splitlines()]
    raw = [line.replace("\t", "    ") for line in raw]
    lines = _join_continuations(raw)

    class_name = ""
    member_names: set[str] = set()
    static_methods: set[str] = set()

    # First pass: declarations, so expressions can qualify members they read.
    for line in lines:
        m = re.match(rf"^class_name\s+({_IDENT})", line)
        if m:
            class_name = m.group(1)
        m = re.match(rf"^(?:var|const)\s+({_IDENT})", line)
        if m:
            member_names.add(m.group(1))
        m = re.match(rf"^(static\s+)?func\s+({_IDENT})\(", line)
        if m and m.group(2) != "_init":
            member_names.add(m.group(2))
            if m.group(1):
                static_methods.add(m.group(2))

    if not class_name:
        raise GsSubsetError("no `class_name` line: cannot name the translated class")

    body: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        indent = len(line) - len(line.lstrip(" "))

        if not stripped:
            i += 1
            continue
        if stripped.startswith(("class_name ", "extends ", "@tool", "@icon")):
            i += 1
            continue

        m = re.match(
            rf"^(?:static\s+)?(var|const)\s+({_IDENT})(?:\s*:\s*[^=]+)?\s*(?:=\s*(.*))?$",
            stripped,
        )
        if m and indent == 0:
            value = m.group(3) if m.group(3) is not None else "None"
            body.append(f"    {m.group(2)} = {_expr(value, member_names, set())}")
            i += 1
            continue

        m = re.match(rf"^(static\s+)?func\s+({_IDENT})\((.*)\)\s*(?:->\s*[^:]+)?:$", stripped)
        if m and indent == 0:
            is_static, name, params = bool(m.group(1)), m.group(2), m.group(3)
            names = _split_params(params)
            py_params: list[str] = []
            for part in _split_top_level(params):
                pname = part.split(":")[0].split("=")[0].strip()
                tail = part.split(":", 1)[1] if ":" in part else ""
                default = None
                if "=" in tail:
                    default = _expr(tail.split("=", 1)[1], member_names, set(names))
                py_params.append(pname + (f"={default}" if default is not None else ""))
            if name == "_init":
                name = "__init__"
            local = set(names)
            decorator = "    @staticmethod\n" if is_static else ""
            sig = ", ".join(([] if is_static else ["self"]) + py_params)
            body.append(f"{decorator}    def {name}({sig}):")
            if not is_static:
                # GDScript calls members without `self.`; a nested def inherits this name.
                body.append("        self_ref = self")
            else:
                # Static methods call each other without `self` in GDScript. In Python
                # those calls must still reach *this* class's method rather than a
                # module-level helper that happens to share the name.
                body.append("        global _CLASS_NS")
                for sm in sorted(static_methods):
                    body.append(
                        f"        {sm} = _CLASS_NS[{class_name!r}][{sm!r}].__func__"
                    )
            i += 1
            count = 0
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    i += 1
                    continue
                if len(nxt) - len(nxt.lstrip(" ")) <= indent:
                    break
                nxt_indent = len(nxt) - len(nxt.lstrip(" "))
                body.append(
                    "    " + " " * nxt_indent
                    + _translate_statement(nxt.strip(), member_names, local, is_static)
                )
                count += 1
                i += 1
            if count == 0:
                body.append("        pass")
            continue

        raise GsSubsetError(f"unhandled GDScript construct: {stripped!r}")

    if not body:
        body.append("    pass")
    return f"class {class_name}:\n" + "\n".join(body) + "\n"


def _finalise(namespace: dict[str, object], name: str) -> type:
    """Attach the Godot-isms a translated class needs, and return the class."""
    # `Vec2i.new(...)` is Godot's constructor. Provide it on the class object.
    setattr(namespace[name], "new", staticmethod(namespace[name]))
    return namespace[name]  # type: ignore[return-value]


def _class_name_in(namespace: dict[str, object]) -> str:
    for key, value in namespace.items():
        if not key.startswith("_") and isinstance(value, type):
            return key
    raise GsSubsetError("translated source defined no class")


def load_source(source: str, label: str = "<translated>") -> type:
    """Translate GDScript *text* (not a file) and return the class it defines."""
    namespace: dict[str, object] = {
        "__builtins__": __builtins__,
        **GODOT_RUNTIME,
        "_CLASS_NS": {},
    }
    exec(compile(translate(source), label, "exec"), namespace)  # noqa: S102 - deliberate
    name = _class_name_in(namespace)
    # The namespace passed to exec is the globals of the translated methods, so the
    # `global _CLASS_NS` in a translated static method resolves to this very dict.
    namespace["_CLASS_NS"][name] = namespace[name].__dict__
    return _finalise(namespace, name)


def load(path: str | Path) -> dict[str, object]:
    """Translate a `.gd` file and execute the result, returning its namespace."""
    text = Path(path).read_text(encoding="utf-8")
    namespace: dict[str, object] = {
        "__builtins__": __builtins__,
        **GODOT_RUNTIME,
        "_CLASS_NS": {},
    }
    exec(compile(translate(text), str(path), "exec"), namespace)  # noqa: S102
    name = _class_name_in(namespace)
    namespace["_CLASS_NS"][name] = namespace[name].__dict__
    _finalise(namespace, name)
    return namespace

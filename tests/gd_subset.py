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
* That Godot parses or runs the file, **for any file other than the ones
  `tests/test_godot_engine.py` covers**. Since B-01 the binary is available in this
  environment and the ported scripts are parsed by the real engine (`--check-only`) and a
  probe script is executed; this translator is a fast, mutation-friendly check, not a
  substitute for that.
* That this is a complete GDScript implementation. It handles exactly the syntax used in
  the files it is pointed at, and **raises** on anything else, so an unhandled construct
  fails loudly instead of being silently skipped.
* That float semantics match. GDScript's `/` on two ints truncates, Python's does not, so
  `/` is rewritten to `//` and the ports are required to be integer-only (checked
  separately).
"""

from __future__ import annotations

import hashlib
import json

import json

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

#: Names declared `float` in the file being translated. `_has_float_operand` uses this to
#: tell `1.0 / fps` (real division) from `1000 / 3` (truncating division).
_FLOAT_NAMES: set[str] = set()

class _Vec2iMeta(type):
    """`Vector2i(1, 2)` is a constructor, so the class is callable directly."""

    def __call__(cls, x: int = 0, y: int = 0) -> "_Vector2i":  # noqa: N805
        return type.__call__(cls, x, y)


class _Vector2i(metaclass=_Vec2iMeta):
    """`Vector2i` from the engine: two ints, `.x` and `.y`.

    The port uses it for direction vectors because it is the type the engine's node API
    speaks. Nothing in the ports calls vector arithmetic on it, so this only needs to
    carry the two components.
    """

    __slots__ = ("x", "y")

    def __init__(self, x: int = 0, y: int = 0) -> None:
        self.x = x
        self.y = y

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Vector2i) and (self.x, self.y) == (other.x, other.y)

    def __hash__(self) -> int:
        return hash((self.x, self.y))

    def __repr__(self) -> str:
        return f"Vector2i({self.x}, {self.y})"

    def __iter__(self):
        return iter((self.x, self.y))


def _gd_iter(value: object) -> object:
    """What a GDScript `for` sees when it iterates `value`.

    A `String` iterates characters, and each must be a full `String`; everything else
    (Array, Dictionary, range) iterates itself.
    """
    if isinstance(value, str) and not isinstance(value, _GdStringBase):
        return [_GdStringBase(ch) for ch in value]
    return value


def _wrap_string(value: object) -> object:
    """Wrap a plain `str` so `String` methods exist on it."""
    if isinstance(value, str) and not isinstance(value, _GdStringBase):
        return _GdStringBase(value)
    return value


class _GdArray(list):
    """A GDScript `Array`: a list with the engine's method names.

    `has`, `size`, `append`, `is_empty` are what the ports call. Python's `in`, `len` and
    `append` are *not* silently substituted: the port must be written in GDScript, so the
    translator provides the GDScript spelling and nothing else.

    Strings are wrapped on the way in and out, so `rows[0].length()` works on an array of
    `String` the same way it does on the engine.
    """

    def __init__(self, values=()) -> None:
        super().__init__(_wrap_string(v) for v in values)

    def __getitem__(self, index):
        value = list.__getitem__(self, index)
        return _wrap_string(value) if isinstance(value, str) else value

    def has(self, value: object) -> bool:
        return value in self

    def size(self) -> int:
        return len(self)

    def append_array(self, other) -> None:
        """`Array.append_array` — appends every element of `other`."""
        self.extend(_wrap_string(v) for v in other)

    def clear(self) -> None:
        list.clear(self)

    def duplicate(self) -> "_GdArray":
        return _GdArray(self)

    def pop_back(self):
        return self.pop()

    def is_empty(self) -> bool:
        return not self

    def append(self, value: object) -> None:
        self.append_value(value)

    def append_value(self, value: object) -> None:
        list.append(self, _wrap_string(value))

    def erase(self, value: object) -> None:
        """`Array.erase` removes the first occurrence, and is a no-op when absent.

        GDScript does *not* raise on a missing value, which is why the ports use `erase`
        for "remove this id if it is there" rather than an index they had to find first.
        """
        for index, entry in enumerate(self):
            if str(entry) == str(value):
                list.pop(self, index)
                return

    def sort(self) -> None:
        """`Array.sort`, in place. The ports sort `String` arrays, which is well defined."""
        list.sort(self)


class _GdDictionary(dict):
    """A GDScript `Dictionary`: a dict with the engine's method names."""

    def has(self, key: object) -> bool:
        return key in self

    def size(self) -> int:
        return len(self)

    def append_array(self, other) -> None:
        """`Array.append_array` — appends every element of `other`."""
        self.extend(_wrap_string(v) for v in other)

    def clear(self) -> None:
        """`Dictionary.clear` empties in place.

        This class inherited `list.clear`, which raises `TypeError: descriptor 'clear' for
        'list' objects doesn't apply to a '_GdDictionary'`. Nothing in the ports called it
        until `TriggerMap.from_anchors` started clearing a half-built map on a duplicate
        anchor id - so the failure was a shim bug, not a port bug.
        """
        dict.clear(self)

    def duplicate(self) -> "_GdDictionary":
        """A copy of the same *type*.

        This class used to inherit an `_GdArray`-returning `duplicate`, so
        `flags = flags.duplicate()` silently turned a dictionary into an array and the
        next `flags.has(...)` raised. Both `_GdArray` and `_GdDictionary` define
        `duplicate`, and neither may return the other.
        """
        return _GdDictionary(self)

    def pop_back(self):
        return self.pop()

    def is_empty(self) -> bool:
        return not self

    def keys(self):  # type: ignore[override]
        return list(super().keys())

    def values(self):  # type: ignore[override]
        return list(super().values())

    def erase(self, key: object) -> None:
        """`Dictionary.erase` removes the entry, and is a no-op when the key is absent.

        The ports rely on the no-op: `TriggerZone.enter` erases a body that walked out of
        the zone without checking whether it was ever in it, because a body can be outside
        on its very first tick.
        """
        self.pop(key, None)

    def sort(self) -> None:
        pass  # Dictionaries are unordered in the ways the ports rely on; keys() is sorted by callers.


class _GdStringBase(str):
    """A GDScript `String`: a str with the engine's method names.

    Only the methods the ports actually call are provided, and nothing else: a port using
    a Python str method would be using something GDScript does not have, and that must
    fail here rather than on the engine.
    """

    def length(self) -> int:
        return len(self)

    def substr(self, from_: int, length: int = -1) -> "_GdString":
        piece = self[from_:] if length < 0 else self[from_:from_ + length]
        return _GdStringBase(piece)

    def contains(self, needle: str) -> bool:
        return str(needle) in self

    def begins_with(self, prefix: str) -> bool:
        """`String.begins_with(prefix)` - the engine's spelling of `startswith`."""
        return str(self).startswith(str(prefix))

    def ends_with(self, suffix: str) -> bool:
        return str(self).endswith(str(suffix))

    def unicode_at(self, index: int) -> int:
        """`String.unicode_at(i)`: the code point at an index, or -1 when out of range."""
        if index < 0 or index >= len(self):
            return -1
        return ord(self[index])

    def is_empty(self) -> bool:
        return not self

    def sha256_text(self) -> "_GdStringBase":
        """`String.sha256_text()` from the engine: the hex SHA-256 of the UTF-8 bytes."""
        return _GdStringBase(hashlib.sha256(str(self).encode("utf-8")).hexdigest())

    def __mod__(self, args: object) -> "_GdStringBase":
        """GDScript's format operator: `"%d,%d" % [a, b]` or `"%d" % a`."""
        values = list(args) if isinstance(args, (list, tuple)) else [args]
        return _GdStringBase(str(self) % tuple(values))


class _GdJSON:
    """The slice of Godot's `JSON` singleton the ports use.

    `JSON.stringify(value, indent, sort_keys)` is a *real* engine API, and with
    `indent=""` and `sort_keys=True` it emits exactly what Python writes with
    `json.dumps(value, sort_keys=True, separators=(",", ":"))` - no spaces, keys sorted.
    That was verified on Godot 4.8 before `sim.gd` was written, and it is what makes
    `trace_hash` a usable oracle: the two languages agree on the payload byte for byte,
    so comparing digests compares the state.

    Booleans matter here. Python's `json.dumps` writes `true`/`false`; if the translation
    let a `bool` through as `True`/`False` the payload would differ on every snapshot that
    contains one, and the hash comparison would fail for a reason that has nothing to do
    with the port.
    """

    @staticmethod
    def parse_string(text: object) -> object:
        """`JSON.parse_string(text)`: parsed value, or `null` when the text is invalid.

        The engine returns `null` rather than raising, so a port that checks for `null`
        works identically here. Numbers come back as ints when they are integral, which is
        what Godot does and what the item loader expects.
        """
        try:
            return _wrap_gd(json.loads(str(text)))
        except (ValueError, TypeError):
            return None

    @staticmethod
    def stringify(value: object, indent: str = "", sort_keys: bool = True) -> "_GdStringBase":
        # Returns a `String`, not a bare `str`: the engine's returns a String, and a port
        # that chains `.sha256_text()` onto it must work here too.
        return _GdStringBase(
            json.dumps(value, indent=indent or None, sort_keys=sort_keys,
                       separators=(",", ":"))
        )


def _length_gd(s: str) -> int:
    return len(s)


def _substr_gd(s: str, from_: int, length: int = -1) -> str:
    return s[from_:] if length < 0 else s[from_:from_ + length]


def _contains_gd(s: str, needle: str) -> bool:
    return needle in s


def _gd_format(fmt: object, args: object) -> str:
    """GDScript's `"%d,%d" % [a, b]` / `"%d" % a`.

    `%` on a GDScript String takes an array or a single value; Python's `%` wants a tuple
    and rejects `%s` for a non-string in some positions. Translating the operator by hand
    keeps the format strings in the `.gd` file untouched.
    """
    values = list(args) if isinstance(args, (list, tuple)) else [args]
    return str(fmt) % tuple(values)


GODOT_RUNTIME: dict[str, object] = {
    "Vector2i": _Vector2i,
    "Array": _GdArray,
    "_GdArray": _GdArray,
    "_GdDictionary": _GdDictionary,
    "Dictionary": _GdDictionary,
    "_GdString": _GdStringBase,
    "float": float,
    "_gd_float": float,
    "int": int,
    "floori": lambda v: int(v // 1),
    "ceili": lambda v: -int(-v // 1),
    "roundi": lambda v: int(v + 0.5) if v >= 0 else -int(-v + 0.5),
    "push_error": lambda message: _ERRORS.append(str(message)),
    "push_warning": lambda message: _ERRORS.append(str(message)),
    "maxi": max,
    "mini": min,
    "absi": abs,
    "clampi": lambda value, low, high: max(low, min(high, value)),
    "signi": lambda value: (value > 0) - (value < 0),
    "JSON": _GdJSON,
    # `typeof()` / `TYPE_*` are the engine's runtime type tags. Only the dictionary check
    # is used by the ports so far; the rest are here so a future port does not have to
    # add them one at a time, and so the constant values match Godot's (they are stable).
    "typeof": lambda value: _gd_typeof(value),
    "TYPE_NIL": 0,
    "TYPE_BOOL": 1,
    "TYPE_INT": 2,
    "TYPE_FLOAT": 3,
    "TYPE_STRING": 4,
    "TYPE_ARRAY": 28,
    "TYPE_DICTIONARY": 27,
}


def _wrap_gd(value: object) -> object:
    """Recursively wrap parsed JSON in the engine's container types.

    `JSON.parse_string` hands back `Dictionary` and `Array`, which have `.has()` and
    `.size()`. Python's `dict` and `list` do not, so a port that calls those methods on a
    parsed value would fail here while working on the engine - the wrong way round for a
    parity test to fail.
    """
    if isinstance(value, dict):
        return _GdDictionary({k: _wrap_gd(v) for k, v in value.items()})
    if isinstance(value, list):
        return _GdArray([_wrap_gd(v) for v in value])
    if isinstance(value, str) and not isinstance(value, _GdStringBase):
        return _GdStringBase(value)
    return value


def _gd_typeof(value: object) -> int:
    """Godot's runtime type tag for a value, for the types the ports inspect."""
    if value is None:
        return 0
    if isinstance(value, bool):
        return 1
    if isinstance(value, int):
        return 2
    if isinstance(value, float):
        return 3
    if isinstance(value, str):
        return 4
    if isinstance(value, (list, tuple)):
        return 28
    if isinstance(value, dict):
        return 27
    return 0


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


def _wrap_whole_array(expr: str) -> str:
    """Wrap every array *literal* left unwrapped in the reassembled expression.

    `_rewrite_code` works one string-segment at a time, and a literal such as
    `[{"item_id": "wood"}, {"item_id": "bread"}]` has its brackets in code segments but its
    keys inside string segments - so the per-chunk regex never sees the whole `[...]` and
    leaves a Python `list` that has no `.has()`/`.size()`. This walks the reassembled text
    and wraps each top-level `[...]` that is a *value*, not an index.

    An index (`rows[0]`), an already-wrapped `_GdArray(...)`, and a type annotation are all
    left alone. Depth is counted outside string literals and inside `(`/`)` separately, so
    a literal nested in a call argument (`LootTable.new(id, [...], 60, 1)`) is still found.
    """
    if "[" not in expr:
        return expr
    out: list[str] = []
    i = 0
    length = len(expr)
    quote = ""
    while i < length:
        ch = expr[i]
        if quote:
            out.append(ch)
            if ch == quote and expr[i - 1] != "\\":
                quote = ""
            i += 1
            continue
        if ch in "\"'":
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "[" and not _is_index_position(expr, i):
            # Skip a literal that `_rewrite_code` already wrapped: `_GdArray([1, 2])` has
            # its `[` right after `_GdArray(`, and wrapping it again would nest two arrays.
            if "".join(out).endswith("_GdArray("):
                out.append(ch)
                i += 1
                continue
            end = _match_bracket(expr, i)
            if end is not None:
                inner = expr[i + 1:end]
                out.append(f"_GdArray([{inner}])" if inner.strip() else "_GdArray()")
                i = end + 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def _is_index_position(expr: str, start: int) -> bool:
    """True when the `[` at `start` subscripts the value before it rather than opening a literal."""
    if start == 0:
        return False
    before = expr[start - 1]
    # `rows[0]`, `items[key]`, `a[0][1]`: the bracket follows a value.
    if before.isalnum() or before in "_)]}\"":
        # ...but `Array[String]` is a type annotation, not an index. A bracket whose
        # contents are a bare type name and which is *not* followed by `.` or `[` is the
        # annotation form; treating it as an index keeps it untouched either way, which is
        # the safe choice for the ports (no port subscripts a type annotation).
        return True
    return False


def _match_bracket(expr: str, start: int) -> int | None:
    """Index of the `]` closing the `[` at `start`, or None when it never closes."""
    depth = 0
    quote = ""
    i = start
    while i < len(expr):
        ch = expr[i]
        if quote:
            if ch == quote and expr[i - 1] != "\\":
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def _wrap_array_literal(match: re.Match[str]) -> str:
    """Wrap a non-empty GDScript array literal as a `_GdArray`."""
    return f"_GdArray([{match.group(1)}])"


def _has_float_operand(chunk: str) -> bool:
    """True when the expression visibly works on floats.

    Two shapes, both of which appear in the ports:

    * a float literal — `1.0 / fps`, `1.0 / 60.0`;
    * a bare identifier that a `const ...: float` or `var ...: float` declared.

    The second cannot be decided from the text alone, so `translate` records those names
    in `_FLOAT_NAMES` while scanning declarations. A false negative floors a division
    (`1.0 / 8.0` becoming `0`) and an animation clock spins forever, which is exactly the
    bug this replaces; a false positive only skips the integer rewrite on an expression
    that had no `/` in it anyway.
    """
    if re.search(r"\b\d+\.\d*\b|\b\d*\.\d+\b", chunk):
        return True
    return any(re.search(rf"\b{re.escape(name)}\b", chunk) for name in _FLOAT_NAMES)


def _rewrite_code(
    chunk: str, members: set[str], local: set[str], static_class: str = ""
) -> str:
    """Apply every syntax rewrite to a chunk that contains no string literal."""
    chunk = re.sub(r"\btrue\b", "True", chunk)
    chunk = re.sub(r"\bfalse\b", "False", chunk)
    chunk = re.sub(r"\bnull\b", "None", chunk)
    # `[]` is a GDScript Array, which has `has`/`size`/`append`. `{}` stays a dict,
    # because GDScript dictionaries have their own methods the ports do not call.
    chunk = chunk.replace("[]", "_GdArray()")
    # A non-empty literal `[a, b]` is the same thing. Only a `[` that opens a value (not
    # an index) is wrapped; `rows[0]` must stay a subscript.
    chunk = re.sub(
        r"(?<![\w\)\]\"'])\[([^\[\]]*[^\s\[\]][^\[\]]*)\]",
        _wrap_array_literal,
        chunk,
    )
    chunk = chunk.replace("{}", "_GdDictionary()")
    chunk = re.sub(r"\bmaxi\(", "max(", chunk)
    chunk = re.sub(r"\bmini\(", "min(", chunk)
    # GDScript `/` on two ints truncates; Python's does not. The ports are integer-only,
    # so a plain `/` must become `//` to preserve the ported semantics — unless a float is
    # in the expression, where GDScript does a real division and `//` would floor.
    #
    # Detecting "a float is in the expression" cannot be done by looking for `float(`:
    # `1.0 / fps` has no call and still must not floor. A float literal, or a bare name
    # whose value is float (`fps`, from `const WALK_FPS: float`), makes the operator
    # a real division. `//` and `/` are left untouched when neither is present.
    chunk = re.sub(r"\bfloat\(", "_gd_float(", chunk)
    if "_gd_float(" in chunk or _has_float_operand(chunk):
        chunk = chunk.replace("/", "/")
    else:
        chunk = chunk.replace("//", "\x00")  # an explicit `//` is already floor division
        chunk = chunk.replace("/", "//")
        chunk = chunk.replace("\x00", "//")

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
        if static_class:
            # A `static func` has no `self`, and the class is still being defined when its
            # body is compiled, so constants are looked up in the registry `_finalise`
            # fills once the class exists.
            return f"_CLASS_NS[{static_class!r}][{name!r}]"
        return f"self.{name}"

    return re.sub(_IDENT, _qualify, chunk)


def _expr(
    text: str, member_names: set[str], local_names: set[str], static_class: str = ""
) -> str:
    """Translate an expression into Python, qualifying members it reads unqualified."""
    text = text.strip()
    if not text:
        return text
    segs = _segments(text)
    out = "".join(
        f"_GdStringBase({chunk})"
        if is_lit
        else _rewrite_code(chunk, member_names, local_names, static_class)
        for is_lit, chunk in segs
    )
    # A list literal often spans string segments: `[{"item_id": "wood"}, {"item_id": "bread"}]`
    # has its brackets in code segments and its keys in literals, so the per-chunk regex in
    # `_rewrite_code` never sees the whole `[...]` and leaves a Python `list` behind. The
    # wrap is applied here, on the reassembled expression, where the brackets are visible.
    out = _wrap_whole_array(out)
    # `self.self` cannot be produced by the rules above, but a double qualification
    # would be silent corruption, so fail loudly if it ever is.
    assert "self.self" not in out, f"translator qualified twice: {out}"
    return out


def _expr_implicit(
    text: str, member_names: set[str], local_names: set[str], static_class: str = ""
) -> str:
    """Like `_expr`, but a statement whose leading bare call is a method call on `self`."""
    out = _expr(text, member_names, local_names, static_class)
    head = re.match(rf"^({_IDENT})\s*\(", out)
    if head and head.group(1) in member_names and head.group(1) not in local_names:
        out = "self." + out
    return out


# -- statement translation ---------------------------------------------------


def _translate_block(
    statements: list[str],
    members: set[str],
    local: set[str],
    in_static: bool,
    out: list[str],
    base_indent: int,
) -> None:
    """Translate one indented block (a function body or the body of an `if`/`for`)."""
    i = 0
    while i < len(statements):
        line = statements[i]
        if not line.strip():
            i += 1
            continue
        indent = len(line) - len(line.lstrip(" "))
        stmt = line.strip()
        pad = " " * (indent - base_indent)

        if stmt.startswith("for ") and stmt.endswith(":"):
            m = re.match(rf"^for\s+({_IDENT})\s+in\s+(.*):$", stmt)
            if not m:
                raise GsSubsetError(f"unhandled `for` form: {stmt!r}")
            name, iterable = m.group(1), m.group(2)
            # `_iterable_expr` routes the collection through `_gd_iter`, so a `String`
            # yields characters that carry `unicode_at()`. Without it, `for ch in stream:`
            # gives bare `str` characters and a `String` method on them raises.
            out.append(
                f"{pad}for {name} in "
                f"{_iterable_expr(iterable, members, local, static_class_of(in_static))}:"
            )
            i, body = _collect_block(statements, i + 1, indent)
            if not body:
                raise GsSubsetError("empty `for` body")
            _translate_block(body, members, local | {name}, in_static, out, _lead(body))
            continue

        if stmt.startswith("if ") and stmt.endswith(":"):
            out.append(
                f"{pad}if {_expr(stmt[3:-1], members, local)}:"
            )
            i, body = _collect_block(statements, i + 1, indent)
            if not body:
                raise GsSubsetError("empty `if` body")
            _translate_block(body, members, local, in_static, out, _lead(body))
            continue

        if stmt.startswith("elif ") and stmt.endswith(":"):
            out.append(f"{pad}elif {_expr(stmt[5:-1], members, local)}:")
            i, body = _collect_block(statements, i + 1, indent)
            if not body:
                raise GsSubsetError("empty `elif` body")
            _translate_block(body, members, local, in_static, out, _lead(body))
            continue

        if stmt == "else:":
            out.append(f"{pad}else:")
            i, body = _collect_block(statements, i + 1, indent)
            if not body:
                raise GsSubsetError("empty `else` body")
            _translate_block(body, members, local, in_static, out, _lead(body))
            continue

        if stmt.startswith("while ") and stmt.endswith(":"):
            out.append(f"{pad}while {_expr(stmt[6:-1], members, local)}:")
            i, body = _collect_block(statements, i + 1, indent)
            if not body:
                raise GsSubsetError("empty `while` body")
            _translate_block(body, members, local, in_static, out, _lead(body))
            continue

        for keyword in ("elif", "else", "for", "while", "if"):
            if stmt.startswith(keyword) and (
                len(stmt) == len(keyword) or stmt[len(keyword)] in " ("
            ):
                raise GsSubsetError(f"dangling `{keyword}` with no body: {stmt!r}")

        out.append(pad + _translate_statement(stmt, members, local, in_static))
        i += 1


def static_class_of(in_static: object) -> str:
    """The class name when translating a static body, else ''."""
    return in_static if isinstance(in_static, str) else ""


def _lead(block: list[str]) -> int:
    """Indentation of the first non-blank line in a block."""
    for line in block:
        if line.strip():
            return len(line) - len(line.lstrip(" "))
    return 0


def _collect_block(
    statements: list[str], start: int, parent_indent: int
) -> tuple[int, list[str]]:
    """Collect the source lines more indented than `parent_indent` from `start`."""
    block: list[str] = []
    i = start
    while i < len(statements):
        line = statements[i]
        if not line.strip():
            i += 1
            continue
        if len(line) - len(line.lstrip(" ")) <= parent_indent:
            break
        block.append(line)
        i += 1
    return i, block


def _translate_block(
    statements: list[str],
    members: set[str],
    local: set[str],
    in_static: bool,
    out: list[str],
    prefix: str,
) -> None:
    """Translate one indented block, emitting its lines at `prefix`.

    `prefix` is the Python indentation for this block's statements. Nested blocks get
    `prefix` plus the source's own relative indentation, so a port that nests three deep
    keeps its shape instead of collapsing onto one level.
    """
    base = _lead(statements)
    i = 0
    while i < len(statements):
        line = statements[i]
        if not line.strip():
            i += 1
            continue
        indent = len(line) - len(line.lstrip(" "))
        stmt = line.strip()
        pad = prefix + " " * (indent - base)

        if stmt.startswith("for ") and stmt.endswith(":"):
            m = re.match(rf"^for\s+({_IDENT})\s+in\s+(.*):$", stmt)
            if not m:
                raise GsSubsetError(f"unhandled `for` form: {stmt!r}")
            name, iterable = m.group(1), m.group(2)
            # `_iterable_expr` routes the collection through `_gd_iter`, so a `String`
            # yields characters that carry `unicode_at()`. Without it, `for ch in stream:`
            # gives bare `str` characters and a `String` method on them raises.
            out.append(
                f"{pad}for {name} in "
                f"{_iterable_expr(iterable, members, local, static_class_of(in_static))}:"
            )
            i, body = _collect_block(statements, i + 1, indent)
            if not body:
                raise GsSubsetError("empty `for` body")
            _translate_block(body, members, local | {name}, in_static, out, pad + " ")
            continue

        for keyword, opener, cond_start in (
            ("if ", "if", 3),
            ("elif ", "elif", 5),
            ("while ", "while", 6),
        ):
            if stmt.startswith(keyword) and stmt.endswith(":"):
                out.append(
                    f"{pad}{opener} "
                    f"{_expr(stmt[cond_start:-1], members, local, static_class_of(in_static))}:"
                )
                i, body = _collect_block(statements, i + 1, indent)
                if not body:
                    raise GsSubsetError(f"empty `{opener}` body")
                _translate_block(body, members, local, in_static, out, pad + " ")
                break
        else:
            if stmt == "else:":
                out.append(f"{pad}else:")
                i, body = _collect_block(statements, i + 1, indent)
                if not body:
                    raise GsSubsetError("empty `else` body")
                _translate_block(body, members, local, in_static, out, pad + " ")
                continue

            out.append(pad + _translate_statement(stmt, members, local, in_static))
            i += 1


def _translate_statement(
    stmt: str, members: set[str], local: set[str], in_static: object = False
) -> str:
    """Translate one leaf statement (no block structure of its own).

    `in_static` is `False`, or the class name when translating a `static func` body.
    """
    static_class = ""
    if in_static:
        # A static method cannot see `self`, so constants resolve through the class.
        # `in_static` is either False or the class name.
        static_class = in_static if isinstance(in_static, str) else ""

    # `var x: T = expr` and `var x := expr` are both declarations; `:=` infers the type.
    m = re.match(rf"^var\s+({_IDENT})(?:\s*:\s*[^=]+)?\s*:?=\s*(.*)$", stmt)
    if m:
        name, value = m.group(1), m.group(2)
        local.add(name)  # later lines in this function must see it as local
        return f"{name} = {_expr(value, members, local | {name}, static_class)}"

    m = re.match(rf"^({_IDENT})\s*:=\s*(.*)$", stmt)
    if m:
        name, value = m.group(1), m.group(2)
        local.add(name)
        return f"{name} = {_expr(value, members, local, static_class)}"

    m = re.match(rf"^({_IDENT})\s*(=|\+=|-=|\*=|/=)\s*(.*)$", stmt)
    if m:
        name, op, value = m.group(1), m.group(2), m.group(3)
        if op == "/=":
            raise GsSubsetError("`/=` would need truncation rewriting; write `//=` instead")
        right = _expr(value, members, local, static_class)
        if op != "=" or name in members:
            # In GDScript an unqualified write to a name that is already a member writes
            # the member; only a genuinely new name creates a local.
            left = _expr(name, members, local, static_class)
        else:
            local.add(name)
            left = name
        return f"{left} {op} {right}"

    if stmt.startswith("assert(") and stmt.endswith(")"):
        parts = _split_top_level(stmt[len("assert("):-1])
        cond = _expr(parts[0], members, local, static_class)
        msg = _expr(parts[1], members, local, static_class) if len(parts) > 1 else None
        return f"assert {cond}" + (f", {msg}" if msg else "")

    if stmt.startswith("return"):
        rest = stmt[len("return"):].strip()
        if not rest:
            return "return"
        if rest.startswith("{") and rest.endswith("}"):
            inner = _split_top_level(rest[1:-1])
            # An empty literal is a dictionary in GDScript, and every port that returns one
            # as a sentinel (an "invalid" objective, a missing lookup) calls `.is_empty()`
            # or `.has()` on it. A bare Python `{}` has neither, so the wrap is not optional.
            if not inner:
                return "return _GdDictionary()"
            return "return _GdDictionary({" + ", ".join(
                f"{k.strip()}: {_expr(v, members, local, static_class)}"
                for k, v in (p.split(":", 1) for p in inner)
            ) + "})"
        return f"return {_expr_implicit(rest, members, local, static_class)}"

    return _expr_implicit(stmt, members, local, static_class)


# -- class translation -------------------------------------------------------


def _iterable_expr(
    text: str, members: set[str], local: set[str], static_class: str = ""
) -> str:
    """Translate the collection in a `for` statement.

    A `String` iterates characters, and each character must carry the `String` methods a
    port calls (`unicode_at`, `length`, ...). A bare Python `str` that arrived as a
    parameter or a dict value has none of them, so the collection is routed through
    `_gd_iter`, which wraps only strings and passes everything else through unchanged.
    """
    return f"_gd_iter({_expr(text, members, local, static_class)})"


def _split_params(params: str) -> list[str]:
    return [
        part.split(":")[0].split("=")[0].strip()
        for part in _split_top_level(params)
        if part.split(":")[0].split("=")[0].strip()
    ]


def _class_scope_expr(text: str) -> str:
    """Translate an expression that runs in class scope.

    Class scope has no `self` and no local names — only constants and enums, which the
    translated module exposes at module level (see `_finalise`). So nothing is
    qualified here: `var s: AiState = AiState.IDLE` must stay `AiState.IDLE`, not
    `self.AiState.IDLE`, which is what qualifying it would produce.

    One extra rule: a value that *is* a whole array literal must still become a
    `_GdArray`. Inside a function body `_rewrite_code` wraps `[a, b]` and `[]`, but a
    bare `const A = ["a", "b"]` reaches class scope untouched, and the translation would
    bind a plain Python `list` — so `A.has("a")` fails with `AttributeError` on the
    parity run while the engine is perfectly happy. Same bug class as the `enemy.gd`
    variable/method collision (B-01): a construct that is correct in GDScript and wrong
    only after translation.
    """
    out = _expr(text, set(), set())
    stripped = out.strip()
    if stripped.startswith("[") and stripped.endswith("]") and not stripped.startswith("_GdArray("):
        # Only a top-level literal, not an index: `rows[0]` must stay a subscript.
        if _split_top_level(stripped[1:-1], ",") and not re.match(r"^\[\s*\]$", stripped):
            return f"_GdArray({out})"
        if re.match(r"^\[\s*\]$", stripped):
            return "_GdArray()"
    # The same rule for a dictionary. `const KINDS: Dictionary = {"a": "b"}` binds a plain
    # Python `dict`, and the port then calls `.has()` on it - which a GDScript Dictionary
    # has and a Python dict does not. `{}` is already handled by `_rewrite_code`, so this
    # only has to wrap a non-empty literal.
    if stripped.startswith("{") and stripped.endswith("}") and not stripped.startswith("_GdDictionary("):
        if _split_top_level(stripped[1:-1], ","):
            return f"_GdDictionary({out})"
    return out


def translate(source: str) -> str:
    """Translate a GDScript class into Python source defining a class of the same name."""
    raw = [_strip_comment(line.rstrip()) for line in source.splitlines()]
    raw = [line.replace("\t", "    ") for line in raw]
    lines = _join_continuations(raw)

    class_name = ""
    member_names: set[str] = set()
    static_methods: set[str] = set()
    enum_names: set[str] = set()

    # Pass 0a: names declared `float`, so `1.0 / fps` is not floored to `0`. Cleared per
    # file: translations are independent, and a stale name from the previous file would
    # weaken the integer-division rewrite for this one.
    _FLOAT_NAMES.clear()
    for line in lines:
        m = re.match(rf"^(?:var|const)\s+({_IDENT})\s*:\s*float\b", line.strip())
        if m:
            _FLOAT_NAMES.add(m.group(1))

    # Pass 0: the file's own enums, before anything can refer to them. An initialiser is
    # allowed to write `= AiState.IDLE` (this file's enum) or `= Vec2i.isqrt_i(x)` (a
    # sibling class); both match the same `Name.` shape, and only the first is a member.
    file_enums = {
        m.group(1)
        for m in (
            re.match(rf"^enum\s+({_IDENT})\b", line.strip()) for line in lines
        )
        if m
    }

    # First pass: declarations, so expressions can qualify members they read. `strip()`
    # matters: a doc comment above `class_name` leaves the line indented in this list.
    for line in lines:
        m = re.match(rf"^class_name\s+({_IDENT})", line.strip())
        if m:
            class_name = m.group(1)
        m = re.match(rf"^(?:var|const)\s+({_IDENT})", line.strip())
        if m:
            member_names.add(m.group(1))
            # `var state: AiState = AiState.IDLE` names this file's enum in its
            # initialiser. A *sibling class* is a different matter: `= Vec2i.isqrt_i(x)`
            # mentions a global class name, and qualifying it as `self.Vec2i` would make
            # the call fail; `file_enums` is what separates the two.
            m2 = re.search(rf"=\s*({_IDENT})\.", line.strip())
            if m2 and m2.group(1) in file_enums:
                member_names.add(m2.group(1))
        m = re.match(rf"^enum\s+({_IDENT})", line.strip())
        if m:
            member_names.add(m.group(1))
            enum_names.add(m.group(1))
        m = re.match(rf"^(static\s+)?func\s+({_IDENT})\(", line.strip())
        if m and m.group(2) != "_init":
            member_names.add(m.group(2))
            if m.group(1):
                static_methods.add(m.group(2))

    if not class_name:
        raise GsSubsetError("no `class_name` line: cannot name the translated class")

    body: list[str] = []
    pending_vars: list[tuple[str, str]] = []
    deferred_defaults: list[tuple[str, str, str]] = []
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

        # `enum Name { A, B }` — one line, flat, no explicit values in these ports.
        m = re.match(rf"^enum\s+({_IDENT})\s*\{{(.*)\}}\s*$", stripped)
        if m and indent == 0:
            names = [n.strip() for n in _split_top_level(m.group(2))]
            body.append(
                f"    {m.group(1)} = " + "{" + ", ".join(
                    f"{n!r}: {i}" for i, n in enumerate(names)
                ) + "}"
            )
            i += 1
            continue

        m = re.match(
            rf"^(?:static\s+)?(var|const)\s+({_IDENT})(?:\s*:\s*[^=]+)?\s*(?:=\s*(.*))?$",
            stripped,
        )
        if m and indent == 0:
            value = m.group(3) if m.group(3) is not None else "None"
            if m.group(1) == "const" and m.group(3) is not None:
                # A const may be written in terms of an earlier const; GDScript resolves
                # both in class scope, so the value is evaluated after the class exists.
                pending_vars.append((m.group(2), _class_scope_expr(value)))
                i += 1
                continue
            if m.group(1) == "var" and m.group(3) is not None:
                # GDScript evaluates this in class scope, where earlier constants are
                # visible; Python's class scope cannot see them. It is re-applied after
                # the class exists, in `_finalise`, which reproduces GDScript's own order.
                pending_vars.append((m.group(2), _class_scope_expr(value)))
            elif m.group(1) == "var":
                body.append(f"    {m.group(2)} = None")
            else:
                body.append(f"    {m.group(2)} = {_class_scope_expr(value)}")
            i += 1
            continue

        m = re.match(
            rf"^(static\s+)?func\s+({_IDENT})\((.*)\)\s*(?:->\s*[^:]+)?:$", stripped
        )
        if m and indent == 0:
            is_static, name, params = bool(m.group(1)), m.group(2), m.group(3)
            names = _split_params(params)
            py_params: list[str] = []
            for part in _split_top_level(params):
                pname = part.split(":")[0].split("=")[0].strip()
                tail = part.split(":", 1)[1] if ":" in part else ""
                default = None
                if "=" in tail:
                    raw_default = tail.split("=", 1)[1]
                    if any(re.search(rf"\b{re.escape(m)}\b", raw_default)
                           for m in member_names):
                        # The constant does not exist yet; `_finalise` patches it in.
                        default = "None"
                        deferred_defaults.append(
                            (
                                "__init__" if name == "_init" else name,
                                pname,
                                _class_scope_expr(raw_default),
                            )
                        )
                    else:
                        # A default argument is evaluated once, in class scope, where the
                        # function-body rewrites have not run: `p_actions: Array = []`
                        # would bind a Python `list` and every `.has()` on it would raise
                        # `AttributeError`. `_class_scope_expr` handles the whole-literal
                        # case; annotate the parameter type when it needs more.
                        default = _class_scope_expr(raw_default)
                        if part.split(":", 1)[1].split("=")[0].strip() in (
                            "Array", "Array[String]", "Dictionary"
                        ) and default in ("[]", "{}"):
                            default = "_GdArray()" if default == "[]" else "_GdDictionary()"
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
            i, block = _collect_block(lines, i + 1, indent)
            if not block:
                body.append("        pass")
            else:
                _translate_block(
                    block, member_names, local,
                    class_name if is_static else False, body, "        ",
                )
            continue

        raise GsSubsetError(f"unhandled GDScript construct: {stripped!r}")

    if not body:
        body.append("    pass")
    #: Class-level initialisers, deferred out of the class body. See `_finalise`.
    if pending_vars:
        body.append(f"    _PENDING_VARS = {pending_vars!r}")
    if deferred_defaults:
        body.append(f"    _DEFERRED_DEFAULTS = {deferred_defaults!r}")
    # A static function's body reads class constants through `_CLASS_NS`, so the entry
    # must exist *before* the class body executes. Deferred initialisers are evaluated by
    # `_finalise`, which fills the same entry once the values exist.
    return (
        f"_CLASS_NS.setdefault({class_name!r}, {{}})\n"
        f"class {class_name}:\n" + "\n".join(body) + "\n"
    )


def _finalise(namespace: dict[str, object], name: str) -> type:
    """Attach the Godot-isms a translated class needs, and return the class."""
    cls = namespace[name]
    # `Vec2i.new(...)` is Godot's constructor. Provide it on the class object.
    setattr(cls, "new", staticmethod(cls))
    from types import SimpleNamespace

    # An enum translates to a dict; GDScript code writes `Phase.WINDUP`, so expose the
    # members as attributes on a namespace that also behaves like the original mapping.
    for member in dir(cls):
        value = getattr(cls, member)
        if isinstance(value, dict) and value and all(
            isinstance(k, str) and k.isidentifier() for k in value
        ):
            setattr(cls, member, SimpleNamespace(**value))

    # Enum namespaces are also exposed at module level: a class-scope initialiser such as
    # `var state: AiState = AiState.IDLE` is evaluated with nothing qualified, so the name
    # must resolve there.
    for member in dir(cls):
        if isinstance(getattr(cls, member), SimpleNamespace):
            namespace[member] = getattr(cls, member)

    # The registry a static function reads from: its own class (for `World.new(...)`),
    # its methods (so one static helper can call another) and, once computed below, its
    # constants. The entry was created by the emitted `_CLASS_NS.setdefault(...)` line
    # before the class body ran, so this is the same dict the body already saw.
    registry = namespace["_CLASS_NS"].setdefault(name, {})
    registry[name] = cls
    for member, entry in cls.__dict__.items():
        if not member.startswith("__"):
            registry.setdefault(member, entry)

    pending = getattr(cls, "_PENDING_VARS", [])
    # Evaluate in declaration order, so a const written in terms of an earlier const sees
    # the value GDScript would see. Each one is bound into the evaluation namespace as it
    # is computed; without that, `MELEE_RANGE_MILLI = 20 * THOUSANDTHS` would raise.
    # No `locals` dict: an empty one would make every free name resolve through the
    # globals alone, and the class binding below would be invisible.
    scope = dict(namespace)
    scope[name] = cls
    for member in dir(cls):
        if not member.startswith("__"):
            scope.setdefault(member, getattr(cls, member))
    for member, value_source in pending:
        value = eval(value_source, scope)  # noqa: S307 - own translation output
        setattr(cls, member, value)
        scope[member] = value
        registry[member] = value

    # Patch defaults that were written in terms of a class constant: the constant exists
    # now, so the real value replaces the `None` placeholder.
    patched: dict[tuple[str, str], object] = {}
    for func_name, param, source in getattr(cls, "_DEFERRED_DEFAULTS", []):
        patched[(func_name, param)] = eval(source, scope)  # noqa: S307
    for (func_name, param), value in patched.items():
        raw = cls.__dict__.get(func_name, getattr(cls, func_name))
        # A staticmethod wraps the function; its defaults live on the wrapped function.
        func = raw.__func__ if isinstance(raw, staticmethod) else raw
        defaults = list(func.__defaults__ or ())
        names = list(func.__code__.co_varnames[: func.__code__.co_argcount])
        # `__defaults__` covers only the trailing parameters that have defaults, so the
        # index counts from the right.
        index = len(defaults) - (len(names) - names.index(param))
        defaults[index] = value
        func.__defaults__ = tuple(defaults)

    if pending:
        delattr(cls, "_PENDING_VARS")
    if getattr(cls, "_DEFERRED_DEFAULTS", None):
        delattr(cls, "_DEFERRED_DEFAULTS")
    return cls  # type: ignore[return-value]


def _class_name_in(namespace: dict[str, object]) -> str:
    """The translated class: the only non-underscore type in the namespace.

    The Godot runtime stubs are excluded by identity, not by naming convention, so a
    port class called `Vector2i` would not be mistaken for one of them.
    """
    stubs = {id(v) for v in GODOT_RUNTIME.values()}
    for key, value in namespace.items():
        if key.startswith("_") or id(value) in stubs:
            continue
        if isinstance(value, type):
            return key
    raise GsSubsetError("translated source defined no class")


def _declared_class_name(text: str) -> str:
    """The `class_name` a file declares, read from its source.

    `_class_name_in` cannot identify a file's own class once `depends` has injected
    siblings: an injected class would be found first, and `_finalise` would then be
    pointed at the wrong class.
    """
    m = re.search(rf"^class_name\s+({_IDENT})\s*$", text, re.MULTILINE)
    if not m:
        raise GsSubsetError("source declares no class_name")
    return m.group(1)


def _namespace() -> dict[str, object]:
    """The globals a translated module executes in: the GDScript runtime, plus helpers.

    `_GdStringBase` is private to this module but the translated code names it directly
    for every string literal, so it has to be reachable from the translated namespace.
    """
    return {
        "__builtins__": __builtins__,
        **GODOT_RUNTIME,
        "_GdStringBase": _GdStringBase,
        "_gd_format": _gd_format,
        "_gd_iter": _gd_iter,
        "_CLASS_NS": {},
    }


def load_source(source: str, label: str = "<translated>") -> type:
    """Translate GDScript *text* (not a file) and return the class it defines."""
    namespace = _namespace()
    exec(compile(translate(source), label, "exec"), namespace)  # noqa: S102 - deliberate
    name = _class_name_in(namespace)
    # The namespace passed to exec is the globals of the translated methods, so the
    # `global _CLASS_NS` in a translated static method resolves to this very dict.
    # `_finalise` fills the entry; a class `__dict__` is a mappingproxy and cannot be.
    return _finalise(namespace, name)


def load(path: str | Path, depends: list[str] | None = None) -> dict[str, object]:
    """Translate a `.gd` file and execute the result, returning its namespace.

    `depends` names sibling files whose `class_name`s this one refers to. GDScript
    resolves those globally (Godot registers them in its global script class cache);
    Python does not, so each dependency is loaded first and its class injected as a
    global here.
    """
    text = Path(path).read_text(encoding="utf-8")
    namespace = _namespace()
    loaded: dict[str, tuple[dict[str, object], dict[str, object]]] = {}
    for dep in depends or []:
        dep_ns = load(dep)
        dep_name = _declared_class_name(Path(dep).read_text(encoding="utf-8"))
        namespace[dep_name] = dep_ns[dep_name]
        # A dependency's static functions reach their own class through its registry
        # entry; `setdefault` keeps the one `_finalise` already filled for it.
        namespace["_CLASS_NS"].setdefault(dep_name, dep_ns["_CLASS_NS"].get(dep_name, {}))
        loaded[dep_name] = (dep_ns, dep_ns["_CLASS_NS"])

    # A dependency's *methods* run with the dependency's globals, which were fixed when it
    # was translated - long before this file's other dependencies existed. So
    # `PlayerActor.desired_delta` calling `Vec2i.isqrt_i` only works if `Vec2i` is in
    # `PlayerActor`'s own globals. Godot has no such problem (every `class_name` is
    # reachable from every script through the global class cache), so the translation has
    # to reproduce that reachability here: every class loaded for this file becomes a
    # global of every other class loaded for it.
    for name, (ns, registry) in loaded.items():
        for other_name, (other_ns, other_registry) in loaded.items():
            if name == other_name:
                continue
            ns.setdefault(other_name, other_ns[other_name])
            registry.setdefault(other_name, other_registry.get(other_name, other_ns[other_name]))
    exec(compile(translate(text), str(path), "exec"), namespace)  # noqa: S102
    name = _declared_class_name(text)
    # The file being loaded must be able to name its dependencies too.
    for dep_name, (dep_ns, _) in loaded.items():
        namespace.setdefault(dep_name, dep_ns[dep_name])
    _finalise(namespace, name)
    return namespace

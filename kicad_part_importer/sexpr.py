"""A small, round-trip-safe S-expression parser/serializer for KiCad files.

KiCad stores symbols (``.kicad_sym``), footprints (``.kicad_mod``) and the
library tables (``sym-lib-table`` / ``fp-lib-table``) as S-expressions.  The
format is whitespace insensitive, so we do not need to preserve the original
byte layout - we only need to parse into a tree we can edit and re-serialize
into something KiCad will happily re-open (and re-format on its next save).

The tree is represented with two node types:

* :class:`SExpr` - a list, e.g. ``(symbol "Device:R" ...)``.  ``.values`` is a
  list of children.  ``.tag`` is a convenience accessor for the first child
  when it is a bare token (the common KiCad case).
* :class:`Atom` - a leaf.  ``.value`` is the string content and ``.quoted``
  records whether it was written as a quoted string.  This distinction matters:
  ``yes`` (a keyword) and ``"yes"`` (a string) are different to KiCad.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator, List, Optional, Union

Node = Union["SExpr", "Atom"]


@dataclass
class Atom:
    """A leaf token: a bare keyword/number or a quoted string."""

    value: str
    quoted: bool = False

    def __str__(self) -> str:  # pragma: no cover - debug aid
        return self.dumps()

    def dumps(self) -> str:
        if self.quoted or _needs_quoting(self.value):
            return '"' + _escape(self.value) + '"'
        return self.value


@dataclass
class SExpr:
    """A parenthesised list of child nodes."""

    values: List[Node] = field(default_factory=list)

    # -- convenience accessors ------------------------------------------------
    @property
    def tag(self) -> Optional[str]:
        """The leading keyword of the list, e.g. ``symbol`` or ``property``."""
        if self.values and isinstance(self.values[0], Atom):
            return self.values[0].value
        return None

    def children(self, tag: str) -> Iterator["SExpr"]:
        """Yield direct child lists whose tag equals ``tag``."""
        for v in self.values:
            if isinstance(v, SExpr) and v.tag == tag:
                yield v

    def first(self, tag: str) -> Optional["SExpr"]:
        for c in self.children(tag):
            return c
        return None

    def atom_args(self) -> List[Atom]:
        """The atom arguments following the tag (skips the leading keyword)."""
        return [v for v in self.values[1:] if isinstance(v, Atom)]

    def dumps(self, indent: int = 0, level: int = 0) -> str:
        return _dump(self, indent, level)


# ---------------------------------------------------------------------------
# Tokenizer + parser
# ---------------------------------------------------------------------------
_WHITESPACE = set(" \t\r\n")


def _tokenize(text: str) -> Iterator[Union[str, Atom]]:
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in _WHITESPACE:
            i += 1
            continue
        if c == "(" or c == ")":
            yield c
            i += 1
            continue
        if c == '"':
            i += 1
            buf = []
            while i < n:
                ch = text[i]
                if ch == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    buf.append(_UNESCAPE.get(nxt, nxt))
                    i += 2
                    continue
                if ch == '"':
                    i += 1
                    break
                buf.append(ch)
                i += 1
            yield Atom("".join(buf), quoted=True)
            continue
        # bare token: read until whitespace or paren
        start = i
        while i < n and text[i] not in _WHITESPACE and text[i] not in "()":
            i += 1
        yield Atom(text[start:i], quoted=False)


def loads(text: str) -> SExpr:
    """Parse a single top-level S-expression from ``text``."""
    tokens = _tokenize(text)
    stack: List[SExpr] = []
    root: Optional[SExpr] = None
    for tok in tokens:
        if tok == "(":
            node = SExpr()
            if stack:
                stack[-1].values.append(node)
            stack.append(node)
        elif tok == ")":
            if not stack:
                raise ValueError("Unbalanced ')' in S-expression")
            root = stack.pop()
        else:  # Atom
            if not stack:
                raise ValueError("Atom outside of any list")
            stack[-1].values.append(tok)
    if stack:
        raise ValueError("Unbalanced '(' in S-expression")
    if root is None:
        raise ValueError("Empty S-expression")
    return root


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------
_ESCAPE = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\t": "\\t", "\r": "\\r"}
_UNESCAPE = {"\\": "\\", '"': '"', "n": "\n", "t": "\t", "r": "\r"}


def _escape(s: str) -> str:
    return "".join(_ESCAPE.get(ch, ch) for ch in s)


def _needs_quoting(s: str) -> bool:
    if s == "":
        return True
    return any(ch in _WHITESPACE or ch in '()"' for ch in s)


def _is_leaf_list(node: SExpr) -> bool:
    """A list with no nested lists - rendered on a single line."""
    return all(isinstance(v, Atom) for v in node.values)


def _dump(node: Node, indent: int, level: int) -> str:
    if isinstance(node, Atom):
        return node.dumps()
    pad = " " * (indent * level)
    if _is_leaf_list(node):
        inner = " ".join(v.dumps() for v in node.values)
        return f"({inner})"
    parts = []
    # keep the leading keyword (and any immediately-following atoms) on the
    # opening line, then put nested lists on their own indented lines.
    head_atoms = []
    rest = list(node.values)
    while rest and isinstance(rest[0], Atom):
        head_atoms.append(rest.pop(0).dumps())
    parts.append("(" + " ".join(head_atoms))
    child_pad = " " * (indent * (level + 1))
    for v in rest:
        parts.append(child_pad + _dump(v, indent, level + 1))
    return "\n".join(parts) + "\n" + pad + ")"


def dumps(node: SExpr, indent: int = 2) -> str:
    """Serialize ``node`` to a KiCad-friendly, pretty-printed string."""
    return _dump(node, indent, 0) + "\n"

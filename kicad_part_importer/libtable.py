"""Read/modify KiCad's ``sym-lib-table`` and ``fp-lib-table``.

Registering our library in the *global* tables is the step that makes an
imported part appear in the symbol/footprint chooser after a refresh, with no
per-project configuration.  The tables are S-expressions like::

    (sym_lib_table
      (version 7)
      (lib (name "CustomParts")(type "KiCad")(uri "${KIPRJMOD}/...")(options "")(descr ""))
    )

We add a ``lib`` entry pointing at our library by absolute path (the ``uri``),
leaving any existing entries untouched.  If an entry with the same ``name``
already exists we update its ``uri`` rather than duplicating it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from . import sexpr
from .sexpr import Atom, SExpr


def _empty_table(root_tag: str) -> SExpr:
    return sexpr.loads(f"({root_tag}\n  (version 7)\n)")


def _make_lib_entry(name: str, uri: str, descr: str = "") -> SExpr:
    return SExpr(
        values=[
            Atom("lib"),
            SExpr([Atom("name"), Atom(name, quoted=True)]),
            SExpr([Atom("type"), Atom("KiCad", quoted=True)]),
            SExpr([Atom("uri"), Atom(uri, quoted=True)]),
            SExpr([Atom("options"), Atom("", quoted=True)]),
            SExpr([Atom("descr"), Atom(descr, quoted=True)]),
        ]
    )


def _entry_name(entry: SExpr) -> Optional[str]:
    name_node = entry.first("name")
    if name_node:
        args = name_node.atom_args()
        if args:
            return args[0].value
    return None


def ensure_library_registered(
    table_path: Path,
    root_tag: str,
    name: str,
    uri: str,
    descr: str = "",
) -> bool:
    """Ensure ``table_path`` contains a ``lib`` entry named ``name``.

    Returns ``True`` if the table was created or modified, ``False`` if the
    entry already pointed at the same URI.  The path is created (with parents)
    if it does not yet exist.
    """
    table_path = Path(table_path)
    if table_path.exists():
        table = sexpr.loads(table_path.read_text(encoding="utf-8"))
    else:
        table = _empty_table(root_tag)

    for entry in table.children("lib"):
        if _entry_name(entry) == name:
            uri_node = entry.first("uri")
            if uri_node:
                args = uri_node.atom_args()
                if args and args[0].value == uri:
                    return False  # already correct
                # update in place
                uri_node.values = [Atom("uri"), Atom(uri, quoted=True)]
                _write_table(table_path, table)
                return True
            entry.values.append(SExpr([Atom("uri"), Atom(uri, quoted=True)]))
            _write_table(table_path, table)
            return True

    table.values.append(_make_lib_entry(name, uri, descr))
    _write_table(table_path, table)
    return True


def _write_table(table_path: Path, table: SExpr) -> None:
    table_path.parent.mkdir(parents=True, exist_ok=True)
    table_path.write_text(sexpr.dumps(table), encoding="utf-8")

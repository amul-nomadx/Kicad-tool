"""Merging symbols from a downloaded ``.kicad_sym`` into the custom library."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from . import sexpr
from .sexpr import Atom, SExpr

_LIB_TAG = "kicad_symbol_lib"


def load_or_create_library(path: Path) -> SExpr:
    """Load a ``.kicad_sym`` library, or build an empty one if absent."""
    path = Path(path)
    if path.exists():
        lib = sexpr.loads(path.read_text(encoding="utf-8"))
        if lib.tag != _LIB_TAG:
            raise ValueError(f"{path} is not a kicad_symbol_lib file")
        return lib
    return new_library()


def new_library() -> SExpr:
    return sexpr.loads(
        f"({_LIB_TAG}\n"
        "  (version 20211014)\n"
        '  (generator "kicad_part_importer")\n'
        ")"
    )


def symbol_name(symbol: SExpr) -> Optional[str]:
    """The library id of a top-level ``(symbol "Name" ...)`` node."""
    args = symbol.atom_args()
    return args[0].value if args else None


def iter_symbols(lib: SExpr):
    """Yield top-level symbol definitions (not nested unit sub-symbols)."""
    yield from lib.children("symbol")


def merge_library(target: SExpr, source: SExpr) -> List[str]:
    """Copy every top-level symbol from ``source`` into ``target``.

    Existing symbols with a matching name are replaced.  Returns the list of
    symbol names that were added or replaced.
    """
    if source.tag != _LIB_TAG:
        raise ValueError("source is not a kicad_symbol_lib")
    merged: List[str] = []
    for sym in iter_symbols(source):
        name = symbol_name(sym)
        if not name:
            continue
        _remove_symbol(target, name)
        target.values.append(sym)
        merged.append(name)
    return merged


def _remove_symbol(lib: SExpr, name: str) -> None:
    lib.values = [
        v
        for v in lib.values
        if not (isinstance(v, SExpr) and v.tag == "symbol" and symbol_name(v) == name)
    ]


def set_footprint(symbol: SExpr, fp_ref: str) -> None:
    """Set the symbol's ``Footprint`` property to ``fp_ref`` (``Nick:Name``).

    If the property is missing it is created.  KiCad symbol properties look
    like ``(property "Footprint" "Lib:Fp" (id 2) (at 0 0 0) ...)``.
    """
    for prop in symbol.children("property"):
        args = prop.atom_args()
        if len(args) >= 2 and args[0].value == "Footprint":
            args[1].value = fp_ref
            args[1].quoted = True
            return
    # create a minimal Footprint property
    symbol.values.append(
        SExpr(
            [
                Atom("property"),
                Atom("Footprint", quoted=True),
                Atom(fp_ref, quoted=True),
                SExpr([Atom("at"), Atom("0"), Atom("0"), Atom("0")]),
            ]
        )
    )


def save_library(lib: SExpr, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(sexpr.dumps(lib), encoding="utf-8")

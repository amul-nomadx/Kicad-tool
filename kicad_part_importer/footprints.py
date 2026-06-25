"""Footprint (``.kicad_mod``) handling: relinking the embedded 3D model path."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from . import sexpr
from .sexpr import Atom, SExpr


def relink_model(footprint: SExpr, model_path: str) -> bool:
    """Point the footprint's ``(model ...)`` entry at ``model_path``.

    KiCad footprints reference a 3D model as the first argument of a ``model``
    node: ``(model "path" (offset ...) (scale ...) (rotate ...))``.  We rewrite
    that path, preserving any offset/scale/rotate transforms.  If the footprint
    has no model entry, one is created with identity transforms.

    Returns ``True`` if a change was made.
    """
    model = footprint.first("model")
    if model is not None:
        args = model.atom_args()
        if args:
            args[0].value = model_path
            args[0].quoted = True
        else:
            model.values.insert(1, Atom(model_path, quoted=True))
        return True
    footprint.values.append(_new_model_node(model_path))
    return True


def _new_model_node(model_path: str) -> SExpr:
    def xyz(tag: str, a: str, b: str, c: str) -> SExpr:
        return SExpr([Atom(tag), SExpr([Atom("xyz"), Atom(a), Atom(b), Atom(c)])])

    return SExpr(
        [
            Atom("model"),
            Atom(model_path, quoted=True),
            xyz("offset", "0", "0", "0"),
            xyz("scale", "1", "1", "1"),
            xyz("rotate", "0", "0", "0"),
        ]
    )


def footprint_name(footprint: SExpr) -> Optional[str]:
    """The footprint id stored in ``(footprint "Name" ...)``."""
    args = footprint.atom_args()
    return args[0].value if args else None


def load(path: Path) -> SExpr:
    fp = sexpr.loads(Path(path).read_text(encoding="utf-8"))
    if fp.tag not in ("footprint", "module"):  # "module" = legacy tag
        raise ValueError(f"{path} is not a footprint file")
    return fp


def save(footprint: SExpr, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(sexpr.dumps(footprint), encoding="utf-8")

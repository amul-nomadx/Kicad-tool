"""End-to-end import of a downloaded part library zip into the custom library.

Workflow (matches the user's ideal flow):

1. Extract the zip to a temp directory.
2. Discover symbol (``.kicad_sym``), footprint (``.kicad_mod``) and 3D model
   (``.step`` / ``.stp`` / ``.wrl``) files anywhere inside it.
3. Copy the 3D models into the custom ``.3dshapes`` folder.
4. Copy the footprints into the custom ``.pretty`` folder, rewriting each
   footprint's ``(model ...)`` path to the copied 3D model location.
5. Merge the symbols into the custom ``.kicad_sym`` and set each symbol's
   ``Footprint`` property to ``CustomLib:Footprint`` so the link is automatic.
6. Register the symbol and footprint libraries in KiCad's global tables.

The caller then just refreshes the symbol/footprint chooser in KiCad.
"""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from . import footprints, libtable, symbols
from .config import ImporterConfig

SYMBOL_EXTS = {".kicad_sym"}
FOOTPRINT_EXTS = {".kicad_mod"}
MODEL_EXTS = {".step", ".stp", ".wrl"}
LEGACY_SYMBOL_EXTS = {".lib"}
LEGACY_FOOTPRINT_EXTS = {".mod", ".emp"}


@dataclass
class ImportResult:
    library_name: str
    symbols_added: List[str] = field(default_factory=list)
    footprints_added: List[str] = field(default_factory=list)
    models_added: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    tables_updated: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.symbols_added or self.footprints_added)

    def summary(self) -> str:
        lines = [f"Imported into library '{self.library_name}':"]
        lines.append(f"  symbols   : {', '.join(self.symbols_added) or '(none)'}")
        lines.append(f"  footprints: {', '.join(self.footprints_added) or '(none)'}")
        lines.append(f"  3D models : {', '.join(self.models_added) or '(none)'}")
        if self.tables_updated:
            lines.append(f"  registered: {', '.join(self.tables_updated)}")
        for w in self.warnings:
            lines.append(f"  ! {w}")
        return "\n".join(lines)


@dataclass
class _Discovered:
    symbol_files: List[Path] = field(default_factory=list)
    footprint_files: List[Path] = field(default_factory=list)
    model_files: List[Path] = field(default_factory=list)
    legacy_symbol_files: List[Path] = field(default_factory=list)
    legacy_footprint_files: List[Path] = field(default_factory=list)


def discover(root: Path) -> _Discovered:
    """Find KiCad asset files anywhere under ``root``."""
    found = _Discovered()
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        ext = path.suffix.lower()
        if ext in SYMBOL_EXTS:
            found.symbol_files.append(path)
        elif ext in FOOTPRINT_EXTS:
            found.footprint_files.append(path)
        elif ext in MODEL_EXTS:
            found.model_files.append(path)
        elif ext in LEGACY_SYMBOL_EXTS:
            found.legacy_symbol_files.append(path)
        elif ext in LEGACY_FOOTPRINT_EXTS:
            found.legacy_footprint_files.append(path)
    return found


def import_zip(zip_path: Path, config: ImporterConfig) -> ImportResult:
    """Import a single library zip into the custom library."""
    zip_path = Path(zip_path)
    if not zipfile.is_zipfile(zip_path):
        raise ValueError(f"{zip_path} is not a valid zip file")
    with tempfile.TemporaryDirectory(prefix="kicad_import_") as tmp:
        tmp_dir = Path(tmp)
        _safe_extract(zip_path, tmp_dir)
        return import_directory(tmp_dir, config)


def import_directory(src: Path, config: ImporterConfig) -> ImportResult:
    """Import already-extracted assets found under ``src``."""
    src = Path(src)
    found = discover(src)
    result = ImportResult(library_name=config.library_name)

    if found.legacy_symbol_files and not found.symbol_files:
        result.warnings.append(
            "Found legacy .lib symbol(s) but no .kicad_sym. Convert with "
            "'kicad-cli sym upgrade' (KiCad 7+) and re-import: "
            + ", ".join(p.name for p in found.legacy_symbol_files)
        )
    if found.legacy_footprint_files and not found.footprint_files:
        result.warnings.append(
            "Found legacy .mod footprint(s) but no .kicad_mod: "
            + ", ".join(p.name for p in found.legacy_footprint_files)
        )

    config.library_root.mkdir(parents=True, exist_ok=True)

    # 1) Copy 3D models, remembering the destination path by basename so
    #    footprints can be relinked to wherever the model landed.
    model_dest_by_stem: Dict[str, Path] = {}
    model_dest_by_name: Dict[str, Path] = {}
    for model in found.model_files:
        dest = _copy_into(model, config.model_dir)
        model_dest_by_stem.setdefault(model.stem.lower(), dest)
        model_dest_by_name[model.name.lower()] = dest
        result.models_added.append(dest.name)

    # 2) Copy footprints, relinking their 3D model path.
    imported_fp_names: List[str] = []
    for fp_file in found.footprint_files:
        fp = footprints.load(fp_file)
        fp_name = footprints.footprint_name(fp) or fp_file.stem
        model_dest = _match_model(fp, fp_file, model_dest_by_stem, model_dest_by_name)
        if model_dest is not None:
            footprints.relink_model(fp, model_dest.resolve().as_posix())
        elif found.model_files:
            result.warnings.append(
                f"Could not match a 3D model to footprint '{fp_name}'."
            )
        dest_path = config.footprint_dir / f"{fp_name}.kicad_mod"
        footprints.save(fp, dest_path)
        imported_fp_names.append(fp_name)
        result.footprints_added.append(fp_name)

    # 3) Merge symbols and wire up the Footprint property.
    if found.symbol_files:
        target_lib = symbols.load_or_create_library(config.symbol_lib_path)
        for sym_file in found.symbol_files:
            source_lib = symbols.load_or_create_library(sym_file)
            added = symbols.merge_library(target_lib, source_lib)
            result.symbols_added.extend(added)
        _wire_footprint_links(target_lib, config.library_name, imported_fp_names)
        symbols.save_library(target_lib, config.symbol_lib_path)

    # 4) Register libraries with KiCad so they appear in the choosers.
    _register_libraries(config, result)
    return result


def _match_model(fp, fp_file, by_stem, by_name) -> Optional[Path]:
    """Pick the copied 3D model that belongs to a footprint."""
    # (a) honour an existing model reference inside the footprint
    model = fp.first("model")
    if model is not None:
        args = model.atom_args()
        if args:
            ref = Path(args[0].value.replace("\\", "/"))
            dest = by_name.get(ref.name.lower()) or by_stem.get(ref.stem.lower())
            if dest:
                return dest
    # (b) match on the footprint's own name
    dest = by_stem.get(fp_file.stem.lower())
    if dest:
        return dest
    # (c) fall back to the only available model
    if len(by_stem) == 1:
        return next(iter(by_stem.values()))
    return None


def _wire_footprint_links(target_lib, lib_name: str, fp_names: List[str]) -> None:
    """Set every imported symbol's Footprint property to ``lib_name:fp``."""
    fp_set = {n.lower(): n for n in fp_names}
    for sym in symbols.iter_symbols(target_lib):
        chosen = None
        # try to keep a footprint the symbol already names
        for prop in sym.children("property"):
            args = prop.atom_args()
            if len(args) >= 2 and args[0].value == "Footprint":
                existing = args[1].value.split(":")[-1]
                if existing.lower() in fp_set:
                    chosen = fp_set[existing.lower()]
                break
        if chosen is None and len(fp_names) == 1:
            chosen = fp_names[0]
        if chosen is not None:
            symbols.set_footprint(sym, f"{lib_name}:{chosen}")


def _register_libraries(config: ImporterConfig, result: ImportResult) -> None:
    if config.kicad_config_dir is None:
        result.warnings.append(
            "KiCad config dir not found - add the libraries manually via "
            "Preferences > Manage Symbol/Footprint Libraries."
        )
        return
    try:
        if result.symbols_added:
            if libtable.ensure_library_registered(
                config.sym_lib_table_path,
                "sym_lib_table",
                config.library_name,
                config.symbol_lib_path.resolve().as_posix(),
                descr="Imported parts",
            ):
                result.tables_updated.append("sym-lib-table")
        if result.footprints_added:
            if libtable.ensure_library_registered(
                config.fp_lib_table_path,
                "fp_lib_table",
                config.library_name,
                config.footprint_dir.resolve().as_posix(),
                descr="Imported parts",
            ):
                result.tables_updated.append("fp-lib-table")
    except OSError as exc:
        result.warnings.append(f"Could not update KiCad library tables: {exc}")


def _copy_into(src: Path, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    shutil.copy2(src, dest)
    return dest


def _safe_extract(zip_path: Path, dest: Path) -> None:
    """Extract a zip, guarding against path traversal (Zip Slip)."""
    dest = dest.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.namelist():
            target = (dest / member).resolve()
            if not str(target).startswith(str(dest)):
                raise ValueError(f"Unsafe path in zip: {member}")
        zf.extractall(dest)

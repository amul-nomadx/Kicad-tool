"""Locating KiCad's configuration and deciding where the custom library lives.

The user's primary target is Windows, but everything here auto-detects so the
same tool works on Linux/macOS too.  Two things matter:

* ``kicad_config_dir`` - where KiCad keeps its *global* library tables
  (``sym-lib-table`` / ``fp-lib-table``) and ``kicad_common.json``.  Adding our
  library here is what makes the part show up in the symbol/footprint pickers
  without per-project setup.
* ``library_root`` - where we store the custom library itself (the merged
  ``.kicad_sym``, the ``.pretty`` footprint folder and the 3D model folder).
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

DEFAULT_LIB_NAME = "CustomParts"


def _platform_config_roots() -> List[Path]:
    """Candidate KiCad config roots, most-likely first, for this OS."""
    home = Path.home()
    if sys.platform.startswith("win"):
        appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
        return [appdata / "kicad"]
    if sys.platform == "darwin":
        return [home / "Library" / "Preferences" / "kicad"]
    # linux / other
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else home / ".config"
    return [base / "kicad"]


def _default_documents_dir() -> Path:
    home = Path.home()
    docs = home / "Documents"
    return docs if docs.exists() else home


def find_kicad_config_dir() -> Optional[Path]:
    """Return the versioned KiCad config dir (e.g. ``.../kicad/8.0``).

    KiCad nests its config under a version folder.  We pick the highest
    version directory that contains a ``sym-lib-table`` (or, failing that, the
    highest version directory that exists).  Returns ``None`` if KiCad config
    cannot be found at all.
    """
    for root in _platform_config_roots():
        if not root.exists():
            continue
        version_dirs = sorted(
            (p for p in root.iterdir() if p.is_dir() and _looks_like_version(p.name)),
            key=lambda p: _version_key(p.name),
            reverse=True,
        )
        # Prefer a version dir that already has a sym-lib-table.
        for vd in version_dirs:
            if (vd / "sym-lib-table").exists():
                return vd
        if version_dirs:
            return version_dirs[0]
        # Some installs keep tables directly in the root.
        if (root / "sym-lib-table").exists():
            return root
    return None


def _looks_like_version(name: str) -> bool:
    head = name.split(".")[0]
    return head.isdigit()


def _version_key(name: str):
    parts = []
    for chunk in name.split("."):
        parts.append(int(chunk) if chunk.isdigit() else -1)
    return parts


@dataclass
class ImporterConfig:
    """Resolved locations the importer will read from and write to."""

    library_name: str
    library_root: Path
    kicad_config_dir: Optional[Path]

    @property
    def symbol_lib_path(self) -> Path:
        return self.library_root / f"{self.library_name}.kicad_sym"

    @property
    def footprint_dir(self) -> Path:
        return self.library_root / f"{self.library_name}.pretty"

    @property
    def model_dir(self) -> Path:
        return self.library_root / f"{self.library_name}.3dshapes"

    @property
    def sym_lib_table_path(self) -> Optional[Path]:
        return self.kicad_config_dir / "sym-lib-table" if self.kicad_config_dir else None

    @property
    def fp_lib_table_path(self) -> Optional[Path]:
        return self.kicad_config_dir / "fp-lib-table" if self.kicad_config_dir else None


def build_config(
    library_name: str = DEFAULT_LIB_NAME,
    library_root: Optional[Path] = None,
    kicad_config_dir: Optional[Path] = None,
) -> ImporterConfig:
    """Resolve an :class:`ImporterConfig`, applying sensible defaults."""
    if library_root is None:
        library_root = _default_documents_dir() / "KiCad" / library_name
    if kicad_config_dir is None:
        kicad_config_dir = find_kicad_config_dir()
    return ImporterConfig(
        library_name=library_name,
        library_root=Path(library_root),
        kicad_config_dir=Path(kicad_config_dir) if kicad_config_dir else None,
    )

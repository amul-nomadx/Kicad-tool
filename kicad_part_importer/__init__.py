"""kicad_part_importer - import downloaded part libraries into KiCad easily.

Drop a vendor zip (SnapEDA, Ultra Librarian, Component Search Engine, ...)
containing a symbol, footprint and 3D model, and this tool merges it into a
single custom library, links the three together, and registers it with KiCad.
"""

from .config import ImporterConfig, build_config
from .importer import ImportResult, import_directory, import_zip

__version__ = "0.1.0"

__all__ = [
    "ImporterConfig",
    "build_config",
    "ImportResult",
    "import_zip",
    "import_directory",
    "__version__",
]

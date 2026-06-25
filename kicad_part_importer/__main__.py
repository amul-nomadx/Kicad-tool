"""Allow ``python -m kicad_part_importer``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())

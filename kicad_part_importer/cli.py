"""Command-line entry point: ``kicad-import part.zip [more.zip ...]``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import DEFAULT_LIB_NAME, build_config
from .importer import import_zip


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kicad-import",
        description="Import a downloaded KiCad part zip (symbol + footprint + "
        "3D model) into a custom library and register it with KiCad.",
    )
    p.add_argument("zips", nargs="*", type=Path, help="One or more library .zip files")
    p.add_argument(
        "--library", "-l", default=DEFAULT_LIB_NAME,
        help=f"Custom library name (default: {DEFAULT_LIB_NAME})",
    )
    p.add_argument(
        "--library-root", type=Path, default=None,
        help="Folder to store the custom library (default: ~/Documents/KiCad/<library>)",
    )
    p.add_argument(
        "--kicad-config", type=Path, default=None,
        help="KiCad config dir holding sym-lib-table/fp-lib-table (auto-detected)",
    )
    p.add_argument(
        "--gui", action="store_true",
        help="Launch the drag-and-drop GUI instead of importing from the command line",
    )
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    if args.gui or not args.zips:
        from .gui import run_gui  # imported lazily so CLI works without tkinter
        return run_gui(
            library_name=args.library,
            library_root=args.library_root,
            kicad_config_dir=args.kicad_config,
        )

    config = build_config(
        library_name=args.library,
        library_root=args.library_root,
        kicad_config_dir=args.kicad_config,
    )
    print(f"Custom library: {config.symbol_lib_path}")
    if config.kicad_config_dir:
        print(f"KiCad config  : {config.kicad_config_dir}")
    else:
        print("KiCad config  : not found (libraries won't auto-register)")

    exit_code = 0
    for zip_path in args.zips:
        print(f"\n== {zip_path} ==")
        try:
            result = import_zip(zip_path, config)
        except (ValueError, OSError) as exc:
            print(f"  ERROR: {exc}", file=sys.stderr)
            exit_code = 1
            continue
        print(result.summary())
        if not result.ok:
            exit_code = 1
    if exit_code == 0:
        print("\nDone. Refresh the symbol/footprint chooser in KiCad to see the parts.")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

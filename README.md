# KiCad Part Importer

KiCad makes importing downloaded parts painful: you get a zip with a symbol, a
footprint, and a 3D model, and you have to manually merge each one into the
right library, fix the 3D model path, set the symbol's footprint link, and
register everything in the library tables. This tool does all of that in one
step.

**Workflow:**

1. Download a part zip from the internet (SnapEDA, Ultra Librarian, Component
   Search Engine / SamacSys, Mouser, etc.) containing a symbol, footprint and
   3D model.
2. Drag the zip onto the tool window (or pass it on the command line).
3. The tool unzips it, copies the assets into one custom library, and links the
   symbol → footprint → 3D model automatically.
4. In KiCad, refresh the Symbol or Footprint chooser — the part is there.

## What it does under the hood

- **Symbols** (`.kicad_sym`) are merged into a single `CustomParts.kicad_sym`.
  Re-importing a part replaces it instead of duplicating.
- **Footprints** (`.kicad_mod`) are copied into `CustomParts.pretty/`.
- **3D models** (`.step` / `.stp` / `.wrl`) are copied into
  `CustomParts.3dshapes/`, and each footprint's `(model ...)` path is rewritten
  to point at the copied file (absolute path → works with zero KiCad config).
- Each imported **symbol's `Footprint` property** is set to
  `CustomParts:<footprint>` so the symbol-to-footprint link is automatic.
- The library is **registered** in KiCad's global `sym-lib-table` and
  `fp-lib-table` so it shows up in the choosers without per-project setup.

By default the custom library lives in `~/Documents/KiCad/CustomParts/` and the
KiCad config dir is auto-detected (Windows `%APPDATA%\kicad`, macOS
`~/Library/Preferences/kicad`, Linux `~/.config/kicad`).

## Install

```bash
pip install -e .
# optional: native drag-and-drop in the GUI
pip install -e ".[dnd]"
```

Python 3.8+ only; the core importer has no third-party dependencies.

## Usage

### GUI (drag-and-drop)

```bash
kicad-import            # no args → opens the GUI
# or
kicad-import --gui
# or
python -m kicad_part_importer
```

Drop a `.zip` onto the window, or click **Choose zip file...**. Native
drag-and-drop needs the optional `tkinterdnd2` package; the button works
without it.

### Command line

```bash
kicad-import part1.zip part2.zip
kicad-import part.zip --library MyParts
kicad-import part.zip --library-root "D:/KiCadLibs/MyParts"
kicad-import part.zip --kicad-config "%APPDATA%/kicad/8.0"
```

| Option | Meaning |
| --- | --- |
| `--library`, `-l` | Custom library name (default `CustomParts`) |
| `--library-root` | Where to store the library (default `~/Documents/KiCad/<library>`) |
| `--kicad-config` | KiCad config dir holding the lib tables (auto-detected) |
| `--gui` | Force the GUI |

After importing, in KiCad use **Symbol Editor / chooser → refresh** (or restart
KiCad) to see the new parts.

## Notes & limitations

- Handles the modern KiCad 6/7/8 formats: `.kicad_sym` and `.kicad_mod`. If a
  zip only contains legacy `.lib` / `.mod` files, the tool warns you to convert
  them first with `kicad-cli sym upgrade`.
- 3D model paths are written as absolute paths to the copied file. This "just
  works" but isn't portable if you later move the library folder — re-import or
  fix the paths if you relocate it.
- Zip extraction is guarded against path-traversal ("Zip Slip").

## Development

```bash
pip install -e ".[dev]"
pytest
```

The codebase is small and layered:

| Module | Responsibility |
| --- | --- |
| `sexpr.py` | Round-trip-safe S-expression parser/serializer |
| `symbols.py` | Load/merge `.kicad_sym`, set the footprint link |
| `footprints.py` | Relink the `(model ...)` path in `.kicad_mod` |
| `libtable.py` | Register the library in `sym-/fp-lib-table` |
| `config.py` | Locate KiCad config and the custom library |
| `importer.py` | Orchestrate the whole zip → library flow |
| `cli.py` / `gui.py` | Entry points |
```

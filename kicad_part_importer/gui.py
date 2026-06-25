"""Drag-and-drop GUI for importing part zips.

Native drag-and-drop requires the optional ``tkinterdnd2`` package.  If it is
installed, you can drop a ``.zip`` straight onto the window.  If not, the
window still works through the "Choose zip file..." button - so the tool is
usable on a bare Python install too.

This module imports ``tkinter`` lazily inside :func:`run_gui` so that the rest
of the package (and the CLI) works in headless environments without Tk.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import List, Optional

from .config import build_config
from .importer import import_zip


def run_gui(
    library_name: str = "CustomParts",
    library_root: Optional[Path] = None,
    kicad_config_dir: Optional[Path] = None,
) -> int:
    try:
        import tkinter as tk
        from tkinter import filedialog, scrolledtext
    except Exception as exc:  # pragma: no cover - depends on platform
        print(f"GUI unavailable (tkinter not installed): {exc}")
        print("Use the command line instead: kicad-import part.zip")
        return 1

    # Optional native drag-and-drop support.
    dnd_files = None
    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD

        root = TkinterDnD.Tk()
        dnd_files = DND_FILES
    except Exception:  # pragma: no cover - optional dependency
        root = tk.Tk()

    config = build_config(
        library_name=library_name,
        library_root=library_root,
        kicad_config_dir=kicad_config_dir,
    )

    root.title("KiCad Part Importer")
    root.geometry("640x460")

    drop = tk.Label(
        root,
        text="Drop a part .zip here\n(or use the button below)",
        relief="ridge",
        borderwidth=2,
        font=("Segoe UI", 13),
        height=5,
    )
    drop.pack(fill="x", padx=12, pady=(12, 6))

    info = tk.Label(
        root,
        text=f"Library: {config.library_name}   →   {config.library_root}",
        anchor="w",
        fg="#444",
    )
    info.pack(fill="x", padx=12)

    log = scrolledtext.ScrolledText(root, height=16, font=("Consolas", 10))
    log.pack(fill="both", expand=True, padx=12, pady=8)

    def write(msg: str) -> None:
        log.insert("end", msg + "\n")
        log.see("end")
        root.update_idletasks()

    busy = {"running": False}

    def do_import(paths: List[Path]) -> None:
        if busy["running"]:
            return
        busy["running"] = True

        def worker() -> None:
            for p in paths:
                write(f"\n== {p.name} ==")
                try:
                    result = import_zip(p, config)
                    write(result.summary())
                except Exception as exc:  # surface any failure to the user
                    write(f"  ERROR: {exc}")
            write("\nDone. Refresh the chooser in KiCad to see the part(s).")
            busy["running"] = False

        threading.Thread(target=worker, daemon=True).start()

    def on_button() -> None:
        files = filedialog.askopenfilenames(
            title="Choose part zip(s)", filetypes=[("Zip archives", "*.zip"), ("All", "*.*")]
        )
        if files:
            do_import([Path(f) for f in files])

    def on_drop(event) -> None:
        do_import([Path(p) for p in _split_dnd(event.data)])

    button = tk.Button(root, text="Choose zip file...", command=on_button)
    button.pack(pady=(0, 12))

    if dnd_files is not None:
        drop.drop_target_register(dnd_files)
        drop.dnd_bind("<<Drop>>", on_drop)
    else:
        write(
            "Tip: install 'tkinterdnd2' (pip install tkinterdnd2) to enable "
            "drag-and-drop. The button works either way."
        )

    if config.kicad_config_dir is None:
        write(
            "Warning: KiCad config dir not found. Imports still work but you "
            "may need to add the library via Preferences > Manage Libraries."
        )

    root.mainloop()
    return 0


def _split_dnd(data: str) -> List[str]:
    """Parse the brace-wrapped, space-separated paths Tk DnD hands us."""
    paths: List[str] = []
    token = ""
    in_brace = False
    for ch in data:
        if ch == "{":
            in_brace = True
            token = ""
        elif ch == "}":
            in_brace = False
            paths.append(token)
            token = ""
        elif ch == " " and not in_brace:
            if token:
                paths.append(token)
                token = ""
        else:
            token += ch
    if token:
        paths.append(token)
    return [p for p in paths if p.lower().endswith(".zip") or Path(p).exists()]

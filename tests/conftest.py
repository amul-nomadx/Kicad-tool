import zipfile
from pathlib import Path

import pytest

SYMBOL_LIB = """\
(kicad_symbol_lib
  (version 20211014)
  (generator "snapeda")
  (symbol "ACME_WIDGET"
    (property "Reference" "U" (at 0 0 0))
    (property "Value" "ACME_WIDGET" (at 0 0 0))
    (property "Footprint" "" (at 0 0 0))
    (property "Datasheet" "~" (at 0 0 0))
  )
)
"""

FOOTPRINT = """\
(footprint "ACME_WIDGET-SOIC8" (layer "F.Cu")
  (descr "ACME widget SOIC-8")
  (pad "1" smd rect (at -1 0) (size 0.6 1.5) (layers "F.Cu" "F.Paste" "F.Mask"))
  (pad "2" smd rect (at 1 0) (size 0.6 1.5) (layers "F.Cu" "F.Paste" "F.Mask"))
  (model "ACME_WIDGET-SOIC8.step"
    (offset (xyz 0 0 0))
    (scale (xyz 1 1 1))
    (rotate (xyz 0 0 0))
  )
)
"""

MODEL_BYTES = b"ISO-10303-21;\nHEADER;\n/* dummy STEP */\nENDSEC;\nEND-ISO-10303-21;\n"


@pytest.fixture
def vendor_zip(tmp_path: Path) -> Path:
    """A SnapEDA-style zip: nested folders, symbol + footprint + 3D model."""
    staging = tmp_path / "staging"
    (staging / "KiCad").mkdir(parents=True)
    (staging / "KiCad" / "ACME_WIDGET.kicad_sym").write_text(SYMBOL_LIB)
    pretty = staging / "KiCad" / "ACME_WIDGET.pretty"
    pretty.mkdir()
    (pretty / "ACME_WIDGET-SOIC8.kicad_mod").write_text(FOOTPRINT)
    (staging / "3D").mkdir()
    (staging / "3D" / "ACME_WIDGET-SOIC8.step").write_bytes(MODEL_BYTES)

    zip_path = tmp_path / "acme_widget.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for f in staging.rglob("*"):
            if f.is_file():
                zf.write(f, f.relative_to(staging))
    return zip_path

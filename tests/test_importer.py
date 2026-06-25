from pathlib import Path

from kicad_part_importer import sexpr, symbols
from kicad_part_importer.config import build_config
from kicad_part_importer.importer import import_zip


def _make_config(tmp_path: Path):
    return build_config(
        library_name="CustomParts",
        library_root=tmp_path / "lib",
        kicad_config_dir=tmp_path / "kicad",
    )


def test_full_import_creates_linked_library(vendor_zip, tmp_path):
    config = _make_config(tmp_path)
    result = import_zip(vendor_zip, config)

    assert result.ok
    assert result.symbols_added == ["ACME_WIDGET"]
    assert result.footprints_added == ["ACME_WIDGET-SOIC8"]
    assert result.models_added == ["ACME_WIDGET-SOIC8.step"]

    # files landed in the right places
    assert config.symbol_lib_path.exists()
    assert (config.footprint_dir / "ACME_WIDGET-SOIC8.kicad_mod").exists()
    assert (config.model_dir / "ACME_WIDGET-SOIC8.step").exists()


def test_symbol_footprint_property_is_linked(vendor_zip, tmp_path):
    config = _make_config(tmp_path)
    import_zip(vendor_zip, config)

    lib = symbols.load_or_create_library(config.symbol_lib_path)
    sym = next(symbols.iter_symbols(lib))
    fp_prop = None
    for prop in sym.children("property"):
        args = prop.atom_args()
        if args and args[0].value == "Footprint":
            fp_prop = args[1].value
    assert fp_prop == "CustomParts:ACME_WIDGET-SOIC8"


def test_footprint_model_path_relinked_to_copied_file(vendor_zip, tmp_path):
    config = _make_config(tmp_path)
    import_zip(vendor_zip, config)

    fp = sexpr.loads(
        (config.footprint_dir / "ACME_WIDGET-SOIC8.kicad_mod").read_text()
    )
    model = fp.first("model")
    model_path = model.atom_args()[0].value
    expected = (config.model_dir / "ACME_WIDGET-SOIC8.step").resolve().as_posix()
    assert model_path == expected
    assert Path(model_path).exists()


def test_libraries_registered_in_tables(vendor_zip, tmp_path):
    config = _make_config(tmp_path)
    result = import_zip(vendor_zip, config)

    assert "sym-lib-table" in result.tables_updated
    assert "fp-lib-table" in result.tables_updated

    sym_table = sexpr.loads(config.sym_lib_table_path.read_text())
    names = [
        e.first("name").atom_args()[0].value for e in sym_table.children("lib")
    ]
    assert "CustomParts" in names

    fp_table = sexpr.loads(config.fp_lib_table_path.read_text())
    uri = next(fp_table.children("lib")).first("uri").atom_args()[0].value
    assert uri == config.footprint_dir.resolve().as_posix()


def test_reimport_replaces_symbol_not_duplicate(vendor_zip, tmp_path):
    config = _make_config(tmp_path)
    import_zip(vendor_zip, config)
    import_zip(vendor_zip, config)  # second time

    lib = symbols.load_or_create_library(config.symbol_lib_path)
    names = [symbols.symbol_name(s) for s in symbols.iter_symbols(lib)]
    assert names.count("ACME_WIDGET") == 1

    # table should not duplicate either
    sym_table = sexpr.loads(config.sym_lib_table_path.read_text())
    libs = [
        e.first("name").atom_args()[0].value for e in sym_table.children("lib")
    ]
    assert libs.count("CustomParts") == 1


def test_invalid_zip_raises(tmp_path):
    import pytest

    bogus = tmp_path / "not_a_zip.zip"
    bogus.write_text("nope")
    config = _make_config(tmp_path)
    with pytest.raises(ValueError):
        import_zip(bogus, config)

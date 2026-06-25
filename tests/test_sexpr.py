from kicad_part_importer import sexpr
from kicad_part_importer.sexpr import Atom, SExpr


def test_roundtrip_preserves_structure():
    text = '(symbol "Device:R" (property "Value" "10k") (pin yes))'
    tree = sexpr.loads(text)
    assert tree.tag == "symbol"
    out = sexpr.loads(sexpr.dumps(tree))
    # re-parse should be structurally identical
    assert sexpr.dumps(out) == sexpr.dumps(tree)


def test_quoted_vs_bare_distinction():
    tree = sexpr.loads('(a yes "yes")')
    args = tree.atom_args()
    assert args[0].value == "yes" and args[0].quoted is False
    assert args[1].value == "yes" and args[1].quoted is True
    dumped = sexpr.dumps(tree)
    assert "yes" in dumped and '"yes"' in dumped


def test_escapes_in_strings():
    tree = sexpr.loads(r'(descr "a \"quote\" and \\ slash")')
    val = tree.atom_args()[0].value
    assert val == 'a "quote" and \\ slash'
    reparsed = sexpr.loads(sexpr.dumps(tree))
    assert reparsed.atom_args()[0].value == val


def test_children_and_first():
    tree = sexpr.loads("(lib (name a) (name b) (uri u))")
    names = [c.atom_args()[0].value for c in tree.children("name")]
    assert names == ["a", "b"]
    assert tree.first("uri").atom_args()[0].value == "u"


def test_unbalanced_raises():
    import pytest

    with pytest.raises(ValueError):
        sexpr.loads("(a (b)")

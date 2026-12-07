import pytest
from haps.gui.formulas import evaluate_formula


def test_ok():
    assert evaluate_formula("sqrt(a)*2 + b**2", {"a": 9, "b": 3}) == pytest.approx(15)


@pytest.mark.parametrize("bad", ["__import__('os')", "a.__class__", "open('x')", "[1]", "lambda: 1"])
def test_rejects_code(bad):
    with pytest.raises(Exception):
        evaluate_formula(bad, {"a": 1})

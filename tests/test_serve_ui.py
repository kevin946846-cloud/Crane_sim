"""tools/serve_ui.py: request checks (no simulation)."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("serve_ui", Path(__file__).resolve().parents[1] / "tools" / "serve_ui.py")
su = importlib.util.module_from_spec(spec)
spec.loader.exec_module(su)


def test_validate():
    assert su.validate({"policies": ["P2", "P1", "X"], "load": 0.9, "seed": 3}) == (["P1", "P2"], 0.9, 3)
    for bad in ({"policies": [], "load": 0.9, "seed": 1}, {"policies": ["P1", "P1S", "P2"], "load": 0.9, "seed": 1},
                {"policies": ["P1"], "load": 1.2, "seed": 1}, {"policies": ["P1"], "load": 0.9, "seed": 0},
                {"policies": ["P3"], "load": 0.9, "seed": 1}):
        with pytest.raises(su.BadRequest):
            su.validate(bad)


def test_clean_nan():
    assert su.clean({"a": float("nan"), "b": [1.0, float("inf")]}) == {"a": None, "b": [1.0, None]}

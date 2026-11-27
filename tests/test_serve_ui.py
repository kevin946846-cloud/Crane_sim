"""tools/serve_ui.py: request checks and run keys (no simulation)."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("serve_ui", Path(__file__).resolve().parents[1] / "tools" / "serve_ui.py")
su = importlib.util.module_from_spec(spec)
spec.loader.exec_module(su)


def test_validate_and_cap():
    pols, loads, seeds, opts = su.validate({"policies": ["P4", "P1", "X"], "loads": [0.9], "seeds": "1-3"})
    assert pols == ["P1", "P4"] and loads == [0.9]
    assert opts == {"horizon": 60.0, "go_rh_scale": 1.0, "sea_scale": 1.0, "mean_model": False}
    with pytest.raises(su.BadRequest):
        su.validate({"policies": ["P1"], "loads": [0.9], "seeds": "1-31"})
    with pytest.raises(su.BadRequest):
        su.validate({"policies": [], "loads": [0.9], "seeds": "1"})
    with pytest.raises(su.BadRequest):
        su.validate({"policies": ["P1"], "loads": [2.0], "seeds": "1"})


def test_seeds_and_keys():
    assert su.parse_seeds("1-3,5") == [1, 2, 3, 5]
    assert su.seeds_spec([1, 2, 3, 5, 7, 8]) == "1-3,5,7-8"
    base = {"horizon": 60.0, "go_rh_scale": 1.0, "sea_scale": 1.0, "mean_model": False}
    assert su.run_key("P4", 2, 1.0, base) == "P4_s2_L1.0_d60"
    o = dict(base, horizon=90.0, mean_model=True, sea_scale=1.25, go_rh_scale=1.4)
    assert su.run_key("P1", 1, 0.9, o) == "P1_s1_L0.9_d60_hor90_mean_sea1.25_gorh1.4"


def test_clean_nan():
    assert su.clean({"a": float("nan"), "b": [1.0, float("inf")]}) == {"a": None, "b": [1.0, None]}

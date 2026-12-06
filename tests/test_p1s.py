"""P1S (rule + sharing): runs to the end, keeps the safety distance, and really shares relocations."""
from tarm.generators import generate
from tarm.metrics import flat, summarize
from tarm.policies import POLICIES
from tarm.sim import simulate


def test_p1s_runs_and_shares():
    sim = simulate(generate(2, 0.9, bg_due_min=60), POLICIES["P1S"]())
    f = flat(summarize(sim))
    assert f["complete"]
    assert f["min_gap"] >= 3 - 1e-9
    assert f["rh_by_sea"] > 0 and f["ldrh_by_land"] > 0

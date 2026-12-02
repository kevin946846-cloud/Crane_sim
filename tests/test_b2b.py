"""v6 bay-to-bay pre-moves (tarm.sim.yard, b2b=True)."""
import json

import pytest

from tarm.generators.scenario import generate
from tarm.metrics import summarize
from tarm.policies import POLICIES
from tarm.sim import simulate


def small(seed=3, load=0.9, b2b=True, **kw):
    return generate(seed, load, warmup_h=1.0, measure_h=6.0, tail_h=1.0, yard={"b2b": b2b}, **kw)


def test_off_is_v5():
    """b2b=False gives the v5 run, task by task."""
    a = simulate(generate(3, 0.9, warmup_h=1.0, measure_h=6.0, tail_h=1.0, yard=True), POLICIES["P3"]())
    b = simulate(small(b2b=False), POLICIES["P3"]())
    assert {i: (t.crane, t.pick_start, t.end) for i, t in a.tasks.items()} == \
           {i: (t.crane, t.pick_start, t.end) for i, t in b.tasks.items()}


@pytest.mark.parametrize("name", ["P1", "P3", "P2L", "P2", "P4L", "P4"])
def test_policies_finish_with_premoves(name):
    sim = simulate(small(), POLICIES[name]())
    assert not sim.deadlock and sim.n_done == len(sim.tasks)
    assert sim.min_gap >= sim.p.delta - 1e-9
    y, T = sim.yard, sim.tasks
    assert all(len(v) <= y.tiers for v in y.stacks.values())
    assert all(n == 0 for n in y.frozen.values())
    assert y.b2b_ids, "no pre-move created"
    for i in y.b2b_ids:
        m = T[i]
        own = T[m.b2b_owner]
        assert own.end is not None and m.end is not None
        if m.b2b_skipped:
            assert m.crane is None and m.pick_start is None and not m.b2b_locked
        else:
            assert m.crane is not None and m.end <= own.pick_start + 1e-9
            if m.l1 == m.b2b_from:          # moved from where it was created: it came closer to its exchange
                assert abs(m.l2 - own.l2) < abs(m.l1 - own.l2)
    json.dumps(summarize(sim), default=float)


def test_no_gate_out_premove_without_lead_time_for_p1():
    """P1 learns of a truck at block arrival: its pre-moves are always dropped (too late)."""
    sim = simulate(small(), POLICIES["P1"]())
    T = sim.tasks
    go = [T[i] for i in sim.yard.b2b_ids if T[T[i].b2b_owner].kind == "GO"]
    assert go and all(m.b2b_skipped or m.b2b_locked for m in go)


def test_premoves_counted_apart_from_rehandles():
    sim = simulate(small(), POLICIES["P4"]())
    m = summarize(sim)
    T = sim.tasks
    n_rh = sum(1 for t in T.values() if t.kind == "R" and t.truck_id is not None and not getattr(t, "b2b", False)
               and sim.window[0] <= sim.trucks[t.truck_id].arrival < sim.window[1])
    assert m["rehandles"]["n"] == n_rh

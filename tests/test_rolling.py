"""Rolling-horizon policies P2 and P4: everything done, safety, precedences, information timing,
seaside order, the seaside crane may help with rehandles, planner records."""
import pytest

from tarm.generators import generate
from tarm.geometry import Params, SEA, LAND
from tarm.metrics import summarize
from tarm.policies import P2, P4
from tarm.sim import simulate

P = Params()
EPS = 1e-6


@pytest.fixture(scope="module")
def runs():
    sc = generate(4, 0.9, warmup_h=1, measure_h=5, tail_h=0.5)
    return sc, {"P2": simulate(sc, P2(time_limit_s=3.0), log_every=5), "P4": simulate(sc, P4(time_limit_s=3.0), log_every=5)}


def test_complete_safe_and_planned(runs):
    sc, sims = runs
    for name, sim in sims.items():
        assert sim.n_done == len(sim.tasks) and not sim.deadlock
        assert sim.min_gap >= P.delta - EPS
        assert all(x2 - x1 >= P.delta - EPS for _, x1, x2, *_ in sim.log)
        m = summarize(sim)
        assert m["planner"]["solved"] > 0 and m["planner"]["fallbacks"] == 0


def test_rules_hold(runs):
    sc, sims = runs
    for name, sim in sims.items():
        T = sim.tasks
        for tk in T.values():
            assert tk.pick_start >= tk.release - EPS
            assert all(T[q].end <= tk.pick_start + EPS for q in tk.preds)
            assert tk.crane in tk.cranes
            if tk.kind == "R" and tk.truck_id is not None:
                tr = sim.trucks[tk.truck_id]
                assert tk.dispatch >= (tr.arrival if name == "P2" else tr.gate_in) - EPS
            if tk.kind in ("GI", "GO", "BG"):
                assert tk.crane == tk.cranes[0]
        starts = [T[i].pick_start for i in sim.sea_order]
        assert starts == sorted(starts)
        for v in (SEA, LAND):
            iv = sorted((t.dispatch, t.end) for t in T.values() if t.crane == v)
            assert all(a[1] <= b[0] + EPS for a, b in zip(iv, iv[1:]))


def test_seaside_crane_helps_with_rehandles(runs):
    sc, sims = runs
    assert any(summarize(sim)["rehandles"]["by_sea_yc"] > 0 for sim in sims.values())


def test_land_only_variants_never_use_the_seaside_crane_for_rehandles():
    from tarm.policies import P2L, P4L
    sc = generate(4, 0.9, warmup_h=1, measure_h=3, tail_h=0.5)
    for pol in (P2L, P4L):
        sim = simulate(sc, pol(time_limit_s=3.0))
        assert sim.n_done == len(sim.tasks)
        assert all(t.crane == LAND for t in sim.tasks.values() if t.kind == "R" and t.truck_id is not None)
        assert all(t.crane == SEA for t in sim.tasks.values() if t.kind == "R" and t.sea_id is not None)


def test_landside_crane_helps_with_loading_rehandles():
    """P4 may give rehandles on top of loading boxes to the landside crane; they end before the LD pick."""
    from tarm.policies import P4
    sc = generate(4, 0.9, warmup_h=1, measure_h=8, tail_h=0.5, ld_rh_scale=3.0)
    sim = simulate(sc, P4(time_limit_s=3.0))
    T = sim.tasks
    ldrh = [t for t in T.values() if t.kind == "R" and t.sea_id is not None]
    assert ldrh and sim.n_done == len(T)
    assert all(t.end <= T[t.sea_id].pick_start + EPS for t in ldrh)
    assert any(t.crane == LAND for t in ldrh)


def test_lis_len():
    from tarm.policies.rolling import lis_len
    assert lis_len([]) == 0 and lis_len([0, 1, 2]) == 3 and lis_len([2, 1, 0]) == 1 and lis_len([1, 0, 2, 3]) == 3


def test_stability_recorded(runs):
    sc, sims = runs
    st = summarize(sims["P4"])["planner"]["stability"]
    assert st["plans"] > 0 and st["start_dev_n"] > 0
    assert 0.0 <= st["rh_switch_share"] <= 1.0 and 0.0 <= st["reorder_share"] <= 1.0


def test_v4_execution_and_replan_options():
    """time mode: a task in the latest plan is not started before its planned start; event-only and
    period-only replanning run to the end safely."""
    import math
    sc = generate(4, 0.9, warmup_h=1, measure_h=3, tail_h=0.5)
    for kw in ({"exec_mode": "time"}, {"period_s": math.inf}, {"replan_events": False, "period_s": 600.0}):
        sim = simulate(sc, P4(time_limit_s=3.0, **kw))
        assert sim.n_done == len(sim.tasks) and not sim.deadlock and sim.min_gap >= P.delta - EPS
    seq = summarize(simulate(sc, P4(time_limit_s=3.0)))["planner"]["stability"]
    tim = summarize(simulate(sc, P4(time_limit_s=3.0, exec_mode="time")))["planner"]["stability"]
    assert tim["start_dev_mean_s"] >= seq["start_dev_mean_s"] - 1.0
    with pytest.raises(ValueError):
        P4(exec_mode="clock")


def test_v4_horizon_and_task_cap_recorded():
    """Look-ahead and task cap are options; plans record whether trucks were cut by the cap or the horizon."""
    sc = generate(4, 0.9, warmup_h=1, measure_h=3, tail_h=0.5)
    tight = summarize(simulate(sc, P4(max_tasks=6)))["planner"]["window"]
    short = summarize(simulate(sc, P4(horizon_s=15 * 60.0)))["planner"]["window"]
    assert tight["cap_share"] > 0 and tight["tasks_mean"] <= 6 + 12     # seaside tasks are never cut
    assert short["overflow_share"] > 0 and short["cap_share"] < tight["cap_share"]
    assert short["sea_mean"] <= tight["sea_mean"] + 1e-9

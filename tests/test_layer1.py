"""Layer-1 seaside plan: feasible for the seaside crane, never worse than EDD, QC order of a call kept, cached."""
import pytest

from tarm.generators import generate
from tarm.geometry import Params, make_task
from tarm.plan.layer1 import sea_plan_edd, sea_plan_mpetd, _lead

P = Params()


@pytest.fixture(scope="module")
def plans():
    sc = generate(3, 0.9, warmup_h=1, measure_h=20, tail_h=1)
    st = []
    return sc, sea_plan_mpetd(sc, stats=st), sea_plan_edd(sc), st


def test_plan_is_feasible_for_one_crane(plans):
    sc, pm, _, _ = plans
    geo = {s.id: make_task(s.id, s.kind, s.bay, P) for s in sc.sea_tasks}
    start = {i: pm[i][0] - _lead(geo[i], P) for i in pm}
    order = sorted(pm, key=lambda i: start[i])
    pos, free = sc.crane_start["1"], 0.0
    for i in order:
        s = next(x for x in sc.sea_tasks if x.id == i)
        assert start[i] >= s.a - _lead(geo[i], P) - 1e-6                 # never before the nominal time
        assert start[i] >= free + abs(pos - geo[i].l1) * P.t_hat - 1e-6  # crane free and there
        if s.kind == "DS":                                              # buffer moves with the AGV
            assert pm[i][1] - pm[i][0] == pytest.approx(s.b - s.a)
        else:                                                           # LD keeps its QC deadline
            assert pm[i][1] == pytest.approx(s.b)
        assert pm[i][2] - pm[i][0] == pytest.approx(s.agv_arrival - s.a)  # same AGV noise as the generator
        free, pos = start[i] + geo[i].h(P), geo[i].l2


def test_not_worse_than_edd_and_call_order_kept(plans):
    sc, pm, pe, st = plans
    assert all(x["obj"] <= x["obj_edd"] + 1e-6 for x in st)
    assert sum(pm[s.id][0] - s.a for s in sc.sea_tasks) <= sum(pe[s.id][0] - s.a for s in sc.sea_tasks) + 1e-6
    by_call = {}
    for s in sorted(sc.sea_tasks, key=lambda x: x.a):
        by_call.setdefault(s.call_id, []).append(pm[s.id][0])
    assert all(v == sorted(v) for v in by_call.values())


def test_cached_across_loads():
    a = sea_plan_mpetd(generate(5, 0.75, warmup_h=1, measure_h=8, tail_h=1))
    b = sea_plan_mpetd(generate(5, 1.0, warmup_h=1, measure_h=8, tail_h=1))
    assert a is b

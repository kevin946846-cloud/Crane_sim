"""Simulator tests: safety distance, precedence and release rules, one task per crane, reproducibility."""
import pytest

from tarm.generators import generate
from tarm.generators.scenario import Scenario, SeaTask, Truck, TruckJob
from tarm.geometry import Params, SEA, LAND
from tarm.metrics import summarize
from tarm.policies import P1, P3
from tarm.sim import simulate

P = Params()
EPS = 1e-6


def short(seed, load):
    return generate(seed, load, warmup_h=1, measure_h=14, tail_h=1)


@pytest.fixture(scope="module")
def runs():
    sc = short(2, 1.5)
    return sc, {name: simulate(sc, pol(), log_every=5) for name, pol in (("P1", P1), ("P3", P3))}


def test_all_done_and_safety(runs):
    sc, sims = runs
    for sim in sims.values():
        assert sim.n_done == len(sim.tasks) and not sim.deadlock
        assert sim.min_gap >= P.delta - EPS
        for _, x1, x2, *_ in sim.log:
            assert x2 - x1 >= P.delta - EPS
            assert P.reach(SEA)[0] - EPS <= x1 <= P.reach(SEA)[1] + EPS
            assert P.reach(LAND)[0] - EPS <= x2 <= P.reach(LAND)[1] + EPS


def test_release_precedence_and_information(runs):
    sc, sims = runs
    for name, sim in sims.items():
        T = sim.tasks
        for tk in T.values():
            assert tk.dispatch <= tk.pick_start <= tk.drop_start <= tk.end
            assert tk.pick_start >= tk.release - EPS
            assert all(T[q].end <= tk.pick_start + EPS for q in tk.preds)
            assert tk.crane in tk.cranes
            if tk.kind == "DS":
                assert tk.pick_start >= tk.agv_arrival - EPS
            if tk.kind == "LD":
                assert tk.drop_start >= tk.agv_arrival - EPS
            if tk.kind in ("GI", "GO"):
                assert tk.pick_start >= sim.trucks[tk.truck_id].arrival - EPS
            if tk.kind == "R" and tk.truck_id is None:
                assert tk.crane == SEA                        # loading rehandles: seaside YC in the real-time rules
            elif tk.kind == "R":
                assert tk.crane == LAND                       # real-time rules: the seaside YC never helps
                tr = sim.trucks[tk.truck_id]
                assert tk.dispatch >= (tr.arrival if name == "P1" else tr.gate_in) - EPS
        starts = [T[i].pick_start for i in sim.sea_order]
        assert starts == sorted(starts)                        # fixed seaside order
        assert all(T[i].crane == SEA for i in sim.sea_order)


def test_one_task_at_a_time(runs):
    sc, sims = runs
    for sim in sims.values():
        for v in (SEA, LAND):
            iv = sorted((t.dispatch, t.end) for t in sim.tasks.values() if t.crane == v)
            assert all(a[1] <= b[0] + EPS for a, b in zip(iv, iv[1:]))


def test_pre_rehandles_only_in_case_2():
    sc = short(2, 0.75)                      # light load: the landside crane has idle time for pre-rehandles
    m1, m3 = summarize(simulate(sc, P1())), summarize(simulate(sc, P3()))
    assert m1["rehandles"]["before_arrival"] == 0
    assert m3["rehandles"]["before_arrival"] > 0
    assert m1["trucks"]["n"] == m3["trucks"]["n"] > 0


def test_reproducible_and_common_random_numbers():
    sc = short(5, 1.0)
    a, b = simulate(sc, P1()), simulate(sc, P1())
    assert summarize(a) == summarize(b)
    c = simulate(sc, P3())
    assert all(a.tasks[i].lam1 == c.tasks[i].lam1 and a.tasks[i].lam2 == c.tasks[i].lam2 for i in a.tasks)


def test_seaside_crane_waits_for_handling_landside_crane():
    """DS to bay 20 while the landside crane picks a GO box at bay 18: the seaside crane stops 3 bays short,
    waits until the pick is over, then pushes the landside crane away (seaside priority)."""
    g, d = 18, 20
    sea = [SeaTask("S1", "DS", d, "C1", 0.0, 0.0, 600.0, 0.0)]
    trucks = [Truck("T1", 0.0, 0.0, 0.0, 0.0, [TruckJob("T1-1", "GO", g, [])])]
    sc = Scenario(0, 1.0, 3600.0, 0.0, 0, 0, sea, trucks, {"1": 2.0, "2": 39.0}, 3600.0)
    sim = simulate(sc, P1(), sigma=0.0, sea_plan="nominal", log_every=1)
    ds, go = sim.tasks["S1"], sim.tasks["T1-1"]
    hb, ha = P.handling["block"], P.handling["agv"]
    assert go.pick_start == pytest.approx((39 - g) * P.t_hat, abs=2)          # landside crane not held up
    pick_end = go.pick_start + hb[0]
    assert ds.pick_start == pytest.approx(2 * P.t_hat, abs=2)
    assert ds.pick_start + ha[0] + d * P.t_hat < pick_end - 10                  # it would have been early
    assert ds.drop_start >= pick_end - EPS
    assert ds.drop_start == pytest.approx(pick_end + (d - g + P.delta) * P.t_hat, abs=3)   # (g-3) -> d after it
    assert ds.t_wait >= 20
    assert sim.min_gap >= P.delta - EPS
    blocked = [x1 for t, x1, x2, *_ in sim.log if go.pick_start + 5 < t < pick_end - 1]
    assert blocked and max(blocked) <= g - P.delta + EPS


def test_starved_landside_crane_gets_right_of_way():
    """A GI box for bay 1 needs the seaside crane at -2 or below. With seaside work back to back the
    landside crane would wait for the whole burst; anti-starvation lets it in after age_s."""
    sea = [SeaTask(f"S{i}", "DS" if i % 2 else "LD", 6, "C1", 0.0, 30.0 + 150.0 * i, 630.0 + 150.0 * i,
                   30.0 + 150.0 * i) for i in range(40)]
    trucks = [Truck("T1", 0.0, 0.0, 60.0, 60.0, [TruckJob("T1-1", "GI", 1, [])])]
    sc = Scenario(0, 1.0, 4 * 3600.0, 0.0, 0, 0, sea, trucks, {"1": 2.0, "2": 39.0}, 4 * 3600.0)
    sim = simulate(sc, P1(), sigma=0.0, age_s=180.0)
    gi = sim.tasks["T1-1"]
    last_sea = max(sim.tasks[i].end for i in sim.sea_order)
    assert sim.n_aged >= 1
    assert gi.end < last_sea - 1800                                               # not after the burst
    assert sim.min_gap >= P.delta - EPS


def test_handling_noise_has_mean_one():
    sc = short(9, 1.0)
    sim = simulate(sc, P1())
    f = [t.lam1 / t.lam1_plan for t in sim.tasks.values()] + [t.lam2 / t.lam2_plan for t in sim.tasks.values()]
    assert sum(f) / len(f) == pytest.approx(1.0, abs=0.04)


def test_background_work_by_own_crane_and_never_before_overdue_rule(runs):
    sc, sims = runs
    for sim in sims.values():
        bg = [t for t in sim.tasks.values() if t.kind == "BG"]
        assert bg and all(t.end is not None and t.crane == t.cranes[0] for t in bg)
        # landside: a truck task is never dispatched while an older background task is overdue
        land_bg = sorted((t for t in bg if t.crane == LAND), key=lambda t: t.release)
        for tk in sim.tasks.values():
            if tk.crane == LAND and tk.kind in ("GI", "GO", "R"):
                overdue = [g for g in land_bg if g.b < tk.dispatch - 1 and g.dispatch > tk.dispatch]
                assert not overdue, (tk.id, overdue[0].id)


# ---------------------------------------------------------------- QC feedback (2026-11-13)
def test_qc_late_moves_later_lifts_of_the_same_qc_only():
    from tarm.sim.engine import Simulator
    from tarm.policies import P1
    sc = generate(3, 0.9, warmup_h=1, measure_h=6, tail_h=1)
    sim = Simulator(sc, P1())
    by_qc = {}
    for t in sim.tasks.values():
        if t.qc:
            by_qc.setdefault(t.qc, []).append(t)
    q, lifts = max(by_qc.items(), key=lambda kv: len(kv[1]))
    lifts.sort(key=lambda t: t.qc_time)
    first, later = lifts[0], lifts[1:]
    other = next(t for qq, ts in by_qc.items() if qq != q for t in ts)
    before = {t.id: (t.qc_time, t.a, t.b, t.agv_arrival) for t in sim.tasks.values() if t.qc}
    sim._qc_late(first, 100.0)
    for t in later:
        assert t.qc_time == pytest.approx(before[t.id][0] + 100)
        if before[t.id][3] > sim.t:
            assert (t.a, t.b, t.agv_arrival) == pytest.approx(tuple(x + 100 for x in before[t.id][1:]))
    assert first.qc_time == before[first.id][0]
    assert (other.qc_time, other.a) == before[other.id][:2]
    assert sim.qc_stops == [(0.0, q, 100.0, first.id, first.kind)]
    a = [sim.tasks[i].a for i in sim.sea_order]
    assert a == sorted(a)


def test_qc_stops_match_their_rules_and_can_be_switched_off():
    from tarm.policies import P1
    sc = generate(2, 1.0, warmup_h=2, measure_h=12, tail_h=1)
    off = simulate(sc, P1(), qc_feedback=False)
    assert off.qc_stops == []
    on = simulate(sc, P1())
    assert on.qc_stops, "a loaded day should stop some QC"
    for t, q, d, tid, kind in on.qc_stops:
        tk = on.tasks[tid]
        assert d > 0 and tk.qc == q and tk.kind == kind
        if kind == "DS":                       # handover later than the platform buffer
            assert t == pytest.approx(tk.pick_start)
            assert tk.pick_start - tk.agv_arrival - on.ds_buffer == pytest.approx(d)
        else:                                  # box at the QC after its QC time (noticed in the tick it ends)
            assert tk.end - 1.0 - EPS <= t <= tk.end + EPS


def test_loading_rehandles_come_before_their_box_and_only_the_seaside_crane_does_them_in_p1():
    from tarm.generators import generate
    from tarm.sim import simulate
    from tarm.policies import P1
    from tarm.geometry import SEA
    base = generate(5, 0.9, warmup_h=1, measure_h=6, tail_h=0.5)
    more = generate(5, 0.9, warmup_h=1, measure_h=6, tail_h=0.5, ld_rh_scale=3.0)
    n = lambda sc: sum(len(t.rehandles) for t in sc.sea_tasks)
    assert n(more) > n(base) > 0 or n(more) > 0
    assert [(t.id, t.qc_time) for t in base.sea_tasks] == [(t.id, t.qc_time) for t in more.sea_tasks]
    sim = simulate(more, P1())
    T = sim.tasks
    for t in T.values():
        if t.kind == "LD" and t.rehandles:
            assert t.preds == [t.rehandles[-1]]
            assert all(T[r].sea_id == t.id and T[r].crane == SEA and T[r].end <= t.pick_start + 1e-6
                       for r in t.rehandles)

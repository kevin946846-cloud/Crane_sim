"""MP-ETD model tests: equal to exhaustive enumeration on small instances, tightening keeps the optimum,
no interference between tasks that run at the same time, frozen tasks and ordering restrictions respected."""
import math
import random

import numpy as np
import pytest

from tarm.geometry import Params, position
from tarm.model import Instance, MTask, exact, solve

P = Params()


def rand_instance(n, seed, hard=False, frozen=False):
    r = random.Random(seed)
    ts = []
    for k in range(n):
        l1 = r.randint(0, 41)
        l2 = r.randint(1, 40) if l1 in (0, 41) else r.choice([0, 41, r.randint(1, 40)])
        cr = (1,) if 0 in (l1, l2) else (2,) if 41 in (l1, l2) else r.choice([(1,), (2,), (1, 2)])
        a = r.uniform(0, 300)
        ts.append(MTask(f"t{k}", l1, l2, r.choice([40, 75]), r.choice([30, 60]), cr, a=a, b=a + r.uniform(200, 900),
                        hard_b=hard, r=a - r.uniform(0, 100) if r.random() < 0.6 else None))
    if frozen:
        t = ts[0]
        ts[0] = MTask(t.id, t.l1, t.l2, t.lam1, t.lam2, t.cranes, fixed_start=10.0, fixed_crane=t.cranes[0])
    prec = [("t1", "t2", ts[1].h(P))] if r.random() < 0.5 else []
    return Instance(ts, {1: (r.uniform(-3, 10), 0.0), 2: (r.uniform(30, 44), 0.0)}, P, prec=prec, rho=50.0)


@pytest.mark.parametrize("seed", range(8))
def test_equals_enumeration(seed):
    inst = rand_instance(4, seed, hard=seed % 3 == 0, frozen=seed % 2 == 1)
    best, _ = exact(inst)
    for solver in ("SCIP", "HIGHS", "CPSAT"):
        for plus in (False, True):
            sol = solve(inst, solver, 30, plus)
            got = sol.objective if sol.ok else math.inf
            if solver == "CPSAT" and got < math.inf:        # integer 0.1 s times: rounded up, never better
                assert best - 1e-6 <= got <= best + max(1.0, 2e-3 * abs(best)), (solver, plus, sol.status)
            else:
                assert got == pytest.approx(best, rel=1e-6, abs=1e-3), (solver, plus, sol.status)


def _trajectory_check(inst, sol):
    T = {t.id: t for t in inst.tasks}
    for i in T:
        for j in T:
            if i >= j or sol.crane[i] == sol.crane[j]:
                continue
            si, sj = sol.S[i], sol.S[j]
            lo, hi = max(si, sj), min(si + T[i].h(P), sj + T[j].h(P))
            for tt in np.linspace(lo, hi, 50) if hi > lo else []:
                xi, xj = position(T[i].geo(), si, tt, P), position(T[j].geo(), sj, tt, P)
                if xi is None or xj is None:
                    continue
                sea, land = (xi, xj) if sol.crane[i] == 1 else (xj, xi)
                assert land - sea >= P.delta - 1e-6, (i, j, tt)


@pytest.mark.parametrize("seed", range(4))
def test_no_interference_during_tasks_and_rules_hold(seed):
    inst = rand_instance(7, 100 + seed)
    sol = solve(inst, "SCIP", 20, True)
    assert sol.ok
    _trajectory_check(inst, sol)
    T = {t.id: t for t in inst.tasks}
    for i, t in T.items():
        assert sol.crane[i] in t.cranes and sol.S[i] >= max(t.a, inst.t0) - 1e-6
    for v, seq in sol.order.items():
        for x, y in zip(seq, seq[1:]):
            assert sol.S[x] + T[x].h(P) + abs(T[y].l1 - T[x].l2) * P.t_hat <= sol.S[y] + 1e-6


def test_frozen_task_first_and_free_pairs():
    ts = [MTask("f", 20, 41, 75, 115, (2,), fixed_start=0.0, fixed_crane=2)]
    ts += [MTask(f"g{k}", 41, 5 + 5 * k, 95, 60, (2,), a=0.0, r=0.0, rank=k) for k in range(4)]
    inst = Instance(ts, {1: (0.0, 0.0), 2: (20.0, 0.0)}, P, free_pairs=set())     # no reordering allowed
    sol = solve(inst, "SCIP", 10, True)
    assert sol.order[2] == ["f", "g0", "g1", "g2", "g3"]
    best, _ = exact(inst)
    assert sol.objective == pytest.approx(best)
    free = solve(Instance(ts, inst.start, P), "SCIP", 10, True)                      # free: shortest first
    assert free.objective <= sol.objective + 1e-6


def test_pinned_task_is_next_on_its_crane():
    ts = [MTask("p", 41, 30, 95, 60, (2,), a=0.0, r=0.0, fixed_crane=2, pinned=True)]
    ts += [MTask(f"g{k}", 41, 38 - k, 95, 60, (2,), a=0.0, r=0.0) for k in range(3)]
    inst = Instance(ts, {1: (0.0, 0.0), 2: (39.0, 0.0)}, P)
    sol = solve(inst, "SCIP", 10, True)
    assert sol.order[2][0] == "p"
    best, _ = exact(inst)
    assert sol.objective == pytest.approx(best)

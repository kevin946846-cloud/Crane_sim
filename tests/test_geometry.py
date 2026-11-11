"""Tests for durations, potential interference and the ETD (Shin & Kim, Definitions 1-3, Lemma 3)."""
import random

import pytest

from tarm.geometry import (LAND, SEA, SEA_IO, LAND_IO, Params, Task, etd, etd_closed_form, make_task,
                           position, potential_interference)

P = Params()


def T(tid, l1, l2, lam1=30.0, lam2=None):
    return Task(tid, "R", float(l1), float(l2), lam1, lam1 if lam2 is None else lam2)


def test_duration_and_kinds():
    go = make_task("go", "GO", 10, P)
    assert (go.l1, go.l2) == (10, LAND_IO)
    assert go.h(P) == pytest.approx(P.handling["block"][0] + 31 * P.t_hat + P.handling["truck"][1])
    ds = make_task("ds", "DS", 5, P)
    assert (ds.l1, ds.l2) == (SEA_IO, 5)
    r = make_task("r", "R", 12, P, to_bay=13)
    assert r.h(P) == pytest.approx(P.handling["block"][0] + P.t_hat + P.handling["block"][1])
    with pytest.raises(ValueError):
        make_task("r", "R", 12, P)


def test_potential_interference_definition_1():
    a, b = T("a", 5, 10), T("b", 20, 25)
    assert not potential_interference(a, SEA, b, LAND, P)         # 10 + 3 <= 20
    c = T("c", 12, 25)
    assert potential_interference(a, SEA, c, LAND, P)             # 10 + 3 > 12
    assert not potential_interference(a, SEA, c, SEA, P)          # same crane: sequencing, not interference
    assert potential_interference(c, LAND, a, SEA, P)             # 12 - 3 < 10


@pytest.mark.parametrize("t1, t2, branch", [
    # Fig. 7, v < v': (a) C1.1, (b) C1.2 only, (c) C1.3 only, (d) none
    ((2, 8), (9, 15), 0),        # l2 + d = 11 > l1' = 9
    ((8, 2), (9, 4), 1),         # C1.1: 5 > 9 no; C1.2: 11 > 9 yes
    ((2, 8), (12, 10), 1),       # C1.1: 11 > 12 no; C1.2: 5 > 12 no; C1.3: 11 > 10 yes
    ((8, 2), (12, 6), 2),        # none: 5 > 12 no, 11 > 12 no, 5 > 6 no
])
def test_closed_form_branches_fig7(t1, t2, branch):
    a, b = T("a", *t1), T("b", *t2)
    base = (a.l2 + P.delta - b.l1) * P.t_hat
    assert etd_closed_form(a, SEA, b, LAND, P) == pytest.approx(base - branch * a.lam1)
    assert etd(a, SEA, b, LAND, P) == pytest.approx(base - branch * a.lam1)


def test_exact_equals_closed_form_with_equal_handling_times():
    rng = random.Random(1)
    checked = 0
    for _ in range(20000):
        lam = rng.choice([0.0, 5.0, 30.0, 60.0])
        p = Params(t_hat=rng.choice([1.0, 4.5, 6.0]), delta=rng.choice([1, 2, 3]))
        a = T("a", rng.randint(0, 41), rng.randint(0, 41), lam)
        b = T("b", rng.randint(0, 41), rng.randint(0, 41), lam)
        for v, v2 in ((SEA, LAND), (LAND, SEA)):
            cf, ex = etd_closed_form(a, v, b, v2, p), etd(a, v, b, v2, p)
            assert (cf is None) == (ex is None)
            if cf is not None:
                assert ex == pytest.approx(cf), (a, b, v, v2, p)
                checked += 1
    assert checked > 10000


def _def2_grid(a, v, b, v2, p, step=1 / 64):
    """Definition 2 by brute force over a fine grid of positions on b's path."""
    d = p.delta * abs(v - v2)
    h = a.h(p)
    n = int(round((b.lmax - b.lmin) / step))
    best = float("-inf")
    for i in range(n + 1):
        l = b.lmin + i * step
        earliest = 0.0 if l == b.l1 else b.lam1 + abs(l - b.l1) * p.t_hat
        if v < v2:
            if a.l1 <= a.l2:
                req = (a.l2 + d - l) * p.t_hat if l < a.l2 + d else None
            elif l < a.l2 + d:
                req = (a.l2 + d - l) * p.t_hat
            elif l < a.l1 + d:
                req = a.lam1 - h + (a.l1 + d - l) * p.t_hat
            else:
                req = None
        else:
            if a.l1 >= a.l2:
                req = (l - a.l2 + d) * p.t_hat if l > a.l2 - d else None
            elif l > a.l2 - d:
                req = (l - a.l2 + d) * p.t_hat
            elif l > a.l1 - d:
                req = a.lam1 - h + (l - a.l1 + d) * p.t_hat
            else:
                req = None
        if req is not None:
            best = max(best, req - earliest)
    return best


def test_exact_matches_definition_2_with_different_handling_times():
    rng = random.Random(2)
    for _ in range(600):
        a = T("a", rng.randint(0, 41), rng.randint(0, 41), rng.choice([35.0, 40.0, 50.0, 80.0]),
              rng.choice([35.0, 45.0, 90.0]))
        b = T("b", rng.randint(0, 41), rng.randint(0, 41), rng.choice([35.0, 40.0, 50.0, 80.0]),
              rng.choice([35.0, 45.0, 90.0]))
        for v, v2 in ((SEA, LAND), (LAND, SEA)):
            ex = etd(a, v, b, v2, P)
            if ex is None:
                continue
            grid = _def2_grid(a, v, b, v2, P)
            assert grid <= ex + 1e-6
            assert ex - grid <= 2 * P.t_hat / 64 + 1e-6, (a, b, v, v2, ex, grid)


def _min_gap(a, v, b, v2, s2, p, step=0.25):
    """Smallest centre distance while b runs on v2 from s2, with a run on v from 0 and v then
    retreating away from v2 at full speed (the best the other crane can do)."""
    h, h2 = a.h(p), b.h(p)
    lo, hi = p.reach(v)
    worst = float("inf")
    t = max(s2, 0.0)
    while t <= s2 + h2 + 1e-9:
        pb = position(b, s2, t, p)
        pa = position(a, 0.0, t, p)
        if pa is None:                       # after a is done: retreat away from the other crane
            back = (t - h) / p.t_hat
            pa = max(lo, a.l2 - back) if v < v2 else min(hi, a.l2 + back)
        if pb is not None:
            worst = min(worst, (pb - pa) if v < v2 else (pa - pb))
        t += step
    return worst


def test_trajectories_respect_safety_distance_at_etd_and_break_below_it():
    rng = random.Random(3)
    tested = 0
    for _ in range(3000):
        a = make_task("a", rng.choice(["R", "LD", "DS", "GO", "GI"]), rng.randint(1, 40), P, to_bay=rng.randint(1, 40))
        b = make_task("b", rng.choice(["R", "LD", "DS", "GO", "GI"]), rng.randint(1, 40), P, to_bay=rng.randint(1, 40))
        for v, v2 in ((SEA, LAND), (LAND, SEA)):
            e = etd(a, v, b, v2, P)
            if e is None:
                continue
            lo, hi = P.reach(v)
            d = P.delta
            # the retreating crane must physically be able to clear b's path
            if v < v2 and b.lmin - d < lo or v > v2 and b.lmax + d > hi:
                continue
            s2 = a.h(P) + e
            if s2 < a.lam1:                  # b would start before a has even picked: not a timing question here
                continue
            assert _min_gap(a, v, b, v2, s2, P) >= d - 1e-6, (a, b, v, v2, e)
            assert _min_gap(a, v, b, v2, s2 - 1.0, P, step=0.05) < d, (a, b, v, v2, e)
            tested += 1
    assert tested > 1000

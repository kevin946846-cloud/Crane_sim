#!/usr/bin/env python3
"""Calibrate pick/drop handling times against PRIVATE terminal aggregates (the input is never committed).

The terminal's job duration runs from the moment the crane starts moving for a job to job completion,
so it contains the empty trip to the pick position. Simulated crane time per task is therefore
  empty trip from the crane's previous drop position + pick + loaded travel + drop.
The six handling values (block, AGV, truck) x (pick, drop) are adjusted (least change) until the mean of
this simulated time per task type (DS, LD, GI, GO, rehandle) matches the terminal mean, with the
baseline rule P1 at load 1.0. Results are rounded to 5 s and copied into geometry.Params by hand.

usage: python tools/calibrate_handling.py PRIVATE_BASIS.json [--sigma 0.25] [--seeds 4]
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from tarm.generators import generate
from tarm.geometry import Params, END_TYPES
from tarm.policies import P1
from tarm.sim import simulate

DATA_KEY = {"DS": "DS", "LD": "LD", "GI": "GI", "GO": "GO", "R": "AH:GO"}
VARS = [("block", 0), ("block", 1), ("agv", 0), ("agv", 1), ("truck", 0), ("truck", 1)]


def crane_time(sim):
    """Per task: empty trip from the crane's previous drop + actual handling + loaded travel."""
    out = defaultdict(list)
    for v in (1, 2):
        done = sorted((t for t in sim.tasks.values() if t.crane == v), key=lambda t: t.pick_start)
        prev = float(sim.sc.crane_start[str(v)])
        for t in done:
            w0, w1 = sim.window
            if w0 <= t.pick_start < w1:
                empty = abs(prev - t.l1) * sim.p.t_hat
                out[t.kind].append((empty, abs(t.l2 - t.l1) * sim.p.t_hat, t.lam1 + t.lam2, t.end - t.pick_start))
            prev = t.l2
    return out


def run(handling, sigma, seeds):
    p = Params(handling=handling)
    acc = defaultdict(list)
    for s in seeds:
        sim = simulate(generate(s, 1.0), P1(), params=p, sigma=sigma)
        for k, rows in crane_time(sim).items():
            acc[k] += rows
    return {k: np.array(v) for k, v in acc.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("basis")
    ap.add_argument("--sigma", type=float, default=0.25)
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--iters", type=int, default=4)
    a = ap.parse_args()
    Y = json.loads(Path(a.basis).read_text(encoding="utf-8"))["yc"]["dur_s"]
    target = {k: float(np.mean(Y[d]["q"])) for k, d in DATA_KEY.items()}
    tq = {k: (float(Y[d]["q"][49]), float(Y[d]["q"][89])) for k, d in DATA_KEY.items()}
    h = {k: list(v) for k, v in Params().handling.items()}
    x0 = np.array([h[e][i] for e, i in VARS])
    kinds = list(DATA_KEY)
    A = np.zeros((len(kinds), len(VARS)))
    for r, k in enumerate(kinds):
        e1, e2 = END_TYPES[k]
        A[r, VARS.index((e1, 0))] = 1
        A[r, VARS.index((e2, 1))] = 1
    seeds = range(1, a.seeds + 1)
    x = x0.copy()
    for it in range(a.iters):
        handling = {e: (x[VARS.index((e, 0))], x[VARS.index((e, 1))]) for e in ("block", "agv", "truck")}
        res = run(handling, a.sigma, seeds)
        sim_mean = np.array([res[k][:, [0, 1, 2]].sum(1).mean() for k in kinds])
        gap = np.array([target[k] for k in kinds]) - sim_mean
        print(f"iter {it}: x={np.round(x, 1).tolist()} gap={np.round(gap, 1).tolist()}")
        x = x + np.linalg.lstsq(A, gap, rcond=None)[0]       # least-norm change
    x = np.round(x / 5) * 5
    handling = {e: (float(x[VARS.index((e, 0))]), float(x[VARS.index((e, 1))])) for e in ("block", "agv", "truck")}
    res = run(handling, a.sigma, seeds)
    print("rounded handling:", handling, "sigma", a.sigma)
    print("kind  target mean/p50/p90   sim mean/p50/p90   mean empty trip")
    for k in kinds:
        tot = res[k][:, [0, 1, 2]].sum(1)
        print(f"{k:3s}  {target[k]:5.0f} {tq[k][0]:5.0f} {tq[k][1]:5.0f}   "
              f"{tot.mean():5.0f} {np.median(tot):5.0f} {np.percentile(tot, 90):5.0f}   {res[k][:, 0].mean():5.0f}")


if __name__ == "__main__":
    main()

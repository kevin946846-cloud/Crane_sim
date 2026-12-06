#!/usr/bin/env python3
"""Warm-up check with common random numbers (CRN).

The main runs start empty at Monday 00:00. Here one Sunday of work (its own draw) is put in front of the very same
main scenario (shifted by 24 h), so Monday onwards has exactly the same ships, trucks, rehandles, background work and
work-time noise as the main run; only the state at Monday 00:00 differs (empty vs what Sunday left). If the dwell of
trucks arriving from hour X on is the same for both, a warm-up of X hours removes the start-up bias.

usage: python tools/warmup_crn.py results/main30_late --policies P1 P2 --load 1.0 --seeds 11-20
(needs the main runs' truck files in <folder>/trucks/)
"""
import argparse
import copy
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from tarm.generators import generate
from tarm.generators.scenario import Scenario
from tarm.policies import POLICIES
from tarm.sim import simulate

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_experiment import truck_rows, seeds  # noqa: E402
from analyze import t975  # noqa: E402

DAY = 86400.0
SUN_SEED = 100000            # Sunday draw = seed + SUN_SEED (independent of the main scenario)


def with_sunday(seed: int, load: float) -> Scenario:
    main = generate(seed, load)                                   # exactly the main-run scenario
    sun = generate(seed + SUN_SEED, load, warmup_h=0, measure_h=24, tail_h=0, start_dow=6)
    sea, trucks, bg = [], [], []
    for t in sun.sea_tasks:                                       # Sunday work, ids prefixed
        if t.a < DAY:
            u = copy.deepcopy(t); u.id = "S" + u.id; u.call_id = "S" + u.call_id; u.qc = "S" + u.qc
            sea.append(u)
    for t in main.sea_tasks:
        u = copy.deepcopy(t)
        u.qc_time += DAY; u.a += DAY; u.b += DAY; u.agv_arrival += DAY
        sea.append(u)
    for tr in sun.trucks:
        if tr.arrival < DAY:
            u = copy.deepcopy(tr); u.id = "S" + u.id
            for j in u.jobs: j.id = "S" + j.id
            trucks.append(u)
    for tr in main.trucks:
        u = copy.deepcopy(tr)
        u.gate_in += DAY; u.arrival += DAY; u.expected_arrival += DAY
        if u.info_time is not None: u.info_time += DAY
        trucks.append(u)
    for b in sun.bg_tasks:
        if b.release < DAY:
            u = copy.deepcopy(b); u.id = "S" + u.id; bg.append(u)
    for b in main.bg_tasks:
        u = copy.deepcopy(b); u.release += DAY; u.due += DAY; bg.append(u)
    sea.sort(key=lambda t: t.a); trucks.sort(key=lambda t: t.gate_in); bg.sort(key=lambda b: b.release)
    return Scenario(seed, load, main.horizon_s + DAY, main.warmup_s + DAY, 6, 0, sea, trucks,
                    crane_start=dict(main.crane_start), measure_s=main.measure_s, bg_tasks=bg, qc_link=main.qc_link)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--policies", nargs="+", default=["P1", "P2"])
    ap.add_argument("--load", type=float, default=1.0)
    ap.add_argument("--seeds", default="11-20")
    ap.add_argument("--warmup-h", type=float, default=4.0)
    a = ap.parse_args()
    folder = Path(a.folder)
    out = folder / "warmup_crn"
    out.mkdir(exist_ok=True)
    for s in seeds(a.seeds):
        sc = None
        for name in a.policies:
            f = out / f"{name}_s{s}_L{a.load}_crn.csv.gz"
            if f.exists():
                continue
            sc = sc or with_sunday(s, a.load)
            t = truck_rows(simulate(sc, POLICIES[name]()))
            t = t[~t.truck.astype(str).str.startswith("S")].copy()   # Monday-onwards trucks = the main run's trucks
            t["arrival"] -= DAY; t["done"] -= DAY; t["gate_in"] -= DAY
            t.to_csv(f, index=False)
            print(f.name, flush=True)
    rows = []
    for name in a.policies:
        for s in seeds(a.seeds):
            m = pd.read_csv(folder / "trucks" / f"{name}_s{s}_L{a.load}_d60.csv.gz")
            c = pd.read_csv(out / f"{name}_s{s}_L{a.load}_crn.csv.gz")
            j = m.merge(c, on="truck", suffixes=("_main", "_crn"))
            assert np.allclose(j.arrival_main, j.arrival_crn), "trucks differ: not common random numbers"
            j["policy"], j["seed"] = name, s
            rows.append(j)
    t = pd.concat(rows)
    t = t[t.dwell_main.notna() & t.dwell_crn.notna()]
    t["hour"] = (t.arrival_main // 3600).astype(int)
    t["d"] = (t.dwell_crn - t.dwell_main) / 60
    hourly = t.groupby(["policy", "hour"]).agg(dwell_main=("dwell_main", "mean"), dwell_crn=("dwell_crn", "mean"),
                                               diff_mean=("d", "mean"), diff_abs_max=("d", lambda v: v.abs().max()),
                                               n=("d", "size")).reset_index()
    hourly[["dwell_main", "dwell_crn"]] /= 60
    hourly.round(3).to_csv(out / "hourly.csv", index=False)
    w0, w1 = a.warmup_h * 3600, (a.warmup_h + 48) * 3600
    win = t[(t.arrival_main >= w0) & (t.arrival_main < w1)]
    summ = []
    for name in a.policies:
        g = win[win.policy == name].groupby("seed")
        dm, dc = g.dwell_main.mean() / 60, g.dwell_crn.mean() / 60
        d = (dc - dm)
        half = t975(len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 and d.std(ddof=1) > 0 else 0.0
        same = (win[win.policy == name].d.abs() < 1e-6).mean()
        summ.append({"policy": name, "load": a.load, "window_main": dm.mean(), "window_sunday": dc.mean(),
                     "diff": d.mean(), "ci95_half": half, "share_trucks_identical": same})
    summ = pd.DataFrame(summ)
    summ.round(4).to_csv(out / "window_mean.csv", index=False)
    print(summ.round(3).to_string(index=False))
    print(hourly[hourly.hour < 14].round(2).to_string(index=False))


if __name__ == "__main__":
    main()

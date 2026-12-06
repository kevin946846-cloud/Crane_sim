#!/usr/bin/env python3
"""Warm-up check (Welch's idea for a system with a daily and weekly arrival cycle).

The main runs start empty at Monday 00:00. Here the same experiment starts 24 h earlier (Sunday 00:00), so
Monday begins with whatever Sunday left behind. If the hourly mean dwell (over seeds, with a Welch moving
average) of the trucks arriving on Monday is the same for both starts from hour X on, a warm-up of X hours
removes the start-up bias. The decisive number is the window mean (Monday 04:00 to Wednesday 04:00):
it should not depend on the start.

usage: python tools/warmup_check.py results/main --policies P1 P2 --load 1.0 --seeds 1-10
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from tarm.generators import generate
from tarm.policies import POLICIES
from tarm.sim import simulate

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_experiment import truck_rows, seeds  # noqa: E402
from analyze import t975  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--policies", nargs="+", default=["P1", "P2"])
    ap.add_argument("--load", type=float, default=1.0)
    ap.add_argument("--seeds", default="1-10")
    ap.add_argument("--warmup-h", type=float, default=4.0)
    a = ap.parse_args()
    folder = Path(a.folder)
    out = folder / "warmup"
    out.mkdir(exist_ok=True)
    for s in seeds(a.seeds):
        sc = None
        for name in a.policies:
            f = out / f"{name}_s{s}_L{a.load}_sun.csv.gz"
            if f.exists():
                continue
            # 24 h more history: start Sunday 00:00 (start_dow 6), same calendar window afterwards
            sc = sc or generate(s, a.load, warmup_h=24 + a.warmup_h, measure_h=48, tail_h=2, start_dow=6)
            t = truck_rows(simulate(sc, POLICIES[name]()))
            t["arrival"] -= 24 * 3600          # Monday 00:00 = 0, as in the main runs
            t["done"] -= 24 * 3600
            t.to_csv(f, index=False)
            print(f.name, flush=True)
    rows = []
    for name in a.policies:
        for s in seeds(a.seeds):
            for start, f in (("Mon 00:00 (main)", folder / "trucks" / f"{name}_s{s}_L{a.load}_d60.csv.gz"),
                             ("Sun 00:00", out / f"{name}_s{s}_L{a.load}_sun.csv.gz")):
                t = pd.read_csv(f)
                t = t[t.dwell.notna()]
                t["policy"], t["seed"], t["start"] = name, s, start
                rows.append(t)
    t = pd.concat(rows)
    w0, w1 = a.warmup_h * 3600, (a.warmup_h + 48) * 3600
    win = t[(t.arrival >= w0) & (t.arrival < w1)].groupby(["policy", "start", "seed"]).dwell.mean().div(60)
    summ = []
    for name in a.policies:
        p = win.loc[name].unstack("start")
        d = (p["Sun 00:00"] - p["Mon 00:00 (main)"]).dropna()
        half = t975(len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
        summ.append({"policy": name, "load": a.load, "mean_main": p["Mon 00:00 (main)"].mean(),
                     "mean_sunday_start": p["Sun 00:00"].mean(), "diff": d.mean(), "ci95_half": half})
    summ = pd.DataFrame(summ)
    summ.round(3).to_csv(out / "window_mean.csv", index=False)
    mon = t[(t.arrival >= 0) & (t.arrival < 24 * 3600)].copy()
    mon["hour"] = (mon.arrival // 3600).astype(int)
    hourly = mon.groupby(["policy", "start", "seed", "hour"]).dwell.mean().div(60).groupby(
        ["policy", "start", "hour"]).mean().rename("mean_dwell_min").reset_index()
    hourly["welch_ma"] = hourly.groupby(["policy", "start"]).mean_dwell_min.transform(
        lambda v: v.rolling(5, center=True, min_periods=1).mean())
    hourly.round(3).to_csv(out / "monday_hourly.csv", index=False)
    print(summ.round(2).to_string(index=False))
    print(hourly.pivot_table(index="hour", columns=["policy", "start"], values="welch_ma").round(1).to_string())


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Run policies x loads x seeds and write one row per run (CSV), plus paired differences against a baseline.

usage: python tools/run_experiment.py --policies P1 P3 --loads 0.75 0.9 1.0 --seeds 1-10 --out results/pilot
       add --bg-due 30 60 120 for a sensitivity run over the background-work due time (minutes)
"""
import argparse
import time
from pathlib import Path

import pandas as pd

from tarm import config
from tarm.generators import generate
from tarm.metrics import flat, summarize
from tarm.policies import POLICIES
from tarm.sim import simulate


def seeds(spec: str):
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--policies", nargs="+", default=["P1", "P3"])
    ap.add_argument("--loads", nargs="+", type=float, default=list(config.LOADS))
    ap.add_argument("--bg-due", nargs="+", type=float, default=[None], help="background due time(s), minutes")
    ap.add_argument("--seeds", default=f"{config.SEEDS[0]}-{config.SEEDS[-1]}")
    ap.add_argument("--baseline", default="P1")
    ap.add_argument("--out", default="results/pilot")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for s in seeds(a.seeds):
        for due in a.bg_due:
            for load in a.loads:
                sc = generate(s, load, bg_due_min=due)
                for name in a.policies:
                    t0 = time.time()
                    f = flat(summarize(simulate(sc, POLICIES[name]())))
                    f["bg_due_min"] = due if due is not None else "default"
                    f["run_s"] = round(time.time() - t0, 2)
                    rows.append(f)
                    print(f"seed {s} due {f['bg_due_min']} load {load} {name}: dwell {f['dwell_mean_min']:.1f} min, "
                          f"land util {f['util_land']:.2f}, sea late {f['sea_late_n']} ({f['run_s']} s)")
    df = pd.DataFrame(rows)
    df.to_csv(out / "runs.csv", index=False, encoding="utf-8-sig")
    keys = ["dwell_mean_min", "dwell_p95_min", "wait_mean_min", "sea_late_n", "sea_late_sum_min", "util_land",
            "util_sea", "util_land_main", "util_sea_main", "bg_delay_sea_min", "bg_delay_land_min", "bg_overdue_land"]
    summ = df.groupby(["bg_due_min", "load", "policy"])[keys].mean().round(3)
    summ.to_csv(out / "summary.csv", encoding="utf-8-sig")
    print(summ.to_string())
    if a.baseline in a.policies:
        base = df[df.policy == a.baseline].set_index(["seed", "bg_due_min", "load"])
        diffs = []
        for name in a.policies:
            if name == a.baseline:
                continue
            d = df[df.policy == name].set_index(["seed", "bg_due_min", "load"])[keys] - base[keys]
            d["policy"] = name
            diffs.append(d.reset_index())
        if diffs:
            dd = pd.concat(diffs)
            g = dd.groupby(["bg_due_min", "load", "policy"])["dwell_mean_min"]
            res = pd.DataFrame({"mean_diff": g.mean(), "sd": g.std(), "n": g.count()})
            res["ci95_half"] = 1.96 * res["sd"] / res["n"] ** 0.5      # normal approx.; t-quantile in the main study
            res.round(3).to_csv(out / f"paired_vs_{a.baseline}.csv", encoding="utf-8-sig")
            print(f"\npaired difference in mean dwell vs {a.baseline} (min):\n", res.round(2).to_string())


if __name__ == "__main__":
    main()

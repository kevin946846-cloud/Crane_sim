#!/usr/bin/env python3
"""Tables for the experiment in a results folder written by run_experiment.py.

  summary_main.csv        mean of each measure per load x policy (background due time 60 min)
  paired_main.csv         paired differences (same seed) between policies, t-based 95 % intervals
  sensitivity.csv         mean dwell per due time x load x policy, and P4 - P1 / P4 - P2 per due time
  welch.csv               warm-up check: mean dwell of the trucks arriving in each hour (all seeds),
                          its Welch moving average, and day 1 against day 2 for the same hours
usage: python tools/analyze.py results/main [--warmup-h 4]
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
        11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093,
        20: 2.086, 25: 2.060, 29: 2.045}
KEYS = ["dwell_mean_min", "dwell_p95_min", "wait_mean_min", "dwell_rh_mean_min", "sea_late_n", "sea_late_sum_min",
        "agv_wait_mean_s", "util_sea", "util_land", "util_sea_main", "util_land_main", "rh_n", "rh_by_sea", "rh_pre",
        "bg_delay_sea_min", "bg_delay_land_min", "bg_overdue_land", "plans", "solve_mean_s", "solve_max_s",
        "optimal_share", "fallbacks", "run_s", "trucks",
        # QC feedback (2026-11-13): quay crane stops caused by this block, vessel completion delay
        "qc_stop_n", "qc_stop_min", "qc_stop_ld_min", "qc_stop_ds_min", "vessel_delay_mean_min",
        "vessel_delay_max_min", "vessel_delayed_share",
        # loading rehandles (2026-11-17)
        "ldrh_n", "ldrh_by_land", "ld_with_rh", "ldrh_done_by_window", "ldrh_late_n", "ldrh_stop_min"]
PAIRS = [("P2", "P1"), ("P3", "P1"), ("P4", "P1"), ("P4", "P2"), ("P4", "P3"), ("P2", "P3"),
         # ablation: rolling plan without seaside help (P2L, P4L) and what the seaside help adds
         ("P2L", "P1"), ("P4L", "P1"), ("P2", "P2L"), ("P4", "P4L"), ("P4L", "P2L")]


def t975(df):
    if df in T975:
        return T975[df]
    keys = sorted(T975)
    return T975[max(k for k in keys if k <= df)] if df < 30 else 1.96


def load_runs(folder: Path) -> pd.DataFrame:
    rows = []
    for f in sorted((folder / "runs").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))["flat"]
        d["key"] = f.stem
        rows.append(d)
    df = pd.DataFrame(rows)
    df["bg_due_min"] = df["bg_due_min"].astype(float)
    return df


def paired(df: pd.DataFrame, measures, by=("bg_due_min", "load")):
    out = []
    for keys, g in df.groupby(list(by)):
        piv = {m: g.pivot_table(index="seed", columns="policy", values=m) for m in measures}
        for a, b in PAIRS:
            for m in measures:
                p = piv[m]
                if a not in p or b not in p:
                    continue
                d = (p[a] - p[b]).dropna()
                n = len(d)
                if n < 2:
                    continue
                half = t975(n - 1) * d.std(ddof=1) / np.sqrt(n)
                base = p[b].loc[d.index].mean()
                out.append(dict(zip(by, keys if isinstance(keys, tuple) else (keys,)), pair=f"{a}-{b}", measure=m,
                                n=n, mean_diff=d.mean(), ci95_half=half, lo=d.mean() - half, hi=d.mean() + half,
                                rel_pct=100 * d.mean() / base if base else np.nan,
                                significant=bool(abs(d.mean()) > half), wins=int((d < 0).sum())))
    return pd.DataFrame(out)


def welch(folder: Path, due: float = 60.0, w: int = 12, hours: int = 52):
    rows = []
    for f in sorted((folder / "trucks").glob(f"*_d{int(due)}.csv.gz")):
        t = pd.read_csv(f)
        pol, s, L, _ = f.name.replace(".csv.gz", "").split("_")
        t["policy"], t["seed"], t["load"] = pol, int(s[1:]), float(L[1:])
        rows.append(t)
    if not rows:
        return pd.DataFrame()
    t = pd.concat(rows)
    t = t[t.dwell.notna()]
    t["hour"] = (t.arrival // 3600).astype(int)
    t = t[t.hour < hours]
    # per seed and hour, then the mean over seeds (Welch: average over replications first)
    y = t.groupby(["policy", "load", "seed", "hour"]).dwell.mean().div(60).groupby(["policy", "load", "hour"]).mean()
    out = []
    for (pol, L), s in y.groupby(level=[0, 1]):
        s = s.droplevel([0, 1]).reindex(range(hours))
        v = s.to_numpy()
        ma = np.full(hours, np.nan)
        for j in range(hours):
            k = min(w, j, hours - 1 - j)
            seg = v[j - k:j + k + 1]
            ma[j] = np.nanmean(seg) if np.isfinite(seg).any() else np.nan
        for j in range(hours):
            out.append({"policy": pol, "load": L, "hour": j, "mean_dwell_min": v[j], "welch_ma": ma[j],
                        "same_hour_next_day": v[j + 24] if j + 24 < hours else np.nan})
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    a = ap.parse_args()
    folder = Path(a.folder)
    res = folder / "analysis"
    res.mkdir(exist_ok=True)
    df = load_runs(folder)
    df.to_csv(res / "runs.csv", index=False, encoding="utf-8-sig")
    main_df = df[df.bg_due_min == 60]
    keys = [k for k in KEYS if k in df]
    summ = main_df.groupby(["load", "policy"])[keys].mean()
    summ["n_seeds"] = main_df.groupby(["load", "policy"]).size()
    summ.round(3).to_csv(res / "summary_main.csv", encoding="utf-8-sig")
    pm = paired(main_df, ["dwell_mean_min", "dwell_p95_min", "wait_mean_min", "dwell_rh_mean_min",
                          "sea_late_sum_min", "sea_late_n", "util_land", "util_sea",
                          "qc_stop_min", "qc_stop_n", "vessel_delay_mean_min", "qc_stop_ld_min"]
                + [m for m in ("ldrh_stop_min", "ldrh_late_n") if m in main_df])
    pm.round(3).to_csv(res / "paired_main.csv", index=False, encoding="utf-8-sig")
    sens = df.groupby(["bg_due_min", "load", "policy"])["dwell_mean_min"].mean().unstack("policy")
    sens.round(2).to_csv(res / "sensitivity_dwell.csv", encoding="utf-8-sig")
    ps = paired(df, ["dwell_mean_min", "sea_late_sum_min"] + (["qc_stop_min", "vessel_delay_mean_min"] if "qc_stop_min" in df else []))
    ps.round(3).to_csv(res / "sensitivity_paired.csv", index=False, encoding="utf-8-sig")
    wl = welch(folder)
    wl.round(3).to_csv(res / "welch.csv", index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 220)
    print("runs:", len(df), df.groupby("bg_due_min").size().to_dict())
    cols = ["dwell_mean_min", "dwell_p95_min", "sea_late_sum_min", "qc_stop_min", "vessel_delay_mean_min", "util_land",
            "util_sea", "rh_by_sea", "rh_pre", "ldrh_n", "ldrh_by_land", "ldrh_late_n", "ldrh_stop_min", "solve_mean_s", "solve_max_s", "optimal_share", "fallbacks", "n_seeds"]
    print(summ[[c for c in cols if c in summ]].round(2).to_string())
    show = pm[pm.measure.isin(["dwell_mean_min", "sea_late_sum_min", "qc_stop_min", "vessel_delay_mean_min"])]
    print(show[["load", "pair", "measure", "n", "mean_diff", "ci95_half", "rel_pct", "significant", "wins"]].round(2).to_string(index=False))
    print(sens.round(1).to_string())


if __name__ == "__main__":
    main()

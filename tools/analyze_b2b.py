#!/usr/bin/env python3
"""v6: bay-to-bay pre-moves on vs off (same seeds, paired).

usage: python tools/analyze_b2b.py results/v6_main [--out reports/2026-12-02_v6_b2b]
Writes runs.csv (one row per run), paired.csv (on - off per policy and load), decomp.csv (effect decomposition
with and without pre-moves) and prints the tables used in the report.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

METRICS = {"dwell_mean_min": "truck dwell (min)", "sea_late_sum_min": "seaside lateness (min/48h)",
           "qc_stop_min": "QC stop (min/48h)", "util_sea": "seaside YC util", "util_land": "landside YC util"}
ORDER = ["P1", "P3", "P2L", "P2", "P4L", "P4"]


def load(d: Path) -> pd.DataFrame:
    rows = [json.loads(f.read_text(encoding="utf-8"))["flat"] for f in sorted((d / "runs").glob("*.json"))]
    df = pd.DataFrame(rows)
    df["b2b"] = df.get("b2b", False).fillna(False).astype(bool)
    return df


def paired(a: pd.Series, b: pd.Series) -> dict:
    d = (a - b).dropna()
    n = len(d)
    if n < 2:
        return {"n": n, "mean": d.mean() if n else np.nan, "hw": np.nan, "p": np.nan, "better": np.nan}
    hw = stats.t.ppf(0.975, n - 1) * d.std(ddof=1) / np.sqrt(n)
    p = stats.ttest_1samp(d, 0.0).pvalue if d.std(ddof=1) > 0 else 1.0
    return {"n": n, "mean": d.mean(), "hw": hw, "p": p, "better": int((d < 0).sum())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    df = load(Path(a.dir))
    out = Path(a.out) if a.out else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
        df.to_csv(out / "runs.csv", index=False)
    key = ["policy", "load", "seed"]
    on, off = df[df.b2b].set_index(key), df[~df.b2b].set_index(key)
    common = on.index.intersection(off.index)
    on, off = on.loc[common], off.loc[common]
    print(f"paired runs: {len(common)}")

    # 1. levels and on - off per policy and load
    rows = []
    for (pol, ld), g in on.groupby(level=["policy", "load"]):
        o = off.loc[g.index]
        r = {"policy": pol, "load": ld, "n": len(g)}
        for m in METRICS:
            r[f"{m}_off"] = o[m].mean()
            r[f"{m}_on"] = g[m].mean()
            pr = paired(g[m], o[m])
            r[f"{m}_diff"], r[f"{m}_hw"], r[f"{m}_p"], r[f"{m}_better"] = pr["mean"], pr["hw"], pr["p"], pr["better"]
        for c in ("b2b_go_n", "b2b_go_done", "b2b_ld_n", "b2b_ld_done", "b2b_ld_by_sea", "b2b_ld_gain", "b2b_go_gain",
                  "b2b_skipped", "b2b_locked"):
            r[c] = g[c].mean() if c in g else np.nan
        rows.append(r)
    pt = pd.DataFrame(rows)
    pt["o"] = pt.policy.map({p: i for i, p in enumerate(ORDER)})
    pt = pt.sort_values(["load", "o"]).drop(columns="o")
    if out:
        pt.to_csv(out / "paired.csv", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    for m, lab in METRICS.items():
        print(f"\n== {lab}: off / on / on-off (95% CI half-width, p, seeds better)")
        print(pt[["policy", "load", f"{m}_off", f"{m}_on", f"{m}_diff", f"{m}_hw", f"{m}_p", f"{m}_better"]]
              .round(3).to_string(index=False))
    print("\n== pre-moves per run (mean over seeds)")
    print(pt[["policy", "load", "b2b_go_n", "b2b_go_done", "b2b_ld_n", "b2b_ld_done", "b2b_ld_by_sea",
              "b2b_ld_gain", "b2b_skipped", "b2b_locked"]].round(1).to_string(index=False))

    # 2. effect decomposition with and without pre-moves
    pairs = {"rolling": ("P2L", "P1"), "sharing": ("P2", "P2L"), "gate info": ("P4", "P2"), "total": ("P4", "P1")}
    rows = []
    for flag, d in (("off", off), ("on", on)):
        for ld in sorted(d.index.get_level_values("load").unique()):
            for name, (x, y) in pairs.items():
                for m in ("dwell_mean_min", "sea_late_sum_min"):
                    try:
                        A = d.xs((x, ld), level=["policy", "load"])[m]
                        B = d.xs((y, ld), level=["policy", "load"])[m]
                    except KeyError:
                        continue
                    pr = paired(A, B.reindex(A.index))
                    rows.append({"b2b": flag, "load": ld, "effect": name, "metric": m, **pr})
    dc = pd.DataFrame(rows)
    if out:
        dc.to_csv(out / "decomp.csv", index=False)
    print("\n== decomposition (paired over seeds)")
    print(dc.round(3).to_string(index=False))


if __name__ == "__main__":
    main()

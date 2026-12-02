#!/usr/bin/env python3
"""Seaside punctuality of the main experiment (seed 30): the slide 3-3 numbers.

Seeds 1-10 come from the committed run table of the same code defaults (reports/2026-11-17_ld_rehandle/runs.csv,
reproduced to the decimal by v4), seeds 11-30 from a v4 results folder. Same paired comparisons and Holm family as
tools/analyze_main30.py, for the lateness (sea_late_sum_min) and QC stop measures.

    python tools/analyze_lateness.py results/main30_late reports/2026-12-02_lateness
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_main30 import COMPARE, holm, paired  # noqa: E402

MEAS = {"sea_late_sum_min": "정시성 위반 시간(분/48h)", "sea_late_n": "해측 마감 초과(건)", "qc_stop_min": "QC 정지(분/48h)"}
V3_RUNS = Path(__file__).resolve().parent.parent / "reports/2026-11-17_ld_rehandle/runs.csv"


def load(v4_dir: Path) -> pd.DataFrame:
    a = pd.read_csv(V3_RUNS, encoding="utf-8-sig")
    a = a[a.seed.between(1, 10)][["policy", "seed", "load"] + list(MEAS)]
    rows = []
    for f in glob.glob(f"{v4_dir}/runs/*.json"):
        r = json.load(open(f, encoding="utf-8"))["flat"]
        if r.get("ld_rh_scale", 1.0) != 1.0 or not (11 <= r["seed"] <= 30):
            continue
        rows.append({k: r[k] for k in ["policy", "seed", "load"] + list(MEAS)})
    df = pd.concat([a, pd.DataFrame(rows)], ignore_index=True).drop_duplicates(["policy", "seed", "load"])
    df["load"] = df.load.astype(float).round(2)
    return df


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    df = load(src)
    n = df.groupby(["policy", "load"]).size()
    print("runs per policy x load:", sorted(set(n.values)))
    loads = sorted(df.load.unique())
    tab = df.groupby(["policy", "load"])[list(MEAS)].mean()
    tab["n"] = n
    tab.round(3).to_csv(out / "summary.csv")
    rows = []
    for lab, a, b in COMPARE:
        for L in loads:
            for m in MEAS:
                rows.append({"question": lab, "a": a, "b": b, "load": L, "measure": m, **paired(df, a, b, m, L)})
    pr = pd.DataFrame(rows)
    for m in MEAS:
        sel = pr.measure == m
        pr.loc[sel, "p_holm"] = holm(pr.loc[sel, "p"].fillna(1.0).values)
    pr.round(4).to_csv(out / "paired.csv", index=False)
    r = np.corrcoef(df.sea_late_sum_min, df.qc_stop_min)[0, 1]
    pd.set_option("display.width", 200)
    print(tab.round(1).to_string())
    print(pr[pr.measure == "sea_late_sum_min"][["question", "load", "n", "mean", "hw", "p", "p_holm", "wins"]]
          .round(3).to_string(index=False))
    print(f"corr(lateness, QC stop) over {len(df)} runs = {r:.3f}")
    (out / "corr.txt").write_text(f"corr(sea_late_sum_min, qc_stop_min) over {len(df)} runs = {r:.4f}\n", encoding="utf-8")


if __name__ == "__main__":
    main()

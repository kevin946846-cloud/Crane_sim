#!/usr/bin/env python3
"""Final main-experiment numbers from ONE results folder (the source of every main-experiment number in the deck).

All 540 runs (6 policies x 3 loads x seeds 1-30) come from the same v4 code and the same folder, so every slide number
(3-1 truck dwell and tails, 3-2 decomposition, 3-3 seaside punctuality, 4-1, 4-2) can be regenerated with two commands:

    python tools/run_experiment.py --policies P1 P3 P2L P2 P4L P4 --loads 0.75 0.9 1.0 --seeds 1-30 --out results/main30_late
    python tools/analyze_final.py results/main30_late reports/2026-12-03_final

Comparisons: same seed, a - b (negative = a is lower = better), mean, 95% t half-width, t-test p, Holm correction
per measure over the 18 comparisons (6 questions x 3 loads), wins = seeds with a < b.
Outputs: summary.csv, paired.csv, tails.csv, tails_paired.csv, variability.csv (3-4: switched-off variability,
from reports/2026-11-19_variability_sources/runs.csv, against these full-variability runs), deck_data.json (inputs of deck/figs_final.py).
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_main30 import COMPARE, holm, paired  # noqa: E402

MEAS = ["dwell_mean_min", "sea_late_sum_min", "sea_late_n", "qc_stop_min", "util_land", "util_sea", "rh_by_sea",
        "ldrh_by_land"]
POLICIES = ["P1", "P3", "P2L", "P2", "P4L", "P4"]
WARMUP_S, MEASURE_S = 4 * 3600.0, 48 * 3600.0


def load_runs(d: Path) -> pd.DataFrame:
    rows = []
    for f in glob.glob(f"{d}/runs/*.json"):
        r = json.load(open(f, encoding="utf-8"))["flat"]
        if r.get("ld_rh_scale", 1.0) != 1.0 or Path(f).stem.count("_") != 3:
            continue
        rows.append({k: r.get(k) for k in ["policy", "seed", "load", "complete", "min_gap", "optimal_share"] + MEAS})
    df = pd.DataFrame(rows).drop_duplicates(["policy", "seed", "load"])
    df["load"] = df.load.astype(float).round(2)
    return df


def load_trucks(d: Path) -> pd.DataFrame:
    out = []
    for f in glob.glob(f"{d}/trucks/*_d60.csv.gz"):
        stem = Path(f).name.replace(".csv.gz", "")
        if stem.count("_") != 3:
            continue
        p, s, L, _ = stem.split("_")
        t = pd.read_csv(f)
        t = t[(t.arrival >= WARMUP_S) & (t.arrival < WARMUP_S + MEASURE_S)]
        out.append(pd.DataFrame({"policy": p, "seed": int(s[1:]), "load": round(float(L[1:]), 2),
                                 "dwell_min": t.dwell.values / 60.0}))
    return pd.concat(out, ignore_index=True)


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    df = load_runs(src)
    n = df.groupby(["policy", "load"]).size()
    assert set(n.values) == {30} and len(n) == 18, f"expected 30 seeds for 18 policy x load cells, got {n.to_dict()}"
    assert df.complete.all() and (df.min_gap >= 3 - 1e-9).all()
    loads = sorted(df.load.unique())
    tab = df.groupby(["policy", "load"])[MEAS + ["optimal_share"]].mean()
    tab["n"] = n
    tab.round(4).to_csv(out / "summary.csv")
    rows = []
    for lab, a, b in COMPARE:
        for L in loads:
            for m in MEAS[:4]:
                rows.append({"question": lab, "a": a, "b": b, "load": L, "measure": m, **paired(df, a, b, m, L)})
    pr = pd.DataFrame(rows)
    for m in MEAS[:4]:
        sel = pr.measure == m
        pr.loc[sel, "p_holm"] = holm(pr.loc[sel, "p"].fillna(1.0).values)
    pr.round(4).to_csv(out / "paired.csv", index=False)

    # tails from the truck records (measured trucks only, as metrics.summarize)
    t = load_trucks(src)
    chk = t.groupby(["policy", "seed", "load"]).dwell_min.mean().rename("from_trucks").reset_index()
    chk = chk.merge(df[["policy", "seed", "load", "dwell_mean_min"]], on=["policy", "seed", "load"])
    gap = float((chk.from_trucks - chk.dwell_mean_min).abs().max())
    tails = t.groupby(["policy", "load", "seed"]).dwell_min.agg(
        p95=lambda x: x.quantile(0.95), over60=lambda x: (x > 60).mean()).reset_index()
    tails.groupby(["policy", "load"])[["p95", "over60"]].mean().round(4).to_csv(out / "tails.csv")
    tp = []
    for L in loads:
        a = tails[(tails.policy == "P4") & (tails.load == L)].set_index("seed")
        b = tails[(tails.policy == "P1") & (tails.load == L)].set_index("seed")
        for m in ("p95", "over60"):
            dd = (a[m] - b[m]).values * (100 if m == "over60" else 1)
            hw = stats.t.ppf(0.975, len(dd) - 1) * dd.std(ddof=1) / np.sqrt(len(dd))
            tp.append({"load": L, "measure": m, "P1": b[m].mean() * (100 if m == "over60" else 1),
                       "P4": a[m].mean() * (100 if m == "over60" else 1), "mean": dd.mean(), "hw": hw,
                       "wins": int((dd < 0).sum())})
    pd.DataFrame(tp).round(3).to_csv(out / "tails_paired.csv", index=False)

    # 3-4: switched-off variability vs the final (full-variability) runs, load 1.0, same seeds
    var_csv = Path(__file__).resolve().parent.parent / "reports/2026-11-19_variability_sources/runs.csv"
    vr = pd.read_csv(var_csv, encoding="utf-8-sig")
    full = df[df.load == 1.0].set_index(["policy", "seed"])
    vrow = []
    for model in ("handling", "agv", "travel", "mean"):
        sub = vr[vr.model == model].set_index(["policy", "seed"])
        for pol in ("P1", "P4"):
            for m in ("dwell_mean_min", "sea_late_sum_min", "sea_late_n"):
                idx = sub.loc[pol].index.intersection(full.loc[pol].index)
                dd = (sub.loc[pol].loc[idx, m] - full.loc[pol].loc[idx, m]).values
                mm, hh = dd.mean(), stats.t.ppf(0.975, len(dd) - 1) * dd.std(ddof=1) / np.sqrt(len(dd))
                vrow.append({"model": model, "policy": pol, "measure": m, "n": len(dd), "mean": mm, "hw": hh,
                             "rel": mm / full.loc[pol].loc[idx, m].mean()})
        eff = (sub.loc["P4", "dwell_mean_min"] - sub.loc["P1", "dwell_mean_min"]).mean()
        vrow.append({"model": model, "policy": "P4-P1", "measure": "dwell_mean_min", "n": 30, "mean": eff})
    vrow.append({"model": "full", "policy": "P4-P1", "measure": "dwell_mean_min", "n": 30,
                 "mean": (full.loc["P4", "dwell_mean_min"] - full.loc["P1", "dwell_mean_min"]).mean()})
    pd.DataFrame(vrow).round(4).to_csv(out / "variability.csv", index=False)

    # deck figure inputs
    per = {f"{p}|{L}|{s}": [r.dwell_mean_min, r.sea_late_sum_min]
           for p, L, s, r in ((r.policy, r.load, r.seed, r) for r in df.itertuples())}
    json.dump({"runs": per, "loads": loads}, open(out / "deck_data.json", "w"), ensure_ascii=False)
    (out / "checks.txt").write_text(
        f"runs: {len(df)} (6 policies x 3 loads x 30 seeds), all complete, min crane gap >= 3 bays\n"
        f"truck-record mean dwell vs run summary: max abs difference {gap:.2e} min\n"
        f"optimal share of rolling plans: {df.optimal_share.min():.3f} (min run) .. "
        f"{tab.optimal_share.dropna().min():.3f}-{tab.optimal_share.dropna().max():.3f} (policy x load means)\n"
        f"corr(sea_late_sum_min, qc_stop_min) = {np.corrcoef(df.sea_late_sum_min, df.qc_stop_min)[0, 1]:.4f}\n",
        encoding="utf-8")
    pd.set_option("display.width", 220)
    print(tab[["dwell_mean_min", "sea_late_sum_min", "sea_late_n", "n"]].round(1).to_string())
    print(pr[pr.measure.isin(["dwell_mean_min", "sea_late_sum_min", "sea_late_n"])]
          [["question", "load", "measure", "mean", "hw", "p_holm", "wins"]].round(3).to_string(index=False))
    print(pd.DataFrame(tp).round(2).to_string(index=False))
    print((out / "checks.txt").read_text())


if __name__ == "__main__":
    main()

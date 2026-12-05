#!/usr/bin/env python3
"""2 x 2 design: dispatching rule vs MILP sequencing  x  no sharing vs sharing (v7 deck).

    P1  rule, no sharing (current practice)      P1S rule + sharing (new, rule-based help)
    P2L MILP sequencing, no sharing              P2  MILP sequencing + sharing

Main runs: P1, P2L, P2 from results/main30_late (unchanged v4 code), P1S from results/ladder.
Usage:  python tools/analyze_ladder.py results/main30_late results/ladder results/capacity30 results/sens30 reports/2026-12-05_ladder

Paired by seed, a - b, mean, 95% t half-width, t-test p, Holm per measure over all comparisons x loads in one table.
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_main30 import holm, paired  # noqa: E402

POL = ["P1", "P1S", "P2L", "P2"]
LOADS = [0.75, 0.9, 1.0]
MEAS = ["dwell_mean_min", "dwell_p95_min", "sea_late_sum_min", "sea_late_n", "util_sea", "util_land",
        "rh_by_sea", "rh_n", "ldrh_by_land", "ldrh_n"]
WARMUP_S, MEASURE_S = 4 * 3600.0, 48 * 3600.0
# effects: (name, a, b)  -> a - b
EFFECTS = [("share_rule", "P1S", "P1"), ("share_milp", "P2", "P2L"),
           ("seq_noshare", "P2L", "P1"), ("seq_share", "P2", "P1S"), ("total", "P2", "P1")]


def load(dirs, variant=""):
    rows = []
    for d in dirs:
        for f in glob.glob(f"{d}/runs/*.json"):
            stem = Path(f).stem
            parts = stem.split("_")
            tail = "_".join(parts[4:])
            if tail != variant:
                continue
            r = json.load(open(f, encoding="utf-8"))["flat"]
            if r.get("policy") not in POL:
                continue
            rows.append({k: r.get(k) for k in ["policy", "seed", "load", "complete", "min_gap"] + MEAS})
    df = pd.DataFrame(rows).drop_duplicates(["policy", "seed", "load"])
    df["load"] = df.load.astype(float).round(2)
    return df


def tails(dirs):
    out = []
    for d in dirs:
        for f in glob.glob(f"{d}/trucks/*_d60.csv.gz"):
            stem = Path(f).name.replace(".csv.gz", "")
            if stem.count("_") != 3:
                continue
            p, s, L, _ = stem.split("_")
            if p not in POL:
                continue
            t = pd.read_csv(f)
            t = t[(t.arrival >= WARMUP_S) & (t.arrival < WARMUP_S + MEASURE_S)]
            out.append(dict(policy=p, seed=int(s[1:]), load=round(float(L[1:]), 2),
                            over60=float((t.dwell / 60 > 60).mean()), p95=float(np.percentile(t.dwell / 60, 95))))
    return pd.DataFrame(out)


def effect_table(df, meas, loads, effects=EFFECTS):
    rows = []
    for m in meas:
        block = []
        for name, a, b in effects:
            for L in loads:
                r = paired(df, a, b, m, L)
                block.append(dict(measure=m, effect=name, a=a, b=b, load=L, **r))
        adj = holm([x["p"] for x in block])
        for x, q in zip(block, adj):
            x["p_holm"] = q
        rows += block
    return pd.DataFrame(rows)


def crossing(curve, target):
    """Load at which a monotone dwell curve reaches target (linear interpolation)."""
    c = curve.sort_index()
    for (l0, y0), (l1, y1) in zip(c.items(), list(c.items())[1:]):
        if y0 <= target <= y1:
            return l0 + (target - y0) / (y1 - y0) * (l1 - l0)
    return np.nan


def main():
    main_dir, lad, cap, sens, out = map(Path, sys.argv[1:6])
    out.mkdir(parents=True, exist_ok=True)
    dirs = [main_dir, lad]
    df = load(dirs)
    df = df[df.load.isin(LOADS)]
    n = df.groupby(["policy", "load"]).size().unstack()
    print(n)
    summ = df.groupby(["policy", "load"])[MEAS].mean().reset_index()
    summ.to_csv(out / "summary.csv", index=False)
    eff = effect_table(df, ["dwell_mean_min", "sea_late_sum_min", "sea_late_n"], LOADS)
    # interaction: (P2 - P2L) - (P1S - P1)
    inter = []
    for m in ["dwell_mean_min", "sea_late_sum_min", "sea_late_n"]:
        for L in LOADS:
            w = df[df.load == L].pivot(index="seed", columns="policy", values=m).dropna()
            d = (w.P2 - w.P2L) - (w.P1S - w.P1)
            from scipy import stats
            hw = stats.t.ppf(0.975, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
            inter.append(dict(measure=m, load=L, n=len(d), mean=d.mean(), hw=hw, p=stats.ttest_1samp(d, 0).pvalue))
    eff.to_csv(out / "effects.csv", index=False)
    pd.DataFrame(inter).to_csv(out / "interaction.csv", index=False)

    tl = tails(dirs)
    tl = tl[tl.load.isin(LOADS)]
    tl.groupby(["policy", "load"])[["over60", "p95"]].mean().reset_index().to_csv(out / "tails.csv", index=False)

    # who did the relocations
    sh = df.assign(rh_sea_share=df.rh_by_sea / df.rh_n, ldrh_land_share=df.ldrh_by_land / df.ldrh_n)
    sh.groupby(["policy", "load"])[["rh_sea_share", "ldrh_land_share", "util_sea", "util_land"]].mean() \
        .reset_index().to_csv(out / "sharing_shares.csv", index=False)

    # mean model at load 1.0 (switched-off variability, same seeds)
    mm = load([lad], "mean")
    var = df[df.load == 1.0]
    mrows = []
    for p in ("P1", "P1S", "P2"):          # P2L mean-model runs were stopped early (7 seeds): not used
        x = mm[mm.policy == p].set_index("seed")
        y = var[var.policy == p].set_index("seed")
        idx = x.index.intersection(y.index)
        for m in ["dwell_mean_min", "sea_late_sum_min", "sea_late_n"]:
            d = (x.loc[idx, m] - y.loc[idx, m]).values
            if len(d) < 2:
                continue
            from scipy import stats
            hw = stats.t.ppf(0.975, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))
            mrows.append(dict(policy=p, measure=m, n=len(d), var_mean=y.loc[idx, m].mean(), mean_model=x.loc[idx, m].mean(),
                              diff=d.mean(), hw=hw, p=stats.ttest_1samp(d, 0).pvalue))
    pd.DataFrame(mrows).to_csv(out / "mean_model.csv", index=False)
    # effects under mean vs variable model (P2 - P1 etc.)
    me = []
    for tag, frame in (("variable", var), ("mean", mm)):
        for name, a, b in [x for x in EFFECTS if "P2L" not in x]:
            for m in ["dwell_mean_min", "sea_late_sum_min"]:
                r = paired(frame, a, b, m, 1.0)
                me.append(dict(model=tag, effect=name, measure=m, **r))
    pd.DataFrame(me).to_csv(out / "mean_model_effects.csv", index=False)

    # capacity: mean dwell by load, all four policies
    cp = pd.concat([load([main_dir, lad, cap])])
    curve = cp.groupby(["policy", "load"]).dwell_mean_min.agg(["mean", "count"]).reset_index()
    curve.to_csv(out / "capacity_curve.csv", index=False)
    target = curve[(curve.policy == "P1") & (curve.load == 0.9)]["mean"].iloc[0]
    caprows = []
    for p in POL:
        c = curve[curve.policy == p].set_index("load")["mean"]
        caprows.append(dict(policy=p, target=target, load_at_target=crossing(c, target)))
    pd.DataFrame(caprows).to_csv(out / "capacity.csv", index=False)

    # relocation-volume sensitivity of both sharing effects
    srows = []
    for g in ("gorh0.5", "", "gorh1.4"):
        f = load([lad, sens], g) if g else df
        for L in (0.9, 1.0):
            for name, a, b in EFFECTS[:2]:
                r = paired(f, a, b, "dwell_mean_min", L)
                srows.append(dict(scale=g or "base", load=L, effect=name, **r))
    pd.DataFrame(srows).to_csv(out / "sensitivity.csv", index=False)
    deck = dict(summary=summ.to_dict("records"), effects=eff.to_dict("records"), interaction=inter,
                mean_model=mrows, capacity=caprows, curve=curve.to_dict("records"), sensitivity=srows)
    (out / "deck_data.json").write_text(json.dumps(deck, default=float, indent=1), encoding="utf-8")
    print("min_gap >= 3:", bool((df.min_gap >= 3 - 1e-9).all()), " complete:", bool(df.complete.all()))


if __name__ == "__main__":
    main()

"""Seaside peak and export-relocation sensitivity (2026-11-19).

Base = main experiment (seeds 1-10). Scenarios: sea_scale 1.25, go_rh_scale 0.5 and 1.4.

    python tools/analyze_night.py results/v3_main results/v4_night reports/2026-11-19_sensitivity_night
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

POLS = ["P1", "P2", "P2L", "P4", "P4L"]
SCEN = ["기준", "해측 ×1.25", "반출 리로 ×0.5", "반출 리로 ×1.4"]
COMP = [("롤링 (P2L − P1)", "P2L", "P1"), ("분담 (P2 − P2L)", "P2", "P2L"), ("게이트 정보 (P4 − P2)", "P4", "P2"),
        ("분담, 정보 있을 때 (P4 − P4L)", "P4", "P4L"), ("전체 (P4 − P1)", "P4", "P1")]
MEAS = ["dwell_mean_min", "qc_stop_min", "ldrh_stop_min", "sea_late_n", "util_land", "util_sea",
        "rh_n", "rh_by_sea", "ldrh_n", "ldrh_by_land", "rh_pre"]


def scen(r):
    if r.get("sea_scale", 1.0) != 1.0:
        return f"해측 ×{r['sea_scale']:g}"
    if r.get("go_rh_scale", 1.0) != 1.0:
        return f"반출 리로 ×{r['go_rh_scale']:g}"
    return "기준"


def load(v3, night):
    rows = []
    for d in (v3, night):
        for f in glob.glob(f"{d}/runs/*.json"):
            r = json.load(open(f))["flat"]
            if r["policy"] in POLS and r["seed"] <= 10 and r["load"] in (0.9, 1.0) and r.get("ld_rh_scale", 1.0) == 1.0:
                rows.append({"scenario": scen(r), **{k: r.get(k, np.nan) for k in ["policy", "seed", "load"] + MEAS}})
    return pd.DataFrame(rows).drop_duplicates(["scenario", "policy", "seed", "load"])


def pdiff(x, y):
    i = x.index.intersection(y.index)
    d = (x[i] - y[i]).values
    n = len(d)
    if n < 2:
        return np.nan, np.nan, n, np.nan
    hw = stats.t.ppf(0.975, n - 1) * d.std(ddof=1) / np.sqrt(n)
    p = stats.ttest_1samp(d, 0).pvalue if d.std() > 0 else 0.0
    return d.mean(), hw, n, p


def main():
    v3, night, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "DejaVu Sans"]
    df = load(v3, night)
    df["go_sea_share"] = df.rh_by_sea / df.rh_n
    df["ld_land_share"] = df.ldrh_by_land / df.ldrh_n
    summ = df.groupby(["scenario", "load", "policy"])[MEAS + ["go_sea_share", "ld_land_share"]].mean()
    summ["n"] = df.groupby(["scenario", "load", "policy"]).size()
    summ.round(3).to_csv(out / "summary.csv")

    def series(s, pol, L, m="dwell_mean_min"):
        return df[(df.scenario == s) & (df.policy == pol) & (df.load == L)].set_index("seed")[m]

    rows = []
    for s in SCEN:
        for L in (0.9, 1.0):
            for lab, a, b in COMP:
                for m in ("dwell_mean_min", "qc_stop_min", "sea_late_n"):
                    mu, hw, n, p = pdiff(series(s, a, L, m), series(s, b, L, m))
                    rows.append({"scenario": s, "load": L, "comparison": lab, "measure": m, "mean": mu, "hw": hw, "n": n, "p": p})
    eff = pd.DataFrame(rows)
    eff.round(3).to_csv(out / "effects.csv", index=False)
    # scenario minus base, same policy
    rows = []
    for s in SCEN[1:]:
        for L in (0.9, 1.0):
            for pol in POLS:
                for m in ("dwell_mean_min", "qc_stop_min", "sea_late_n", "util_sea", "util_land"):
                    mu, hw, n, p = pdiff(series(s, pol, L, m), series("기준", pol, L, m))
                    rows.append({"scenario": s, "load": L, "policy": pol, "measure": m, "mean": mu, "hw": hw, "n": n, "p": p})
    vs = pd.DataFrame(rows)
    vs.round(3).to_csv(out / "vs_base.csv", index=False)

    # figure: effect decomposition by scenario
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
    cols = {"롤링 (P2L − P1)": "#2f6fbd", "분담 (P2 − P2L)": "#b8432f", "게이트 정보 (P4 − P2)": "#d4762c"}
    for ax, L in zip(axes, (0.9, 1.0)):
        x = np.arange(len(SCEN))
        for k, (lab, c) in enumerate(cols.items()):
            e = eff[(eff.load == L) & (eff.comparison == lab) & (eff.measure == "dwell_mean_min")].set_index("scenario").reindex(SCEN)
            ax.bar(x + (k - 1) * 0.26, -e["mean"], 0.26, yerr=e["hw"], color=c, capsize=2, label=lab if L == 0.9 else None,
                   error_kw={"lw": 0.8})
        ax.set_xticks(x, SCEN, fontsize=8)
        ax.set_title(f"부하 {L:.1f}", fontsize=10, loc="left")
        ax.axhline(0, color="#57606a", lw=0.6)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e5e8eb", lw=0.6)
        ax.set_axisbelow(True)
    axes[0].set_ylabel("체류 감소(분, 클수록 좋음)", fontsize=8)
    axes[0].legend(fontsize=8, frameon=False)
    fig.suptitle("시나리오별 효과 분해 (seed 10개, 오차막대 = 95% 신뢰구간)", fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out / "fig_effects_by_scenario.png", dpi=170)
    d = summ.reset_index()
    print(d.pivot_table(index=["scenario", "load"], columns="policy", values="dwell_mean_min").round(1).to_string())
    print(d.pivot_table(index=["scenario", "load"], columns="policy", values="qc_stop_min").round(0).to_string())
    print(d.pivot_table(index=["scenario", "load"], columns="policy", values="sea_late_n").round(1).to_string())
    print(d[d.policy.isin(["P2", "P4"])].pivot_table(index=["scenario", "load"], columns="policy", values="go_sea_share").round(3).to_string())
    print(d[d.policy.isin(["P1", "P4"])].pivot_table(index=["scenario", "load"], columns="policy", values=["util_sea", "util_land"]).round(2).to_string())
    print(eff[eff.measure == "dwell_mean_min"].round(2).to_string(index=False))


if __name__ == "__main__":
    main()

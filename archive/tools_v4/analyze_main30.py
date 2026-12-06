"""Main experiment with 30 seeds: v3 runs (seeds 1-10) + v4 runs of the same code defaults (seeds 11-30).

Outputs the policy table, the paired comparisons that answer the three research questions (with Holm
correction over the family), the replication check (seeds needed for the target precision, from the
10-seed pilot and from all 30), and the effect decomposition figure.

    python tools/analyze_main30.py results/v3_main results/v4_main30 reports/2026-11-18_main30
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

MEAS = {"dwell_mean_min": "트럭 평균 체류(분)", "qc_stop_min": "QC 정지(분/48h)", "ldrh_stop_min": "적하 리로케이션 탓 QC 정지(분/48h)",
        "sea_late_n": "해측 마감 초과(건)", "util_land": "육측 YC 가동률", "util_sea": "해측 YC 가동률",
        "rh_by_sea": "반출 리로케이션 중 해측 YC(개)", "ldrh_by_land": "적하 리로케이션 중 육측 YC(개)", "rh_pre": "도착 전 반출 리로케이션(개)"}
# research questions: (label, a, b) -> a - b
COMPARE = [("RQ1 롤링 계획 (분담 없이)", "P2L", "P1"),
           ("RQ2 리로케이션 작업 분담", "P2", "P2L"),
           ("RQ3 게이트 사전 정보 (롤링)", "P4", "P2"),
           ("RQ3 게이트 사전 정보 (실시간)", "P3", "P1"),
           ("RQ2 분담 (게이트 정보 있을 때)", "P4", "P4L"),
           ("전체: 제안 vs 기준", "P4", "P1")]


def load(dirs):
    rows = []
    for d in dirs:
        for f in glob.glob(f"{d}/runs/*.json"):
            r = json.load(open(f))["flat"]
            if r.get("ld_rh_scale", 1.0) != 1.0:
                continue
            rows.append(r)
    df = pd.DataFrame(rows).drop_duplicates(["policy", "seed", "load"])
    return df


def paired(df, a, b, m, load, seeds=None):
    x = df[(df.policy == a) & (df.load == load)].set_index("seed")[m]
    y = df[(df.policy == b) & (df.load == load)].set_index("seed")[m]
    idx = x.index.intersection(y.index)
    if seeds is not None:
        idx = idx.intersection(seeds)
    d = (x[idx] - y[idx]).values
    n = len(d)
    if n < 2:
        return dict(n=n, mean=np.nan, sd=np.nan, hw=np.nan, p=np.nan, wins=0)
    sd = d.std(ddof=1)
    hw = stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)
    p = stats.ttest_1samp(d, 0).pvalue if sd > 0 else 0.0
    return dict(n=n, mean=d.mean(), sd=sd, hw=hw, p=p, wins=int((d < 0).sum()))


def holm(p):
    p = np.asarray(p, float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    m = len(p)
    run = 0.0
    for k, i in enumerate(order):
        run = max(run, (m - k) * p[i])
        adj[i] = min(1.0, run)
    return adj


def main():
    v3, v4, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "DejaVu Sans"]
    df = load([v3, v4])
    loads = sorted(df.load.unique())
    # 1. policy table
    tab = df.groupby(["policy", "load"])[list(MEAS)].mean()
    tab["n"] = df.groupby(["policy", "load"]).size()
    tab.round(3).to_csv(out / "summary.csv")
    # 2. paired comparisons, Holm over the dwell family
    rows = []
    for lab, a, b in COMPARE:
        for L in loads:
            for m in MEAS:
                r = paired(df, a, b, m, L)
                rows.append({"question": lab, "a": a, "b": b, "load": L, "measure": m, **r})
    pr = pd.DataFrame(rows)
    for m in MEAS:
        sel = pr.measure == m
        pr.loc[sel, "p_holm"] = holm(pr.loc[sel, "p"].fillna(1.0).values)
    pr.round(4).to_csv(out / "paired.csv", index=False)
    # 3. replication check: seeds needed so that the 95% half-width <= 25% of |effect| (and <= 2 min for dwell)
    rep = []
    for lab, a, b in COMPARE:
        for L in loads:
            pilot = paired(df, a, b, "dwell_mean_min", L, seeds=range(1, 11))
            full = paired(df, a, b, "dwell_mean_min", L)
            for name, r in (("pilot 10", pilot), ("all", full)):
                if not np.isfinite(r["sd"]):
                    continue
                E_rel = 0.25 * abs(r["mean"])
                n_rel = int(np.ceil((1.96 * r["sd"] / E_rel) ** 2)) if E_rel > 0 else np.nan
                n_abs = int(np.ceil((1.96 * r["sd"] / 2.0) ** 2))
                rep.append({"question": lab, "a": a, "b": b, "load": L, "basis": name, "n": r["n"], "mean": r["mean"],
                            "sd": r["sd"], "hw": r["hw"], "n_for_25pct": n_rel, "n_for_2min": n_abs})
    rep = pd.DataFrame(rep)
    rep.round(3).to_csv(out / "replications.csv", index=False)
    # 4. decomposition figure: P1 -> P2L (rolling) -> P2 (sharing) -> P4 (gate info)
    comps = [("롤링 계획\n(P2L − P1)", "P2L", "P1", "#2f6fbd"), ("리로케이션 작업 분담\n(P2 − P2L)", "P2", "P2L", "#b8432f"),
             ("게이트 사전 정보\n(P4 − P2)", "P4", "P2", "#d4762c")]
    fig, axes = plt.subplots(1, len(loads), figsize=(3.6 * len(loads), 3.6), sharey=True)
    for ax, L in zip(np.atleast_1d(axes), loads):
        p1 = tab.loc[("P1", L), "dwell_mean_min"]
        level = p1
        ax.bar(0, p1, 0.6, color="#9aa4ae")
        ax.text(0, p1 + 1, f"{p1:.1f}", ha="center", fontsize=8)
        for k, (name, a, b, c) in enumerate(comps, start=1):
            r = paired(df, a, b, "dwell_mean_min", L)
            new = level + r["mean"]
            ax.bar(k, new - level, 0.6, bottom=level, color=c)
            ax.errorbar(k, new, yerr=r["hw"], color="#1f2328", capsize=3, lw=1)
            ax.text(k + 0.33, (level + new) / 2, f"{r['mean']:+.1f}", fontsize=8, va="center")
            level = new
        p4 = tab.loc[("P4", L), "dwell_mean_min"]
        ax.bar(4, p4, 0.6, color="#57606a")
        ax.text(4, p4 + 1, f"{p4:.1f}", ha="center", fontsize=8)
        ax.set_xticks(range(5), ["P1", "롤링", "분담", "정보", "P4"], fontsize=8)
        ax.set_title(f"부하 {L:.2f}".rstrip("0") if round(L * 10) != L * 10 else f"부하 {L:.1f}", fontsize=10, loc="left")
        ax.set_ylim(0, tab.xs("P1", level=0)["dwell_mean_min"].max() * 1.12)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e5e8eb", lw=0.6)
        ax.set_axisbelow(True)
    np.atleast_1d(axes)[0].set_ylabel("트럭 평균 체류(분)", fontsize=8)
    fig.suptitle("P1 → P4 체류 감소를 세 요인으로 나눔 (seed 30개, 오차막대 = 95% 신뢰구간)", fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out / "fig_decomposition.png", dpi=170)
    print(tab[["dwell_mean_min", "qc_stop_min", "ldrh_stop_min", "n"]].round(1).to_string())
    print(pr[pr.measure.isin(["dwell_mean_min", "qc_stop_min", "ldrh_stop_min"])][["question", "load", "measure", "n", "mean", "hw", "p_holm", "wins"]].round(3).to_string(index=False))
    print(rep.round(2).to_string(index=False))


if __name__ == "__main__":
    main()

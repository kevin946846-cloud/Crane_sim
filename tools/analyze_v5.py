"""v5 main experiment (tracked stacks) and its comparison with v4 (drawn rehandles).

    python tools/analyze_v5.py results/v5_main30 reports/2026-12-01_v5_main30 [results/v3_main results/v4_main30]

Writes the same tables as analyze_main30.py for v5 (summary.csv, paired.csv with Holm correction,
fig_decomposition.png), plus
  * v4_vs_v5.csv: the research-question comparisons side by side (mean and 95% half-width, seed 1-30);
  * rehandles.csv: rehandles per policy and load (v5: an outcome; v4: an input), and the paired change
    against P1 (do the policies create or save rehandles?).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_main30 as A  # noqa: E402

RH = {"rh_n": "반출 리로케이션(개, 창 안 트럭)", "ldrh_n": "적하 리로케이션(개, 창 안 적하)",
      "yard_go_rh_mean": "반출 박스당 리로케이션(스냅숏)", "yard_ld_rh_mean": "적하 박스당 리로케이션(스냅숏)",
      "yard_n_wait": "위 반출·적하 박스를 기다린 경우", "yard_n_relocated_out": "옮겨진 반출·적하 박스"}


def main():
    v5dir, out = Path(sys.argv[1]), Path(sys.argv[2])
    v4dirs = [Path(x) for x in sys.argv[3:]] or [Path("results/v3_main"), Path("results/v4_main30")]
    out.mkdir(parents=True, exist_ok=True)
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "DejaVu Sans"]
    v5 = A.load([v5dir])
    v4 = A.load(v4dirs)
    v4 = v4[v4.seed.between(1, 30)]
    loads = sorted(v5.load.unique())
    n_runs = v5.groupby(["policy", "load"]).size()
    print("v5 runs per policy x load:\n", n_runs.unstack().to_string())

    # 1. summary and paired comparisons (same family and Holm correction as v4)
    tab = v5.groupby(["policy", "load"])[list(A.MEAS)].mean()
    tab["n"] = n_runs
    tab.round(3).to_csv(out / "summary.csv")
    rows = []
    for lab, a, b in A.COMPARE:
        for L in loads:
            for m in A.MEAS:
                rows.append({"question": lab, "a": a, "b": b, "load": L, "measure": m, **A.paired(v5, a, b, m, L)})
    pr = pd.DataFrame(rows)
    for m in A.MEAS:
        sel = pr.measure == m
        pr.loc[sel, "p_holm"] = A.holm(pr.loc[sel, "p"].fillna(1.0).values)
    pr.round(4).to_csv(out / "paired.csv", index=False)

    # 2. v4 vs v5 side by side
    cmp_rows = []
    for lab, a, b in A.COMPARE:
        for L in loads:
            for m in ("dwell_mean_min", "qc_stop_min", "ldrh_stop_min", "sea_late_n"):
                r4, r5 = A.paired(v4, a, b, m, L), A.paired(v5, a, b, m, L)
                cmp_rows.append({"question": lab, "a": a, "b": b, "load": L, "measure": m,
                                 "v4_mean": r4["mean"], "v4_hw": r4["hw"], "v4_n": r4["n"], "v4_wins": r4["wins"],
                                 "v5_mean": r5["mean"], "v5_hw": r5["hw"], "v5_n": r5["n"], "v5_wins": r5["wins"],
                                 "v5_p": r5["p"]})
    cmp = pd.DataFrame(cmp_rows)
    cmp.round(3).to_csv(out / "v4_vs_v5.csv", index=False)
    lev = []
    for L in loads:
        for pol in ("P1", "P2L", "P2", "P3", "P4L", "P4"):
            x4 = v4[(v4.policy == pol) & (v4.load == L)]
            x5 = v5[(v5.policy == pol) & (v5.load == L)]
            lev.append({"policy": pol, "load": L, "v4_dwell": x4.dwell_mean_min.mean(), "v5_dwell": x5.dwell_mean_min.mean(),
                        "v4_qc_stop": x4.qc_stop_min.mean(), "v5_qc_stop": x5.qc_stop_min.mean(),
                        "v4_rh": x4.rh_n.mean() + x4.ldrh_n.mean(), "v5_rh": x5.rh_n.mean() + x5.ldrh_n.mean()})
    lev = pd.DataFrame(lev)
    lev.round(2).to_csv(out / "levels_v4_v5.csv", index=False)

    # 3. rehandles: per policy, and paired change against P1
    cols = [c for c in RH if c in v5.columns]
    rh = v5.groupby(["policy", "load"])[cols].mean()
    rh.round(3).to_csv(out / "rehandles.csv")
    rhp = []
    for L in loads:
        for pol in ("P2L", "P2", "P3", "P4L", "P4"):
            v5["rh_total"] = v5.rh_n + v5.ldrh_n
            r = A.paired(v5, pol, "P1", "rh_total", L)
            rhp.append({"policy": pol, "vs": "P1", "load": L, **r})
    pd.DataFrame(rhp).round(3).to_csv(out / "rehandles_paired.csv", index=False)

    # 4. decomposition figure (same layout as v4)
    comps = [("롤링", "P2L", "P1", "#2A5FA8"), ("분담", "P2", "P2L", "#1F3A5F"), ("정보", "P4", "P2", "#9DB4D3")]
    fig, axes = plt.subplots(1, len(loads), figsize=(3.6 * len(loads), 3.6), sharey=True)
    for ax, L in zip(np.atleast_1d(axes), loads):
        if ("P1", L) not in tab.index or ("P4", L) not in tab.index:
            continue
        p1 = tab.loc[("P1", L), "dwell_mean_min"]
        level = p1
        ax.bar(0, p1, 0.6, color="#9aa4ae")
        ax.text(0, p1 + 1, f"{p1:.1f}", ha="center", fontsize=8)
        for k, (name, a, b, c) in enumerate(comps, start=1):
            r = A.paired(v5, a, b, "dwell_mean_min", L)
            new = level + r["mean"]
            ax.bar(k, new - level, 0.6, bottom=level, color=c)
            ax.errorbar(k, new, yerr=r["hw"], color="#1f2328", capsize=3, lw=1)
            ax.text(k + 0.33, (level + new) / 2, f"{r['mean']:+.1f}", fontsize=8, va="center")
            level = new
        p4 = tab.loc[("P4", L), "dwell_mean_min"]
        ax.bar(4, p4, 0.6, color="#57606a")
        ax.text(4, p4 + 1, f"{p4:.1f}", ha="center", fontsize=8)
        ax.set_xticks(range(5), ["P1", "롤링", "분담", "정보", "P4"], fontsize=8)
        ax.set_title(f"부하 {L:g}", fontsize=10, loc="left")
        ax.set_ylim(0, tab.xs("P1", level=0)["dwell_mean_min"].max() * 1.12)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e5e8eb", lw=0.6)
        ax.set_axisbelow(True)
    np.atleast_1d(axes)[0].set_ylabel("트럭 평균 체류(분)", fontsize=8)
    fig.suptitle("v5(적재 추적) P1 → P4 체류 감소 분해 (seed 30, 오차막대 = 95% 신뢰구간)", fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out / "fig_decomposition.png", dpi=170)

    pd.set_option("display.width", 200)
    print(lev.round(1).to_string(index=False))
    print(cmp[cmp.measure.isin(["dwell_mean_min", "qc_stop_min"])]
          [["question", "load", "measure", "v4_mean", "v4_hw", "v5_mean", "v5_hw", "v5_n", "v5_wins", "v5_p"]]
          .round(2).to_string(index=False))
    print(rh.round(2).to_string())
    print(pd.DataFrame(rhp).round(2)[["policy", "load", "n", "mean", "hw", "p"]].to_string(index=False))


if __name__ == "__main__":
    main()

"""Mean model vs model with variability (2026-11-18).

Mean model: crane handling times, AGV arrivals and gate-to-block travel at their means; vessel and truck
arrivals stay random (same draws). Compares levels, policy effects and the planned-time execution penalty.

    python tools/analyze_mean.py results/v4_mean results/v3_main results/v4_roll reports/2026-11-18_mean_model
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


def runs(d, pat="*.json"):
    return [json.load(open(f))["flat"] | {"file": Path(f).stem} for f in glob.glob(f"{d}/runs/{pat}")]


def main():
    mean_d, v3_d, roll_d, out = (Path(x) for x in sys.argv[1:5])
    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "DejaVu Sans"]
    m = pd.DataFrame(runs(mean_d))
    m["variant"] = np.where(m.file.str.contains("exectime"), m.policy + " 시각 고수", m.policy)
    m["model"] = "평균"
    v = pd.DataFrame([r for r in runs(v3_d) if r["seed"] <= 10 and r["load"] in (0.9, 1.0)
                      and r["policy"] in ("P1", "P2", "P2L", "P4")])
    v["variant"] = v.policy
    t = pd.DataFrame([r for r in runs(roll_d, "*exectime*.json")])
    t["variant"] = "P4 시각 고수"
    v = pd.concat([v, t], ignore_index=True)
    v["model"] = "변동"
    df = pd.concat([m, v], ignore_index=True)[["model", "variant", "seed", "load", "dwell_mean_min", "qc_stop_min",
                                                  "sea_late_n", "util_land", "util_sea"]]
    df.to_csv(out / "runs.csv", index=False)
    lv = df.groupby(["model", "variant", "load"])[["dwell_mean_min", "qc_stop_min", "sea_late_n"]].mean().unstack(0)
    lv.round(2).to_csv(out / "levels.csv")

    def diff(model, a, b, load, meas="dwell_mean_min"):
        x = df[(df.model == model) & (df.variant == a) & (df.load == load)].set_index("seed")[meas]
        y = df[(df.model == model) & (df.variant == b) & (df.load == load)].set_index("seed")[meas]
        i = x.index.intersection(y.index)
        d = (x[i] - y[i]).values
        n = len(d)
        hw = stats.t.ppf(0.975, n - 1) * d.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
        return d.mean(), hw, n

    comps = [("전체 효과 P4 − P1", "P4", "P1"), ("롤링 P2L − P1", "P2L", "P1"), ("분담 P2 − P2L", "P2", "P2L"),
             ("게이트 정보 P4 − P2", "P4", "P2"), ("시각 고수의 손해 P4 시각 고수 − P4", "P4 시각 고수", "P4")]
    rows = []
    for lab, a, b in comps:
        for L in (0.9, 1.0):
            for model in ("변동", "평균"):
                mu, hw, n = diff(model, a, b, L)
                rows.append({"comparison": lab, "load": L, "model": model, "mean": mu, "hw": hw, "n": n})
    # the same policy, mean model minus variable model (paired by seed: same arrivals)
    for pol in ("P1", "P2L", "P2", "P4", "P4 시각 고수"):
        for L in (0.9, 1.0):
            x = df[(df.model == "평균") & (df.variant == pol) & (df.load == L)].set_index("seed").dwell_mean_min
            y = df[(df.model == "변동") & (df.variant == pol) & (df.load == L)].set_index("seed").dwell_mean_min
            i = x.index.intersection(y.index)
            d = (x[i] - y[i]).values
            n = len(d)
            hw = stats.t.ppf(0.975, n - 1) * d.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
            rows.append({"comparison": f"평균 모형 − 변동 모형 ({pol})", "load": L, "model": "", "mean": d.mean(), "hw": hw, "n": n})
    res = pd.DataFrame(rows)
    res.round(2).to_csv(out / "comparisons.csv", index=False)

    # figure: dwell by policy, mean vs variable, both loads
    pols = ["P1", "P2L", "P2", "P4", "P4 시각 고수"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
    for ax, L in zip(axes, (0.9, 1.0)):
        x = np.arange(len(pols))
        for k, (model, c) in enumerate((("평균", "#9aa4ae"), ("변동", "#2f6fbd"))):
            vals = [df[(df.model == model) & (df.variant == p) & (df.load == L)].dwell_mean_min.mean() for p in pols]
            ax.bar(x + (k - 0.5) * 0.38, vals, 0.38, color=c, label=f"{model} 모형" if L == 0.9 else None)
            for xi, vv in zip(x, vals):
                ax.text(xi + (k - 0.5) * 0.38, vv + 1, f"{vv:.0f}", ha="center", fontsize=7)
        ax.set_xticks(x, pols, fontsize=8)
        ax.set_title(f"부하 {L:.1f}", fontsize=10, loc="left")
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e5e8eb", lw=0.6)
        ax.set_axisbelow(True)
    axes[0].set_ylabel("트럭 평균 체류(분)", fontsize=8)
    axes[0].legend(fontsize=8, frameon=False)
    fig.suptitle("평균 모형(작업시간·AGV·주행 고정) 대 변동 모형, seed 1~10", fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out / "fig_mean_vs_var.png", dpi=170)
    print(lv.round(1).to_string())
    print(res.round(2).to_string(index=False))


if __name__ == "__main__":
    main()

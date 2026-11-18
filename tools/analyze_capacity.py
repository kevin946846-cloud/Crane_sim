"""Capacity curve (2026-11-18): mean truck dwell against load for P1, P2 and P4 (seeds 1-10), and how much
more truck traffic each policy can take at the same service level.

    python tools/analyze_capacity.py results/v3_main results/v4_capacity reports/2026-11-18_capacity
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

POL = {"P1": ("P1 기준", "#9aa4ae"), "P2": ("P2 롤링 + 분담", "#5aa0e0"), "P4": ("P4 제안", "#2f6fbd")}


def load_runs(dirs):
    rows = []
    for d in dirs:
        for f in glob.glob(f"{d}/runs/*.json"):
            r = json.load(open(f))["flat"]
            if r["policy"] in POL and r["seed"] <= 10 and r.get("ld_rh_scale", 1.0) == 1.0:
                rows.append({k: r[k] for k in ("policy", "seed", "load", "dwell_mean_min", "util_land", "qc_stop_min")})
    return pd.DataFrame(rows).drop_duplicates(["policy", "seed", "load"])


def capacity(curve: pd.Series, target: float) -> float:
    """Load at which the mean dwell curve reaches ``target`` (linear interpolation; nan if outside)."""
    x, y = curve.index.values, curve.values
    for i in range(len(x) - 1):
        if (y[i] - target) * (y[i + 1] - target) <= 0 and y[i + 1] != y[i]:
            return float(x[i] + (target - y[i]) * (x[i + 1] - x[i]) / (y[i + 1] - y[i]))
    return float("nan")


def main():
    v3, cap, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "DejaVu Sans"]
    df = load_runs([v3, cap])
    df = df[df.groupby(["policy", "load"]).seed.transform("count") == 10]
    tab = df.pivot_table(index="load", columns="policy", values="dwell_mean_min", aggfunc="mean")
    tab.round(2).to_csv(out / "dwell_by_load.csv")
    util = df.pivot_table(index="load", columns="policy", values="util_land", aggfunc="mean")
    seeds = sorted(df.seed.unique())
    rng = np.random.default_rng(0)
    targets = {"P1의 부하 0.9 수준": float(tab.loc[0.9, "P1"]), "30분": 30.0, "45분": 45.0}
    res = []
    for name, T in targets.items():
        base = {p: capacity(tab[p].dropna(), T) for p in POL}
        boots = {p: [] for p in POL}
        for _ in range(2000):
            s = rng.choice(seeds, len(seeds))
            sub = pd.concat([df[df.seed == k] for k in s])
            t = sub.pivot_table(index="load", columns="policy", values="dwell_mean_min", aggfunc="mean")
            for p in POL:
                boots[p].append(capacity(t[p].dropna(), T))
        for p in POL:
            b = np.array(boots[p])
            ratio = np.array(boots[p]) / np.array(boots["P1"]) - 1
            res.append({"target": name, "target_min": T, "policy": p, "load": base[p],
                        "load_lo": np.nanpercentile(b, 2.5), "load_hi": np.nanpercentile(b, 97.5),
                        "gain_vs_P1": base[p] / base["P1"] - 1 if base["P1"] == base["P1"] else np.nan,
                        "gain_lo": np.nanpercentile(ratio, 2.5), "gain_hi": np.nanpercentile(ratio, 97.5),
                        "boot_valid": float(np.mean(np.isfinite(b)))})
    res = pd.DataFrame(res)
    res.round(3).to_csv(out / "capacity.csv", index=False)

    fig, ax = plt.subplots(figsize=(7, 4))
    for p, (lab, c) in POL.items():
        g = df[df.policy == p].groupby("load").dwell_mean_min
        m, s, n = g.mean(), g.std(), g.count()
        hw = 2.262 * s / np.sqrt(n)
        ax.plot(m.index, m.values, "-o", color=c, label=lab, ms=4)
        ax.fill_between(m.index, m - hw, m + hw, color=c, alpha=0.15, lw=0)
    T = targets["P1의 부하 0.9 수준"]
    ax.axhline(T, color="#57606a", lw=0.8, ls="--")
    r = res[res.target == "P1의 부하 0.9 수준"].set_index("policy")
    for p in ("P1", "P4"):
        if np.isfinite(r.loc[p, "load"]):
            ax.plot([r.loc[p, "load"]] * 2, [0, T], color=POL[p][1], lw=0.8, ls=":")
    ax.text(0.755, T + 2, f"지금 P1 수준 {T:.0f}분", fontsize=8, color="#57606a")
    ax.set_xlabel("부하 (트럭 도착률 배수, 0.9 = 현재 수준)", fontsize=8)
    ax.set_ylabel("트럭 평균 체류(분)", fontsize=8)
    ax.set_title("부하에 따른 트럭 체류 (seed 10개, 띠 = 95% 신뢰구간)", fontsize=10, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(color="#e5e8eb", lw=0.6)
    ax.set_ylim(bottom=0)
    ax.legend(fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(out / "fig_capacity.png", dpi=170)
    print(tab.round(1).to_string())
    print(util.round(2).to_string())
    print(res.round(3).to_string(index=False))


if __name__ == "__main__":
    main()

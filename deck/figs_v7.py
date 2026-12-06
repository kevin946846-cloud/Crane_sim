#!/usr/bin/env python3
"""Figures of the v7 deck (2 x 2: rule / MILP sequencing x no sharing / sharing).

    python deck/figs_v7.py results/main30_late results/ladder results/capacity30 results/sens30 deck/v7
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from analyze_ladder import load, POL, LOADS  # noqa: E402
from analyze_main30 import holm, paired  # noqa: E402

for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"):
    try:
        fm.fontManager.addfont(f)
    except FileNotFoundError:
        pass
plt.rcParams.update({"font.family": "Noto Sans CJK JP", "font.size": 11, "axes.unicode_minus": False,
                     "axes.edgecolor": "#C4C8CE", "axes.labelcolor": "#3C4450", "xtick.color": "#3C4450",
                     "ytick.color": "#3C4450", "axes.linewidth": 0.8, "savefig.dpi": 300})
INK, MUTE, GRID = "#1F2A37", "#6B7480", "#E4E6EA"
RULE, MILP = "#9AA1A9", "#2A5FA8"
COL = {"P1": RULE, "P1S": "#5E6670", "P2L": "#8FB0DA", "P2": MILP}
NAME = {"P1": "현행", "P1S": "분담", "P2L": "계획", "P2": "계획 + 분담"}


def style(ax, grid="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis=grid, color=GRID, lw=0.7)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=3)


def ci(x):
    x = np.asarray(x, float)
    return x.mean(), stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))


def fig_dwell(df, out):
    """Interaction plot: x = sharing off/on, line = rule / MILP, one panel per load."""
    fig, axes = plt.subplots(1, 3, figsize=(7.4, 3.6), sharey=False)
    for ax, L in zip(axes, LOADS):
        d = df[df.load == L]
        for (a, b), c, lab in ((("P1", "P1S"), RULE, "국소 규칙"), (("P2L", "P2"), MILP, "60분 계획 (MILP)")):
            ms, hs = zip(*[ci(d[d.policy == p].dwell_mean_min) for p in (a, b)])
            ax.errorbar([0, 1], ms, yerr=hs, color=c, lw=2.2, marker="o", ms=7, capsize=3, label=lab)
            for x, m, p in zip((0, 1), ms, (a, b)):
                ax.annotate(f"{m:.1f}", (x, m), textcoords="offset points", xytext=(-26 if x == 0 else 8, -3),
                            fontsize=10, color=c if c == MILP else "#4A525C", fontweight="bold")
        ax.set_xticks([0, 1], ["분담 없음", "분담 있음"])
        ax.set_xlim(-0.45, 1.45)
        ax.set_title(f"부하 {L:g}" + (" (기준)" if L == 0.9 else ""), fontsize=11, color=INK)
        ax.set_ylim(0, None)
        style(ax)
    axes[0].set_ylabel("트럭 평균 체류 (분)")
    axes[0].legend(frameon=False, fontsize=9.5, loc="lower left")
    fig.tight_layout(w_pad=1.2)
    fig.savefig(out / "f_dwell_2x2.png", bbox_inches="tight")
    plt.close(fig)


def fig_sea(df, out):
    """Seaside lateness change vs current practice (P1), paired, Holm over 3 policies x 3 loads."""
    rows = []
    for p in ("P1S", "P2L", "P2"):
        for L in LOADS:
            r = paired(df, p, "P1", "sea_late_sum_min", L)
            rows.append((p, L, r["mean"], r["hw"], r["p"]))
    adj = holm([r[4] for r in rows])
    fig, ax = plt.subplots(figsize=(7.4, 3.5))
    off = {0.75: -0.22, 0.9: 0.0, 1.0: 0.22}
    mk = {0.75: "o", 0.9: "s", 1.0: "D"}
    for k, ((p, L, m, h, _), q) in enumerate(zip(rows, adj)):
        y = ("P1S", "P2L", "P2").index(p) + off[L]
        c = COL[p] if p != "P2L" else "#4F7FC0"
        ax.errorbar(m, y, xerr=h, color=c, lw=1.6, capsize=2.5, fmt="none")
        ax.plot(m, y, mk[L], ms=6.5, mfc=c if q < 0.05 else "white", mec=c, mew=1.5,
                label=f"부하 {L:g}" if p == "P1S" else None)
    ax.axvline(0, color=INK, lw=0.9)
    ax.set_yticks([0, 1, 2], [NAME[p] for p in ("P1S", "P2L", "P2")])
    ax.invert_yaxis()
    ax.set_xlabel("현행 대비 정시성 위반 변화 (분/48h, 음수 = 줄어듦)")
    style(ax, "x")
    leg = ax.legend(frameon=False, fontsize=9, loc="lower right")
    for h in leg.legend_handles:
        h.set_mfc("#9AA1A9"); h.set_mec("#9AA1A9")
    fig.tight_layout()
    fig.savefig(out / "f_sea.png", bbox_inches="tight")
    plt.close(fig)
    return rows, adj


def fig_mean(df, mm, out):
    """Mean model minus variable model at load 1.0, per policy."""
    var = df[df.load == 1.0]
    pols = [p for p in ("P1", "P1S", "P2") if (mm.policy == p).sum() >= 2]
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 0.75 * len(pols) + 0.9), sharey=True)
    res = {}
    for ax, m, lab in ((axes[0], "dwell_mean_min", "트럭 체류 차이 (분)"),
                       (axes[1], "sea_late_sum_min", "정시성 위반 차이 (분/48h)")):
        for k, p in enumerate(pols):
            x = mm[mm.policy == p].set_index("seed")[m]
            y = var[var.policy == p].set_index("seed")[m]
            idx = x.index.intersection(y.index)
            if len(idx) < 2:
                continue
            mu, hw = ci(x[idx] - y[idx])
            pv = stats.ttest_1samp((x[idx] - y[idx]).values, 0).pvalue
            res[(p, m)] = (mu, hw, pv, len(idx))
            c = COL[p] if p != "P2L" else "#4F7FC0"
            ax.errorbar(mu, k, xerr=hw, color=c, lw=1.8, capsize=3, fmt="none")
            ax.plot(mu, k, "o", ms=7, mfc=c if pv < 0.05 else "white", mec=c, mew=1.6)
        ax.axvline(0, color=INK, lw=0.9)
        ax.set_xlabel(lab)
        style(ax, "x")
    axes[0].set_yticks(range(len(pols)), [NAME[p] for p in pols])
    axes[0].invert_yaxis()
    fig.tight_layout(w_pad=1.5)
    fig.savefig(out / "f_mean.png", bbox_inches="tight")
    plt.close(fig)
    return res


def fig_use(sens, curve, out):
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.4), gridspec_kw=dict(width_ratios=[1, 1.25]))
    ax = axes[0]
    xs = [0.5, 1.0, 1.4]
    for eff, c, lab in (("share_rule", "#5E6670", "규칙 위에서 분담"), ("share_milp", MILP, "계획 위에서 분담")):
        ms, hs = [], []
        for g in ("gorh0.5", "base", "gorh1.4"):
            r = sens[(sens.scale == g) & (sens.load == 0.9) & (sens.effect == eff)]
            ms.append(-r["mean"].iloc[0] if len(r) else np.nan)
            hs.append(r["hw"].iloc[0] if len(r) else np.nan)
        ax.errorbar(xs, ms, yerr=hs, color=c, lw=2, marker="o", capsize=3, label=lab)
        for x, m in zip(xs, ms):
            if np.isfinite(m):
                off = ((8, -15) if c == MILP else (8, 9)) if x == 0.5 else (6, -10 if c == MILP else 4)
                ax.annotate(f"{m:.1f}", (x, m), textcoords="offset points", xytext=off, fontsize=9, color=c)
    ax.set_xticks(xs, ["×0.5", "기준", "×1.4"])
    ax.set_xlabel("반출 리로케이션 양")
    ax.set_ylabel("분담으로 줄어든 체류 (분, 부하 0.9)")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    style(ax)
    ax = axes[1]
    target = curve[(curve.policy == "P1") & (curve.load == 0.9)]["mean"].iloc[0]
    for p in POL:
        c = curve[curve.policy == p].sort_values("load")
        ax.plot(c.load, c["mean"], marker="o", ms=4, lw=2, color=COL[p] if p != "P2L" else "#4F7FC0", label=NAME[p])
    ax.axhline(target, color="#C0392B", lw=1, ls="--")
    ax.text(0.755, target + 4, f"현행 서비스 수준 {target:.1f}분", color="#C0392B", fontsize=9)
    ax.set_xlabel("부하 (트럭 물량 배수)")
    ax.set_ylabel("트럭 평균 체류 (분)")
    ax.set_ylim(0, 260)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    style(ax)
    fig.tight_layout(w_pad=1.6)
    fig.savefig(out / "f_use.png", bbox_inches="tight")
    plt.close(fig)


def main():
    import pandas as pd
    main_dir, lad, cap, sens_dir, out = map(Path, sys.argv[1:6])
    rep = Path(sys.argv[6]) if len(sys.argv) > 6 else Path("reports/2026-12-05_ladder")
    out.mkdir(parents=True, exist_ok=True)
    df = load([main_dir, lad])
    df = df[df.load.isin(LOADS)]
    fig_dwell(df, out)
    fig_sea(df, out)
    mm = load([lad], "mean")
    fig_mean(df, mm, out)
    fig_use(pd.read_csv(rep / "sensitivity.csv"), pd.read_csv(rep / "capacity_curve.csv"), out)


if __name__ == "__main__":
    main()

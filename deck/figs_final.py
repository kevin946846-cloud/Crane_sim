"""Slide 3-1 (seed-by-seed dumbbell) and 3-2 (decomposition over load) from the final results folder.

    python deck/figs_final.py reports/2026-12-03_final/deck_data.json <out_dir>

Same layout as deck/figs.py F1/F2 (which read the 2026-11-18 run set); Korean glyphs in Noto Sans CJK.
Values on 3-2 are reductions (P1-side minus P4-side): rolling = -(P2L - P1), sharing = -(P2 - P2L), info = -(P4 - P2)."""
import json
import sys
from collections import defaultdict

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from scipy import stats

for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"):
    try:
        fm.fontManager.addfont(f)
    except FileNotFoundError:
        pass
plt.rcParams.update({"font.family": "Noto Sans CJK JP",
                     "font.size": 11, "axes.unicode_minus": False, "axes.edgecolor": "#C4C8CE",
                     "axes.labelcolor": "#3C4450", "xtick.color": "#3C4450", "ytick.color": "#3C4450",
                     "axes.linewidth": 0.8, "savefig.dpi": 300})
INK, MUTE, GRID = "#1F2A37", "#6B7480", "#E4E6EA"
P1C, P4C = "#9AA1A9", "#2A5FA8"
ROLL, SHARE, INFO = "#2A5FA8", "#1F3A5F", "#9DB4D3"
LOADS = [0.75, 0.9, 1.0]


def style(ax, grid="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis=grid, color=GRID, lw=0.7)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=3)


def ci(d):
    d = np.asarray(d)
    return d.mean(), stats.t.ppf(0.975, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))


data = json.load(open(sys.argv[1], encoding="utf-8"))
OUT = sys.argv[2].rstrip("/") + "/"
D = defaultdict(dict)
for k, (dw, late) in data["runs"].items():
    p, L, s = k.split("|")
    D[(p, round(float(L), 2))][int(s)] = dw
seeds = list(range(1, 31))
V = {(p, L): np.array([D[(p, L)][s] for s in seeds]) for (p, L) in D}

# ---------------- F1: seed-by-seed dumbbell (3-1) ----------------
fig, axes = plt.subplots(1, 3, figsize=(7.6, 4.3), sharex=True, sharey=True)
fig.subplots_adjust(left=0.085, right=0.985, top=0.885, bottom=0.115, wspace=0.08)
o = np.argsort(V[("P1", 1.0)])
y = np.arange(30)
xmax = max(V[("P1", L)].max() for L in LOADS)
for ax, L in zip(axes, LOADS):
    style(ax, grid="x")
    p1, p4 = V[("P1", L)], V[("P4", L)]
    for yi, i in zip(y, o):
        ax.plot([p4[i], p1[i]], [yi, yi], color="#CBD3DE", lw=1.6, zorder=2, solid_capstyle="round")
    ax.scatter(p1[o], y, s=13, color=P1C, zorder=3, linewidths=0)
    ax.scatter(p4[o], y, s=13, color=P4C, zorder=3, linewidths=0)
    ax.set_ylim(-0.8, 29.8)
    ax.set_xlim(0, max(290, np.ceil(xmax / 10) * 10 + 10))
    ax.set_xticks([0, 100, 200])
    tag = {0.75: "부하 0.75", 0.9: "부하 0.9 (기준)", 1.0: "부하 1.0"}[L]
    ax.text(0, 1.085, tag, transform=ax.transAxes, fontsize=11.5, color=INK, fontweight="bold", va="bottom")
    ax.text(0, 1.015, f"P1 {p1.mean():.1f} → P4 {p4.mean():.1f}분", transform=ax.transAxes, fontsize=10.5,
            color=MUTE, va="bottom")
    ax.set_xlabel("트럭 평균 체류 (분)", fontsize=10.5)
    print(f"F1 load {L}: P1 {p1.mean():.2f} P4 {p4.mean():.2f} wins {(p4 < p1).sum()}/30")
axes[0].set_yticks(y, [str(seeds[i]) for i in o], fontsize=7.2)
axes[0].set_ylabel("↑\nP1\n체\n류\n가\n긴\nseed", rotation=0, va="center", ha="center", labelpad=13, fontsize=10,
                   linespacing=1.1)
top = o[-1]
for ax, L in zip(axes, LOADS):
    ax.text(V[("P4", L)][top] - 5, 29, "P4", color=P4C, fontsize=10, fontweight="bold", va="center", ha="right")
    ax.text(V[("P1", L)][top] + 5, 29, "P1", color=P1C, fontsize=10, fontweight="bold", va="center", ha="left")
fig.savefig(OUT + "f1_dumbbell.png", transparent=True)
plt.close(fig)

# ---------------- F2: decomposition over load (3-2) ----------------
COMP = [("롤링 계획", "P2L", "P1", ROLL), ("리로케이션 분담", "P2", "P2L", SHARE), ("게이트 정보", "P4", "P2", INFO)]
fig, ax = plt.subplots(figsize=(7.3, 4.25))
fig.subplots_adjust(left=0.095, right=0.79, top=0.95, bottom=0.17)
style(ax)
x = np.arange(3)
for name, a, b, c in COMP:
    r = [ci(V[(b, L)] - V[(a, L)]) for L in LOADS]
    m = np.array([q[0] for q in r])
    h = np.array([q[1] for q in r])
    ax.fill_between(x, m - h, m + h, color=c, alpha=(0.22 if c == INFO else 0.11), lw=0)
    ax.plot(x, m, color=c, lw=2.2, marker="o", ms=6.5, zorder=3)
    for k, (xi, mi) in enumerate(zip(x, m)):
        if name == "리로케이션 분담":
            dx, ha, dy, va = [(-0.07, "right", 0.1, "top"), (0.06, "left", -0.9, "top"), (-0.07, "right", 0.6, "bottom")][k]
        elif name == "롤링 계획":
            dx, ha, dy, va = (-0.07, "right", 0.9, "bottom")
        else:
            dx, ha, dy, va = [(0, "center", -1.1, "top"), (0, "center", -1.1, "top"), (0, "center", 1.0, "bottom")][k]
        ax.text(xi + dx, mi + dy, f"{mi:.1f}", ha=ha, va=va, fontsize=10.5, color=(MUTE if c == INFO else c),
                fontweight="bold")
    ax.text(2.13, m[-1], name, va="center", fontsize=11.5, fontweight="bold", color=(MUTE if c == INFO else c))
    print("F2", name, np.round(m, 2), np.round(h, 2))
ax.axhline(0, color=INK, lw=0.9)
ax.set_xticks(x, ["0.75\n가벼움", "0.9\n기준", "1.0\n무거움"])
ax.set_xlim(-0.3, 2.1)
ax.set_ylim(-1, 37)
ax.set_xlabel("부하 (트럭 도착률 배수)", fontsize=10.5)
ax.set_ylabel("P1 대비 줄어든 체류 (분)", fontsize=10.5)
fig.savefig(OUT + "f2_decomp.png", transparent=True)
plt.close(fig)

# ---------------- F3: mean vs variable model (3-4), from variability.csv next to deck_data.json ----------------
import os
import pandas as pd
vr = pd.read_csv(os.path.join(os.path.dirname(sys.argv[1]), "variability.csv"))
COND = [("handling", "작업시간 흔들림만 끔"), ("agv", "AGV 도착만 고정"), ("travel", "게이트 주행만 고정"),
        ("mean", "평균 모형 (셋 다 고정)")]


def rows(pol, m):
    out = []
    for key, _ in COND:
        r = vr[(vr.model == key) & (vr.policy == pol) & (vr.measure == m)].iloc[0]
        out.append((float(r["mean"]), float(r["hw"])))
    return out


DW = {p: rows(p, "dwell_mean_min") for p in ("P1", "P4")}
LT = {p: rows(p, "sea_late_sum_min") for p in ("P1", "P4")}
fig, axes = plt.subplots(1, 2, figsize=(7.7, 3.9), sharey=True)
fig.subplots_adjust(left=0.215, right=0.985, top=0.86, bottom=0.15, wspace=0.09)
yy = np.arange(4)[::-1]
for ax, dat, lab, lim in [(axes[0], DW, "트럭 평균 체류 차이 (분)", (-12, 12)),
                          (axes[1], LT, "정시성 위반 시간 차이 (분/48h)", (-100, 60))]:
    style(ax, grid="x")
    ax.axvline(0, color=INK, lw=0.9, zorder=2)
    for pol, dy, c in [("P1", 0.14, P1C), ("P4", -0.14, P4C)]:
        for yi, (m, h) in zip(yy, dat[pol]):
            sig = abs(m) > h
            ax.plot([m - h, m + h], [yi + dy, yi + dy], color=c, lw=1.8, zorder=3, solid_capstyle="round")
            ax.scatter([m], [yi + dy], s=30 if sig else 22, color=c if sig else "white", edgecolors=c,
                       linewidths=1.4, zorder=4)
    ax.set_xlim(*lim)
    ax.set_xlabel(lab, fontsize=10.5)
    ax.axhspan(-0.45, 0.45, color="#EEF3FA", zorder=0)
axes[0].set_yticks(yy, [c[1] for c in COND], fontsize=10.5)
axes[0].set_ylim(-0.6, 3.6)
axes[0].text(0, 1.03, "트럭 체류: 모두 0을 지남", transform=axes[0].transAxes, fontsize=11, color=INK, fontweight="bold")
axes[1].text(0, 1.03, "정시성 위반: 평균 모형이 적게 봄", transform=axes[1].transAxes, fontsize=11, color=INK,
             fontweight="bold")
axes[1].scatter([], [], s=24, color=P1C, label="P1 현행")
axes[1].scatter([], [], s=24, color=P4C, label="P4 제안")
axes[1].legend(loc="upper right", frameon=False, fontsize=10, handletextpad=0.2, borderaxespad=0.1)
fig.savefig(OUT + "f3_meanvar_late.png", transparent=True)
plt.close(fig)
print("F3 dwell", DW, "\nF3 late", LT)

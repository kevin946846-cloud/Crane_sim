"""Slide figures for the final deck (deck3). No titles inside: the slide panel carries the heading.
Each figure is drawn at the size it is placed on the slide, so 11 pt here is 11 pt on the slide.
Writes annotation anchors (figure-fraction coordinates) to anchors.json for native PPT callouts."""
import csv
import json
from collections import defaultdict

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from scipy import stats

OUT = "/home/claude/deck3/img/"
REP = "/home/claude/crane_sim/reports/"
plt.rcParams.update({
    "font.family": "Freesentation", "font.size": 11, "axes.unicode_minus": False,
    "axes.edgecolor": "#C4C8CE", "axes.labelcolor": "#3C4450", "xtick.color": "#3C4450",
    "ytick.color": "#3C4450", "axes.linewidth": 0.8, "savefig.dpi": 300})
INK, MUTE, GRID = "#1F2A37", "#6B7480", "#E4E6EA"
P1C, P4C, P2C = "#9AA1A9", "#2A5FA8", "#7FA6DA"
ROLL, SHARE, INFO = "#2A5FA8", "#1F3A5F", "#9DB4D3"
anchors = {}
pending = []


def later(key, fig, ax, x, y):
    pending.append((key, fig, ax, x, y))


def flush(fig):
    fig.canvas.draw()
    for item in [p for p in pending if p[1] is fig]:
        key, f, ax, x, y = item
        anchors[key] = frac(f, ax, x, y)
        pending.remove(item)


def style(ax, grid="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis=grid, color=GRID, lw=0.7)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=3)


def frac(fig, ax, x, y):
    """data -> figure fraction, y measured from the top (PPT convention)"""
    px = ax.transData.transform((x, y))
    fx, fy = fig.transFigure.inverted().transform(px)
    return [round(float(fx), 4), round(float(1 - fy), 4)]


def ci(d):
    d = np.asarray(d)
    return d.mean(), stats.t.ppf(0.975, len(d) - 1) * d.std(ddof=1) / np.sqrt(len(d))


# ---------------- F3: mean vs variable model (forest) ----------------
COND = ["작업시간 흔들림만 끔", "AGV 도착만 고정", "게이트 주행만 고정", "평균 모형 (셋 다 고정)"]
DW = {"P1": [(3.5, 7.3), (2.9, 4.8), (1.7, 3.4), (-1.6, 5.4)], "P4": [(-2.3, 3.2), (0.4, 2.2), (0.9, 2.9), (-1.8, 2.9)]}
QC = {"P1": [(-23.3, 35.7), (-48.8, 36.5), (2.0, 33.0), (-46.7, 42.2)], "P4": [(-26.3, 37.2), (-11.7, 41.5), (9.0, 33.9), (-42.1, 39.6)]}
fig, axes = plt.subplots(1, 2, figsize=(7.7, 3.9), sharey=True)
fig.subplots_adjust(left=0.215, right=0.985, top=0.86, bottom=0.15, wspace=0.09)
yy = np.arange(4)[::-1]
for ax, data, lab, lim in [(axes[0], DW, "트럭 평균 체류 차이 (분)", (-12, 12)), (axes[1], QC, "정시성 위반 시간 차이 (분/48h)", (-100, 60))]:
    style(ax, grid="x")
    ax.axvline(0, color=INK, lw=0.9, zorder=2)
    for pol, dy, c in [("P1", 0.14, P1C), ("P4", -0.14, P4C)]:
        for yi, (m, h) in zip(yy, data[pol]):
            sig = abs(m) > h
            ax.plot([m - h, m + h], [yi + dy, yi + dy], color=c, lw=1.8, zorder=3, solid_capstyle="round")
            ax.scatter([m], [yi + dy], s=30 if sig else 22, color=c if sig else "white", edgecolors=c,
                       linewidths=1.4, zorder=4)
    ax.set_xlim(*lim)
    ax.set_xlabel(lab, fontsize=10.5)
    ax.axhspan(-0.45, 0.45, color="#EEF3FA", zorder=0)
axes[0].set_yticks(yy, COND, fontsize=10.5)
axes[0].set_ylim(-0.6, 3.6)
axes[0].text(0, 1.03, "트럭 체류: 모두 0을 지남", transform=axes[0].transAxes, fontsize=11, color=INK, fontweight="bold")
axes[1].text(0, 1.03, "정시성 위반: 평균 모형이 적게 봄", transform=axes[1].transAxes, fontsize=11, color=INK, fontweight="bold")
axes[1].scatter([], [], s=24, color=P1C, label="P1 현행")
axes[1].scatter([], [], s=24, color=P4C, label="P4 제안")
axes[1].legend(loc="upper right", frameon=False, fontsize=10, handletextpad=0.2, borderaxespad=0.1)
anchors["forest_agv_p1"] = frac(fig, axes[1], -48.8, yy[1] + 0.14)
anchors["forest_mean_row"] = [frac(fig, axes[1], -100, -0.45), frac(fig, axes[1], 60, 0.45)]
flush(fig)
fig.savefig(OUT + "f3_meanvar_late.png", transparent=True)
plt.close(fig)

# ---------------- F6: QC stop decomposition (seed 30, from main30 paired.csv) ----------------
pc = [dict(a=r["a"], b=r["b"], load=str(r["load"]), measure=r["m"], mean=r["mean"], hw=r["hw"]) for r in json.load(open("/tmp/late_paired.json"))]
def pick(a, b, L, meas="sea_late_sum_min"):
    r = next(r for r in pc if r["a"] == a and r["b"] == b and r["load"] == L and r["measure"] == meas)
    return -float(r["mean"]), float(r["hw"])      # positive = minutes reduced
QCOMP = [("전체 P4 − P1", "P4", "P1", "#8A929B"), ("롤링 계획", "P2L", "P1", ROLL), ("리로케이션 분담", "P2", "P2L", SHARE), ("게이트 정보", "P4", "P2", INFO)]
fig, ax = plt.subplots(figsize=(7.3, 4.25))
fig.subplots_adjust(left=0.1, right=0.985, top=0.86, bottom=0.15)
style(ax)
bwid = 0.19
for j, (name, a, b, c) in enumerate(QCOMP):
    vals = [pick(a, b, L) for L in ["0.75", "0.9", "1.0"]]
    xs = np.arange(3) + (j - 1.5) * (bwid + 0.02)
    m = np.array([v[0] for v in vals]); h = np.array([v[1] for v in vals])
    ax.bar(xs, m, width=bwid, color=c, zorder=3, label=name)
    ax.errorbar(xs, m, yerr=h, fmt="none", ecolor="#5A6472", elinewidth=0.9, capsize=2.5, zorder=4)
    for xi, mi, hi in zip(xs, m, h):
        ax.text(xi, (mi + hi + 3) if mi >= 0 else (mi - hi - 3), f"{mi:.0f}", ha="center",
                va="bottom" if mi >= 0 else "top", fontsize=9.5, color=INK, fontweight="bold")
    if name == "롤링 계획":
        later("qc_roll_09", fig, ax, xs[1], m[1] + h[1] + 14)
ax.axhline(0, color=INK, lw=0.9, zorder=2)
ax.set_xticks(range(3), ["부하 0.75", "부하 0.9 (기준)", "부하 1.0"])
ax.set_ylim(-72, 165)
ax.set_ylabel("P1 대비 줄어든 정시성 위반 시간 (분/48h)", fontsize=10.5)
ax.legend(loc="upper left", ncol=4, frameon=False, fontsize=10, bbox_to_anchor=(0, 1.13), handlelength=1.1, columnspacing=1.2)
flush(fig)
fig.savefig(OUT + "f6_late.png", transparent=True)
plt.close(fig)
json.dump(anchors, open("/home/claude/deck3/anchors_late.json", "w"), ensure_ascii=False, indent=1)
print("f6", anchors.get("qc_roll_09"))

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


# ---------------- F1: seed-by-seed dumbbell ----------------
rows = json.load(open("/tmp/paired.json"))
D = defaultdict(dict)
for p, L, s, dw, q in rows:
    D[(p, L)][s] = dw
seeds = list(range(1, 31))
LOADS = [0.75, 0.9, 1.0]
p1 = {L: np.array([D[("P1", L)][s] for s in seeds]) for L in LOADS}
p4 = {L: np.array([D[("P4", L)][s] for s in seeds]) for L in LOADS}

fig, axes = plt.subplots(1, 3, figsize=(7.6, 4.3), sharex=True, sharey=True)
fig.subplots_adjust(left=0.085, right=0.985, top=0.885, bottom=0.115, wspace=0.08)
o = np.argsort(p1[1.0])
y = np.arange(30)
for ax, L in zip(axes, LOADS):
    style(ax, grid="x")
    for yi, i in zip(y, o):
        ax.plot([p4[L][i], p1[L][i]], [yi, yi], color="#CBD3DE", lw=1.6, zorder=2, solid_capstyle="round")
    ax.scatter(p1[L][o], y, s=13, color=P1C, zorder=3, linewidths=0)
    ax.scatter(p4[L][o], y, s=13, color=P4C, zorder=3, linewidths=0)
    ax.set_ylim(-0.8, 29.8)
    ax.set_xlim(0, 290)
    ax.set_xticks([0, 100, 200])
    m1, m4 = p1[L].mean(), p4[L].mean()
    tag = {0.75: "부하 0.75", 0.9: "부하 0.9 (기준)", 1.0: "부하 1.0"}[L]
    ax.text(0, 1.085, tag, transform=ax.transAxes, fontsize=11.5, color=INK, fontweight="bold", va="bottom")
    ax.text(0, 1.015, f"P1 {m1:.1f} → P4 {m4:.1f}분", transform=ax.transAxes, fontsize=10.5, color=MUTE, va="bottom")
    ax.set_xlabel("트럭 평균 체류 (분)", fontsize=10.5)
axes[0].set_yticks(y, [str(seeds[i]) for i in o], fontsize=7.2)
axes[0].set_ylabel("↑\nP1\n체\n류\n가\n긴\nseed", rotation=0, va="center", ha="center", labelpad=13,
                   fontsize=10, linespacing=1.1)
top = o[-1]
for ax, L in zip(axes, LOADS):
    ax.text(p4[L][top] - 5, 29, "P4", color=P4C, fontsize=10, fontweight="bold", va="center", ha="right")
    ax.text(p1[L][top] + 5, 29, "P1", color=P1C, fontsize=10, fontweight="bold", va="center", ha="left")
# anchor: the hardest day (top row) in the load 1.0 panel
anchors["dumbbell_top"] = {"p4": frac(fig, axes[2], p4[1.0][top], 29), "p1": frac(fig, axes[2], p1[1.0][top], 29),
                           "seed": int(seeds[top]), "v1": round(float(p1[1.0][top])), "v4": round(float(p4[1.0][top]))}
flush(fig)
fig.savefig(OUT + "f1_dumbbell.png", transparent=True)
plt.close(fig)

# ---------------- F2: decomposition over load ----------------
DD = json.load(open("/tmp/decomp.json"))
COMP = [("롤링 계획", "P2L", "P1", ROLL), ("리로케이션 분담", "P2", "P2L", SHARE), ("게이트 정보", "P4", "P2", INFO)]
SL = ["0.75", "0.9", "1.0"]


def red(v, a, b):
    d = np.array(v[b]) - np.array(v[a])
    m, h = ci(d)
    return m, h


fig, ax = plt.subplots(figsize=(7.3, 4.25))
fig.subplots_adjust(left=0.095, right=0.79, top=0.95, bottom=0.17)
style(ax)
x = np.arange(3)
for name, a, b, c in COMP:
    r = [red(DD["main"][L], a, b) for L in SL]
    m = np.array([q[0] for q in r]); h = np.array([q[1] for q in r])
    ax.fill_between(x, m - h, m + h, color=c, alpha=(0.22 if c == INFO else 0.11), lw=0)
    ax.plot(x, m, color=c, lw=2.2, marker="o", ms=6.5, zorder=3)
    for k, (xi, mi) in enumerate(zip(x, m)):
        if name == "리로케이션 분담":
            dx, ha, dy, va = [(-0.07, "right", 0.1, "top"), (0.06, "left", -0.9, "top"), (-0.07, "right", 0.6, "bottom")][k]
        elif name == "롤링 계획":
            dx, ha, dy, va = (-0.07, "right", 0.9, "bottom")
        else:
            dx, ha, dy, va = [(0, "center", -1.1, "top"), (0, "center", -1.1, "top"), (0, "center", 1.0, "bottom")][k]
        ax.text(xi + dx, mi + dy, f"{mi:.1f}", ha=ha, va=va, fontsize=10.5, color=(MUTE if c == INFO else c), fontweight="bold")
    ax.text(2.13, m[-1], name, va="center", fontsize=11.5, fontweight="bold", color=(MUTE if c == INFO else c))
    if name == "리로케이션 분담":
        later("decomp_share_end", fig, ax, 2, m[-1])
        later("decomp_share_mid", fig, ax, 1, m[1])
    if name == "롤링 계획":
        later("decomp_roll_end", fig, ax, 2, m[-1])
ax.axhline(0, color=INK, lw=0.9)
ax.set_xticks(x, ["0.75\n가벼움", "0.9\n기준", "1.0\n무거움"])
ax.set_xlim(-0.3, 2.1)
ax.set_ylim(-1, 37)
ax.set_xlabel("부하 (트럭 도착률 배수)", fontsize=10.5)
ax.set_ylabel("P1 대비 줄어든 체류 (분)", fontsize=10.5)
flush(fig)
fig.savefig(OUT + "f2_decomp.png", transparent=True)
plt.close(fig)

# ---------------- F3: mean vs variable model (forest) ----------------
COND = ["작업시간 흔들림만 끔", "AGV 도착만 고정", "게이트 주행만 고정", "평균 모형 (셋 다 고정)"]
DW = {"P1": [(3.5, 7.3), (2.9, 4.8), (1.7, 3.4), (-1.6, 5.4)], "P4": [(-2.3, 3.2), (0.4, 2.2), (0.9, 2.9), (-1.8, 2.9)]}
QC = {"P1": [(-23.4, 32.6), (-50.9, 33.2), (4.7, 29.2), (-50.0, 37.7)], "P4": [(-24.2, 32.1), (-12.6, 38.1), (12.1, 30.9), (-40.3, 34.7)]}
fig, axes = plt.subplots(1, 2, figsize=(7.7, 3.9), sharey=True)
fig.subplots_adjust(left=0.215, right=0.985, top=0.86, bottom=0.15, wspace=0.09)
yy = np.arange(4)[::-1]
for ax, data, lab, lim in [(axes[0], DW, "트럭 평균 체류 차이 (분)", (-12, 12)), (axes[1], QC, "QC 정지 차이 (분/48h)", (-100, 60))]:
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
axes[1].text(0, 1.03, "QC 정지: 평균 모형이 적게 봄", transform=axes[1].transAxes, fontsize=11, color=INK, fontweight="bold")
axes[1].scatter([], [], s=24, color=P1C, label="P1 현행")
axes[1].scatter([], [], s=24, color=P4C, label="P4 제안")
axes[1].legend(loc="upper right", frameon=False, fontsize=10, handletextpad=0.2, borderaxespad=0.1)
anchors["forest_agv_p1"] = frac(fig, axes[1], -50.9, yy[1] + 0.14)
anchors["forest_mean_row"] = [frac(fig, axes[1], -100, -0.45), frac(fig, axes[1], 60, 0.45)]
flush(fig)
fig.savefig(OUT + "f3_meanvar.png", transparent=True)
plt.close(fig)

# ---------------- F4: relocation sensitivity (seed 10) ----------------
fig, axes = plt.subplots(1, 2, figsize=(5.75, 3.1), sharey=True)
fig.subplots_adjust(left=0.12, right=0.80, top=0.89, bottom=0.2, wspace=0.08)
SC = ["0.5", "1", "1.4"]
for ax, L in zip(axes, ["0.9", "1.0"]):
    style(ax)
    for name, a, b, c in COMP:
        r = [red(DD["go"][L][s], a, b) for s in SC]
        m = np.array([q[0] for q in r]); h = np.array([q[1] for q in r])
        ax.errorbar(x, m, yerr=h, color=c, lw=1.9, marker="o", ms=5, capsize=2.5, elinewidth=1, zorder=3)
        ax.text(2.12, m[-1], f"{m[-1]:.1f}", va="center", fontsize=9.5, color=c, fontweight="bold")
        if L == "1.0":
            ax.text(2.62, m[-1], {"롤링 계획": "롤링", "리로케이션 분담": "분담", "게이트 정보": "정보"}[name],
                    va="center", fontsize=10, fontweight="bold", color=c)
        if name == "리로케이션 분담" and L == "0.9":
            later("sens_share_09", fig, ax, 2, m[-1])
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_xticks(x, ["×0.5", "기준", "×1.4"], fontsize=10)
    ax.set_xlim(-0.3, 2.45)
    ax.set_title(f"부하 {L}", fontsize=10.5, color=INK, loc="left", pad=3)
axes[0].set_ylabel("P1 대비 줄어든 체류 (분)", fontsize=10)
fig.text(0.46, 0.035, "리로케이션이 있는 반출의 비율", fontsize=10, color="#3C4450", ha="center")
flush(fig)
fig.savefig(OUT + "f4_sens.png", transparent=True)
plt.close(fig)

# ---------------- F5: capacity curve (seed 10) ----------------
cap = list(csv.DictReader(open(REP + "2026-11-18_capacity/dwell_by_load.csv")))
lo = np.array([float(r["load"]) for r in cap])
fig, ax = plt.subplots(figsize=(5.75, 3.1))
fig.subplots_adjust(left=0.115, right=0.97, top=0.95, bottom=0.2)
style(ax)
for pol, c, lab in [("P1", P1C, "P1 현행"), ("P2", P2C, "P2"), ("P4", P4C, "P4 제안")]:
    v = np.array([float(r[pol]) for r in cap])
    ax.plot(lo, v, color=c, lw=2.0, marker="o", ms=4.5, zorder=3, label=lab)
ax.axhline(45.83, color=MUTE, lw=0.9, ls=(0, (4, 3)), zorder=2)
ax.text(0.752, 49, "현재 P1 수준 45.8분", fontsize=9.5, color=MUTE)
ax.plot([0.9, 0.9], [0, 45.83], color=MUTE, lw=0.8, ls=":")
ax.plot([1.087, 1.087], [0, 45.83], color=P4C, lw=0.8, ls=":")
ax.set_xlim(0.73, 1.22)
ax.set_ylim(0, 210)
ax.set_xticks([0.75, 0.8, 0.9, 1.0, 1.1, 1.2])
ax.set_xlabel("부하 (0.9 = 현재 수준)", fontsize=10)
ax.set_ylabel("트럭 평균 체류 (분)", fontsize=10)
ax.legend(loc="upper left", frameon=False, fontsize=10, handlelength=1.6, borderaxespad=0.3)
anchors["cap_p1"] = frac(fig, ax, 0.9, 45.83)
anchors["cap_p4"] = frac(fig, ax, 1.087, 45.83)
anchors["cap_base"] = frac(fig, ax, 0.9, 0)
anchors["cap_base4"] = frac(fig, ax, 1.087, 0)
flush(fig)
fig.savefig(OUT + "f5_capacity.png", transparent=True)
plt.close(fig)

json.dump(anchors, open("/home/claude/deck3/anchors.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(anchors, ensure_ascii=False))

# ---------------- F6: QC stop decomposition (seed 30, from main30 paired.csv) ----------------
pc = list(csv.DictReader(open(REP + "2026-11-18_main30/paired.csv")))
def pick(a, b, L, meas="qc_stop_min"):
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
ax.set_ylabel("P1 대비 줄어든 QC 정지 (분/48h)", fontsize=10.5)
ax.legend(loc="upper left", ncol=4, frameon=False, fontsize=10, bbox_to_anchor=(0, 1.13), handlelength=1.1, columnspacing=1.2)
flush(fig)
fig.savefig(OUT + "f6_qc.png", transparent=True)
plt.close(fig)
json.dump(anchors, open("/home/claude/deck3/anchors.json", "w"), ensure_ascii=False, indent=1)
print("f6", anchors.get("qc_roll_09"))

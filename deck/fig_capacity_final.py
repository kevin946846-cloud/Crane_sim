"""Slide 3-5 right panel: capacity curve from the 30-seed capacity report.

    python deck/fig_capacity_final.py reports/2026-12-03_capacity30 <out.png>

Prints the figure-fraction anchors of the target line at the P1 and P4 crossing loads (used to place the
native arrow and label on the slide)."""
import json
import sys

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm

for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"):
    try:
        fm.fontManager.addfont(f)
    except FileNotFoundError:
        pass
plt.rcParams.update({"font.family": "Noto Sans CJK JP", "font.size": 11, "axes.unicode_minus": False,
                     "axes.edgecolor": "#C4C8CE", "axes.labelcolor": "#3C4450", "xtick.color": "#3C4450",
                     "ytick.color": "#3C4450", "axes.linewidth": 0.8, "savefig.dpi": 300})
MUTE, GRID = "#6B7480", "#E4E6EA"
P1C, P2C, P4C = "#9AA1A9", "#7FA6DA", "#2A5FA8"
rep, out = sys.argv[1].rstrip("/"), sys.argv[2]
tab = pd.read_csv(f"{rep}/dwell_by_load.csv").set_index("load")
cap = pd.read_csv(f"{rep}/capacity.csv")
c = cap[cap.target == "P1의 부하 0.9 수준"].set_index("policy")
T = float(c.loc["P1", "target_min"])
x1, x4 = float(c.loc["P1", "load"]), float(c.loc["P4", "load"])

fig, ax = plt.subplots(figsize=(5.75, 3.1))
fig.subplots_adjust(left=0.115, right=0.97, top=0.95, bottom=0.2)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.grid(axis="y", color=GRID, lw=0.7)
ax.set_axisbelow(True)
ax.tick_params(length=0, pad=3)
for pol, col, lab in [("P1", P1C, "P1 현행"), ("P2", P2C, "P2"), ("P4", P4C, "P4 제안")]:
    ax.plot(tab.index, tab[pol], color=col, lw=2.0, marker="o", ms=4.5, zorder=3, label=lab)
ax.axhline(T, color=MUTE, lw=0.9, ls=(0, (4, 3)), zorder=2)
ax.text(0.752, T + 4, f"현재 P1 수준 {T:.1f}분", fontsize=9.5, color=MUTE)
ax.plot([x1, x1], [0, T], color=MUTE, lw=0.8, ls=":")
ax.plot([x4, x4], [0, T], color=P4C, lw=0.8, ls=":")
ax.text(x4, T + 4, f"{x4:.2f}", fontsize=10, color=P4C, ha="center", fontweight="bold")
ymax = max(210, float(np.ceil(tab.values.max() / 50) * 50) + 10)
ax.set_xlim(0.73, 1.22)
ax.set_ylim(0, ymax)
ax.set_xticks([0.75, 0.8, 0.9, 1.0, 1.1, 1.2])
ax.set_xlabel("부하 (0.9 = 현재 수준)", fontsize=10)
ax.set_ylabel("트럭 평균 체류 (분)", fontsize=10)
ax.legend(loc="upper left", frameon=False, fontsize=10, handlelength=1.6, borderaxespad=0.3)
fig.canvas.draw()


def frac(x, y):
    fx, fy = fig.transFigure.inverted().transform(ax.transData.transform((x, y)))
    return [round(float(fx), 4), round(float(1 - fy), 4)]


fig.savefig(out, transparent=True)
print(json.dumps({"p1": frac(x1, T), "p4": frac(x4, T), "target": T, "x1": x1, "x4": x4,
                  "gain": float(c.loc["P4", "gain_vs_P1"]), "lo": float(c.loc["P4", "gain_lo"]),
                  "hi": float(c.loc["P4", "gain_hi"])}))

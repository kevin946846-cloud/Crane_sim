"""3-3 figure from the reproducible lateness report (reports/2026-12-02_lateness/paired.csv).
Same layout as deck/figs_late.py F6; Korean glyphs in Noto Sans CJK (= Source Han Sans, the Korean part of the deck font)."""
import sys, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
fm.fontManager.addfont('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
fm.fontManager.addfont('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc')
plt.rcParams.update({"font.family": "Noto Sans CJK JP", "font.size": 11, "axes.unicode_minus": False,
    "axes.edgecolor": "#C4C8CE", "axes.labelcolor": "#3C4450", "xtick.color": "#3C4450",
    "ytick.color": "#3C4450", "axes.linewidth": 0.8, "savefig.dpi": 300})
INK, GRID = "#1F2A37", "#E4E6EA"
ROLL, SHARE, INFO = "#2A5FA8", "#1F3A5F", "#9DB4D3"
pr = pd.read_csv(sys.argv[1]); OUT = sys.argv[2]
def pick(a, b, L):
    r = pr[(pr.a == a) & (pr.b == b) & (pr.load == L) & (pr.measure == "sea_late_sum_min")].iloc[0]
    return -float(r["mean"]), float(r["hw"])
QCOMP = [("전체 (P1 − P4)", "P4", "P1", "#8A929B"), ("롤링 계획", "P2L", "P1", ROLL), ("리로케이션 분담", "P2", "P2L", SHARE), ("게이트 정보", "P4", "P2", INFO)]
fig, ax = plt.subplots(figsize=(7.3, 4.25))
fig.subplots_adjust(left=0.1, right=0.985, top=0.86, bottom=0.15)
for s in ("top", "right"): ax.spines[s].set_visible(False)
ax.grid(axis="y", color=GRID, lw=0.7); ax.set_axisbelow(True); ax.tick_params(length=0, pad=3)
bwid = 0.19
for j, (name, a, b, c) in enumerate(QCOMP):
    vals = [pick(a, b, L) for L in (0.75, 0.9, 1.0)]
    xs = np.arange(3) + (j - 1.5) * (bwid + 0.02)
    m = np.array([v[0] for v in vals]); h = np.array([v[1] for v in vals])
    ax.bar(xs, m, width=bwid, color=c, zorder=3, label=name)
    ax.errorbar(xs, m, yerr=h, fmt="none", ecolor="#5A6472", elinewidth=0.9, capsize=2.5, zorder=4)
    for xi, mi, hi in zip(xs, m, h):
        ax.text(xi, (mi + hi + 3) if mi >= 0 else (mi - hi - 3), f"{mi:.0f}", ha="center",
                va="bottom" if mi >= 0 else "top", fontsize=9.5, color=INK, fontweight="bold")
    print(name, np.round(m, 1), np.round(h, 1))
ax.axhline(0, color=INK, lw=0.9, zorder=2)
ax.set_xticks(range(3), ["부하 0.75", "부하 0.9 (기준)", "부하 1.0"])
ax.set_ylim(-72, 175)
ax.set_ylabel("P1 대비 줄어든 정시성 위반 시간 (분/48h)", fontsize=10.5)
ax.legend(loc="upper left", ncol=4, frameon=False, fontsize=10, bbox_to_anchor=(0, 1.13), handlelength=1.1, columnspacing=1.2)
fig.savefig(OUT, transparent=True)

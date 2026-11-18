"""Space-time diagram of the two cranes for one hour: P1 against P4 on the same scenario (2026-11-18).

Each line is a crane's bay position over time, coloured by the kind of task it is working on. It shows at a
glance that the cranes never come closer than the safety distance and, under P4, which crane takes which
relocations.

    python tools/space_time.py --seed 3 --load 1.0 --out reports/2026-11-18_space_time
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tarm.generators.scenario import generate  # noqa: E402
from tarm.geometry import SEA, LAND  # noqa: E402
from tarm.policies import realtime, rolling  # noqa: E402
from tarm.sim.engine import simulate  # noqa: E402

COL = {"SEAJOB": "#2f6fbd", "LDREL": "#5aa0e0", "TRUCK": "#d4762c", "GOREL": "#b8432f", "BG": "#9aa4ae", None: "#d0d7de"}
LAB = {"SEAJOB": "양하·적하", "LDREL": "적하 리로케이션", "TRUCK": "반입·반출(트럭)", "GOREL": "반출 리로케이션",
       "BG": "배경 작업", None: "빈 시간"}


def cls(tk):
    if tk is None:
        return None
    if tk.kind in ("DS", "LD"):
        return "SEAJOB"
    if tk.kind in ("GI", "GO"):
        return "TRUCK"
    if tk.kind == "R":
        return "LDREL" if tk.sea_id is not None else "GOREL"
    return "BG"


def run(sc, pol):
    sim = simulate(sc, pol, log_every=5.0)
    return sim


def pick_window(sim, length=3600.0):
    """Hour in the measurement window where the sea crane did the most export relocations."""
    w0, w1 = sim.window
    starts = [t.pick_start for t in sim.tasks.values()
              if t.kind == "R" and t.sea_id is None and t.crane == SEA and t.pick_start and w0 <= t.pick_start < w1 - length]
    if not starts:
        return w0
    starts = np.sort(starts)
    best, t_best = 0, w0
    for s in starts:
        k = np.searchsorted(starts, s + length) - np.searchsorted(starts, s - 600)
        if k > best:
            best, t_best = k, s - 600
    return t_best


def panel(ax, sim, t0, length, title):
    log = [r for r in sim.log if t0 <= r[0] <= t0 + length]
    T = sim.tasks
    gap = min(abs(r[2] - r[1]) for r in log) if log else np.nan
    for v, k_pos, k_task, lw in ((SEA, 1, 5, 2.2), (LAND, 2, 6, 2.2)):
        pts, cols = [], []
        for a, b in zip(log[:-1], log[1:]):
            tk = T.get(a[k_task]) if a[k_task] is not None else None
            pts.append([((a[0] - t0) / 60, a[k_pos]), ((b[0] - t0) / 60, b[k_pos])])
            cols.append(COL[cls(tk)])
        ax.add_collection(LineCollection(pts, colors=cols, linewidths=lw, capstyle="round"))
    ax.set_xlim(0, length / 60)
    ax.set_ylim(-1, 42)
    ax.invert_yaxis()
    ax.set_yticks([0, 10, 20, 30, 41], ["해측 0", "10", "20", "30", "육측 41"])
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(colors="#57606a", labelsize=8)
    ax.grid(color="#eaeef2", lw=0.6)
    ax.set_title(f"{title}   (두 크레인 최소 간격 {gap:.0f}베이, 안전거리 3)", fontsize=10, loc="left", color="#1f2328")
    # count relocations by crane in the hour
    rel = [t for t in T.values() if t.kind == "R" and t.pick_start and t0 <= t.pick_start < t0 + length]
    go_sea = sum(1 for t in rel if t.sea_id is None and t.crane == SEA)
    go_all = sum(1 for t in rel if t.sea_id is None)
    ld_land = sum(1 for t in rel if t.sea_id is not None and t.crane == LAND)
    ld_all = sum(1 for t in rel if t.sea_id is not None)
    ax.text(1.0, 1.01, f"반출 리로케이션 {go_all}개 중 해측 YC {go_sea}개 · 적하 리로케이션 {ld_all}개 중 육측 YC {ld_land}개",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=8, color="#57606a")
    return gap


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--load", type=float, default=1.0)
    ap.add_argument("--out", default="reports/2026-11-18_space_time")
    a = ap.parse_args()
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "DejaVu Sans"]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sc = generate(a.seed, a.load)
    s4 = run(sc, rolling.P4())
    s1 = run(generate(a.seed, a.load), realtime.P1())
    t0 = pick_window(s4)
    fig, ax = plt.subplots(2, 1, figsize=(11, 6.4), sharex=True)
    g1 = panel(ax[0], s1, t0, 3600, "P1 (실시간, 분담 없음)")
    g4 = panel(ax[1], s4, t0, 3600, "P4 (게이트 정보 + 통합 롤링 계획 + 리로케이션 작업 분담)")
    ax[1].set_xlabel(f"분 (시뮬레이션 {t0 / 3600:.1f}시간부터 1시간, seed {a.seed}, 부하 {a.load:g})", fontsize=8, color="#57606a")
    for x in ax:
        x.set_ylabel("베이 위치", fontsize=8, color="#57606a")
    handles = [plt.Line2D([], [], color=COL[k], lw=3) for k in COL]
    fig.legend(handles, [LAB[k] for k in COL], ncol=6, fontsize=8, frameon=False, loc="lower center")
    fig.text(0.01, 0.985, "위쪽 선 = 해측 YC, 아래쪽 선 = 육측 YC. 선 색 = 그때 하고 있던 작업", fontsize=8, color="#57606a", va="top")
    fig.tight_layout(rect=(0, 0.05, 1, 0.97))
    f = out / f"space_time_s{a.seed}_L{a.load:g}.png"
    fig.savefig(f, dpi=170)
    print(f, f"t0 = {t0:.0f} s", f"min gap P1 {g1:.1f}, P4 {g4:.1f}")


if __name__ == "__main__":
    main()

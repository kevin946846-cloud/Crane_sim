"""Data for the v7 demo page: 2 x 2 results (from reports/2026-12-05_ladder) + a one-hour replay of the four
policies on the same scenario. Synthetic scenario and virtual parameters only.

    python tools/export_demo_v7.py --seed 3 --load 0.9 --out ui_v7/data.js
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from tarm.generators.scenario import generate  # noqa: E402
from tarm.geometry import SEA  # noqa: E402
from tarm.policies import POLICIES  # noqa: E402
from space_time import cls, pick_window, run  # noqa: E402

POL = ["P1", "P1S", "P2L", "P2"]
KIND = {"SEAJOB": "sea", "LDREL": "ldrel", "TRUCK": "truck", "GOREL": "gorel", "BG": "bg", None: ""}


def replay(sim, t0, length=3600.0):
    T = sim.tasks
    fr = []
    for t, ps, pl, hs, hl, ks, kl in sim.log:
        if t0 <= t <= t0 + length:
            fr.append([round(t - t0), round(ps, 2), round(pl, 2),
                       KIND[cls(T[ks])] if ks else "", KIND[cls(T[kl])] if kl else ""])
    tasks = []
    for tk in T.values():
        if tk.end is None or tk.dispatch is None or tk.end < t0 or tk.dispatch > t0 + length:
            continue
        tasks.append([round(tk.dispatch - t0), round(tk.end - t0), "S" if tk.crane == SEA else "L",
                      KIND[cls(tk)], tk.l1, tk.l2])
    tasks.sort()
    trucks = [round((tr.done - tr.arrival) / 60, 1) for tr in sim.trucks.values()
              if tr.done is not None and t0 <= tr.arrival <= t0 + length]
    helped = sum(1 for x in tasks if (x[3] == "gorel" and x[2] == "S") or (x[3] == "ldrel" and x[2] == "L"))
    gap = min(abs(f[2] - f[1]) for f in fr)
    return dict(frames=fr, tasks=tasks, hour=dict(trucks=len(trucks), dwell=round(sum(trucks) / max(1, len(trucks)), 1),
                                                   helped=helped, min_gap=round(gap, 1)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--load", type=float, default=0.9)
    ap.add_argument("--rep", default="reports/2026-12-05_ladder")
    ap.add_argument("--out", default="ui_v7/data.js")
    a = ap.parse_args()
    rep = ROOT / a.rep
    summ = pd.read_csv(rep / "summary.csv")
    eff = pd.read_csv(rep / "effects.csv")
    inter = pd.read_csv(rep / "interaction.csv")
    tails = pd.read_csv(rep / "tails.csv")
    res = {}
    for p in POL:
        res[p] = {}
        for L in (0.75, 0.9, 1.0):
            r = summ[(summ.policy == p) & (summ.load.round(2) == L)].iloc[0]
            t = tails[(tails.policy == p) & (tails.load.round(2) == L)].iloc[0]
            res[p][str(L)] = dict(dwell=round(r.dwell_mean_min, 1), late=round(r.sea_late_sum_min), miss=round(r.sea_late_n, 1),
                                  over60=round(t.over60 * 100, 1))
    effects = [dict(effect=r.effect, measure=r.measure, load=round(r.load, 2), mean=round(r["mean"], 1), hw=round(r.hw, 1),
                    p=round(r.p_holm, 4), wins=int(r.wins)) for _, r in eff.iterrows()]
    ints = [dict(measure=r.measure, load=round(r.load, 2), mean=round(r["mean"], 1), hw=round(r.hw, 1), p=round(r.p, 3))
            for _, r in inter.iterrows()]
    sims = {p: run(generate(a.seed, a.load), POLICIES[p]()) for p in POL}
    # hour where both sharing policies show the most cross help (P1S + P2), scanned every 10 minutes
    w0, w1 = sims["P2"].window
    def helped(sim, a0):
        return sum(1 for tk in sim.tasks.values() if tk.kind == "R" and tk.pick_start and a0 <= tk.pick_start < a0 + 3600
                   and ((tk.sea_id is None and tk.crane == SEA) or (tk.sea_id is not None and tk.crane != SEA)))
    t0 = max((w0 + 600 * k for k in range(int((w1 - w0 - 3600) // 600))),
             key=lambda a0: min(helped(sims["P1S"], a0), helped(sims["P2"], a0)) * 10 + helped(sims["P2"], a0))
    rp = {p: replay(sims[p], t0) for p in POL}
    for p in POL:
        print(p, rp[p]["hour"])
    data = dict(results=res, effects=effects, interaction=ints, replay=rp,
                meta=dict(seed=a.seed, load=a.load, t0_h=round(t0 / 3600, 2), bays=40))
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("window.DEMO = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print("wrote", out, out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()

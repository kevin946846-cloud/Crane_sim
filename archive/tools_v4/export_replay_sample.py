"""Small replay sample for designing the simulation screens (2026-11-23).

One hour of the same scenario under P1 and P4 (seed 3, load 1.0, same hour as the space-time figure):
crane positions and states every 5 seconds, the tasks touched in that hour, and the trucks at the block.
Synthetic scenario and virtual parameters only.

    python tools/export_replay_sample.py --out reports/2026-11-23_replay_sample
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from tarm.generators.scenario import generate  # noqa: E402
from tarm.geometry import SEA, LAND  # noqa: E402
from tarm.policies import realtime, rolling  # noqa: E402
from space_time import cls, pick_window, run  # noqa: E402

PHASE = {"idle": "대기", "to_pick": "빈 주행", "picking": "집기", "to_drop": "적재 주행", "dropping": "내리기"}
KIND = {"SEAJOB": "양하·적하", "LDREL": "적하 리로케이션", "TRUCK": "반입·반출", "GOREL": "반출 리로케이션",
        "BG": "배경 작업", None: ""}


def r1(x):
    return None if x is None else round(x, 1)


def export(sim, t0, length, policy, out):
    T = sim.tasks
    rows = []
    for t, p_sea, p_land, ph_sea, ph_land, k_sea, k_land in sim.log:
        if not (t0 <= t <= t0 + length):
            continue
        trucks = sum(1 for tr in sim.trucks.values() if tr.arrival <= t and (tr.done is None or tr.done > t))
        agv = sum(1 for tk in T.values() if tk.agv_arrival is not None and tk.agv_arrival <= t
                  and ((tk.kind == "DS" and (tk.pick_start is None or tk.pick_start > t))
                       or (tk.kind == "LD" and (tk.end is None or tk.end > t))))
        rows.append({
            "time_s": r1(t - t0), "sea_bay": r1(p_sea), "land_bay": r1(p_land),
            "sea_state": PHASE.get(ph_sea, ph_sea), "land_state": PHASE.get(ph_land, ph_land),
            "sea_task": k_sea or "", "land_task": k_land or "",
            "sea_task_kind": KIND[cls(T[k_sea])] if k_sea else "", "land_task_kind": KIND[cls(T[k_land])] if k_land else "",
            "gap_bays": r1(abs(p_land - p_sea)), "trucks_at_block": trucks, "agv_waiting": agv,
        })
    with open(out / f"frames_{policy}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    trows = []
    for tk in T.values():
        if tk.end is None or tk.end < t0 or tk.dispatch is None or tk.dispatch > t0 + length:
            continue
        trows.append({
            "task": tk.id, "kind": KIND[cls(tk)], "from_bay": tk.l1, "to_bay": tk.l2,
            "crane": "해측 YC" if tk.crane == SEA else "육측 YC",
            "start_s": r1(tk.dispatch - t0), "pick_start_s": r1(tk.pick_start - t0) if tk.pick_start else None,
            "drop_start_s": r1(tk.drop_start - t0) if tk.drop_start else None, "end_s": r1(tk.end - t0),
            "truck": tk.truck_id or "",
        })
    trows.sort(key=lambda r: r["start_s"])
    with open(out / f"tasks_{policy}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(trows[0]))
        w.writeheader()
        w.writerows(trows)
    vrows = []
    for tr in sim.trucks.values():
        if tr.arrival > t0 + length or (tr.done is not None and tr.done < t0):
            continue
        vrows.append({"truck": tr.id, "gate_in_s": r1(tr.gate_in - t0), "arrival_s": r1(tr.arrival - t0),
                      "done_s": r1(tr.done - t0) if tr.done else None,
                      "dwell_min": round((tr.done - tr.arrival) / 60, 1) if tr.done else None,
                      "jobs": len(tr.tasks), "relocations": len(tr.rehandles)})
    vrows.sort(key=lambda r: r["arrival_s"])
    with open(out / f"trucks_{policy}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(vrows[0]))
        w.writeheader()
        w.writerows(vrows)
    return len(rows), len(trows), len(vrows), min(r["gap_bays"] for r in rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--load", type=float, default=1.0)
    ap.add_argument("--out", default="reports/2026-11-23_replay_sample")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    s4 = run(generate(a.seed, a.load), rolling.P4())
    s1 = run(generate(a.seed, a.load), realtime.P1())
    t0 = pick_window(s4)
    for name, sim in (("P1", s1), ("P4", s4)):
        print(name, "frames, tasks, trucks, min gap:", export(sim, t0, 3600.0, name, out))
    print(f"window starts at simulation time {t0:.0f} s ({t0 / 3600:.2f} h)")


if __name__ == "__main__":
    main()

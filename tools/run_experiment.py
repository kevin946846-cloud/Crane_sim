#!/usr/bin/env python3
"""Run policies x loads x seeds (x background due times). One JSON (all metrics) and one truck table per run,
written as soon as the run ends, so an interrupted batch resumes where it stopped (finished runs are skipped).

usage: python tools/run_experiment.py --policies P1 P2 P3 P4 --loads 0.75 0.9 1.0 --seeds 1-10 --out results/main
       add --bg-due 30 120 for the sensitivity runs over the background-work due time (minutes)
       add --ld-rh-scale 3 for the sensitivity run with more rehandles on loading boxes
       python tools/analyze.py results/main   -> tables with paired differences
"""
import argparse
import json
import time
from pathlib import Path

import pandas as pd

from tarm import config
from tarm.generators import generate
from tarm.metrics import flat, summarize
from tarm.policies import POLICIES
from tarm.sim import simulate


def seeds(spec: str):
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def truck_rows(sim):
    T = sim.tasks
    rows = []
    for tr in sim.trucks.values():
        service = sum(T[i].end - T[i].pick_start for i in tr.tasks) if tr.done is not None else None
        rows.append({
            "truck": tr.id, "gate_in": tr.gate_in, "arrival": tr.arrival, "done": tr.done,
            "dwell": (tr.done - tr.arrival) if tr.done is not None else None,
            "wait": (tr.done - tr.arrival - service) if tr.done is not None else None,
            "n_go": sum(T[i].kind == "GO" for i in tr.tasks), "n_gi": sum(T[i].kind == "GI" for i in tr.tasks),
            "n_rh": len(tr.rehandles), "rh_by_sea": sum(T[r].crane == 1 for r in tr.rehandles),
            "rh_before_arrival": sum(T[r].end is not None and T[r].end <= tr.arrival for r in tr.rehandles),
        })
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--policies", nargs="+", default=list(config.POLICIES))
    ap.add_argument("--loads", nargs="+", type=float, default=list(config.LOADS))
    ap.add_argument("--bg-due", nargs="+", type=float, default=[config.BG_DUE_MIN], help="background due time(s), min")
    ap.add_argument("--seeds", default=f"{config.SEEDS[0]}-{config.SEEDS[-1]}")
    ap.add_argument("--out", default="results/main")
    ap.add_argument("--ld-rh-scale", type=float, default=1.0, help="x share of loading boxes with rehandles")
    a = ap.parse_args()
    out = Path(a.out)
    (out / "runs").mkdir(parents=True, exist_ok=True)
    (out / "trucks").mkdir(parents=True, exist_ok=True)
    for s in seeds(a.seeds):
        for due in a.bg_due:
            for load in a.loads:
                sc = None
                for name in a.policies:
                    key = f"{name}_s{s}_L{load}_d{int(due)}" + (f"_x{a.ld_rh_scale:g}" if a.ld_rh_scale != 1 else "")
                    if (out / "runs" / f"{key}.json").exists():
                        continue
                    sc = sc or generate(s, load, bg_due_min=due, ld_rh_scale=a.ld_rh_scale)
                    t0 = time.time()
                    sim = simulate(sc, POLICIES[name]())
                    m = summarize(sim)
                    f = flat(m)
                    f.update(bg_due_min=due, ld_rh_scale=a.ld_rh_scale, run_s=round(time.time() - t0, 2))
                    tr = truck_rows(sim)
                    tr.insert(0, "key", key)
                    tr.to_csv(out / "trucks" / f"{key}.csv.gz", index=False)
                    (out / "runs" / f"{key}.json").write_text(json.dumps({"flat": f, "full": m}, default=float),
                                                               encoding="utf-8")
                    print(f"{key}: dwell {f['dwell_mean_min']:.1f} min, land util {f['util_land']:.2f}, "
                          f"sea late {f['sea_late_n']}, {f['run_s']} s", flush=True)


if __name__ == "__main__":
    main()

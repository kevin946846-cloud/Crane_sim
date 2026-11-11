#!/usr/bin/env python3
"""Write one generated scenario to CSV files so it can be inspected in Excel.

usage: python tools/make_scenario.py --seed 1 --load 1.0 --out results/scenario_s1_L1.0
"""
import argparse
import csv
import json
from pathlib import Path

from tarm.generators import generate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--load", type=float, default=1.0)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    sc = generate(a.seed, a.load)
    out = Path(a.out or f"results/scenario_s{a.seed}_L{a.load}")
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "sea_tasks.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "kind", "bay", "call_id", "qc_time_s", "a_s", "b_s", "agv_arrival_s"])
        for t in sc.sea_tasks:
            w.writerow([t.id, t.kind, t.bay, t.call_id, round(t.qc_time), round(t.a), round(t.b), round(t.agv_arrival)])
    with open(out / "truck_jobs.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["truck_id", "gate_in_s", "travel_s", "arrival_s", "expected_arrival_s", "job_id", "kind", "bay",
                    "rehandles", "rehandle_targets"])
        for tr in sc.trucks:
            for j in tr.jobs:
                w.writerow([tr.id, round(tr.gate_in), round(tr.travel_s), round(tr.arrival), round(tr.expected_arrival),
                            j.id, j.kind, j.bay, len(j.rehandles), " ".join(str(tb) for _, tb in j.rehandles)])
    (out / "summary.json").write_text(json.dumps(sc.summary(), ensure_ascii=False, indent=1, default=float),
                                      encoding="utf-8")
    print(sc.summary(), "->", out)


if __name__ == "__main__":
    main()

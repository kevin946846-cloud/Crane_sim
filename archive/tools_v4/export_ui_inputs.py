"""Generate the input scenarios (no simulation) and write a workload summary for the UI.

For every seed and load the scenario generator is run (about 0.5 s each) and summarised over the
48 h measurement window: how many ships, sea tasks, trucks, relocations and background moves the
block receives, and how much crane time that work needs.

Crane time = expected pick + loaded travel + drop of each task (geometry.make_task(...).h, the same
handling times the simulator uses), without empty travel or waiting. Sea work = DS/LD + loading
relocations + seaside background moves; land work = GI/GO + delivery relocations + landside background.
Each item is placed in the hour it becomes known/needed: sea tasks at the planned AGV arrival, trucks at
block arrival, background moves at release.

If main-experiment results exist (results/main30_late, the final run set), each seed also gets its P1 and
P4 mean truck dwell and QC stop, so the UI can relate input workload to outcome.

Usage:
    python tools/export_ui_inputs.py                       # seeds 1-30, loads 0.75 0.9 1.0
    python tools/export_ui_inputs.py --seeds 1-10 --loads 0.9
Writes ui/data/inputs.js and, if ui/index.html exists, a single-file copy ui/dist/crane_sim_ui.html.
"""
from __future__ import annotations

import argparse
import glob
import json
import re
from pathlib import Path

import numpy as np

from tarm.geometry import Params, make_task
from tarm.generators.scenario import generate

ROOT = Path(__file__).resolve().parents[1]
KINDS = ["DSLD", "LDR", "GIGO", "GOR", "BG_SEA", "BG_LAND"]   # order used in the hourly arrays


def parse_seeds(text: str) -> list[int]:
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def summarise(seed: int, load: float, p: Params) -> dict:
    S = generate(seed=seed, load=load)
    t0, t1 = S.warmup_s, S.warmup_s + S.measure_s
    n_hours = int(round(S.measure_s / 3600))
    hourly = {k: np.zeros(n_hours) for k in KINDS}
    cnt = {k: 0 for k in ["DS", "LD", "LDR", "GI", "GO", "GO_with_R", "GOR", "BG_SEA", "BG_LAND", "trucks"]}
    calls = set()

    def add(kind: str, t: float, sec: float) -> bool:
        if not (t0 <= t < t1):
            return False
        hourly[kind][int((t - t0) // 3600)] += sec / 60.0
        return True

    for s in S.sea_tasks:
        if add("DSLD", s.a, make_task(s.id, s.kind, s.bay, p).h(p)):
            cnt[s.kind] += 1
            calls.add(s.call_id)
            for k, (fb, tb) in enumerate(s.rehandles or []):
                add("LDR", s.a, make_task(f"{s.id}-R{k}", "R", fb, p, to_bay=tb).h(p))
                cnt["LDR"] += 1
    for tr in S.trucks:
        if not (t0 <= tr.arrival < t1):
            continue
        cnt["trucks"] += 1
        for j in tr.jobs:
            add("GIGO", tr.arrival, make_task(j.id, j.kind, j.bay, p).h(p))
            cnt[j.kind] += 1
            if j.rehandles:
                cnt["GO_with_R"] += 1
            for k, (fb, tb) in enumerate(j.rehandles):
                add("GOR", tr.arrival, make_task(f"{j.id}-R{k}", "R", fb, p, to_bay=tb).h(p))
                cnt["GOR"] += 1
    for g in S.bg_tasks:
        kind = "BG_SEA" if g.side == "SEA" else "BG_LAND"
        if add(kind, g.release, make_task(g.id, "BG", g.from_bay, p, to_bay=g.to_bay).h(p)):
            cnt[kind] += 1

    sea_h = (hourly["DSLD"].sum() + hourly["LDR"].sum() + hourly["BG_SEA"].sum()) / 60
    land_h = (hourly["GIGO"].sum() + hourly["GOR"].sum() + hourly["BG_LAND"].sum()) / 60
    land_hourly = hourly["GIGO"] + hourly["GOR"] + hourly["BG_LAND"]
    sea_hourly = hourly["DSLD"] + hourly["LDR"] + hourly["BG_SEA"]
    return {
        "seed": seed, "load": load, "hours": n_hours, "calls": len(calls),
        "count": cnt,
        "crane_h": {k: round(float(v.sum() / 60), 2) for k, v in hourly.items()},
        "sea_h": round(float(sea_h), 2), "land_h": round(float(land_h), 2),
        "sea_util": round(float(sea_h / n_hours), 3), "land_util": round(float(land_h / n_hours), 3),
        "peak_land_min": round(float(land_hourly.max()), 1), "peak_land_hour": int(land_hourly.argmax()),
        "peak_sea_min": round(float(sea_hourly.max()), 1), "peak_sea_hour": int(sea_hourly.argmax()),
        "hours_land_over60": int((land_hourly > 60).sum()), "hours_sea_over60": int((sea_hourly > 60).sum()),
        "hourly": {k: [round(float(x), 1) for x in v] for k, v in hourly.items()},
    }


def load_outcomes() -> dict:
    """(seed, load, policy) -> dwell / QC stop from the main experiment, if the runs are on disk."""
    out = {}
    for d in ("results/main30_late/runs",):
        for f in glob.glob(str(ROOT / d / "P[14]_s*_L*_d60.json")):
            fl = json.load(open(f))["flat"]
            out[f"{fl['seed']}|{fl['load']}|{fl['policy']}"] = {
                "dwell": round(float(fl["dwell_mean_min"]), 1), "qc": round(float(fl["qc_stop_min"]), 1),
                "late": round(float(fl["sea_late_sum_min"]))}
    return out


def build_dist():
    """Single file for sharing: ui/index.html with every ui/data/*.js script inlined."""
    index = ROOT / "ui" / "index.html"
    if not index.exists():
        return

    def inline(m):
        f = ROOT / "ui" / "data" / m.group(1)
        return ("<script>\n" + f.read_text(encoding="utf-8") + "</script>") if f.exists() else m.group(0)

    html = re.sub(r'<script src="data/([\w.-]+\.js)"></script>', inline, index.read_text(encoding="utf-8"))
    dist = ROOT / "ui" / "dist" / "crane_sim_ui.html"
    dist.parent.mkdir(parents=True, exist_ok=True)
    dist.write_text(html, encoding="utf-8")
    print(f"single file -> {dist.relative_to(ROOT)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="1-30")
    ap.add_argument("--loads", nargs="+", type=float, default=[0.75, 0.9, 1.0])
    ap.add_argument("--out", default=str(ROOT / "ui" / "data" / "inputs.js"))
    a = ap.parse_args()
    p = Params()
    rows = [summarise(s, L, p) for L in a.loads for s in parse_seeds(a.seeds)]
    outcomes = load_outcomes()
    for r in rows:
        for pol in ("P1", "P4"):
            r[pol] = outcomes.get(f"{r['seed']}|{r['load']}|{pol}")
    data = {"note": "virtual_v1 parameters, generated before any simulation; crane time = pick + loaded travel + drop",
            "kinds": KINDS, "rows": rows}
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("window.INPUTS = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"{len(rows)} scenarios -> {out}")

    build_dist()


if __name__ == "__main__":
    main()

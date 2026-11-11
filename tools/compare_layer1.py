"""Compare the layer-1 seaside plans EDD and MP-ETD: planned AGV delay and simulated results under P1.

usage: python tools/compare_layer1.py [--seeds 1-10] [--load 0.9] [--out results/layer1.csv]
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tarm.generators import generate
from tarm.plan.layer1 import sea_plan_mpetd, sea_plan_edd
from tarm.sim import simulate
from tarm.policies import P1
from tarm.metrics import summarize, flat
ap = argparse.ArgumentParser()
ap.add_argument("--seeds", default="1-10")
ap.add_argument("--load", type=float, default=0.9)
ap.add_argument("--out", default="results/layer1.csv")
args = ap.parse_args()
lo, _, hi = args.seeds.partition("-")
rows = []
for seed in range(int(lo), int(hi or lo) + 1):
    sc = generate(seed, args.load)
    st = []; t0 = time.time(); pm = sea_plan_mpetd(sc, stats=st); tm = time.time() - t0
    pe = sea_plan_edd(sc)
    w0, w1 = sc.warmup_s, sc.warmup_s + sc.measure_s
    sel = [s for s in sc.sea_tasks if w0 <= s.a < w1]
    r = {"seed": seed, "plan_s": tm, "chunks_improved": sum(x["used"] == "mpetd" for x in st), "chunks": len(st),
         "opt": sum(x["status"] == "optimal" for x in st)}
    for name, pl in (("edd", pe), ("mpetd", pm)):
        r[f"delay_{name}_min"] = np.mean([pl[s.id][0] - s.a for s in sel]) / 60
        m = summarize(simulate(sc, P1(), sea_plan=name))
        f = flat(m)
        r[f"late_n_{name}"] = f["sea_late_n"]; r[f"late_sum_{name}"] = f["sea_late_sum_min"]
        r[f"agv_wait_{name}"] = f["agv_wait_mean_s"]; r[f"dwell_{name}"] = f["dwell_mean_min"]
        r[f"util_sea_{name}"] = f["util_sea"]
    rows.append(r); print({k: round(v, 2) if isinstance(v, float) else v for k, v in r.items()}, flush=True)
df = pd.DataFrame(rows)
print(df.mean(numeric_only=True).round(2).to_string())
d = df["dwell_mpetd"] - df["dwell_edd"]; print("dwell diff mean %.2f sd %.2f ci %.2f" % (d.mean(), d.std(), 1.96 * d.std() / len(d) ** .5))
dd = df["delay_mpetd_min"] - df["delay_edd_min"]; print("planned AGV delay diff mean %.2f min (ci %.2f)" % (dd.mean(), 1.96 * dd.std() / len(dd) ** .5))
Path(args.out).parent.mkdir(parents=True, exist_ok=True)
df.to_csv(args.out, index=False, encoding="utf-8-sig")

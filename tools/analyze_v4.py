"""v4 sensitivity analysis: compare each v4 setting with the v3 base runs of the same policy, seed and load.

usage: python tools/analyze_v4.py results/v4_sens results/v3_main  ->  results/v4_sens/analysis/*.csv
"""
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

MEAS = ["stab_rh_switch", "stab_reorder", "stab_dev_abs_min", "stab_dev_mean_min", "dwell_mean_min", "qc_stop_min", "ldrh_stop_min", "rh_by_sea", "rh_pre", "ldrh_by_land", "sea_late_n"]


def load(d):
    rows = [json.load(open(f))["flat"] for f in glob.glob(f"{d}/runs/*.json")]
    df = pd.DataFrame(rows)
    for c in ("ds_buffer", "rho", "info_lead", "info_err", "period_min"):
        if c not in df:
            df[c] = np.nan
    return df


def setting(r):
    if pd.notna(r["ds_buffer"]):
        return f"buffer {r['ds_buffer']:g}"
    if pd.notna(r["rho"]):
        return f"rho {r['rho']:g}"
    if isinstance(r.get("exec_mode"), str) and r["exec_mode"] != "sequence":
        return f"exec {r['exec_mode']}"
    ev = r.get("replan_events", True)
    per = r.get("period_min", np.nan)
    if (isinstance(ev, (bool, np.bool_)) and not ev) or pd.notna(per):
        per_s = "none" if pd.notna(per) and np.isinf(per) else (f"{per:g} min" if pd.notna(per) else "5 min")
        return f"replan events {'on' if ev is not False else 'off'}, period {per_s}"
    if pd.notna(r["info_lead"]):
        err = r.get("info_err", np.nan)
        err = 0.2 if pd.isna(err) else err
        return f"lead {r['info_lead']:g} min, err {err:g}"
    return "base"


def ci(x):
    x = np.asarray(x, float)
    if len(x) < 2:
        return np.nan
    t975 = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571, 7: 2.447, 8: 2.365, 9: 2.306, 10: 2.262,
            11: 2.228, 12: 2.201}.get(len(x), 1.96)      # t quantile for n-1 degrees of freedom
    return float(t975 * x.std(ddof=1) / np.sqrt(len(x)))


def main(v4, v3):
    a = load(v4)
    b = load(v3)
    b = b[(b.get("ld_rh_scale", 1) == 1)]
    a["setting"] = a.apply(setting, axis=1)
    b["setting"] = "base"
    out = Path(v4) / "analysis"
    out.mkdir(exist_ok=True)
    meas = [m for m in MEAS if m in a]
    allr = pd.concat([a, b[b.policy.isin(a.policy.unique())]], ignore_index=True)
    summ = allr.groupby(["setting", "policy", "load"])[meas].mean().reset_index()
    summ["n"] = allr.groupby(["setting", "policy", "load"]).size().values
    summ.to_csv(out / "summary.csv", index=False)
    # paired: setting vs base (same policy), and P4 - P1 / P4 - P2 / P4 - P4L within a setting
    rows = []
    key = ["policy", "seed", "load"]
    base = b.set_index(key)
    for (s, p, ld), g in a.groupby(["setting", "policy", "load"]):
        g = g.set_index(key)
        idx = g.index.intersection(base.index)
        for m in meas:
            d = g.loc[idx, m] - base.loc[idx, m]
            rows.append(dict(setting=s, compare=f"{p}: setting - base", load=ld, measure=m, mean_diff=d.mean(),
                             ci95_half=ci(d), n=len(d), wins=int((d < 0).sum())))
    for s, g in allr.groupby("setting"):
        g = g.set_index(key)
        for x, y in (("P4", "P1"), ("P4", "P2"), ("P4", "P4L"), ("P4", "P3")):
            for ld in sorted(g.reset_index().load.unique()):
                try:
                    gx = g.xs((x, ld), level=("policy", "load"))
                    gy = g.xs((y, ld), level=("policy", "load"))
                except KeyError:
                    continue
                idx = gx.index.intersection(gy.index)
                if len(idx) < 2:
                    continue
                for m in meas:
                    d = gx.loc[idx, m] - gy.loc[idx, m]
                    rows.append(dict(setting=s, compare=f"{x} - {y}", load=ld, measure=m, mean_diff=d.mean(),
                                     ci95_half=ci(d), n=len(d), wins=int((d < 0).sum())))
    pr = pd.DataFrame(rows)
    pr["significant"] = (pr.mean_diff.abs() > pr.ci95_half)
    pr.to_csv(out / "paired.csv", index=False)
    print(summ.round(2).to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

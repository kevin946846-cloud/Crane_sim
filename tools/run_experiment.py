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
            "n_rh": len(rh := [r for r in tr.rehandles if not getattr(T[r], "b2b", False)]),
            "rh_by_sea": sum(T[r].crane == 1 for r in rh),
            "rh_before_arrival": sum(T[r].end is not None and T[r].end <= tr.arrival for r in rh),
            "n_b2b": sum(getattr(T[r], "b2b", False) and not T[r].b2b_skipped for r in tr.rehandles),  # v6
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
    # v4 sensitivity options (defaults = v3)
    ap.add_argument("--ds-buffer", type=float, default=None, help="QC discharge buffer in lifts (base 2)")
    ap.add_argument("--rho", type=float, default=None, help="seaside lateness penalty, rolling policies (base 100)")
    ap.add_argument("--info-lead", type=float, default=None, help="booking lead time in minutes (base: gate-in)")
    ap.add_argument("--info-err", type=float, default=config.INFO_ERR_FRAC, help="booked arrival error sd / lead")
    ap.add_argument("--exec-mode", choices=("sequence", "time"), default=None,
                    help="rolling execution: sequence only (base) or also wait for the planned start")
    ap.add_argument("--period", type=float, default=None, help="max minutes between plans, rolling (base 5; inf)")
    ap.add_argument("--no-events", action="store_true", help="rolling: replan on the period only")
    ap.add_argument("--horizon", type=float, default=None, help="rolling look-ahead in minutes (base 60)")
    ap.add_argument("--max-tasks", type=int, default=None, help="rolling: max tasks per plan (base 40)")
    ap.add_argument("--sea-scale", type=float, default=1.0, help="this block's share of every call x (seaside peak)")
    ap.add_argument("--go-rh-scale", type=float, default=1.0, help="share of export boxes with relocations x")
    ap.add_argument("--mean-model", action="store_true",
                    help="mean model: handling times, AGV arrivals and gate travel at their means (arrivals stay random)")
    ap.add_argument("--fix", nargs="+", choices=("handling", "agv", "travel"), default=None,
                    help="part of the mean model: fix only these sources at their means (all three = --mean-model)")
    ap.add_argument("--yard", action="store_true",
                    help="v5: track the block's stacks; rehandles found at run time instead of drawn")
    ap.add_argument("--b2b", action="store_true",
                    help="v6 (needs --yard): bay-to-bay pre-moves of outbound boxes towards their exchange")
    ap.add_argument("--b2b-gain", type=int, default=5, help="v6: least bays gained for a pre-move (base 5)")
    ap.add_argument("--yard-dest", choices=("nearest", "data"), default="data",
                    help="v5: rehandle destination = rule alone (nearest) or near a bay drawn from the data's shifts")
    a = ap.parse_args()
    if a.b2b and not a.yard:
        ap.error("--b2b needs --yard")
    fix = set(a.fix or ())
    out = Path(a.out)
    (out / "runs").mkdir(parents=True, exist_ok=True)
    (out / "trucks").mkdir(parents=True, exist_ok=True)
    for s in seeds(a.seeds):
        for due in a.bg_due:
            for load in a.loads:
                sc = None
                for name in a.policies:
                    key = (f"{name}_s{s}_L{load}_d{int(due)}" + (f"_x{a.ld_rh_scale:g}" if a.ld_rh_scale != 1 else "")
                           + (f"_buf{a.ds_buffer:g}" if a.ds_buffer is not None else "")
                           + (f"_rho{a.rho:g}" if a.rho is not None else "")
                           + (f"_lead{a.info_lead:g}e{a.info_err:g}" if a.info_lead is not None else "")
                           + (f"_exec{a.exec_mode}" if a.exec_mode is not None else "")
                           + (f"_per{a.period:g}" if a.period is not None else "")
                           + ("_ev0" if a.no_events else "")
                           + (f"_hor{a.horizon:g}" if a.horizon is not None else "")
                           + (f"_cap{a.max_tasks}" if a.max_tasks is not None else "")
                           + ("_mean" if a.mean_model else "")
                           + (("_fix-" + "-".join(sorted(fix))) if fix else "")
                           + (f"_sea{a.sea_scale:g}" if a.sea_scale != 1.0 else "")
                           + (f"_gorh{a.go_rh_scale:g}" if a.go_rh_scale != 1.0 else "")
                           + ("_yard" if a.yard else "")
                           + ("-data" if a.yard and a.yard_dest == "data" else "")
                           + ((f"_b2b{a.b2b_gain}") if a.b2b else ""))
                    if (out / "runs" / f"{key}.json").exists():
                        continue
                    sc = sc or generate(s, load, bg_due_min=due, ld_rh_scale=a.ld_rh_scale,
                                        ds_buffer_lifts=a.ds_buffer, info_lead_min=a.info_lead,
                                        info_err_frac=a.info_err, mean_model=a.mean_model,
                                        sea_scale=a.sea_scale, go_rh_scale=a.go_rh_scale,
                                        fix_agv="agv" in fix, fix_travel="travel" in fix,
                                        yard=({"dest": a.yard_dest, "b2b": a.b2b, "b2b_min_gain": a.b2b_gain}
                                              if a.yard else False))
                    t0 = time.time()
                    kw = {}
                    if name in ("P2", "P4", "P2L", "P4L"):
                        if a.rho is not None:
                            kw["rho"] = a.rho
                        if a.exec_mode is not None:
                            kw["exec_mode"] = a.exec_mode
                        if a.period is not None:
                            kw["period_s"] = a.period * 60.0
                        if a.no_events:
                            kw["replan_events"] = False
                        if a.horizon is not None:
                            kw["horizon_s"] = a.horizon * 60.0
                        if a.max_tasks is not None:
                            kw["max_tasks"] = a.max_tasks
                    sim = simulate(sc, POLICIES[name](**kw), **({"sigma": 0.0} if (a.mean_model or "handling" in fix) else {}))
                    m = summarize(sim)
                    f = flat(m)
                    f.update(mean_model=a.mean_model, fix=",".join(sorted(fix)) or None, sea_scale=a.sea_scale, go_rh_scale=a.go_rh_scale, bg_due_min=due, ld_rh_scale=a.ld_rh_scale, ds_buffer=a.ds_buffer, rho=a.rho,
                             exec_mode=a.exec_mode, period_min=a.period, replan_events=not a.no_events,
                             horizon_min=a.horizon if a.horizon is not None else 60.0,
                             max_tasks=a.max_tasks if a.max_tasks is not None else 40,
                             info_lead=a.info_lead, info_err=a.info_err if a.info_lead is not None else None,
                             model=config.MODEL_VERSION, run_s=round(time.time() - t0, 2), yard=a.yard,
                             yard_dest=a.yard_dest if a.yard else None, b2b=a.b2b,
                             b2b_gain=a.b2b_gain if a.b2b else None)
                    if sim.yard is not None:
                        ys = sim.yard.stats()
                        m["yard"] = ys
                        f.update(yard_go_rh_mean=ys["go_mean"], yard_go_rh0=ys["go_share"].get("0", 0.0),
                                 yard_ld_rh_mean=ys["ld_mean"], yard_ld_rh0=ys["ld_share"].get("0", 0.0),
                                 yard_n_wait=ys["n_wait"], yard_n_relocated_out=ys["n_relocated_out"],
                                 yard_n_redirect=ys["n_redirect"], yard_fill_end=ys["fill_end"],
                                 **{k: v for k, v in ys.items() if k.startswith("b2b_")})
                    tr = truck_rows(sim)
                    tr.insert(0, "key", key)
                    tr.to_csv(out / "trucks" / f"{key}.csv.gz", index=False)
                    (out / "runs" / f"{key}.json").write_text(json.dumps({"flat": f, "full": m}, default=float),
                                                               encoding="utf-8")
                    print(f"{key}: dwell {f['dwell_mean_min']:.1f} min, land util {f['util_land']:.2f}, "
                          f"sea late {f['sea_late_n']}, {f['run_s']} s", flush=True)


if __name__ == "__main__":
    main()

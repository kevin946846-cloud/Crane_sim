"""Performance measures of one simulation run, over the statistics window (warm-up excluded).

Trucks are counted if they arrive at the block inside the window; seaside tasks if their planned
earliest start a lies inside it; crane times are the parts of the window spent in each state.
  dwell    = truck leaves (last handover task ends) - block arrival
  service  = sum over its handover tasks (GI/GO) of (end - pick start)
  wait     = dwell - service: time the truck stands at the block while nothing is done for it
  late     = seaside pick start after the window end b
  agv_wait = DS: pick start - AGV arrival; LD: drop start - AGV arrival
  bg delay = background move start - release; overdue = started after its due time
  share_<kind> = part of the window a crane spends on tasks of that kind (dispatch to end)
  qc stop  = QC feedback: seconds a quay crane stood because this block was late (LD box not at the QC by
             its QC time; DS handover later than the platform buffer), counted when it happens in the window
  vessel delay = per call (with a lift of this block in the window): the largest total stop over its QCs,
             i.e. how much later the call's work ends because of this block
"""
from __future__ import annotations

import numpy as np

from .geometry import SEA, LAND


def _stats(x) -> dict:
    x = np.asarray(x, float)
    if x.size == 0:
        return {"n": 0}
    return {"n": int(x.size), "mean": float(x.mean()), "std": float(x.std(ddof=1)) if x.size > 1 else 0.0,
            "p50": float(np.percentile(x, 50)), "p90": float(np.percentile(x, 90)),
            "p95": float(np.percentile(x, 95)), "max": float(x.max())}


def summarize(sim) -> dict:
    w0, w1 = sim.window
    T = sim.tasks
    trucks = [tr for tr in sim.trucks.values() if w0 <= tr.arrival < w1]
    rows = []
    for tr in trucks:
        if tr.done is None:
            continue
        service = sum(T[i].end - T[i].pick_start for i in tr.tasks)
        has_go = any(T[i].kind == "GO" for i in tr.tasks)
        rows.append((tr.done - tr.arrival, tr.done - tr.arrival - service, bool(tr.rehandles), has_go))
    dwell = [r[0] for r in rows]
    wait = [r[1] for r in rows]
    out = {
        "policy": sim.policy.name, "seed": sim.sc.seed, "load": sim.sc.load,
        "complete": sim.n_done == len(T), "deadlock": sim.deadlock, "end_h": sim.t / 3600,
        "min_gap": sim.min_gap,
        "trucks": {
            "n": len(trucks), "unfinished": sum(tr.done is None for tr in trucks),
            "dwell_s": _stats(dwell), "wait_s": _stats(wait),
            "dwell_rh_s": _stats([r[0] for r in rows if r[2]]),
            "dwell_go_no_rh_s": _stats([r[0] for r in rows if r[3] and not r[2]]),
            "dwell_gi_only_s": _stats([r[0] for r in rows if not r[3]]),
            "sum_dwell_h": float(sum(dwell) / 3600),
        },
    }
    sea = [tk for tk in T.values() if tk.kind in ("DS", "LD") and w0 <= tk.a < w1]
    late = [max(0.0, tk.pick_start - tk.b) for tk in sea if tk.pick_start is not None]
    agv = [(tk.pick_start if tk.kind == "DS" else tk.drop_start) - tk.agv_arrival for tk in sea
           if tk.end is not None]
    out["sea"] = {"n": len(sea), "late_n": int(sum(x > 1e-6 for x in late)), "late_sum_s": float(sum(late)),
                  "late_s": _stats([x for x in late if x > 1e-6]), "agv_wait_s": _stats(agv)}
    stops = [x for x in getattr(sim, "qc_stops", []) if w0 <= x[0] < w1]
    by_qc: dict = {}
    for _, q, d, _, _ in getattr(sim, "qc_stops", []):
        by_qc[q] = by_qc.get(q, 0.0) + d
    calls = {tk.qc.rsplit("-", 1)[0] for tk in sea if tk.qc}
    vdel = [max([d for q, d in by_qc.items() if q.rsplit("-", 1)[0] == c] or [0.0]) for c in sorted(calls)]
    out["qc"] = {"feedback": bool(getattr(sim, "qc_feedback", False)), "stop_n": len(stops),
                 "stop_sum_s": float(sum(x[2] for x in stops)),
                 "stop_ld_s": float(sum(x[2] for x in stops if x[4] == "LD")),
                 "stop_ds_s": float(sum(x[2] for x in stops if x[4] == "DS")),
                 "stop_s": _stats([x[2] for x in stops]),
                 "calls": len(vdel), "vessel_delay_s": _stats(vdel),
                 "vessel_delayed_share": float(np.mean([v > 1e-6 for v in vdel])) if vdel else 0.0}
    span = w1 - w0
    cr = {}
    for v, name in ((SEA, "sea_yc"), (LAND, "land_yc")):
        c = sim.cranes[v]
        busy = c.acc["empty_move"] + c.acc["loaded_move"] + c.acc["wait"] + c.acc["handling"]
        done_here = [tk for tk in T.values() if tk.crane == v and tk.pick_start is not None and w0 <= tk.pick_start < w1]
        share = {}
        for tk in T.values():
            if tk.crane == v and tk.end is not None:
                o = sim._overlap(tk.dispatch, tk.end)
                if o > 0:
                    share[tk.kind] = share.get(tk.kind, 0.0) + o / span
        cr[name] = {"util": busy / span, "work": (busy - c.acc["wait"]) / span,
                    **{k: c.acc[k] / span for k in c.acc},
                    **{f"share_{k}": x for k, x in share.items()},
                    "empty_bays": c.bays["empty"], "loaded_bays": c.bays["loaded"],
                    "tasks": {k: sum(tk.kind == k for tk in done_here) for k in ("DS", "LD", "GI", "GO", "R")}}
    out["cranes"] = cr
    # v6: bay-to-bay pre-moves are not rehandles (counted in the yard statistics)
    rh = [tk for tk in T.values() if tk.kind == "R" and tk.truck_id is not None and not getattr(tk, "b2b", False)
          and w0 <= sim.trucks[tk.truck_id].arrival < w1]
    out["rehandles"] = {
        "n": len(rh),
        "by_sea_yc": sum(tk.crane == SEA for tk in rh),
        "before_arrival": sum(tk.end is not None and tk.end <= sim.trucks[tk.truck_id].arrival for tk in rh),
    }
    # rehandles on top of loading boxes (LD in the window): who did them, how early, and the QC stops of
    # loading boxes that had rehandles
    def rhs(tk):
        return [r for r in tk.rehandles if not getattr(T[r], "b2b", False)]
    ldrh = [tk for tk in T.values() if tk.kind == "R" and tk.sea_id is not None and tk.sea_id in {x.id for x in sea}
            and not getattr(tk, "b2b", False)]
    ld_with = [tk for tk in sea if tk.kind == "LD" and rhs(tk)]
    lead = [T[rhs(tk)[-1]].end and (tk.pick_start - T[rhs(tk)[-1]].end) for tk in ld_with
            if tk.pick_start is not None and T[rhs(tk)[-1]].end is not None]
    out["ld_rehandles"] = {
        "n": len(ldrh), "ld_with": len(ld_with),
        "by_land_yc": sum(tk.crane == LAND for tk in ldrh),
        "done_by_window": sum(T[rhs(tk)[-1]].end is not None and T[rhs(tk)[-1]].end <= tk.a + 1e-6
                              for tk in ld_with),
        "lead_s": _stats(lead),
        "stop_s": float(sum(x[2] for x in stops if x[4] == "LD" and rhs(T[x[3]]))),
        "late_n": sum(tk.pick_start is not None and tk.pick_start > tk.b + 1e-6 for tk in ld_with),
    }
    bg = {}
    for v, name in ((SEA, "sea_yc"), (LAND, "land_yc")):
        b = [tk for tk in T.values() if tk.kind == "BG" and tk.crane == v and w0 <= tk.release < w1]
        d = [tk.pick_start - tk.release for tk in b if tk.pick_start is not None]
        bg[name] = {"n": len(b), "delay_s": _stats(d),
                    "overdue_share": float(np.mean([tk.pick_start > tk.b for tk in b])) if b else 0.0}
    out["background"] = bg
    out["engine"] = {"ticks": sim.ticks, "jumps": sim.jumps, "aged": sim.n_aged}
    st = getattr(sim.policy, "stats", None)
    if st is not None:                       # rolling-horizon planner
        solved = [x for x in st if x["status"] != "skipped"]
        ts = [x["solve_s"] for x in solved]
        out["planner"] = {
            "plans": len(st), "solved": len(solved), "skipped": len(st) - len(solved),
            "optimal_share": float(np.mean([x["status"] == "optimal" for x in solved])) if solved else 0.0,
            "fallbacks": int(getattr(sim.policy, "n_fallback", 0)),
            "solve_mean_s": float(np.mean(ts)) if ts else 0.0, "solve_max_s": float(max(ts)) if ts else 0.0,
            "tasks_mean": float(np.mean([x["n"] for x in solved])) if solved else 0.0,
            "tasks_max": int(max(x["n"] for x in solved)) if solved else 0,
            "overflow_plans": sum(x.get("overflow_trucks", 0) > 0 for x in solved),
        }
        # horizon study (v4, 2026-11-26): plans inside the measurement window
        hw = [x for x in solved if w0 <= x["t"] < w1]
        out["planner"]["window"] = {
            "plans": len(hw),
            "overflow_share": float(np.mean([x.get("overflow_trucks", 0) > 0 for x in hw])) if hw else 0.0,
            "cap_share": float(np.mean([x.get("overflow_cap", 0) == 1 for x in hw])) if hw else 0.0,
            "tasks_mean": float(np.mean([x["n"] for x in hw])) if hw else 0.0,
            "sea_mean": float(np.mean([x.get("n_sea", 0) for x in hw])) if hw else 0.0,
            "truck_tasks_mean": float(np.mean([x.get("n_truck_tasks", 0) for x in hw])) if hw else 0.0,
            "ldrh_mean": float(np.mean([x.get("n_ld_rh", 0) for x in hw])) if hw else 0.0,
            "optimal_share": float(np.mean([x["status"] == "optimal" for x in hw])) if hw else 0.0,
            "solve_mean_s": float(np.mean([x["solve_s"] for x in hw])) if hw else 0.0,
        }
        # plan stability (v4, 2026-11-18): plans and task starts inside the measurement window
        win = [x for x in solved if w0 <= x["t"] < w1 and "stab_common" in x]
        rc = sum(x["stab_rh_common"] for x in win)
        sc = sum(x["stab_same_crane"] for x in win)
        ps = getattr(sim.policy, "plan_S", {})
        dev = [T[i].pick_start - s for i, s in ps.items()
               if i in T and T[i].pick_start is not None and w0 <= T[i].pick_start < w1]
        out["planner"]["stability"] = {
            "plans": len(win),
            "rh_switch_share": sum(x["stab_rh_switch"] for x in win) / rc if rc else 0.0,
            "reorder_share": sum(x["stab_reorder"] for x in win) / sc if sc else 0.0,
            "reorder_per_plan": float(np.mean([x["stab_reorder"] for x in win])) if win else 0.0,
            "start_dev_abs_s": float(np.mean(np.abs(dev))) if dev else 0.0,
            "start_dev_mean_s": float(np.mean(dev)) if dev else 0.0,
            "start_dev_n": len(dev),
        }
    return out


def flat(m: dict) -> dict:
    """One-line summary for tables."""
    t, s, c = m["trucks"], m["sea"], m["cranes"]
    return {
        "policy": m["policy"], "seed": m["seed"], "load": m["load"], "complete": m["complete"],
        "trucks": t["n"], "dwell_mean_min": t["dwell_s"].get("mean", np.nan) / 60,
        "dwell_p95_min": t["dwell_s"].get("p95", np.nan) / 60, "wait_mean_min": t["wait_s"].get("mean", np.nan) / 60,
        "dwell_rh_mean_min": t["dwell_rh_s"].get("mean", np.nan) / 60,
        "sea_late_n": s["late_n"], "sea_late_sum_min": s["late_sum_s"] / 60,
        "agv_wait_mean_s": s["agv_wait_s"].get("mean", np.nan),
        "util_sea": c["sea_yc"]["util"], "util_land": c["land_yc"]["util"],
        "util_sea_main": c["sea_yc"]["util"] - c["sea_yc"].get("share_BG", 0.0),
        "util_land_main": c["land_yc"]["util"] - c["land_yc"].get("share_BG", 0.0),
        "bg_delay_sea_min": m["background"]["sea_yc"]["delay_s"].get("mean", np.nan) / 60,
        "bg_delay_land_min": m["background"]["land_yc"]["delay_s"].get("mean", np.nan) / 60,
        "bg_overdue_land": m["background"]["land_yc"]["overdue_share"],
        "rh_pre": m["rehandles"]["before_arrival"], "rh_n": m["rehandles"]["n"], "min_gap": m["min_gap"],
        "rh_by_sea": m["rehandles"]["by_sea_yc"],
        "ldrh_n": m.get("ld_rehandles", {}).get("n", 0),
        "ldrh_by_land": m.get("ld_rehandles", {}).get("by_land_yc", 0),
        "ld_with_rh": m.get("ld_rehandles", {}).get("ld_with", 0),
        "ldrh_done_by_window": m.get("ld_rehandles", {}).get("done_by_window", 0),
        "ldrh_late_n": m.get("ld_rehandles", {}).get("late_n", 0),
        "ldrh_stop_min": m.get("ld_rehandles", {}).get("stop_s", 0.0) / 60,
        "plans": m.get("planner", {}).get("solved", 0),
        "solve_mean_s": m.get("planner", {}).get("solve_mean_s", 0.0),
        "solve_max_s": m.get("planner", {}).get("solve_max_s", 0.0),
        "optimal_share": m.get("planner", {}).get("optimal_share", np.nan),
        "fallbacks": m.get("planner", {}).get("fallbacks", 0),
        "plan_overflow_share": m.get("planner", {}).get("window", {}).get("overflow_share", np.nan),
        "plan_cap_share": m.get("planner", {}).get("window", {}).get("cap_share", np.nan),
        "plan_tasks_mean": m.get("planner", {}).get("window", {}).get("tasks_mean", np.nan),
        "plan_sea_mean": m.get("planner", {}).get("window", {}).get("sea_mean", np.nan),
        "plan_truck_tasks_mean": m.get("planner", {}).get("window", {}).get("truck_tasks_mean", np.nan),
        "plan_ldrh_mean": m.get("planner", {}).get("window", {}).get("ldrh_mean", np.nan),
        "plan_optimal_share": m.get("planner", {}).get("window", {}).get("optimal_share", np.nan),
        "plan_solve_mean_s": m.get("planner", {}).get("window", {}).get("solve_mean_s", np.nan),
        "stab_rh_switch": m.get("planner", {}).get("stability", {}).get("rh_switch_share", np.nan),
        "stab_reorder": m.get("planner", {}).get("stability", {}).get("reorder_share", np.nan),
        "stab_dev_abs_min": m.get("planner", {}).get("stability", {}).get("start_dev_abs_s", np.nan) / 60,
        "stab_dev_mean_min": m.get("planner", {}).get("stability", {}).get("start_dev_mean_s", np.nan) / 60,
        "qc_stop_n": m.get("qc", {}).get("stop_n", 0),
        "qc_stop_min": m.get("qc", {}).get("stop_sum_s", 0.0) / 60,
        "qc_stop_ld_min": m.get("qc", {}).get("stop_ld_s", 0.0) / 60,
        "qc_stop_ds_min": m.get("qc", {}).get("stop_ds_s", 0.0) / 60,
        "vessel_delay_mean_min": m.get("qc", {}).get("vessel_delay_s", {}).get("mean", 0.0) / 60,
        "vessel_delay_max_min": m.get("qc", {}).get("vessel_delay_s", {}).get("max", 0.0) / 60,
        "vessel_delayed_share": m.get("qc", {}).get("vessel_delayed_share", 0.0),
    }

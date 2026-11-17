#!/usr/bin/env python3
"""Build the virtual parameter file (params/virtual_v1.json) from a PRIVATE basis of terminal aggregates.

The basis (quantiles p1..p99, shares and rates aggregated from the operator's records) is never committed.
This script perturbs every value before writing it, so the repository only holds virtual parameters:
  quantile arrays  x common factor exp(N(0, 0.05)) x smoothed point noise, re-sorted
  shares           log-normal noise (sd 0.10), renormalised
  rates            x exp(N(0, 0.04))
The representative block is the average block (terminal totals / 23 blocks).

usage: python tools/build_params.py PRIVATE_BASIS.json params/virtual_v1.json
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

SEED = 20261111
rng = np.random.default_rng(SEED)
N_BLOCKS = 23
SLOTS_SRC, SLOTS = 43, 40


def pq(q, sd=0.05):
    q = np.asarray(q["q"] if isinstance(q, dict) else q, float)
    f = math.exp(rng.normal(0, sd))
    eps = np.convolve(rng.normal(0, sd / 2, len(q)), np.ones(9) / 9, mode="same")
    out = np.where(q >= 0, q * f * np.exp(eps), q / f * np.exp(-eps))
    return [round(float(x), 2) for x in np.sort(out)]


def ps(d, sd=0.10, keyf=str):
    keys = [k for k, v in d.items() if v > 0 and k.lstrip("-").isdigit() or (v > 0 and not k.lstrip("-").isdigit() and keyf is str)]
    p = np.array([d[k] for k in keys], float) * np.exp(rng.normal(0, sd, len(keys)))
    p = p / p.sum()
    return {keyf(k): round(float(x), 6) for k, x in zip(keys, p)}


def rate(x, sd=0.04):
    return round(float(x) * math.exp(rng.normal(0, sd)), 4)


def slots40(share):
    """Rescale a 43-slot share to the virtual 40-slot block."""
    out = {}
    for k, v in share.items():
        if not k.isdigit():
            continue
        s = min(SLOTS, max(1, round(int(k) * SLOTS / SLOTS_SRC)))
        out[str(s)] = out.get(str(s), 0.0) + v
    return out


MAIN_JOBS = {"DS", "LD", "GI", "GO", "AH:GO", "AH:LD"}   # AH:LD explicit since 2026-11-17


def background(Y: dict, days: float) -> dict:
    """Rates, hour profile, positions, shifts and mean crane time of the other YC work, per side."""
    cnt = {k: v for k, v in Y["count"].items() if k != "AH"}
    cnt.update({f"AH:{k}": v for k, v in Y["ah_type_count"].items()})
    groups = [k for k in cnt if k not in MAIN_JOBS and k in Y["dur_s"] and k in Y["side_share"]]
    out = {"per_day": {}, "hour_share": {}, "slots": {}, "shift": {}, "crane_time_mean_s": {},
           "due_min": 60}            # assumption: deferred at most this long before it goes ahead of truck work
    for side in ("SEA", "LAND"):
        w = {g: cnt[g] * Y["side_share"][g].get(side, 0.0) for g in groups}
        tot = sum(w.values())

        def mix(table, keyf=lambda k: k):
            acc = {}
            ws = 0.0
            for g, wg in w.items():
                d = table.get(g)
                if not d:
                    continue
                ws += wg
                for k, v in d.items():
                    if k.lstrip("-").isdigit():
                        kk = keyf(k)
                        acc[kk] = acc.get(kk, 0.0) + wg * v
            return {k: v / ws for k, v in acc.items()}

        out["per_day"][side] = rate(tot / days / N_BLOCKS)
        out["hour_share"][side] = ps(mix(Y["hour_share"]))
        out["slots"][side] = ps(slots40(mix(Y["slot_share"])))
        sh = mix(Y["slot_shift_share"], keyf=lambda k: str(round(int(k) * SLOTS / SLOTS_SRC)))
        out["shift"][side] = ps({k: v for k, v in sh.items() if abs(int(k)) <= 20})
        out["crane_time_mean_s"][side] = rate(sum(w[g] * float(np.mean(Y["dur_s"][g]["q"])) for g in w) / tot)
    return out


def main(src: Path, dst: Path):
    B = json.loads(src.read_text(encoding="utf-8"))
    C, Q, Y, VL, TR = B["calls"], B["qc"], B["yc"], B["vessel_link"], B["trucks"]
    days = B["meta"]["days"]
    shift = {}
    for k, v in Y["slot_shift_share"]["AH:GO"].items():
        s = round(int(k) * SLOTS / SLOTS_SRC)
        shift[str(s)] = shift.get(str(s), 0.0) + v
    P = {
        "meta": {
            "version": "virtual_v1",          # v1.3 (2026-11-17): + LD rehandles
            "note": "Virtual parameters: aggregated from operator records, then perturbed. Not real terminal values.",
            "quantiles": "p1..p99 (99 values); draws interpolate between them",
            "block": "average block of the terminal (totals / 23)",
            "slots": SLOTS,
        },
        "calls": {
            "per_day": rate(C["n_per_89d"] / days),
            "interarrival_h": pq(C["interarrival_h"]),
            "atb_to_work_start_h": pq(C["atb_to_work_start_h"]),
            "qc_work_hours": pq(Q["qc_work_hours"]),          # per QC; not used by the generator since v1.1
            "type_switches": pq(Q["type_switches_per_qc_call"]),
            "n_ds": pq(C["n_ds"]), "n_ld": pq(C["n_ld"]),
            "n_ds_mean": rate(C["n_ds_mean"]), "n_ld_mean": rate(C["n_ld_mean"]),
            "block_share_of_call": round(1 / N_BLOCKS, 6),
        },
        "sea": {
            "ds_agv_after_qc_s": pq(VL["ds_vehicle_arrival_after_qc_end_s"]),
            "ld_lead_before_qc_s": pq(VL["ld_lead_before_qc_start_s"]),
            "yc_per_qc": {k: round(min(1.0, float(v)), 4) for k, v in VL["yc_per_qc"].items()},   # share of QC boxes moved by a YC
            "window_W_s": 600,                 # team decision 2026-11-11
            "agv_noise_sd_s": 90,              # assumption: actual AGV arrival = planned + N(0, sd), cut at 3 sd
        },
        "slots": {k: ps(slots40(Y["slot_share"][k])) for k in ("DS", "LD", "GI", "GO")},
        "rehandle": {
            "go_rh_cnt_share": ps({k: v for k, v in Y["rh_cnt_share"]["GO"].items() if int(k) <= 6}),
            "go_shift_share": ps({k: v for k, v in shift.items() if abs(int(k)) <= 10}),
        },
        "trucks": {
            "block_visits_per_day": rate(TR["block_visits_per_89d"] / days / N_BLOCKS),
            "combo_share": ps(TR["block_visit_combo_share"], keyf=str),
            "hour_share": ps({k: v for k, v in TR["gate_hour_share"].items() if k.isdigit()}),
            "dow_share": ps({k: v for k, v in TR["gate_dow_share"].items() if k.isdigit()}),   # 0 = Monday
            "travel_min": {"dist": "triangular", "low": 4.0, "mode": 5.5, "high": 8.0},   # team decision: pure gate->block 4-8 min
        },
    }
    # added 2026-11-11 (separate stream, so the values above stay as they were): span of a call's QC work
    # (first QC start to last QC end) drawn jointly with the call's volume
    global rng
    rng = np.random.default_rng(SEED + 1)
    P["calls"]["work_span_h"] = pq(C["work_span_h"])
    r = np.array(C["spearman_ds_ld_work"], float)
    off = np.triu(rng.normal(0, 0.02, r.shape), 1)
    r = np.clip(np.round(r + off + off.T, 2), -0.95, 0.95)
    np.fill_diagonal(r, 1.0)
    assert np.all(np.linalg.eigvalsh(2 * np.sin(np.pi * r / 6)) > 0)
    P["calls"]["spearman_ds_ld_work"] = r.tolist()
    # added 2026-11-11: berth capacity (vessels worked at the same time) and work end -> departure
    rng = np.random.default_rng(SEED + 2)
    P["calls"]["berths"] = len([k for k in C["berth_share"] if k.startswith("B") and k[1:].isdigit()])
    P["calls"]["work_end_to_atd_h"] = pq(C["work_end_to_atd_h"])
    # independent perturbations can push the berth utilisation (calls/day x berth hours / berths) to 1 or
    # above, where the berth queue has no steady state. Rescale the virtual work span so that the
    # utilisation stays at the original level times a small factor.
    pos_mean = lambda q: float(np.mean(np.maximum(0.0, q)))
    berths = P["calls"]["berths"]
    rho = C["n_per_89d"] / days * pos_mean(C["berth_hours"]) / 24 / berths
    rho_v = rho * math.exp(rng.normal(0, 0.01))
    hours_v = rho_v * 24 * berths / P["calls"]["per_day"]
    span_target = hours_v - pos_mean(P["calls"]["atb_to_work_start_h"]) - pos_mean(P["calls"]["work_end_to_atd_h"])
    f = span_target / pos_mean(P["calls"]["work_span_h"])
    P["calls"]["work_span_h"] = [round(x * f, 2) for x in P["calls"]["work_span_h"]]
    # added 2026-11-11: background crane work (housekeeping, pre-positioning, relocation, inter-block
    # moves, ...: every YC job that is not DS, LD, GI, GO or a GO rehandle), per crane side
    rng = np.random.default_rng(SEED + 3)
    P["background"] = background(Y, days)
    # added 2026-11-13: quay cranes per call and the mean QC lift cycle (start to start), for the QC
    # feedback (a late yard delays its QC and the QC's later lifts)
    rng = np.random.default_rng(SEED + 4)
    P["qc"] = {
        "qcs_share": ps({k: v for k, v in C["qcs_share"].items() if k.isdigit()}),
        "cycle_s": {t: round(float(np.mean(pq(Q["start_interval_s"][t]))), 1) for t in ("DS", "LD")},
        "ds_buffer_lifts": 2,           # platform slots: a late DS handover stops the QC only beyond this
    }
    # added 2026-11-17: rehandles on top of a loading box (AH:LD), count per LD and bay shift; they left the
    # seaside background work above (MAIN_JOBS)
    rng = np.random.default_rng(SEED + 5)
    ld_shift = {}
    for k, v in Y["slot_shift_share"]["AH:LD"].items():
        s_ = round(int(k) * SLOTS / SLOTS_SRC)
        ld_shift[str(s_)] = ld_shift.get(str(s_), 0.0) + v
    P["rehandle"]["ld_rh_cnt_share"] = ps({k: v for k, v in Y["rh_cnt_share"]["LD"].items() if int(k) <= 6})
    P["rehandle"]["ld_shift_share"] = ps({k: v for k, v in ld_shift.items() if abs(int(k)) <= 10})
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf-8")
    print("written", dst)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

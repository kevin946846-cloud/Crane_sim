"""Scenario generator: everything one simulation run needs, drawn from the virtual parameters.

Time is in seconds from the simulation start (t = 0, a Monday 00:00 unless ``start_dow``/``start_hour``
say otherwise). Random streams are split so that
  * the seaside stream does not depend on the truck load level or the policy, and
  * truck arrivals are nested across load levels: the trucks of load 1.0 are a subset of load 1.25,
    which are a subset of load 1.5 (thinning of one stream generated at the highest load).
The same seed therefore gives every policy and every load the same seaside work and comparable trucks.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

import copy

import numpy as np

from .sampling import draw_q, draw_copula, median_q, pick

DEFAULT_PARAMS = Path(__file__).resolve().parents[3] / "params" / "virtual_v1.json"
SLOTS = 40
L_MAX = 1.5          # highest load level; lower loads thin this stream
PRE_DAYS = 20        # seaside history generated before t = 0
from ..config import BASE_LOAD  # noqa: E402  (default load = today's terminal level)


def load_params(path: str | Path | None = None) -> dict:
    return json.loads(Path(path or DEFAULT_PARAMS).read_text(encoding="utf-8"))


@dataclass
class SeaTask:
    id: str
    kind: str            # DS or LD
    bay: int
    call_id: str
    qc_time: float       # when the QC handles this box (DS: QC done, LD: QC needs it)
    a: float             # planned AGV arrival at the block = earliest start of the YC task
    b: float             # window end = what the QC tolerates (DS: a + platform buffer; LD: QC deadline
                         # = QC time - AGV trip - drop); a + W when the parameter file has no QC block
    agv_arrival: float   # realised AGV arrival in the simulation
    qc: str = ""         # quay crane of this lift ("<call>-Q<k>"); its later lifts wait when this one is late
    rehandles: list = field(default_factory=list)   # LD only: [(from_bay, to_bay), ...], top first


@dataclass
class TruckJob:
    id: str
    kind: str                        # GI or GO
    bay: int
    rehandles: list = field(default_factory=list)   # GO only: [(from_bay, to_bay), ...], top first


@dataclass
class Truck:
    id: str
    gate_in: float
    travel_s: float
    arrival: float                   # realised block arrival = gate_in + travel
    expected_arrival: float          # what a plan can know at gate-in = gate_in + mean travel
    jobs: list = field(default_factory=list)
    info_time: float | None = None   # v4: when the terminal learns of the visit (None = gate_in; earlier with a
                                     # booking lead time, see generate(info_lead_min=...))


@dataclass
class BgTask:
    id: str
    side: str            # SEA or LAND: the crane that does it
    release: float       # from when it can be done
    from_bay: int
    to_bay: int
    due: float           # after this it goes ahead of truck work (never ahead of seaside work)


@dataclass
class Scenario:
    seed: int
    load: float
    horizon_s: float
    warmup_s: float
    start_dow: int
    start_hour: int
    sea_tasks: list
    trucks: list
    crane_start: dict
    measure_s: float = 0.0           # statistics window = [warmup_s, warmup_s + measure_s)
    bg_tasks: list = field(default_factory=list)   # background crane work (independent of load and policy)
    qc_link: dict = field(default_factory=dict)    # QC feedback constants: travel_ld_s, ds_buffer_s
    yard: dict = field(default_factory=dict)       # v5: initial block stacks and yard settings ({} = v4 model)

    def summary(self) -> dict:
        jobs = [j for t in self.trucks for j in t.jobs]
        go = [j for j in jobs if j.kind == "GO"]
        days = self.horizon_s / 86400
        return {
            "seed": self.seed, "load": self.load, "horizon_h": self.horizon_s / 3600,
            "sea_tasks": len(self.sea_tasks), "sea_per_day": round(len(self.sea_tasks) / days, 1),
            "DS": sum(t.kind == "DS" for t in self.sea_tasks), "LD": sum(t.kind == "LD" for t in self.sea_tasks),
            "trucks": len(self.trucks), "trucks_per_day": round(len(self.trucks) / days, 1),
            "GI": sum(j.kind == "GI" for j in jobs), "GO": len(go),
            "rehandles": sum(len(j.rehandles) for j in go),
            "go_with_rehandle": round(np.mean([len(j.rehandles) > 0 for j in go]), 3) if go else 0.0,
            "ld_rehandles": sum(len(t.rehandles) for t in self.sea_tasks),
            "ld_with_rehandle": round(np.mean([len(t.rehandles) > 0 for t in self.sea_tasks if t.kind == "LD"]), 3)
            if any(t.kind == "LD" for t in self.sea_tasks) else 0.0,
            "bg_sea": sum(b.side == "SEA" for b in self.bg_tasks),
            "bg_land": sum(b.side == "LAND" for b in self.bg_tasks),
        }

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- seaside -------------------------------------
def _sea(rng: np.random.Generator, P: dict, horizon: float, agv_noise: bool = True) -> list[SeaTask]:
    C, S = P["calls"], P["sea"]
    W = float(S["window_W_s"])
    sd = float(S["agv_noise_sd_s"])
    Q = P.get("qc")
    if Q:                                   # windows from the QC's tolerance (team decision 2026-11-13)
        from ..geometry import Params
        ds_buffer = Q["ds_buffer_lifts"] * Q["cycle_s"]["DS"]
        ld_margin = float(S["ds_agv_after_qc_s"][24]) + Params().handling["agv"][1]   # AGV trip + drop
    ds_lag = median_q(S["ds_agv_after_qc_s"])
    ld_lead = median_q(S["ld_lead_before_qc_s"])
    p_blk = C["block_share_of_call"]
    # calls from PRE_DAYS before the start: vessels are already being worked at t = 0 and the berth queue
    # has settled (with berth utilisation near 0.95 it needs about a week to forget the empty start)
    t, calls = -PRE_DAYS * 86400.0, []
    mean_ia = float(np.mean(draw_q(rng, C["interarrival_h"], 20000)))
    scale = (24.0 / C["per_day"]) / mean_ia           # keep the parameter file's call rate
    while t < horizon + 6 * 3600:
        t += max(0.1, float(draw_q(rng, C["interarrival_h"]))) * scale * 3600
        calls.append(t)
    # per-call volumes: quantile shape, scaled so the mean matches the parameter file
    k_ds = C["n_ds_mean"] / float(np.mean(np.maximum(0, draw_q(rng, C["n_ds"], 20000)))) * S["yc_per_qc"]["DS"]
    k_ld = C["n_ld_mean"] / float(np.mean(np.maximum(0, draw_q(rng, C["n_ld"], 20000)))) * S["yc_per_qc"]["LD"]
    berth_free = [-np.inf] * int(C.get("berths", 3))   # a vessel that finds all berths busy waits
    tasks: list[SeaTask] = []
    n = 0
    for ci, t_req in enumerate(calls):
        bi = int(np.argmin(berth_free))
        atb = max(t_req, berth_free[bi])
        ws = atb + max(0.0, float(draw_q(rng, C["atb_to_work_start_h"]))) * 3600
        # volume and work span of the call are drawn jointly: big calls are worked longer
        n_ds_q, n_ld_q, span_h = draw_copula(rng, [C["n_ds"], C["n_ld"], C["work_span_h"]], C["spearman_ds_ld_work"])
        dur = max(2.0, span_h) * 3600
        berth_free[bi] = ws + dur + max(0.0, float(draw_q(rng, C["work_end_to_atd_h"]))) * 3600
        n_ds_call = max(0.0, n_ds_q) * k_ds
        n_ld_call = max(0.0, n_ld_q) * k_ld
        n_ds = int(rng.binomial(int(round(n_ds_call)), p_blk))
        n_ld = int(rng.binomial(int(round(n_ld_call)), p_blk))
        if n_ds + n_ld == 0:
            continue
        # QC sequence: alternating discharge / load runs (bay by bay), number of switches drawn
        s = int(np.clip(round(float(draw_q(rng, C["type_switches"]))), 0, 9)) if n_ds and n_ld else 0
        runs = s + 1
        kinds = ["DS" if i % 2 == 0 else "LD" for i in range(runs)] if n_ds else ["LD"]
        ds_runs = max(1, sum(k == "DS" for k in kinds))
        ld_runs = max(1, sum(k == "LD" for k in kinds))
        ds_split = rng.multinomial(n_ds, np.ones(ds_runs) / ds_runs) if n_ds else []
        ld_split = rng.multinomial(n_ld, np.ones(ld_runs) / ld_runs) if n_ld else []
        seq = []
        di = li = 0
        for k in kinds:
            if k == "DS":
                seq += ["DS"] * int(ds_split[di]); di += 1
            else:
                seq += ["LD"] * int(ld_split[li]); li += 1
        times = ws + np.sort(rng.uniform(0, dur, len(seq)))
        for kind, qt in zip(seq, times):
            bay = pick(rng, P["slots"][kind])
            a = qt + ds_lag if kind == "DS" else qt - ld_lead
            noise = float(np.clip(rng.normal(0, sd), -3 * sd, 3 * sd)) if sd > 0 else 0.0
            if not agv_noise:                  # mean model: the draw is still made so the stream stays aligned
                noise = 0.0
            n += 1
            if Q:
                b = a + ds_buffer if kind == "DS" else qt - ld_margin
            else:
                b = a + W
            tasks.append(SeaTask(f"S{n:05d}", kind, int(bay), f"C{ci + 1:03d}", float(qt), float(a), float(b),
                                 float(a + noise)))
    tasks = [t for t in tasks if 0 <= t.a < horizon]
    tasks.sort(key=lambda x: x.a)
    return tasks


def _assign_qcs(rng: np.random.Generator, P: dict, sea: list) -> dict:
    """Quay crane of every seaside lift (own stream, so the seaside tasks stay as they were) and the constants
    of the QC feedback. A call gets k cranes (data share); this block's lifts are spread over them at random.
      travel_ld_s  block -> QC trip of a loaded AGV (p25 of QC -> block, i.e. driving without queueing):
                   a loading box must leave the block by QC time - travel_ld_s
      ds_buffer_s  platform slots x mean DS cycle: a discharge handover may be this late before the QC stops"""
    Q = P.get("qc")
    if not Q:
        return {}
    keys, probs = zip(*sorted(Q["qcs_share"].items()))
    probs = np.array(probs) / np.sum(probs)
    k_of = {}
    for t in sea:
        if t.call_id not in k_of:
            k_of[t.call_id] = int(keys[rng.choice(len(keys), p=probs)])
        t.qc = f"{t.call_id}-Q{int(rng.integers(k_of[t.call_id])) + 1}"
    return {"travel_ld_s": float(P["sea"]["ds_agv_after_qc_s"][24]),
            "ds_buffer_s": float(Q["ds_buffer_lifts"] * Q["cycle_s"]["DS"])}


def _ld_rehandles(rng: np.random.Generator, P: dict, sea: list, scale: float = 1.0) -> None:
    """Boxes on top of each loading box (own stream): count and bay shift from the parameters.
    ``scale`` multiplies the share of loading boxes with at least one rehandle (sensitivity runs); the
    split among 1, 2, ... rehandles stays as in the data."""
    R = P.get("rehandle", {})
    cnt, shift = R.get("ld_rh_cnt_share"), R.get("ld_shift_share")
    if not cnt or not shift:
        return
    cnt = {int(k): float(v) for k, v in cnt.items()}
    pos = sum(v for k, v in cnt.items() if k > 0)
    f = min(scale, 1.0 / pos) if pos > 0 else 0.0
    cnt = {k: (v * f if k > 0 else 0.0) for k, v in cnt.items()}
    cnt[0] = 1.0 - sum(cnt.values())
    for t in sea:
        if t.kind != "LD":
            continue
        n = int(pick(rng, {str(k): v for k, v in cnt.items()}))
        t.rehandles = [(t.bay, int(np.clip(t.bay + int(pick(rng, shift)), 1, SLOTS))) for _ in range(n)]


def _scale_sea(rng: np.random.Generator, P: dict, sea: list, scale: float, horizon: float,
               agv_noise: bool = True) -> list:
    """Seaside peak (2026-11-19, sensitivity): this block gets ``scale`` x its share of every call. The calls
    and the base lifts stay exactly as drawn; each call gets Binomial(n, scale - 1) extra lifts, each copying
    the kind and timing rules of a random lift of the same call, at a QC time inside the call's work span.
    Own random stream, so the default scenario is unchanged."""
    if scale <= 1.0:
        return sea
    sd = float(P["sea"]["agv_noise_sd_s"])
    by_call: dict = {}
    for t in sea:
        by_call.setdefault(t.call_id, []).append(t)
    extra, n = [], 0
    for call in sorted(by_call):
        ts = by_call[call]
        k = int(rng.binomial(len(ts), scale - 1.0))
        q0, q1 = min(t.qc_time for t in ts), max(t.qc_time for t in ts)
        for _ in range(k):
            tm = ts[int(rng.integers(len(ts)))]
            qt = float(rng.uniform(q0, q1)) if q1 > q0 else tm.qc_time
            bay = int(pick(rng, P["slots"][tm.kind]))
            a = qt + (tm.a - tm.qc_time)
            b = qt + (tm.b - tm.qc_time)
            noise = float(np.clip(rng.normal(0, sd), -3 * sd, 3 * sd)) if sd > 0 else 0.0
            n += 1
            extra.append(SeaTask(f"X{n:05d}", tm.kind, bay, call, qt, a, b, a + (noise if agv_noise else 0.0)))
    out = sea + [t for t in extra if 0 <= t.a < horizon]
    out.sort(key=lambda x: x.a)
    return out


def _scale_go_rehandles(rng: np.random.Generator, P: dict, trucks: list, scale: float) -> None:
    """Export relocations (2026-11-19, sensitivity): ``scale`` x the share of export boxes with at least one
    relocation; the split among 1, 2, ... stays as in the data. Applied after the trucks are drawn, with its
    own stream, so arrivals and all other truck inputs are unchanged. scale < 1 removes the relocations of
    a random part of the boxes that have them; scale > 1 gives some boxes without relocations a count drawn
    from the data's split of 1, 2, ..."""
    if scale == 1.0:
        return
    R = P["rehandle"]
    cnt = {int(k): float(v) for k, v in R["go_rh_cnt_share"].items()}
    pos = sum(v for k, v in cnt.items() if k > 0)
    cond = {str(k): v / pos for k, v in cnt.items() if k > 0}
    target = min(1.0, pos * scale)
    p_add = max(0.0, (target - pos) / (1.0 - pos)) if pos < 1 else 0.0
    p_keep = min(1.0, target / pos) if pos > 0 else 0.0
    for tr in trucks:
        for j in tr.jobs:
            if j.kind != "GO":
                continue
            u = float(rng.random())
            if j.rehandles and scale < 1.0 and u >= p_keep:
                j.rehandles = []
            elif not j.rehandles and scale > 1.0 and u < p_add:
                m = int(pick(rng, cond))
                j.rehandles = [(j.bay, int(np.clip(j.bay + int(pick(rng, R["go_shift_share"])), 1, SLOTS)))
                               for _ in range(m)]


# ---------------------------------------------------------------- trucks --------------------------------------
def _travel(rng, spec):
    return float(rng.triangular(spec["low"], spec["mode"], spec["high"])) * 60.0


def _trucks(rng: np.random.Generator, P: dict, horizon: float, load: float, start_dow: int, start_hour: int,
            mean_travel_only: bool = False, collect: list | None = None) -> list[Truck]:
    TR, R = P["trucks"], P["rehandle"]
    hour = {int(k): v for k, v in TR["hour_share"].items()}
    dow = {int(k): v for k, v in TR["dow_share"].items()}
    spec = TR["travel_min"]
    mean_travel = (spec["low"] + spec["mode"] + spec["high"]) / 3 * 60.0
    per_day = TR["block_visits_per_day"]
    trucks: list[Truck] = []
    n = 0
    n_hours = int(np.ceil(horizon / 3600))
    for hi in range(n_hours):
        abs_h = start_hour + hi
        d = (start_dow + abs_h // 24) % 7
        lam = per_day * L_MAX * 7 * dow.get(d, 1 / 7) * hour.get(abs_h % 24, 1 / 24)
        k = rng.poisson(lam)
        for t0 in np.sort(rng.uniform(0, 3600, k)):
            u = rng.random()                         # thinning key: nested trucks across loads
            gate = hi * 3600 + float(t0)
            travel = _travel(rng, spec)
            if mean_travel_only:                     # mean model: drawn (stream aligned) but replaced by the mean
                travel = mean_travel
            combo = pick(rng, TR["combo_share"], cast=str)
            gi, go = combo.split("+")
            jobs = []
            for kind, cnt in (("GI", int(gi[:-2])), ("GO", int(go[:-2]))):
                for _ in range(cnt):
                    bay = int(pick(rng, P["slots"][kind]))
                    reh = []
                    if kind == "GO":
                        for _r in range(int(pick(rng, R["go_rh_cnt_share"]))):
                            to = int(np.clip(bay + int(pick(rng, R["go_shift_share"])), 1, SLOTS))
                            reh.append((bay, to))
                    jobs.append((kind, bay, reh))
            entries = []
            if collect is not None:                  # v5: every export box drawn at the highest load
                for i, (kind, bay, _r) in enumerate(jobs):
                    if kind == "GO":
                        entries.append({"bay": bay, "job": None, "i": i})
                collect.extend(entries)
            if u >= load / L_MAX or gate >= horizon:
                continue
            n += 1
            tid = f"T{n:05d}"
            for e in entries:
                e["job"] = f"{tid}-{e['i'] + 1}"
            trucks.append(Truck(tid, gate, travel, gate + travel, gate + mean_travel,
                                [TruckJob(f"{tid}-{i + 1}", kind, bay, reh) for i, (kind, bay, reh) in enumerate(jobs)]))
    return trucks


def _booking_info(seed: int, trucks: list, lead_min: float, err_frac: float) -> None:
    """v4: each truck is known lead_min before its block arrival (never later than gate-in), with an expected
    arrival = real arrival + N(0, (err_frac * lead)^2). Draws are keyed by the truck's gate time, so a truck
    gets the same error at every load (trucks are nested across loads)."""
    lead = lead_min * 60.0
    for tr in trucks:
        r = np.random.default_rng([seed, 7, int(round(tr.gate_in * 1000))])
        tr.info_time = min(tr.gate_in, tr.arrival - lead)
        err = float(r.normal(0.0, err_frac * lead)) if err_frac > 0 else 0.0
        tr.expected_arrival = max(tr.info_time, tr.arrival + err)


# ---------------------------------------------------------------- background work --------------------------------
def _background(rng: np.random.Generator, P: dict, horizon: float, start_hour: int,
                due_min: float | None = None) -> list[BgTask]:
    """Other YC work per crane side: hourly Poisson arrivals, start bay and shift from the parameters."""
    BG = P.get("background")
    if not BG:
        return []
    due = float(BG["due_min"] if due_min is None else due_min) * 60.0
    out: list[BgTask] = []
    n = 0
    for side in ("SEA", "LAND"):
        hour = {int(k): v for k, v in BG["hour_share"][side].items()}
        for hi in range(int(np.ceil(horizon / 3600))):
            lam = BG["per_day"][side] * hour.get((start_hour + hi) % 24, 1 / 24)
            for t0 in np.sort(rng.uniform(0, 3600, rng.poisson(lam))):
                fb = int(pick(rng, BG["slots"][side]))
                tb = int(np.clip(fb + int(pick(rng, BG["shift"][side])), 1, SLOTS))
                t = hi * 3600 + float(t0)
                if t < horizon:
                    n += 1
                    out.append(BgTask(f"B{side[0]}{n:05d}", side, t, fb, tb, t + due))
    out.sort(key=lambda b: b.release)
    return out


# ---------------------------------------------------------------- v5: block stacks -------------------------------
YARD_DEFAULTS = {"rows": 10, "tiers": 6, "fill": 0.47, "ld_good": 0.92, "ld_know_h": 4.0, "reach": 10,
                 "row_alpha": 0.5, "dest": "nearest"}


def _yard_init(rng: np.random.Generator, sea: list, go_all: list, horizon: float, cfg: dict) -> dict:
    """v5 (2026-12-01): initial stacks of the block, the same at every load and for every policy.

    Every bay holds round(fill x rows x tiers) boxes (more if its outbound boxes need it). Outbound boxes are
    the loading boxes of the run and the export boxes of every truck drawn at the highest load (those of
    trucks thinned out at a lower load stay as ordinary boxes); the rest are boxes that do not leave during
    the run. Boxes go to random stacks of their bay (row weights Dirichlet(``row_alpha``) when > 0, so some
    stacks are fuller than others). Inside a stack, export boxes and ordinary boxes are in
    random order (the terminal does not know when a truck will come); a loading box sits above them with
    probability ``ld_good`` (export boxes are stacked for the vessel), earlier loads higher, else at random."""
    rows, tiers = int(cfg["rows"]), int(cfg["tiers"])
    cap = rows * tiers
    by_bay: dict = {b: [] for b in range(1, SLOTS + 1)}
    for t in sea:
        if t.kind == "LD":
            by_bay[int(t.bay)].append({"id": t.id, "kind": "LD", "job": t.id, "a": float(t.a)})
    for k, e in enumerate(go_all):
        jid = e["job"]
        by_bay[int(e["bay"])].append({"id": jid if jid else f"G{k:05d}", "kind": "GO" if jid else "FILL",
                                      "job": jid, "a": None})
    stacks: dict = {}
    n_fill = 0
    for b in range(1, SLOTS + 1):
        boxes = by_bay[b]
        if len(boxes) > cap - rows:
            raise ValueError(f"bay {b}: {len(boxes)} outbound boxes do not fit")
        total = min(cap - rows, max(len(boxes), int(round(cfg["fill"] * cap))))
        for _ in range(total - len(boxes)):
            n_fill += 1
            boxes.append({"id": f"F{n_fill:05d}", "kind": "FILL", "job": None, "a": None})
        order = rng.permutation(len(boxes))
        h = [0] * rows
        cols: list = [[] for _ in range(rows)]
        alpha = float(cfg.get("row_alpha", 0.0))
        wrow = rng.dirichlet([alpha] * rows) if alpha > 0 else np.ones(rows) / rows   # uneven stack heights
        for k in order:
            free = [r for r in range(rows) if h[r] < tiers]
            w = np.array([wrow[r] for r in free]) + 1e-12
            r = int(free[int(rng.choice(len(free), p=w / w.sum()))])
            h[r] += 1
            bx = boxes[int(k)]
            if bx["kind"] == "LD" and rng.random() < cfg["ld_good"]:
                key = 2.0 - bx["a"] / max(horizon, 1.0)          # above the rest, earlier loads higher
            else:
                key = float(rng.random())
            cols[r].append((key, bx))
        for r in range(rows):
            stacks[f"{b},{r}"] = [[bx["id"], bx["kind"], bx["job"]] for _, bx in sorted(cols[r], key=lambda x: x[0])]
    out = dict(cfg)
    out["stacks"] = stacks
    return out


# ---------------------------------------------------------------- public ---------------------------------------
def generate(seed: int, load: float = BASE_LOAD, params: dict | None = None, warmup_h: float = 4.0,
             measure_h: float = 48.0, tail_h: float = 2.0, start_dow: int = 0, start_hour: int = 0,
             background: bool = True, bg_due_min: float | None = None, ld_rh_scale: float = 1.0,
             ds_buffer_lifts: float | None = None, info_lead_min: float | None = None,
             info_err_frac: float = 0.2, mean_model: bool = False, sea_scale: float = 1.0,
             go_rh_scale: float = 1.0, fix_agv: bool = False, fix_travel: bool = False,
             yard: bool | dict = False) -> Scenario:
    """Draw one scenario. ``load`` scales the truck arrival rate (1.0 = parameter file level, max 1.5;
    default 0.9 = today's terminal level, see tarm.config).
    ``background``: include the other crane work (housekeeping etc.); it does not depend on ``load``.
    ``bg_due_min``: how long background work may be deferred before it goes ahead of truck work
    (default: the parameter file's value, an assumption; only the due times change, not the draws).
    ``ld_rh_scale``: multiplies the share of loading boxes with rehandles (sensitivity; 1 = data).
    v4 options (team decisions 2026-11-17), all off by default so v3 scenarios are unchanged:
    ``ds_buffer_lifts``: QC platform buffer for discharge in lifts (default: parameter file, 2); the loading
      deadline is not changed.
    ``info_lead_min``: the terminal learns of each truck this many minutes before its block arrival (a booking
      lead time) instead of at gate-in; the arrival then known is the real one plus a normal error with standard
      deviation ``info_err_frac`` x lead time (own random stream).
    ``mean_model`` (2026-11-18): AGV arrivals exactly as planned and gate-to-block travel fixed at its mean;
      vessel and truck arrivals stay random. Run it with ``simulate(..., sigma=0)`` so crane handling times are
      their means too. All random draws are still made, so the other inputs match the default scenario.
    ``sea_scale`` (2026-11-19): this block's share of every call x sea_scale (> 1 adds lifts, same calls).
    ``go_rh_scale`` (2026-11-19): share of export boxes with relocations x go_rh_scale (arrivals unchanged).
    ``fix_agv`` / ``fix_travel`` (2026-11-19): one part of the mean model at a time (AGV arrivals as planned /
      gate-to-block travel at its mean); ``mean_model`` = both, plus ``sigma=0`` in the simulator.
    ``yard`` (v5, 2026-12-01): track the block's stacks. Rehandles are then not drawn: the simulator finds them
      from the boxes on top at the time (see tarm.sim.yard). True = defaults (YARD_DEFAULTS), or a dict of
      overrides. Own random stream; every other input is the same as without it."""
    if not 0 < load <= L_MAX:
        raise ValueError(f"load must be in (0, {L_MAX}]")
    P = params or load_params()
    horizon = (warmup_h + measure_h + tail_h) * 3600
    # independent streams (children of one seed sequence; adding a child leaves the others unchanged)
    sea_rng, truck_rng, bg_rng, qc_rng, ldrh_rng, info_rng, seax_rng, gorh_rng, yard_rng = (
        np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(9))
    if ds_buffer_lifts is not None:
        P = copy.deepcopy(P)
        P["qc"]["ds_buffer_lifts"] = float(ds_buffer_lifts)
    agv_noise = not (mean_model or fix_agv)
    sea = _sea(sea_rng, P, horizon, agv_noise=agv_noise)
    sea = _scale_sea(seax_rng, P, sea, sea_scale, horizon, agv_noise=agv_noise)
    qc_link = _assign_qcs(qc_rng, P, sea)
    _ld_rehandles(ldrh_rng, P, sea, ld_rh_scale)
    go_all: list | None = [] if yard else None
    trucks = _trucks(truck_rng, P, horizon, load, start_dow, start_hour, mean_travel_only=mean_model or fix_travel,
                     collect=go_all)
    _scale_go_rehandles(gorh_rng, P, trucks, go_rh_scale)
    if info_lead_min is not None:
        _booking_info(seed, trucks, float(info_lead_min), float(info_err_frac))
    bg = _background(bg_rng, P, horizon, start_hour, bg_due_min) if background else []
    yd = {}
    if yard:
        cfg = dict(YARD_DEFAULTS)
        if isinstance(yard, dict):
            cfg.update(yard)
        for t in sea:
            t.rehandles = []
        for tr in trucks:
            for j in tr.jobs:
                j.rehandles = []
        if cfg.get("dest") == "data":
            R = P.get("rehandle", {})
            cfg["shift"] = {"go": R.get("go_shift_share", {}), "ld": R.get("ld_shift_share", {})}
        yd = _yard_init(yard_rng, sea, go_all, horizon, cfg)
    return Scenario(seed, load, horizon, warmup_h * 3600, start_dow, start_hour, sea, trucks,
                    crane_start={"1": 2.0, "2": 39.0}, measure_s=measure_h * 3600, bg_tasks=bg, qc_link=qc_link,
                    yard=yd)

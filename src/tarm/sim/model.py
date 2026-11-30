"""Simulation tasks built from a scenario: one task = one container move (main job or rehandle)."""
from __future__ import annotations

import zlib
from dataclasses import dataclass, field

import numpy as np

from ..geometry import Params, make_task, SEA, LAND

PRIORITY = {"DS": 0, "LD": 0, "GI": 1, "GO": 1, "R": 2, "BG": 3}


@dataclass
class SimTask:
    id: str
    kind: str                    # DS, LD, GI, GO, R, BG (background work)
    l1: float
    l2: float
    lam1: float                  # actual pick time (with variation)
    lam2: float                  # actual drop time
    lam1_plan: float             # planned handling times (what a plan may assume)
    lam2_plan: float
    release: float               # earliest dispatch (physical): AGV / truck / information
    info: dict = field(default_factory=dict)   # {"case1": t, "case2": t}: when a planner learns of the task
    preds: list = field(default_factory=list)  # task ids that must be finished first
    cranes: tuple = (LAND,)      # cranes allowed to do it (policies may narrow further)
    truck_id: str | None = None
    agv_arrival: float | None = None           # sea tasks: realised AGV arrival
    a: float | None = None                     # sea tasks: planned earliest start; BG: release
    b: float | None = None                     # sea tasks: planned latest start; BG: due
    qc: str | None = None                      # sea tasks: quay crane of the lift
    qc_time: float | None = None               # sea tasks: when the QC handles the box (DS done / LD needed)
    sea_id: str | None = None                  # rehandles on top of a loading box: that LD task
    rehandles: list = field(default_factory=list)   # LD: its rehandle ids, top first
    box: str | None = None                     # v5: the tracked box it moves (GO, LD, R)
    # filled by the simulator
    dispatch: float | None = None
    pick_start: float | None = None
    drop_start: float | None = None
    end: float | None = None
    crane: int | None = None
    t_empty: float = 0.0          # seconds moving empty while assigned (dispatch -> pick)
    t_loaded: float = 0.0         # seconds moving loaded
    t_wait: float = 0.0           # seconds assigned but standing (release, AGV, predecessor, other crane)

    @property
    def priority(self) -> int:
        if self.sea_id is not None:            # LD rehandles move with seaside priority (team decision 2026-11-17)
            return PRIORITY["LD"]
        return PRIORITY[self.kind]

    def h_plan(self, p: Params) -> float:
        return self.lam1_plan + abs(self.l2 - self.l1) * p.t_hat + self.lam2_plan


@dataclass
class SimTruck:
    id: str
    gate_in: float
    arrival: float
    expected_arrival: float
    tasks: list                   # ids of its GI/GO tasks (handover jobs) in order
    rehandles: list               # ids of its rehandle tasks, top first
    seq: list                     # all its task ids in the natural order: per job, rehandles then the job
    done: float | None = None
    info_time: float | None = None   # v4: when the terminal learns of the visit (None = gate_in)

    @property
    def known_at(self) -> float:
        return self.gate_in if self.info_time is None else self.info_time


SIGMA = 0.45      # log-normal spread of pick/drop times; chosen so the upper tail (p90) of task times fits


def _noise(seed: int, tid: str, sigma: float) -> tuple[float, float]:
    """Mean-1 log-normal factors for pick and drop, fixed per (seed, task id) for common random numbers."""
    if sigma <= 0:
        return 1.0, 1.0
    r = np.random.default_rng([seed, zlib.crc32(tid.encode())])
    f = np.exp(r.normal(-0.5 * sigma * sigma, sigma, 2))
    return float(f[0]), float(f[1])


def build(scenario, p: Params | None = None, sigma: float = SIGMA, sea_plan="mpetd"):
    """Return (tasks by id, trucks by id, seaside order) for a scenario.

    sigma: log-normal spread of pick/drop times; the factors have mean 1, so the planned handling times
           (Params.handling) are expected values. 0 = deterministic.
    sea_plan: layer-1 seaside plan, a name in tarm.plan.SEA_PLANS or a function(scenario, p) returning
              {task id: (planned AGV arrival a, window end b, realised AGV arrival)}.
    For seaside tasks, SimTask.a/b are the window for the crane's pick start (LD: AGV window - lead).
    """
    from ..plan.layer1 import SEA_PLANS
    p = p or Params()
    plan = (SEA_PLANS[sea_plan] if isinstance(sea_plan, str) else sea_plan)(scenario, p)
    tasks: dict[str, SimTask] = {}
    trucks: dict[str, SimTruck] = {}
    sea_order: list[str] = []
    for s in scenario.sea_tasks:
        base = make_task(s.id, s.kind, s.bay, p)
        f1, f2 = _noise(scenario.seed, s.id, sigma)
        a_agv, b_agv, agv = plan[s.id]
        lead = 0.0 if s.kind == "DS" else base.lam1 + abs(base.l2 - base.l1) * p.t_hat
        # DS: pick at the AGV once it is there. LD: the crane may start so that it reaches the exchange
        # when the AGV arrives; the drop itself waits for the AGV.
        tasks[s.id] = SimTask(s.id, s.kind, base.l1, base.l2, base.lam1 * f1, base.lam2 * f2, base.lam1, base.lam2,
                              release=max(0.0, agv - lead), info={"case1": 0.0, "case2": 0.0}, cranes=(SEA,),
                              agv_arrival=agv, a=a_agv - lead, b=b_agv - lead,
                              qc=getattr(s, "qc", "") or None, qc_time=s.qc_time)
        sea_order.append(s.id)
        preds = []
        for k, (fb, tb) in enumerate(getattr(s, "rehandles", []) or []):
            rid = f"{s.id}-R{k + 1}"
            rb = make_task(rid, "R", fb, p, to_bay=tb)
            g1, g2 = _noise(scenario.seed, rid, sigma)
            # known with the QC plan (both cases); either crane may do it (policies may narrow)
            tasks[rid] = SimTask(rid, "R", rb.l1, rb.l2, rb.lam1 * g1, rb.lam2 * g2, rb.lam1, rb.lam2,
                                 release=0.0, info={"case1": 0.0, "case2": 0.0}, preds=list(preds),
                                 cranes=(SEA, LAND), sea_id=s.id)
            preds = [rid]
        tasks[s.id].preds = list(preds)
        tasks[s.id].rehandles = [f"{s.id}-R{k + 1}" for k in range(len(getattr(s, "rehandles", []) or []))]
    for tr in scenario.trucks:
        handover, rh_ids, seq = [], [], []
        kn = tr.gate_in if getattr(tr, "info_time", None) is None else tr.info_time   # v4 booking lead time
        for j in tr.jobs:
            preds = []
            for k, (fb, tb) in enumerate(j.rehandles):
                rid = f"{j.id}-R{k + 1}"
                base = make_task(rid, "R", fb, p, to_bay=tb)
                f1, f2 = _noise(scenario.seed, rid, sigma)
                tasks[rid] = SimTask(rid, "R", base.l1, base.l2, base.lam1 * f1, base.lam2 * f2, base.lam1, base.lam2,
                                     release=kn, info={"case1": tr.arrival, "case2": kn},
                                     preds=list(preds), cranes=(SEA, LAND), truck_id=tr.id)
                preds = [rid]                      # rehandles of one box in order, top first
                rh_ids.append(rid)
                seq.append(rid)
            base = make_task(j.id, j.kind, j.bay, p)
            f1, f2 = _noise(scenario.seed, j.id, sigma)
            tasks[j.id] = SimTask(j.id, j.kind, base.l1, base.l2, base.lam1 * f1, base.lam2 * f2, base.lam1, base.lam2,
                                  release=tr.arrival, info={"case1": tr.arrival, "case2": kn},
                                  preds=list(preds), cranes=(LAND,), truck_id=tr.id)
            handover.append(j.id)
            seq.append(j.id)
        trucks[tr.id] = SimTruck(tr.id, tr.gate_in, tr.arrival, tr.expected_arrival, handover, rh_ids, seq,
                                 info_time=getattr(tr, "info_time", None))
    sea_order.sort(key=lambda i: tasks[i].a)
    for g in getattr(scenario, "bg_tasks", []):
        base = make_task(g.id, "BG", g.from_bay, p, to_bay=g.to_bay)
        f1, f2 = _noise(scenario.seed, g.id, sigma)
        tasks[g.id] = SimTask(g.id, "BG", base.l1, base.l2, base.lam1 * f1, base.lam2 * f2, base.lam1, base.lam2,
                              release=g.release, info={"case1": g.release, "case2": g.release},
                              cranes=(SEA,) if g.side == "SEA" else (LAND,), a=g.release, b=g.due)
    return tasks, trucks, sea_order

"""Layer 1: seaside plan made once at the start of the run (the AGV side is scheduled around it).

The generator gives each seaside task a nominal AGV arrival at the block derived from the QC time
(DS: QC done + lag, LD: QC needs it - lead). Real AGVs are dispatched so that they meet a ready yard
crane, so the planned windows must respect the seaside crane's capacity. A plan returns, per seaside
task, the planned AGV arrival a, the window end b = a + W and the realised AGV arrival
(planned + the task's own noise, so common random numbers are kept).

``sea_plan_edd``: earliest-due-date forward pass. Tasks in nominal order; each crane start is the later
of its nominal start and the moment the seaside crane is free and has travelled to the pick position.
Uses planned (mean) handling times. Stage 4 replaces this with the MP-ETD plan and keeps EDD as
the starting solution and fallback.
"""
from __future__ import annotations

from ..geometry import Params, make_task


def _lead(task, p: Params) -> float:
    """LD: the crane starts this long before the AGV arrives (pick + loaded travel to the exchange)."""
    return task.lam1 + abs(task.l2 - task.l1) * p.t_hat if task.kind == "LD" else 0.0


def sea_plan_edd(scenario, p: Params | None = None) -> dict:
    p = p or Params()
    pos = float(scenario.crane_start["1"])
    free = 0.0
    out = {}
    for s in sorted(scenario.sea_tasks, key=lambda x: x.a):
        tk = make_task(s.id, s.kind, s.bay, p)
        lead = _lead(tk, p)
        start = max(s.a - lead, free + abs(pos - tk.l1) * p.t_hat)
        a = start + lead
        out[s.id] = (a, a + (s.b - s.a), a + (s.agv_arrival - s.a))
        free, pos = start + tk.h(p), tk.l2
    return out


def sea_plan_nominal(scenario, p: Params | None = None) -> dict:
    """No capacity check: the generator's nominal windows (for tests and comparison)."""
    return {s.id: (s.a, s.b, s.agv_arrival) for s in scenario.sea_tasks}


SEA_PLANS = {"edd": sea_plan_edd, "nominal": sea_plan_nominal}

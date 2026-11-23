"""Layer 1: seaside plan made once at the start of the run (the AGV side is scheduled around it).

The generator gives each seaside task a nominal AGV arrival at the block derived from the QC time
(DS: QC done + lag, LD: QC needs it - lead). Real AGVs are dispatched so that they meet a ready yard
crane, so the planned windows must respect the seaside crane's capacity. A plan returns, per seaside
task, the planned AGV arrival a, the window end b and the realised AGV arrival (planned + the task's own
noise, so common random numbers are kept). The window end comes from what the QC tolerates (generator):
DS: b = a + the platform buffer, so it moves with the planned AGV; LD: b = the QC deadline (QC time - AGV
trip - drop), fixed, so a plan that moves an LD later only shortens its window.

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


def _b_out(s, a: float) -> float:
    """Planned window end for task s planned at AGV time a: LD keeps its QC deadline, DS moves with a."""
    return s.b if s.kind == "LD" else a + (s.b - s.a)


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
        out[s.id] = (a, _b_out(s, a), a + (s.agv_arrival - s.a))
        free, pos = start + tk.h(p), tk.l2
    return out


def _forward(order, a_crane, h, l1, l2, pos, free, t_hat):
    """Earliest starts for a fixed order on one crane: S_k = max(a_k, previous end + empty trip)."""
    S = {}
    for i in order:
        S[i] = max(a_crane[i], free + abs(pos - l1[i]) * t_hat)
        free, pos = S[i] + h[i], l2[i]
    return S, pos, free


_CACHE: dict = {}


def _key(scenario, p, *args):
    sig = tuple((s.id, round(s.a, 3), round(s.b, 3), s.bay, s.kind) for s in scenario.sea_tasks)
    return (scenario.seed, hash(sig), repr(p), args)


def sea_plan_mpetd(scenario, p: Params | None = None, chunk_h: float = 4.0, swap_window_s: float = 1800.0,
                   solver: str = "SCIP", time_limit_s: float = 10.0, rho: float = 100.0, stats: list | None = None):
    """Cached wrapper: the seaside plan depends only on the seaside work, so every load and policy of a
    seed reuses one plan (common random numbers even if a solve hits its time limit).

    The cache holds the plan only (a, b). Each task's realised AGV arrival is added afterwards from the
    scenario at hand (2026-11-23: it used to be cached too, so a full-variability and an AGV-fixed
    scenario of one seed run in one process shared the first one's AGV arrivals; now they share the plan
    and keep their own arrivals)."""
    p = p or Params()
    key = _key(scenario, p, chunk_h, swap_window_s, solver, time_limit_s, rho)
    if key not in _CACHE or stats is not None:
        st = []
        _CACHE[key] = (_sea_plan_mpetd(scenario, p, chunk_h, swap_window_s, solver, time_limit_s, rho, st), st)
    plan, st = _CACHE[key]
    if stats is not None:
        stats.extend(st)
    return {s.id: (plan[s.id][0], plan[s.id][1], plan[s.id][0] + (s.agv_arrival - s.a)) for s in scenario.sea_tasks}


def _sea_plan_mpetd(scenario, p, chunk_h, swap_window_s, solver, time_limit_s, rho, stats):
    """Layer 1 with MP-ETD: one seaside crane, tasks in 4-hour chunks solved one after another.

    Objective per chunk: sum of (S - a) (AGV waiting against the nominal time) + rho * lateness beyond the
    window. Tasks of the same vessel call keep their QC order; tasks of different calls may change places
    if their nominal times are at most ``swap_window_s`` apart. The EDD order is the starting solution and
    is kept whenever the solver does not beat it within the time limit. ``stats`` (a list) receives one
    record per chunk.
    """
    from ..model import Instance, MTask, solve, objective_of
    from ..geometry import SEA
    p = p or Params()
    tasks = sorted(scenario.sea_tasks, key=lambda x: x.a)
    geo = {s.id: make_task(s.id, s.kind, s.bay, p) for s in tasks}
    lead = {i: _lead(t, p) for i, t in geo.items()}
    a_c = {s.id: s.a - lead[s.id] for s in tasks}
    W = {s.id: s.b - s.a for s in tasks}
    h = {i: t.h(p) for i, t in geo.items()}
    l1 = {i: t.l1 for i, t in geo.items()}
    l2 = {i: t.l2 for i, t in geo.items()}
    call = {s.id: s.call_id for s in tasks}
    rank = {s.id: k for k, s in enumerate(tasks)}
    pos, free = float(scenario.crane_start["1"]), 0.0
    S_all = {}
    chunks = []
    for s in tasks:
        if not chunks or s.a >= chunks[-1][0] + chunk_h * 3600:
            chunks.append((s.a, []))
        chunks[-1][1].append(s.id)
    for c0, ids in chunks:
        edd = list(ids)
        S_edd, pos_e, free_e = _forward(edd, a_c, h, l1, l2, pos, free, p.t_hat)
        mt = [MTask(i, l1[i], l2[i], geo[i].lam1, geo[i].lam2, (SEA,), a=a_c[i], b=a_c[i] + W[i], w_start=1.0,
                    rank=rank[i]) for i in ids]
        free_pairs = {frozenset((i, j)) for x, i in enumerate(ids) for j in ids[x + 1:]
                      if call[i] != call[j] and abs(a_c[i] - a_c[j]) <= swap_window_s}
        inst = Instance(mt, {SEA: (pos, free)}, p, free_pairs=free_pairs, rho=rho)
        obj_edd = objective_of(inst, S_edd)
        order, S, used = edd, S_edd, "edd"
        sol = None
        if free_pairs:
            sol = solve(inst, solver, time_limit_s, plus=True, hint={i: (SEA, S_edd[i]) for i in ids})
            if sol.ok:
                o = sol.order[SEA]
                S_o, _, _ = _forward(o, a_c, h, l1, l2, pos, free, p.t_hat)
                if objective_of(inst, S_o) < obj_edd - 1e-6:
                    order, S, used = o, S_o, "mpetd"
        S_all.update(S)
        last = order[-1]
        pos, free = l2[last], S[last] + h[last]
        if stats is not None:
            stats.append({"chunk_start_h": c0 / 3600, "n": len(ids), "free_pairs": len(free_pairs), "used": used,
                          "obj_edd": obj_edd, "obj": objective_of(inst, S),
                          "status": sol.status if sol else "no_swaps", "solve_s": sol.solve_s if sol else 0.0,
                          "bound": sol.bound if sol else None})
    out = {}
    for s in tasks:
        a = S_all[s.id] + lead[s.id]
        out[s.id] = (a, _b_out(s, a))          # realised AGV arrival: added by the cached wrapper
    return out


def sea_plan_nominal(scenario, p: Params | None = None) -> dict:
    """No capacity check: the generator's nominal windows (for tests and comparison)."""
    return {s.id: (s.a, s.b, s.agv_arrival) for s in scenario.sea_tasks}


SEA_PLANS = {"edd": sea_plan_edd, "mpetd": sea_plan_mpetd, "nominal": sea_plan_nominal}

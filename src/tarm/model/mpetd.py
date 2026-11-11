"""MP-ETD (Shin & Kim, EJOR draft, eqs. 2-17) adapted to one twin-ARMG block, with the MP-ETD+ tightening
(eqs. 18-24). The formulation is written once as a MILP; ``solve`` runs it on any OR-Tools backend
(SCIP, HIGHS, CBC, CP-SAT, or GUROBI/CPLEX where installed).

Changes against the paper (see the design document):
  * crane start state (position l0, available time e) instead of time 0, and frozen tasks (in progress or
    already handed to a crane) with a fixed crane and start that precede the crane's other tasks;
  * per-end pick/drop times (lam1, lam2), with the exact ETD of geometry.etd;
  * soft latest starts (S <= b + u, penalty rho) next to hard ones, so a plan always exists;
  * an optional extra objective term w_start * (S - a) (layer 1: AGV waiting against the nominal time);
  * optional sequencing restriction: pairs outside ``free_pairs`` keep the order given by ``rank``
    (layer 1 keeps the QC sequence of one vessel call).
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from itertools import permutations, product

from ortools.linear_solver import pywraplp

from ..geometry import Params, Task, etd, potential_interference

INF = math.inf


@dataclass
class MTask:
    id: str
    l1: float
    l2: float
    lam1: float
    lam2: float
    cranes: tuple                    # V_tau
    a: float = 0.0                   # earliest start
    b: float = INF                   # latest start
    hard_b: bool = False             # False: S <= b + u with penalty rho
    r: float | None = None           # set -> objective-related task, flow F = S + h - r (job arrival r)
    w_flow: float = 1.0
    w_start: float = 0.0             # objective weight on S - a
    rank: float = 0.0                # natural order (used where reordering is not allowed)
    fixed_start: float | None = None
    fixed_crane: int | None = None

    def h(self, p: Params) -> float:
        return self.lam1 + abs(self.l2 - self.l1) * p.t_hat + self.lam2

    def geo(self) -> Task:
        return Task(self.id, "M", float(self.l1), float(self.l2), float(self.lam1), float(self.lam2))


@dataclass
class Instance:
    tasks: list
    start: dict                       # crane -> (position l0, available time e)
    params: Params = field(default_factory=Params)
    prec: list = field(default_factory=list)       # (i, j, g): S_i + g <= S_j
    free_pairs: set | None = None    # frozenset({i, j}) that may be sequenced either way on one crane; None = all
    rho: float = 100.0
    t0: float = 0.0

    @property
    def cranes(self):
        return sorted(self.start)


@dataclass
class Solution:
    status: str                       # optimal, feasible, infeasible, error
    objective: float | None
    S: dict
    crane: dict
    order: dict                       # crane -> task ids in start order
    solve_s: float
    bound: float | None = None
    n_bin: int = 0
    n_cons: int = 0

    @property
    def ok(self):
        return self.status in ("optimal", "feasible")


# ------------------------------------------------------------------ precomputation ----------------------------------
def interference(inst: Instance) -> dict:
    """Theta with ETDs: {(i, j, v, w): Delta} for task pairs that may interfere when done by cranes v != w."""
    p = inst.params
    T = {t.id: t for t in inst.tasks}
    geo = {t.id: t.geo() for t in inst.tasks}
    out = {}
    for i, j in permutations(T, 2):
        for v in T[i].cranes:
            for w in T[j].cranes:
                if v == w or not potential_interference(geo[i], v, geo[j], w, p):
                    continue
                d = etd(geo[i], v, geo[j], w, p)
                if d is not None:
                    out[(i, j, v, w)] = d
    return out


def temporal_network(inst: Instance):
    """Proposition 2: longest paths d over time windows (hard b only) and precedences (Floyd-Warshall).

    Returns (es, ls, d) or None if the temporal constraints alone are infeasible."""
    ids = [t.id for t in inst.tasks]
    n = len(ids) + 1
    k = {tid: q + 1 for q, tid in enumerate(ids)}
    D = [[-INF] * n for _ in range(n)]
    for q in range(n):
        D[q][q] = 0.0
    for t in inst.tasks:
        lo = t.fixed_start if t.fixed_start is not None else max(t.a, inst.t0)
        D[0][k[t.id]] = max(D[0][k[t.id]], lo)
        hi = t.fixed_start if t.fixed_start is not None else (t.b if t.hard_b else INF)
        if hi < INF:
            D[k[t.id]][0] = max(D[k[t.id]][0], -hi)
    for i, j, g in inst.prec:
        D[k[i]][k[j]] = max(D[k[i]][k[j]], g)
    for m in range(n):
        Dm = D[m]
        for i in range(n):
            dim = D[i][m]
            if dim == -INF:
                continue
            Di = D[i]
            for j in range(n):
                if Dm[j] != -INF and dim + Dm[j] > Di[j]:
                    Di[j] = dim + Dm[j]
    if any(D[q][q] > 1e-9 for q in range(n)):
        return None
    es = {tid: D[0][k[tid]] for tid in ids}
    ls = {tid: (-D[k[tid]][0] if D[k[tid]][0] > -INF else INF) for tid in ids}
    d = {(i, j): D[k[i]][k[j]] for i in ids for j in ids if i != j and D[k[i]][k[j]] > -INF}
    return es, ls, d


# ------------------------------------------------------------------ model -------------------------------------------
def build(inst: Instance, solver: str = "SCIP", plus: bool = True):
    p = inst.params
    T = {t.id: t for t in inst.tasks}
    ids = list(T)
    h = {i: T[i].h(p) for i in ids}
    th = p.t_hat
    s = pywraplp.Solver.CreateSolver(solver)
    if s is None:
        raise RuntimeError(f"solver {solver} is not available")
    theta = interference(inst)
    tn = temporal_network(inst) if plus else None
    if plus and tn is None:
        return s, None, "infeasible"
    es = {i: max(T[i].a, inst.t0) if T[i].fixed_start is None else T[i].fixed_start for i in ids}
    if tn:
        es = {i: max(es[i], tn[0][i]) for i in ids}
    # a safe upper bound on every start: all work done back to back after the latest release / crane time
    span = sum(h[i] + (41 + p.delta) * th for i in ids)
    top = max([es[i] for i in ids] + [e for _, e in inst.start.values()]) + span
    ls = {i: T[i].fixed_start if T[i].fixed_start is not None else min(top, T[i].b if T[i].hard_b else INF) for i in ids}
    if tn:
        ls = {i: min(ls[i], tn[1][i]) for i in ids}
    if any(es[i] > ls[i] + 1e-6 for i in ids):
        return s, None, "infeasible"

    S = {i: s.NumVar(es[i], ls[i], f"S[{i}]") for i in ids}
    X = {}
    for i in ids:
        vs = (T[i].fixed_crane,) if T[i].fixed_crane is not None else T[i].cranes
        for v in T[i].cranes:
            X[i, v] = s.IntVar(1 if (len(vs) == 1 and v == vs[0]) else 0, 1 if v in vs else 0, f"X[{i},{v}]")
        s.Add(sum(X[i, v] for v in T[i].cranes) == 1)                                           # (3)
    for i in ids:                                                                                # (4) start state
        if T[i].fixed_start is not None:
            continue
        for v in T[i].cranes:
            l0, e = inst.start[v]
            need = e + abs(T[i].l1 - l0) * th
            if need > es[i]:
                s.Add(S[i] >= need - (need - es[i]) * (1 - X[i, v]))
    # same-crane sequencing (5), (6)
    Y = {}
    for i, j in permutations(ids, 2):
        for v in set(T[i].cranes) & set(T[j].cranes):
            Y[i, j, v] = s.IntVar(0, 1, f"Y[{i},{j},{v}]")
    for i, j in permutations(ids, 2):
        if i > j:
            continue
        for v in set(T[i].cranes) & set(T[j].cranes):
            s.Add(X[i, v] + X[j, v] - 1 <= Y[i, j, v] + Y[j, i, v])                               # (5)
            s.Add(Y[i, j, v] + Y[j, i, v] <= 1)
            fi, fj = T[i].fixed_start is not None, T[j].fixed_start is not None
            # frozen tasks come first on their crane; outside free_pairs the natural order is kept
            if fi and not fj:
                Y[j, i, v].SetBounds(0, 0)
            elif fj and not fi:
                Y[i, j, v].SetBounds(0, 0)
            elif fi and fj:
                (Y[j, i, v] if T[i].fixed_start <= T[j].fixed_start else Y[i, j, v]).SetBounds(0, 0)
            elif inst.free_pairs is not None and frozenset((i, j)) not in inst.free_pairs:
                (Y[j, i, v] if (T[i].rank, i) < (T[j].rank, j) else Y[i, j, v]).SetBounds(0, 0)
    for (i, j, v), y in Y.items():
        gap = h[i] + abs(T[j].l1 - T[i].l2) * th
        if plus and gap + es[i] > ls[j] + 1e-6:                                                  # (21)
            y.SetBounds(0, 0)
            continue
        M = ls[i] + gap - es[j]
        if M > 0:
            s.Add(S[i] + gap <= S[j] + M * (1 - y))                                              # (6)
    # interference (7), (8)
    Z = {}
    for (i, j, v, w) in theta:
        for key in ((i, j), (j, i)):
            if key not in Z:
                Z[key] = s.IntVar(0, 1, f"Z[{key[0]},{key[1]}]")
    for (i, j, v, w), dl in theta.items():
        s.Add(X[i, v] + X[j, w] - 1 <= Z[i, j] + Z[j, i])                                      # (7)
        gap = h[i] + dl
        if plus and es[i] + gap > ls[j] + 1e-6:                                                  # (22)
            s.Add(X[i, v] + X[j, w] + Z[i, j] <= 2)
            continue
        M = ls[i] + gap - es[j]
        if M > 0:
            s.Add(S[i] + gap <= S[j] + M * (3 - Z[i, j] - X[i, v] - X[j, w]))                    # (8)
    if plus:
        dmin = {}
        for (i, j, v, w), dl in theta.items():
            dmin[i, j] = min(dmin.get((i, j), INF), dl)
        for (i, j), dl in dmin.items():                                                          # (23)
            if es[i] + h[i] + dl > ls[j] + 1e-6:
                Z[i, j].SetBounds(0, 0)
        for i, j in permutations(ids, 2):                                                        # (24)
            W = [(v, w) for v in T[i].cranes for w in T[j].cranes if v != w]
            if any((i, j, v, w) not in theta or (j, i, w, v) not in theta for v, w in W):
                continue                                                  # not in Pi** (every v != w interferes)
            share = bool(set(T[i].cranes) & set(T[j].cranes))
            tij = abs(T[j].l1 - T[i].l2) * th if share else INF
            tji = abs(T[i].l1 - T[j].l2) * th if share else INF
            dij = min((theta[i, j, v, w] for v, w in W), default=INF)
            dji = min((theta[j, i, w, v] for v, w in W), default=INF)
            if min(tij, dij) < INF and min(tji, dji) < INF and ls[j] < es[i] + h[i] + min(tij, dij) - 1e-6:
                s.Add(S[j] + h[j] + min(tji, dji) <= S[i])
        for (i, j), dd in tn[2].items():                                                         # (20)
            s.Add(S[i] + dd <= S[j])
    else:
        for i, j, g in inst.prec:                                                                # (11)
            s.Add(S[i] + g <= S[j])
    # objective (2) with soft latest starts and the start term
    obj = []
    for i in ids:
        t = T[i]
        if t.r is not None and t.fixed_start is None:
            F = s.NumVar(0, s.infinity(), f"F[{i}]")
            s.Add(S[i] + h[i] - t.r <= F)                                                         # (12)
            obj.append(t.w_flow * F)
        if not t.hard_b and t.b < INF and t.fixed_start is None:
            u = s.NumVar(0, s.infinity(), f"u[{i}]")
            s.Add(S[i] <= t.b + u)
            obj.append(inst.rho * u)
        if t.w_start and t.fixed_start is None:
            obj.append(t.w_start * (S[i] - t.a))
    s.Minimize(sum(obj) if obj else 0)
    return s, {"S": S, "X": X, "Y": Y, "Z": Z, "ids": ids}, "built"


def solve(inst: Instance, solver: str = "SCIP", time_limit_s: float = 10.0, plus: bool = True,
          hint: dict | None = None, threads: int = 1) -> Solution:
    """Solve; ``hint`` = {task id: (crane, start)} from a heuristic (passed to the solver as a start)."""
    t_start = time.time()
    s, var, st = build(inst, solver, plus)
    if var is None:
        return Solution(st, None, {}, {}, {}, time.time() - t_start)
    s.SetTimeLimit(int(time_limit_s * 1000))
    try:
        s.SetNumThreads(threads)
    except Exception:
        pass
    if hint and solver.upper() != "HIGHS":        # HiGHS 1.11 through OR-Tools 9.14 crashes on hints
        vs, vals = [], []
        for i, (v, start) in hint.items():
            if i in var["S"]:
                vs.append(var["S"][i]); vals.append(float(start))
            for (j, w), x in var["X"].items():
                if j == i:
                    vs.append(x); vals.append(1.0 if w == v else 0.0)
        s.SetHint(vs, vals)
    code = s.Solve()
    took = time.time() - t_start
    status = {pywraplp.Solver.OPTIMAL: "optimal", pywraplp.Solver.FEASIBLE: "feasible",
              pywraplp.Solver.INFEASIBLE: "infeasible"}.get(code, "error")
    n_bin = sum(1 for _ in var["X"]) + len(var["Y"]) + len(var["Z"])
    if status not in ("optimal", "feasible"):
        return Solution(status, None, {}, {}, {}, took, n_bin=n_bin, n_cons=s.NumConstraints())
    S = {i: var["S"][i].solution_value() for i in var["ids"]}
    crane = {i: v for (i, v), x in var["X"].items() if x.solution_value() > 0.5}
    order = {v: sorted((i for i in S if crane[i] == v), key=lambda i: S[i]) for v in inst.cranes}
    try:
        bound = s.Objective().BestBound()
    except Exception:
        bound = None
    return Solution(status, s.Objective().Value(), S, crane, order, took, bound, n_bin, s.NumConstraints())


# ------------------------------------------------------------------ evaluation and exact reference --------------------
def objective_of(inst: Instance, S: dict) -> float:
    p = inst.params
    tot = 0.0
    for t in inst.tasks:
        if t.fixed_start is not None:
            continue
        if t.r is not None:
            tot += t.w_flow * max(0.0, S[t.id] + t.h(p) - t.r)
        if not t.hard_b and t.b < INF:
            tot += inst.rho * max(0.0, S[t.id] - t.b)
        if t.w_start:
            tot += t.w_start * (S[t.id] - t.a)
    return tot


def earliest_schedule(inst: Instance, crane: dict, order: dict, zdir: dict | None = None):
    """Earliest starts for given assignments, crane orders and interference directions (longest paths).

    zdir: {(i, j): True} meaning i before j for every interfering pair on different cranes.
    Returns S or None if the choice is infeasible."""
    p = inst.params
    T = {t.id: t for t in inst.tasks}
    th = p.t_hat
    arcs = []                                    # (i, j, w): S_j >= S_i + w ; i = None -> constant
    for i, t in T.items():
        if t.fixed_start is not None:
            arcs.append((None, i, t.fixed_start))
            arcs.append((i, None, -t.fixed_start))
            continue
        arcs.append((None, i, max(t.a, inst.t0)))
        if t.hard_b:
            arcs.append((i, None, -t.b))
        l0, e = inst.start[crane[i]]
        arcs.append((None, i, e + abs(t.l1 - l0) * th))
    for v, seq in order.items():
        for q, i in enumerate(seq):
            for j in seq[q + 1:]:
                arcs.append((i, j, T[i].h(p) + abs(T[j].l1 - T[i].l2) * th))
    for i, j, g in inst.prec:
        arcs.append((i, j, g))
    theta = interference(inst)
    for (i, j, v, w), dl in theta.items():
        if crane[i] == v and crane[j] == w and zdir is not None and zdir.get((i, j)):
            arcs.append((i, j, T[i].h(p) + dl))
    S = {i: -INF for i in T}
    for _ in range(len(T) + 2):
        changed = False
        for i, j, w in arcs:
            if j is None:
                continue
            val = w if i is None else S[i] + w
            if val > S[j] + 1e-9:
                S[j] = val
                changed = True
        if not changed:
            break
    else:
        return None                              # positive cycle: the choice is infeasible
    for i, j, w in arcs:                         # upper bounds: 0 >= S_i + w
        if j is None and S[i] > -w + 1e-6:
            return None
    return S


def exact(inst: Instance):
    """Enumerate assignments, crane orders and interference directions (tiny instances only)."""
    T = {t.id: t for t in inst.tasks}
    ids = list(T)
    theta = interference(inst)
    best, arg = INF, None
    choices = [((T[i].fixed_crane,) if T[i].fixed_crane is not None else T[i].cranes) for i in ids]
    for assign in product(*choices):
        crane = dict(zip(ids, assign))
        per = {v: [i for i in ids if crane[i] == v] for v in inst.cranes}
        orders = []
        for v in inst.cranes:
            fixed = sorted((i for i in per[v] if T[i].fixed_start is not None), key=lambda i: T[i].fixed_start)
            rest = [i for i in per[v] if T[i].fixed_start is None]
            opts = []
            for perm in permutations(rest):
                seq = fixed + list(perm)
                if inst.free_pairs is not None and any(
                        frozenset((x, y)) not in inst.free_pairs and (T[x].rank, x) > (T[y].rank, y)
                        for q, x in enumerate(perm) for y in perm[q + 1:]):
                    continue
                opts.append(seq)
            orders.append(opts)
        pairs = sorted({tuple(sorted((i, j))) for (i, j, v, w) in theta if crane[i] == v and crane[j] == w})
        for combo in product(*orders):
            order = dict(zip(inst.cranes, combo))
            for dirs in product((True, False), repeat=len(pairs)):
                z = {}
                for (i, j), d in zip(pairs, dirs):
                    z[(i, j) if d else (j, i)] = True
                S = earliest_schedule(inst, crane, order, z)
                if S is None:
                    continue
                val = objective_of(inst, S)
                if val < best - 1e-9:
                    best, arg = val, (crane, order, S)
    return best, arg

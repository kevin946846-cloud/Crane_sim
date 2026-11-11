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
    pinned: bool = False             # with fixed_crane: the crane's next task (before all non-fixed others)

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
    """Theta with ETDs: {(i, j, v, w): Delta} for task pairs that may interfere when done by cranes v != w.

    Pairs of two frozen tasks (fixed start) are left out: both are already being executed and their
    modelled paths are estimates, so the simulator, not the plan, keeps them apart."""
    p = inst.params
    T = {t.id: t for t in inst.tasks}
    geo = {t.id: t.geo() for t in inst.tasks}
    out = {}
    for i, j in permutations(T, 2):
        if T[i].fixed_start is not None and T[j].fixed_start is not None:
            continue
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
            elif T[i].pinned and T[i].fixed_crane == v and not T[j].pinned:
                Y[j, i, v].SetBounds(0, 0)
            elif T[j].pinned and T[j].fixed_crane == v and not T[i].pinned:
                Y[i, j, v].SetBounds(0, 0)
            elif inst.free_pairs is not None and frozenset((i, j)) not in inst.free_pairs:
                (Y[j, i, v] if (T[i].rank, i) < (T[j].rank, j) else Y[i, j, v]).SetBounds(0, 0)
    for (i, j, v), y in Y.items():
        gap = h[i] + abs(T[j].l1 - T[i].l2) * th
        if plus and (gap + es[i] > ls[j] + 1e-6 or tn[2].get((j, i), -INF) > 0):               # (21), closure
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
          hint: dict | None = None, threads: int = 1, stall_s: float | None = None) -> Solution:
    """Solve; ``hint`` = {task id: (crane, start)} from a heuristic (passed to the solver as a start).

    solver "CPSAT" runs the native CP-SAT form (solve_cpsat); any other name builds the MILP for that
    OR-Tools backend (SCIP, HIGHS, CBC, CP-SAT through the MILP interface, GUROBI/CPLEX if installed)."""
    if solver.upper() == "CPSAT":
        return solve_cpsat(inst, time_limit_s, plus, hint, stall_s=stall_s)
    t_start = time.time()
    s, var, st = build(inst, solver, plus)
    if var is None:
        return Solution(st, None, {}, {}, {}, time.time() - t_start)
    s.SetTimeLimit(int(time_limit_s * 1000))
    if solver.upper() == "CP-SAT":
        # CP-SAT works on integers: continuous times are scaled to 0.1 s; one worker and a fixed seed keep it
        # deterministic. On rolling-horizon instances it matched SCIP within 0.4 % at about 1/30 of the time.
        s.SetSolverSpecificParametersAsString(f"num_workers:{threads}\nmip_var_scaling:10\nrandom_seed:1")
    else:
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
            fixed += [i for i in per[v] if T[i].fixed_start is None and T[i].pinned and T[i].fixed_crane == v]
            rest = [i for i in per[v] if i not in fixed]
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


# ------------------------------------------------------------------ native CP-SAT form of the same model -------------
def solve_cpsat(inst: Instance, time_limit_s: float = 10.0, plus: bool = True, hint: dict | None = None,
                unit: float = 0.1, seed: int = 1, stall_s: float | None = None) -> Solution:
    """MP-ETD(+) written directly for CP-SAT. Same variables and constraints as ``build``; every big-M
    constraint (4), (6), (8) becomes the same inequality enforced only when its binaries are 1, which CP-SAT
    propagates far better. Times are integers in ``unit`` seconds: earliest starts and durations are
    rounded up and latest starts down, so a solution is feasible for the continuous model too.
    ``stall_s``: stop once no better solution has been found for this long (None: run to the time limit)."""
    from ortools.sat.python import cp_model
    t_start = time.time()
    p = inst.params
    T = {t.id: t for t in inst.tasks}
    ids = list(T)
    th = p.t_hat
    up = lambda x: int(math.ceil(x / unit - 1e-9))
    dn = lambda x: int(math.floor(x / unit + 1e-9))
    h = {i: T[i].h(p) for i in ids}
    theta = interference(inst)
    tn = temporal_network(inst) if plus else None
    if plus and tn is None:
        return Solution("infeasible", None, {}, {}, {}, time.time() - t_start)
    es = {i: max(T[i].a, inst.t0) if T[i].fixed_start is None else T[i].fixed_start for i in ids}
    if tn:
        es = {i: max(es[i], tn[0][i]) for i in ids}
    span = sum(h[i] + (41 + p.delta) * th for i in ids)
    top = max([es[i] for i in ids] + [e for _, e in inst.start.values()]) + span
    ls = {i: T[i].fixed_start if T[i].fixed_start is not None else min(top, T[i].b if T[i].hard_b else INF) for i in ids}
    if tn:
        ls = {i: min(ls[i], tn[1][i]) for i in ids}
    m = cp_model.CpModel()
    S = {}
    for i in ids:
        if T[i].fixed_start is not None:
            v0 = int(round(T[i].fixed_start / unit))
            S[i] = m.NewIntVar(v0, v0, f"S[{i}]")
        else:
            lo, hi = up(es[i]), dn(ls[i])
            if lo > hi:
                return Solution("infeasible", None, {}, {}, {}, time.time() - t_start)
            S[i] = m.NewIntVar(lo, hi, f"S[{i}]")
    X = {}
    for i in ids:
        vs = (T[i].fixed_crane,) if T[i].fixed_crane is not None else T[i].cranes
        for v in T[i].cranes:
            X[i, v] = m.NewConstant(1 if (len(vs) == 1 and v == vs[0]) else 0) if (len(vs) == 1 or v not in vs) \
                else m.NewBoolVar(f"X[{i},{v}]")
        m.Add(sum(X[i, v] for v in T[i].cranes) == 1)                                          # (3)
        if T[i].fixed_start is None:
            for v in T[i].cranes:                                                               # (4)
                l0, e = inst.start[v]
                m.Add(S[i] >= up(e + abs(T[i].l1 - l0) * th)).OnlyEnforceIf(X[i, v])
    Y = {}
    for i, j in permutations(ids, 2):
        for v in set(T[i].cranes) & set(T[j].cranes):
            Y[i, j, v] = m.NewBoolVar(f"Y[{i},{j},{v}]")
    fixed_y = set()
    for i, j in permutations(ids, 2):
        if i > j:
            continue
        for v in set(T[i].cranes) & set(T[j].cranes):
            m.Add(Y[i, j, v] + Y[j, i, v] >= X[i, v] + X[j, v] - 1)                            # (5)
            m.Add(Y[i, j, v] + Y[j, i, v] <= 1)
            fi, fj = T[i].fixed_start is not None, T[j].fixed_start is not None
            if fi and not fj:
                fixed_y.add((j, i, v))
            elif fj and not fi:
                fixed_y.add((i, j, v))
            elif fi and fj:
                fixed_y.add((j, i, v) if T[i].fixed_start <= T[j].fixed_start else (i, j, v))
            elif T[i].pinned and T[i].fixed_crane == v and not T[j].pinned:
                fixed_y.add((j, i, v))
            elif T[j].pinned and T[j].fixed_crane == v and not T[i].pinned:
                fixed_y.add((i, j, v))
            elif inst.free_pairs is not None and frozenset((i, j)) not in inst.free_pairs:
                fixed_y.add((j, i, v) if (T[i].rank, i) < (T[j].rank, j) else (i, j, v))
    for (i, j, v), y in Y.items():
        gap = h[i] + abs(T[j].l1 - T[i].l2) * th
        if (i, j, v) in fixed_y or (plus and (gap + es[i] > ls[j] + 1e-6 or tn[2].get((j, i), -INF) > 0)):
            m.Add(y == 0)                                                                       # (21), closure
            continue
        m.AddImplication(y, X[i, v])
        m.AddImplication(y, X[j, v])
        m.Add(S[j] >= S[i] + up(gap)).OnlyEnforceIf(y)                                          # (6)
    Z = {}
    for (i, j, v, w) in theta:
        for key in ((i, j), (j, i)):
            if key not in Z:
                Z[key] = m.NewBoolVar(f"Z[{key[0]},{key[1]}]")
    for (i, j, v, w), dl in theta.items():
        m.Add(Z[i, j] + Z[j, i] >= X[i, v] + X[j, w] - 1)                                      # (7)
        gap = h[i] + dl
        if plus and es[i] + gap > ls[j] + 1e-6:                                                 # (22)
            m.AddBoolOr([X[i, v].Not(), X[j, w].Not(), Z[i, j].Not()])
            continue
        m.Add(S[j] >= S[i] + up(gap)).OnlyEnforceIf([Z[i, j], X[i, v], X[j, w]])                # (8)
    if plus:
        dmin = {}
        for (i, j, v, w), dl in theta.items():
            dmin[i, j] = min(dmin.get((i, j), INF), dl)
        for (i, j), dl in dmin.items():                                                         # (23)
            if es[i] + h[i] + dl > ls[j] + 1e-6:
                m.Add(Z[i, j] == 0)
        for i, j in permutations(ids, 2):                                                       # (24)
            W = [(v, w) for v in T[i].cranes for w in T[j].cranes if v != w]
            if any((i, j, v, w) not in theta or (j, i, w, v) not in theta for v, w in W):
                continue
            share = bool(set(T[i].cranes) & set(T[j].cranes))
            tij = abs(T[j].l1 - T[i].l2) * th if share else INF
            tji = abs(T[i].l1 - T[j].l2) * th if share else INF
            dij = min((theta[i, j, v, w] for v, w in W), default=INF)
            dji = min((theta[j, i, w, v] for v, w in W), default=INF)
            if min(tij, dij) < INF and min(tji, dji) < INF and ls[j] < es[i] + h[i] + min(tij, dij) - 1e-6:
                m.Add(S[i] >= S[j] + up(h[j] + min(tji, dji)))
        for (i, j), dd in tn[2].items():                                                        # (20)
            if T[i].fixed_start is None and T[j].fixed_start is None:   # a fixed end is in es/ls already
                m.Add(S[j] >= S[i] + up(dd))
    else:
        for i, j, g in inst.prec:                                                               # (11)
            if T[i].fixed_start is None or T[j].fixed_start is None:
                m.Add(S[j] >= S[i] + up(g))
    obj = []
    big = up(top + max(h.values(), default=0.0)) + 1
    for i in ids:
        t = T[i]
        if t.fixed_start is not None:
            continue
        if t.r is not None:                                                                     # (12)
            F = m.NewIntVar(0, big, f"F[{i}]")
            m.Add(F >= S[i] + up(h[i]) - dn(t.r))
            obj.append(int(round(t.w_flow * 1000)) * F)
        if not t.hard_b and t.b < INF:
            u = m.NewIntVar(0, big, f"u[{i}]")
            m.Add(u >= S[i] - dn(t.b))
            obj.append(int(round(inst.rho * 1000)) * u)
        if t.w_start:
            obj.append(int(round(t.w_start * 1000)) * S[i])
    m.Minimize(sum(obj) if obj else 0)
    if hint:
        for i, (v, s0) in hint.items():
            if i in S and T[i].fixed_start is None:
                m.AddHint(S[i], min(max(int(round(s0 / unit)), up(es[i])), dn(ls[i])))
            for w in T.get(i, MTask("", 0, 0, 0, 0, ())).cranes:
                x = X.get((i, w))
                if x is not None and not isinstance(x, int) and hasattr(x, "Index") and x.Index() >= 0:
                    try:
                        m.AddHint(x, 1 if w == v else 0)
                    except Exception:
                        pass
    sv = cp_model.CpSolver()
    sv.parameters.max_time_in_seconds = float(time_limit_s)
    sv.parameters.num_workers = 1
    sv.parameters.random_seed = seed
    if stall_s:
        import threading

        class _Stall(cp_model.CpSolverSolutionCallback):
            def __init__(self):
                super().__init__()
                self.timer = None

            def on_solution_callback(self):
                if self.timer:
                    self.timer.cancel()
                self.timer = threading.Timer(stall_s, self.StopSearch)
                self.timer.daemon = True
                self.timer.start()

        cb = _Stall()
        code = sv.Solve(m, cb)
        if cb.timer:
            cb.timer.cancel()
    else:
        code = sv.Solve(m)
    took = time.time() - t_start
    status = {cp_model.OPTIMAL: "optimal", cp_model.FEASIBLE: "feasible", cp_model.INFEASIBLE: "infeasible"}.get(code, "error")
    n_bin = len(Y) + len(Z) + sum(1 for x in X.values() if hasattr(x, "Index"))
    if status not in ("optimal", "feasible"):
        return Solution(status, None, {}, {}, {}, took, n_bin=n_bin)
    Sv = {i: sv.Value(S[i]) * unit for i in ids}
    crane = {i: v for (i, v), x in X.items() if sv.Value(x) == 1}
    order = {v: sorted((i for i in Sv if crane[i] == v), key=lambda i: Sv[i]) for v in inst.cranes}
    obj_val = objective_of(inst, Sv)
    bound = sv.BestObjectiveBound() / 1000 * unit
    return Solution(status, obj_val, Sv, crane, order, took, bound, n_bin)

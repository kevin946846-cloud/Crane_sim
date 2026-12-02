"""Rolling-horizon policies: P2 (case 1, trucks known at block arrival) and P4 (case 2, known at gate-in).

When: P2 replans when a truck reaches the block, P4 also when one passes the gate; both at the latest
``period_s`` after the previous plan.
State: each crane's task in progress is frozen (fixed crane, start so that it ends at the estimated end);
the first undispatched task of each crane's previous queue is pinned as that crane's next task.
Tasks: seaside tasks not started whose window opens within ``horizon_s`` (layer-1 order as precedences,
window end soft with penalty rho) and the rehandles on top of those loading boxes (before the LD; since
2026-11-17); the waiting trucks' GI/GO tasks and their remaining rehandles as separate
tasks; P4 also the trucks on their way (GI/GO from the expected arrival, rehandles from now). Rehandles may
be done by either crane (``sea_help``: mutual help; without it truck rehandles stay with the landside and
loading rehandles with the seaside crane). Background work stays outside the plan (same rule in every policy).
Objective: sum of truck task flow times (S + h - arrival) + rho * seaside lateness.
Scope: trucks are taken first come first served while their landside work (planned handling + an empty trip
each) fits in the horizon, at most ``max_tasks`` tasks; later trucks are appended to the landside queue in
arrival order (they could not start within the horizon anyway).
Solve: MP-ETD+ (native CP-SAT form) with a time limit, stopped early after ``stall_s`` without improvement.
Execution: each crane follows its queue in order; a task is started when it is ready (truck there or due
just in time, predecessors done); times in the plan are not enforced. If the head waits for a rehandle that
the plan gave to the other crane and nobody has started, the waiting crane does it itself. Before a task that is not ready the
crane may do background work that fits. The seaside crane never lets a truck-side task push back a
seaside task that is due; when one is due it first does the rehandles on top of it, and it never starts a
loading box while a rehandle above it is still unassigned. Empty queue -> the real-time rule (P2: P1, P4: P3).
v6 pre-moves (bay-to-bay, optional): planned like rehandles (the box's own job is planned at the pre-move's
target bay); a crane drops one it would not end in time; the seaside crane also fills gaps with pre-moves of
loading boxes beyond the horizon (as in the real-time rule).
Fallback: no solution -> previous queues are kept; no previous plan -> the real-time rule.

v4 options (2026-11-18, defaults = v3): ``exec_mode="time"`` also keeps a crane from leaving for a planned
task before its planned start (start - travel); late tasks simply start when ready (right shift).
``replan_events=False`` replans on the period only; ``period_s=math.inf`` with events on replans on events only.
Plan stability is recorded per plan (rehandles whose crane changed, tasks whose order changed) and the planned
start of each task in the last plan before it was dispatched (``plan_S``), for planned-vs-actual start.
"""
from __future__ import annotations

import math

from ..geometry import SEA, LAND
from ..model import Instance, MTask, solve
from ..sim.engine import Policy, TO_PICK, PICKING, TO_DROP, DROPPING
from .realtime import P1, P3, Background, SeaFixedOrder, sea_preds, b2b_ok, opt_b2b

EPS = 1e-9


class Rolling(Policy):
    name, case = "rolling", 1

    def __init__(self, horizon_s: float = 3600.0, period_s: float = 300.0, time_limit_s: float = 10.0,
                 solver: str = "CPSAT", max_tasks: int = 40, sea_help: bool = True, rho: float = 100.0,
                 stall_s: float | None = 1.0, empty_trip_s: float = 60.0, exec_mode: str = "sequence",
                 replan_events: bool = True):
        if exec_mode not in ("sequence", "time"):
            raise ValueError(f"exec_mode {exec_mode!r}")
        self.exec_mode, self.replan_events = exec_mode, replan_events
        self.horizon_s, self.period_s, self.time_limit_s = horizon_s, period_s, time_limit_s
        self.solver, self.max_tasks, self.sea_help, self.rho = solver, max_tasks, sea_help, rho
        self.stall_s, self.empty_trip_s = stall_s, empty_trip_s

    # ------------------------------------------------------------------ set-up
    def reset(self, sim):
        self.rule = P1() if self.case == 1 else P3()
        self.rule.reset(sim)
        self.sea_rule = SeaFixedOrder()
        self.sea_rule.reset(sim)
        self.bg = {SEA: Background(SEA), LAND: Background(LAND)}
        for b in self.bg.values():
            b.reset(sim)
        self.queue = {SEA: [], LAND: []}
        self.last_plan = -math.inf
        self.seen_arr = self.seen_gate = 0
        self.stats: list[dict] = []
        self.n_fallback = 0
        self.has_plan = False
        self.cur_S: dict = {}          # planned start of each task in the latest plan
        self.plan_S: dict = {}         # planned start in the last plan before the task was dispatched
        self.prev_plan = None          # (crane of each task, order per crane) of the latest plan

    # ------------------------------------------------------------------ triggers
    def on_tick(self, sim):
        t = sim.t
        arr, n = sim.trucks_by_arrival, self.seen_arr
        while n < len(arr) and arr[n].arrival <= t + EPS:
            n += 1
        new = n > self.seen_arr
        self.seen_arr = n
        if self.case == 2:
            g, m = sim.trucks_by_gate, self.seen_gate
            while m < len(g) and g[m].known_at <= t + EPS:
                m += 1
            new |= m > self.seen_gate
            self.seen_gate = m
        if (new and self.replan_events) or t >= self.last_plan + self.period_s - EPS:
            self.replan(sim)

    # ------------------------------------------------------------------ planning
    def _end_estimate(self, sim, c, tk):
        p, t = sim.p, sim.t
        if c.phase == TO_PICK:
            start = max(t + abs(c.pos - tk.l1) * p.t_hat, tk.release)
            return start + tk.h_plan(p)
        if c.phase == PICKING:
            return t + max(c.left, 0.0) + abs(tk.l2 - tk.l1) * p.t_hat + tk.lam2_plan
        if c.phase == TO_DROP:
            arrive = t + abs(c.pos - tk.l2) * p.t_hat
            if tk.kind == "LD":
                arrive = max(arrive, tk.agv_arrival)
            return arrive + tk.lam2_plan
        if c.phase == DROPPING:
            return t + max(c.left, 0.0)
        return t

    def _trucks_in_scope(self, sim):
        t = sim.t
        out = [tr for tr in sim.trucks_by_arrival[:self.seen_arr] if sim.remaining(tr)]
        if self.case == 2:
            out += [tr for tr in sim.trucks_by_gate[:self.seen_gate] if tr.arrival > t + EPS and sim.remaining(tr)]
        return out

    def replan(self, sim):
        t0, p, T = sim.t, sim.p, sim.tasks
        self.last_plan = t0
        mt, prec, ids = [], [], set()
        start = {}
        for v, c in sim.cranes.items():
            if c.task is not None and T[c.task].kind != "BG":
                tk = T[c.task]
                e = self._end_estimate(sim, c, tk)
                mt.append(MTask(tk.id, tk.l1, tk.l2, tk.lam1_plan, tk.lam2_plan, (v,), fixed_start=e - tk.h_plan(p),
                                fixed_crane=v))
                ids.add(tk.id)
                start[v] = (tk.l2, e)
            elif c.task is not None:                                   # background move: crane busy until it ends
                tk = T[c.task]
                start[v] = (tk.l2, self._end_estimate(sim, c, tk))
            else:
                start[v] = (c.pos, t0)
        pinned = {}
        for v in (SEA, LAND):
            for tid in self.queue[v]:
                if T[tid].dispatch is None:
                    pinned[tid] = v
                    break
        # seaside tasks in the horizon, in layer-1 order
        sea = [i for i in sim.sea_order if T[i].dispatch is None and T[i].a <= t0 + self.horizon_s]
        if getattr(sim, "yard", None) is not None:
            # v5: a seaside box stacked above another one goes first, even if the seaside order (shifted by
            # QC feedback) says otherwise; it is pulled into the plan if it lies beyond the horizon
            seen, order = set(), []

            def visit(i):
                if i in seen:
                    return
                seen.add(i)
                for qt in sea_preds(sim, T[i]):
                    visit(qt.id)
                order.append(i)
            for i in sea:
                visit(i)
            sea = order
        prev = None
        n_ldrh = 0
        for i in sea:
            tk = T[i]
            # rehandles on top of a loading box: either crane (sea_help) or the seaside crane alone, before the LD
            for r in tk.rehandles:
                rt = T[r]
                if rt.dispatch is not None or r in ids:      # v5: a rehandle may be shared by two boxes
                    continue
                cr = (SEA, LAND) if self.sea_help else (SEA,)
                pv = pinned.get(r)
                mt.append(MTask(r, rt.l1, rt.l2, rt.lam1_plan, rt.lam2_plan, cr, a=t0,
                                fixed_crane=pv if pv in cr else None, pinned=pv in cr if pv else False))
                ids.add(r)
                n_ldrh += 1
            for r in tk.rehandles + [i]:
                if r != i and r not in ids:                  # v6: a skipped pre-move is not in the plan
                    continue
                for q in T[r].preds:
                    if q in ids and T[q].end is None:
                        prec.append((q, r, T[q].h_plan(p)))
            mt.append(MTask(i, self._l1(T, tk, ids), tk.l2, tk.lam1_plan, tk.lam2_plan, (SEA,), a=max(t0, tk.a), b=tk.b,
                            fixed_crane=SEA if pinned.get(i) == SEA else None, pinned=pinned.get(i) == SEA))
            ids.add(i)
            if prev is not None:
                prec.append((prev, i, T[prev].h_plan(p)))
            prev = i
        # trucks, first come first served, while their landside work fits in the horizon (and the size limit)
        overflow = []
        work = 0.0
        cut_by_cap = False                     # first truck left out because of the task cap (not the horizon)
        for tr in self._trucks_in_scope(sim):
            todo = sim.remaining(tr)
            need = sum(T[i].h_plan(p) + self.empty_trip_s for i in todo)
            if overflow or (work > 0 and work + need > self.horizon_s) or len(mt) + len(todo) > self.max_tasks:
                if not overflow:
                    cut_by_cap = not (work > 0 and work + need > self.horizon_s)
                overflow.append(tr)
                continue
            work += need
            arrived = tr.arrival <= t0 + EPS
            r = tr.arrival if arrived else tr.expected_arrival
            for i in todo:
                if i in ids:                                  # v5: shared with a box already in the plan
                    continue
                tk = T[i]
                if tk.kind == "R":
                    cr = (SEA, LAND) if self.sea_help else (LAND,)
                    a, rr = t0, None
                else:
                    cr, a, rr = (LAND,), max(t0, r), r
                pv = pinned.get(i)
                mt.append(MTask(i, self._l1(T, tk, ids), tk.l2, tk.lam1_plan, tk.lam2_plan, cr, a=a, r=rr,
                                fixed_crane=pv if pv in cr else None, pinned=pv in cr if pv else False))
                ids.add(i)
            for i in todo:
                for q in T[i].preds:
                    if T[q].end is None and q in ids:
                        prec.append((q, i, T[q].h_plan(p)))
        if getattr(sim, "yard", None) is not None:
            # v5: precedences across boxes (a box waits for an outbound box on top, or for its own move)
            have = {(a, b) for a, b, _ in prec}
            for m in mt:
                for q in T[m.id].preds:
                    if q in ids and T[q].end is None and (q, m.id) not in have:
                        prec.append((q, m.id, T[q].h_plan(p)))
                        have.add((q, m.id))
        n_truck = sum(1 for m in mt if m.fixed_start is None and m.id not in sea)    # truck tasks + LD rehandles
        rec = {"t": t0, "n": len(mt), "n_truck_tasks": n_truck - n_ldrh, "n_ld_rh": n_ldrh, "n_sea": len(sea),
               "overflow_trucks": len(overflow), "overflow_cap": int(cut_by_cap)}
        if n_truck == 0:                       # nothing to decide: the seaside crane follows the seaside order
            self.queue = {SEA: [], LAND: []}
            self.has_plan = True
            rec.update(status="skipped", solve_s=0.0)
            self.stats.append(rec)
            return
        inst = Instance(mt, start, p, prec=prec, rho=self.rho, t0=t0)
        sol = solve(inst, self.solver, self.time_limit_s, plus=True, stall_s=self.stall_s)
        rec.update(status=sol.status, solve_s=sol.solve_s, objective=sol.objective, bound=sol.bound)
        if sol.ok:
            q = {v: [i for i in sol.order.get(v, []) if T[i].dispatch is None] for v in (SEA, LAND)}
            rec.update(self._stability(T, sol, q))
            self.cur_S = {i: s for i, s in sol.S.items() if T[i].dispatch is None}
            self.plan_S.update(self.cur_S)
            self.prev_plan = ({i: sol.crane[i] for v in q for i in q[v]}, {v: list(q[v]) for v in q})
            for tr in overflow:
                q[LAND] += sim.remaining(tr)
            self.queue = q
            self.has_plan = True
        else:
            self.n_fallback += 1
            rec["fallback"] = "previous" if self.has_plan else "rule"
        self.stats.append(rec)

    @staticmethod
    def _l1(T, tk, ids):
        """v6: an outbound box with a pre-move in the plan is planned at the pre-move's target bay."""
        for q in tk.preds:
            qt = T[q]
            if q in ids and getattr(qt, "b2b", False) and qt.end is None:
                return qt.l2
        return tk.l1

    def _stability(self, T, sol, q):
        """Change against the previous plan, over tasks in both plans and not yet dispatched."""
        if self.prev_plan is None:
            return {}
        pc, po = self.prev_plan
        now = {i: v for v in q for i in q[v]}
        common = [i for i in now if i in pc]
        rh = [i for i in common if T[i].kind == "R"]
        reorder = 0
        n_same = 0
        for v in (SEA, LAND):
            new_pos = {i: k for k, i in enumerate(q[v])}
            seq = [new_pos[i] for i in po.get(v, []) if i in new_pos and T[i].dispatch is None]
            n_same += len(seq)
            reorder += len(seq) - lis_len(seq)
        return {"stab_common": len(common), "stab_rh_common": len(rh),
                "stab_rh_switch": sum(pc[i] != now[i] for i in rh),
                "stab_same_crane": n_same, "stab_reorder": reorder}

    # ------------------------------------------------------------------ execution
    def _head(self, sim, v):
        q = self.queue[v]
        while q and sim.tasks[q[0]].dispatch is not None:
            q.pop(0)
        return sim.tasks[q[0]] if q else None

    def _ready_at(self, sim, v, tk):
        """Earliest time crane v should leave for tk (inf: waits for a predecessor of the other crane)."""
        if not sim.known(tk):
            return tk.info[f"case{self.case}"]
        if not sim.preds_done(tk):
            return math.inf
        travel = sim.travel(v, tk.l1)
        if tk.kind in ("DS", "LD"):
            return self._time_guard(tk, tk.release - travel, travel)
        if tk.kind in ("GI", "GO"):
            tr = sim.trucks[tk.truck_id]
            arr = tr.arrival if tr.arrival <= sim.t + EPS else tr.expected_arrival
            return self._time_guard(tk, arr - travel, travel)
        return self._time_guard(tk, sim.t, travel)

    def _time_guard(self, tk, ready, travel):
        """exec_mode "time": do not leave before the planned start of the latest plan (start - travel)."""
        if self.exec_mode == "time":
            s = self.cur_S.get(tk.id)
            if s is not None:
                return max(ready, s - travel)
        return ready

    def _open_pred(self, sim, v, tk):
        """First predecessor of tk (along its chain) that is not dispatched, known and startable by crane v."""
        T = sim.tasks
        for q in tk.preds:
            qt = T[q]
            if qt.end is not None or qt.dispatch is not None:
                continue
            deeper = self._open_pred(sim, v, qt)
            if deeper is not None:
                return deeper
            if v in qt.cranes and sim.known(qt) and sim.preds_done(qt) and b2b_ok(sim, qt, v):
                if v == SEA and qt.sea_id is None:   # helping with truck work only if seaside work is not delayed
                    nxt, due = self._sea_due(sim)
                    p = sim.p
                    if nxt is not None and sim.t + sim.travel(SEA, qt.l1) + qt.h_plan(p) + \
                            abs(qt.l2 - nxt.l1) * p.t_hat > due + EPS:
                        return None
                self.n_steal = getattr(self, "n_steal", 0) + 1
                return q
        return None

    def _sea_due(self, sim):
        nxt = self.sea_rule.next(sim)
        return (nxt, self.sea_rule.due(sim, nxt)) if nxt is not None else (None, math.inf)

    def select(self, sim, v):
        t, p = sim.t, sim.p
        if v == LAND:
            tid = self.bg[LAND].overdue(sim)
            if tid is not None:
                return tid
        head = self._head(sim, v) if self.has_plan else None
        while head is not None and opt_b2b(head) and sim.known(head) and sim.preds_done(head) \
                and not b2b_ok(sim, head, v):          # v6: a pre-move that would end too late is dropped
            head = self._head(sim, v)
        if head is None:
            if v == SEA:
                return self.sea_rule.select(sim)
            return self.rule.select(sim, LAND)
        if v == SEA:
            nxt, due = self._sea_due(sim)
            if head.kind not in ("DS", "LD") and nxt is not None:
                if t + EPS >= due:                                         # seaside work first
                    return self.sea_rule.job(sim, nxt)
                if t + sim.travel(SEA, head.l1) + head.h_plan(p) + abs(head.l2 - nxt.l1) * p.t_hat > due + EPS:
                    head = nxt                                             # the helping move would not fit
        ready = self._ready_at(sim, v, head)
        if t + EPS >= ready:
            return head.id
        steal = self._open_pred(sim, v, head)
        if steal is not None:                 # the head waits for a rehandle nobody has started: do it here
            return steal
        def fits(g):
            return t + sim.travel(v, g.l1) + g.h_plan(p) + abs(g.l2 - head.l1) * p.t_hat <= ready
        if v == SEA and ready < math.inf:
            nxt, due = self._sea_due(sim)

            def fits_sea(g):
                if not fits(g):
                    return False
                return nxt is None or t + sim.travel(SEA, g.l1) + g.h_plan(p) + abs(g.l2 - nxt.l1) * p.t_hat <= due
            m = self.sea_rule.b2b_gap(sim, fits_sea)
            if m is not None and m not in self.queue[LAND]:
                return m
        return self.bg[v].oldest(sim, fits)

    def park(self, sim, v):
        head = self._head(sim, v) if self.has_plan else None
        if head is not None:
            return head.l1
        return self.sea_rule.park(sim) if v == SEA else None

    def wakeup(self, sim):
        w = [self.last_plan + self.period_s]
        for v in (SEA, LAND):
            head = self._head(sim, v) if self.has_plan else None
            if head is not None:
                r = self._ready_at(sim, v, head)
                if r < math.inf:
                    w.append(r)
        nxt, due = self._sea_due(sim)
        if due < math.inf:
            w.append(due)
        rw = self.rule.wakeup(sim)
        if rw is not None:
            w.append(rw)
        w = [x for x in w if x > sim.t + EPS]
        return min(w) if w else None


def lis_len(seq) -> int:
    """Length of the longest increasing subsequence (distinct values)."""
    import bisect
    tails: list = []
    for x in seq:
        k = bisect.bisect_left(tails, x)
        if k == len(tails):
            tails.append(x)
        else:
            tails[k] = x
    return len(tails)


class P2(Rolling):
    name, case = "P2", 1


class P4(Rolling):
    name, case = "P4", 2


class P2L(Rolling):
    """P2 without seaside help: rehandles by the landside crane only (ablation)."""
    name, case = "P2L", 1

    def __init__(self, **kw):
        kw.setdefault("sea_help", False)
        super().__init__(**kw)


class P4L(Rolling):
    """P4 without seaside help: rehandles by the landside crane only (ablation)."""
    name, case = "P4L", 2

    def __init__(self, **kw):
        kw.setdefault("sea_help", False)
        super().__init__(**kw)

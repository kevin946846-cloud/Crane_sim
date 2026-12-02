"""Real-time dispatching rules (no optimisation): P1 (case 1) and P3 (case 2).

Seaside crane (both rules): seaside tasks in the fixed seaside order, dispatched just in time, i.e. when
the crane would reach the pick position by the task's release. A loading box with boxes on top: the crane
starts its rehandles so early that the box itself can be picked at the release (rehandle time worked
back from the window; team decision 2026-11-17); the landside crane never does them. In between it does its own background
work (oldest first) if the move fits before the next seaside task must start. While waiting it moves
towards the next task's pick position at idle priority (it can be pushed). It never helps with truck work.

Landside crane
  P1: overdue background work first (waiting longer than its due time), then trucks first come, first
      served by block arrival; the head truck's tasks are done one by one in their natural order (for each
      box: rehandles top first, then the box itself); then background work.
  P3: as P1, but when no truck is waiting it first does the next rehandle of the truck that has passed
      the gate earliest and is still on its way, and only then background work. It decides again after
      every move.

v6 (2026-12-02), bay-to-bay pre-moves (``yard b2b``), the same in every policy: a pre-move is optional work.
  Seaside crane: in a gap (as background work, before it) it pre-moves the next loading boxes that are free on
  top, if the move fits before the next seaside task must start; when a loading box is due, its pre-move is
  dropped if not started (the rehandle time worked back from the window leaves it out).
  Landside crane: P3 treats a pre-move like a rehandle of a truck on its way (only if it ends before the
  truck's expected arrival); P1 learns of it at block arrival, when it is dropped (too late).
"""
from __future__ import annotations

from ..geometry import SEA, LAND
from ..sim.engine import Policy


class Background:
    """Background work of one crane, oldest first."""

    SCAN = 10          # look at this many released tasks for one that fits

    def __init__(self, v):
        self.v, self.ptr = v, 0

    def reset(self, sim):
        self.ptr = 0

    def _released(self, sim):
        lst = sim.bg[self.v]
        while self.ptr < len(lst) and lst[self.ptr].dispatch is not None:
            self.ptr += 1
        for tk in lst[self.ptr:]:
            if tk.release > sim.t + 1e-9:
                return
            if tk.dispatch is None:
                yield tk

    def overdue(self, sim):
        for tk in self._released(sim):
            return tk.id if tk.b <= sim.t + 1e-9 else None
        return None

    def oldest(self, sim, fits=None):
        for k, tk in enumerate(self._released(sim)):
            if k >= self.SCAN:
                break
            if fits is None or fits(tk):
                return tk.id
        return None


def opt_b2b(tk) -> bool:
    """v6: an optional bay-to-bay pre-move."""
    return bool(getattr(tk, "b2b", False)) and not tk.b2b_locked


def b2b_ok(sim, tk, v) -> bool:
    """v6: crane v may start tk now (a pre-move that would end too late is skipped here)."""
    y = getattr(sim, "yard", None)
    return y is None or y.b2b_ok(tk, v)


def sea_preds(sim, tk, seen=None):
    """v5: seaside tasks not yet dispatched that tk waits for, directly or through rehandles."""
    seen = set() if seen is None else seen
    out = []
    for q in tk.preds:
        if q in seen:
            continue
        seen.add(q)
        qt = sim.tasks[q]
        if qt.end is not None or qt.dispatch is not None:
            continue
        if qt.kind in ("DS", "LD"):
            out.append(qt)
        elif qt.kind == "R":
            out += sea_preds(sim, qt, seen)
    return out


def first_free_sea(sim, tk):
    """v5: a seaside box under another seaside box that has to go first (stacked above it, possibly with
    other boxes between): that one first. The seaside order can change while the run goes (QC feedback),
    the stack cannot."""
    for qt in sea_preds(sim, tk):
        return first_free_sea(sim, qt)
    return tk


def open_pred(sim, tk, v):
    """v5: first predecessor of tk (depth first) that is not started, known and startable by crane v."""
    T = sim.tasks
    for q in tk.preds:
        qt = T[q]
        if qt.end is not None or qt.dispatch is not None:
            continue
        deeper = open_pred(sim, qt, v)
        if deeper is not None:
            return deeper
        if v in qt.cranes and sim.known(qt) and sim.preds_done(qt) and b2b_ok(sim, qt, v):
            return q
    return None


class SeaFixedOrder:
    """Seaside crane: fixed order, just in time; background work in the gaps."""

    def __init__(self):
        self.ptr = 0
        self.bg = Background(SEA)

    def reset(self, sim):
        self.ptr = 0
        self.bg.reset(sim)

    def next(self, sim):
        order = sim.sea_order
        while self.ptr < len(order) and sim.tasks[order[self.ptr]].dispatch is not None:
            self.ptr += 1
        if self.ptr >= len(order):
            return None
        tk = sim.tasks[order[self.ptr]]
        return first_free_sea(sim, tk) if getattr(sim, "yard", None) is not None else tk

    @staticmethod
    def rh_need(sim, tk):
        """Planned seconds for the loading box's rehandles not yet dispatched (each: move, then back)."""
        p = sim.p
        return sum(sim.tasks[r].h_plan(p) + abs(sim.tasks[r].l2 - tk.l1) * p.t_hat
                   for r in tk.rehandles if sim.tasks[r].dispatch is None and not opt_b2b(sim.tasks[r]))

    def due(self, sim, tk):
        """Time at which the crane must leave to have the box free and reach it by the release."""
        return tk.release - sim.travel(SEA, tk.l1) - self.rh_need(sim, tk)

    @staticmethod
    def job(sim, tk):
        """The seaside task itself once every rehandle on top of it is dispatched; before that its next
        rehandle if the seaside crane may start it now, else None (the other crane is still moving the box
        above: wait instead of standing at the LD, which nobody could then free)."""
        for r in tk.rehandles:
            rt = sim.tasks[r]
            if rt.dispatch is None and opt_b2b(rt):
                sim.yard.skip(r)                  # v6: due now: no time for the pre-move
                continue
            if rt.dispatch is None:
                return r if SEA in rt.cranes and sim.preds_done(rt) else None
        if getattr(sim, "yard", None) is not None:
            # v5: other predecessors (its own box to be moved first, an outbound box on top): never stand at
            # the box while a predecessor nobody has started is still open; start it here if possible
            T = sim.tasks
            if any(T[q].end is None and T[q].dispatch is None for q in tk.preds):
                return open_pred(sim, tk, SEA)
        return tk.id

    def select(self, sim):
        tk = self.next(sim)
        if tk is not None and sim.t + 1e-9 >= self.due(sim, tk):
            return self.job(sim, tk)
        p = sim.p

        def fits(g):
            if tk is None:
                return True
            done = sim.t + sim.travel(SEA, g.l1) + g.h_plan(p) + abs(g.l2 - tk.l1) * p.t_hat
            return done + self.rh_need(sim, tk) <= tk.release
        m = self.b2b_gap(sim, fits)
        if m is not None:
            return m
        return self.bg.oldest(sim, fits)

    SCAN_B2B = 30

    def b2b_gap(self, sim, fits):
        """v6: pre-move of the earliest coming loading box that is free on top, if it fits in the gap."""
        y = getattr(sim, "yard", None)
        if y is None or not y.b2b_open:
            return None
        T, order = sim.tasks, sim.sea_order
        k = 0
        for i in order[self.ptr:]:
            tk = T[i]
            if tk.dispatch is not None or tk.kind != "LD":
                continue
            k += 1
            if k > self.SCAN_B2B:
                break
            for r in tk.rehandles:
                rt = T[r]
                if rt.dispatch is None and opt_b2b(rt) and SEA in rt.cranes and sim.known(rt) \
                        and sim.preds_done(rt) and fits(rt) and b2b_ok(sim, rt, SEA):
                    return r
        return None

    def park(self, sim):
        tk = self.next(sim)
        return tk.l1 if tk is not None else None

    def wakeup(self, sim):
        tk = self.next(sim)
        return self.due(sim, tk) if tk is not None else None


class FifoTrucks:
    """Landside crane: trucks in order of block arrival, each truck's tasks in natural order."""

    def __init__(self):
        self.ptr = 0

    def reset(self, sim):
        self.ptr = 0

    def head(self, sim):
        """Earliest-arrived truck that still has undispatched tasks and is at the block now."""
        lst = sim.trucks_by_arrival
        while self.ptr < len(lst) and not sim.remaining(lst[self.ptr]):
            self.ptr += 1
        for tr in lst[self.ptr:]:
            if tr.arrival > sim.t + 1e-9:
                return None
            if sim.remaining(tr):
                return tr
        return None

    def select(self, sim):
        tr = self.head(sim)
        if tr is None:
            return None
        for tid in sim.remaining(tr):
            if sim.preds_done(sim.tasks[tid]):
                return tid
        if getattr(sim, "yard", None) is not None:
            # v5: the head truck may wait for a box of a later truck on top of its own: serve the next
            # arrived truck that can be served (first come, first served among those)
            for tr2 in sim.trucks_by_arrival[self.ptr:]:
                if tr2.arrival > sim.t + 1e-9:
                    break
                for tid in sim.remaining(tr2):
                    if sim.preds_done(sim.tasks[tid]):
                        return tid
        return None


class P1(Policy):
    name, case = "P1", 1

    def __init__(self):
        self.sea, self.land, self.land_bg = SeaFixedOrder(), FifoTrucks(), Background(LAND)

    def reset(self, sim):
        self.sea.reset(sim)
        self.land.reset(sim)
        self.land_bg.reset(sim)

    def truck_work(self, sim):
        return self.land.select(sim)

    def select(self, sim, v):
        if v == SEA:
            return self.sea.select(sim)
        for rule in (self.land_bg.overdue, self.truck_work, self.land_bg.oldest):
            tid = rule(sim)
            if tid is not None:
                return tid
        return None

    def park(self, sim, v):
        return self.sea.park(sim) if v == SEA else None

    def wakeup(self, sim):
        return self.sea.wakeup(sim)


class P3(P1):
    name, case = "P3", 2

    def __init__(self):
        super().__init__()
        self.gptr = 0

    def reset(self, sim):
        super().reset(sim)
        self.gptr = 0

    def pre_rehandle(self, sim):
        """Next rehandle of the earliest gated-in truck that is still travelling to the block."""
        lst = sim.trucks_by_gate
        while self.gptr < len(lst) and lst[self.gptr].arrival <= sim.t:
            self.gptr += 1                        # arrived trucks are FIFO's business
        for tr in lst[self.gptr:]:
            if tr.known_at > sim.t + 1e-9:
                break
            if tr.arrival <= sim.t + 1e-9:
                continue
            for rid in tr.rehandles:
                tk = sim.tasks[rid]
                if tk.dispatch is None and sim.known(tk) and sim.preds_done(tk) and b2b_ok(sim, tk, LAND):
                    return rid
        return None

    def truck_work(self, sim):
        tid = self.land.select(sim)
        return tid if tid is not None else self.pre_rehandle(sim)

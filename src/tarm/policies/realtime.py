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
        return sim.tasks[order[self.ptr]] if self.ptr < len(order) else None

    @staticmethod
    def rh_need(sim, tk):
        """Planned seconds for the loading box's rehandles not yet dispatched (each: move, then back)."""
        p = sim.p
        return sum(sim.tasks[r].h_plan(p) + abs(sim.tasks[r].l2 - tk.l1) * p.t_hat
                   for r in tk.rehandles if sim.tasks[r].dispatch is None)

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
            if rt.dispatch is None:
                return r if SEA in rt.cranes and sim.preds_done(rt) else None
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
        return self.bg.oldest(sim, fits)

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
                if tk.dispatch is None and sim.known(tk) and sim.preds_done(tk):
                    return rid
        return None

    def truck_work(self, sim):
        tid = self.land.select(sim)
        return tid if tid is not None else self.pre_rehandle(sim)


class P1S(P1):
    """P1 plus rule-based sharing (no optimisation, case 1 information).

    Seaside crane: its own seaside task when due (as P1); otherwise the next rehandle of the
    earliest-arrived waiting truck behind the one the landside crane is serving, if it fits before the next seaside
    task must start (same test as background work); otherwise background work.
    Landside crane: overdue background, trucks first come first served (as P1); when no truck task can
    start, the next rehandle of a loading box in the seaside order whose window opens within the next
    hour; then background work.
    """
    name, case = "P1S", 1
    LD_AHEAD_S = 3600.0

    def __init__(self):
        super().__init__()
        self.tptr = 0

    def reset(self, sim):
        super().reset(sim)
        self.tptr = 0

    def _fits_sea(self, sim, g):
        tk = self.sea.next(sim)
        if tk is None:
            return True
        p = sim.p
        done = sim.t + sim.travel(SEA, g.l1) + g.h_plan(p) + abs(g.l2 - tk.l1) * p.t_hat
        return done + self.sea.rh_need(sim, tk) <= tk.release

    def help_trucks(self, sim):
        lst = sim.trucks_by_arrival
        while self.tptr < len(lst) and not sim.remaining(lst[self.tptr]):
            self.tptr += 1
        head = self.land.head(sim)               # the truck the landside crane is serving: leave it alone
        for tr in lst[self.tptr:]:
            if tr.arrival > sim.t + 1e-9:
                return None
            if tr is head:
                continue
            for rid in tr.rehandles:
                rt = sim.tasks[rid]
                if rt.dispatch is not None:
                    continue
                if SEA in rt.cranes and sim.preds_done(rt) and self._fits_sea(sim, rt):
                    return rid
                break                              # next rehandle of this truck not startable: next truck
        return None

    def help_loading(self, sim):
        order, horizon = sim.sea_order, sim.t + self.LD_AHEAD_S
        for sid in order[self.sea.ptr:]:
            tk = sim.tasks[sid]
            if tk.dispatch is not None or not tk.rehandles:
                continue
            if tk.release > horizon:
                return None
            for r in tk.rehandles:
                rt = sim.tasks[r]
                if rt.dispatch is not None:
                    continue
                if LAND in rt.cranes and sim.preds_done(rt):
                    return r
                break
        return None

    def select(self, sim, v):
        if v == SEA:
            tk = self.sea.next(sim)
            if tk is not None and sim.t + 1e-9 >= self.sea.due(sim, tk):
                return self.sea.job(sim, tk)
            tid = self.help_trucks(sim)
            if tid is not None:
                return tid
            return self.sea.bg.oldest(sim, lambda g: self._fits_sea(sim, g))
        for rule in (self.land_bg.overdue, self.truck_work, self.help_loading, self.land_bg.oldest):
            tid = rule(sim)
            if tid is not None:
                return tid
        return None

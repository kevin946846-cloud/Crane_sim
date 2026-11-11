"""Real-time dispatching rules (no optimisation): P1 (case 1) and P3 (case 2).

Seaside crane (both rules): seaside tasks in the fixed seaside order, dispatched just in time, i.e. when
the crane would reach the pick position by the task's release. While waiting it moves towards the next
task's pick position at idle priority (it can be pushed). It never helps with truck work.

Landside crane
  P1: trucks first come, first served by block arrival. The head truck's tasks are done one by one in
      their natural order (for each box: rehandles top first, then the box itself).
  P3: as P1 while a truck is waiting at the block. When no truck is waiting, the crane does the next
      rehandle of the truck that has passed the gate earliest and is still on its way, then decides again.
"""
from __future__ import annotations

from ..geometry import SEA, LAND
from ..sim.engine import Policy


class SeaFixedOrder:
    """Seaside crane: fixed order, just in time."""

    def __init__(self):
        self.ptr = 0

    def reset(self, sim):
        self.ptr = 0

    def next(self, sim):
        order = sim.sea_order
        while self.ptr < len(order) and sim.tasks[order[self.ptr]].dispatch is not None:
            self.ptr += 1
        return sim.tasks[order[self.ptr]] if self.ptr < len(order) else None

    def due(self, sim, tk):
        """Time at which the crane must leave to reach the pick position by the release."""
        return tk.release - sim.travel(SEA, tk.l1)

    def select(self, sim):
        tk = self.next(sim)
        if tk is not None and sim.t + 1e-9 >= self.due(sim, tk):
            return tk.id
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
        return None


class P1(Policy):
    name, case = "P1", 1

    def __init__(self):
        self.sea, self.land = SeaFixedOrder(), FifoTrucks()

    def reset(self, sim):
        self.sea.reset(sim)
        self.land.reset(sim)

    def select(self, sim, v):
        return self.sea.select(sim) if v == SEA else self.land.select(sim)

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
            if tr.gate_in > sim.t + 1e-9:
                break
            if tr.arrival <= sim.t + 1e-9:
                continue
            for rid in tr.rehandles:
                tk = sim.tasks[rid]
                if tk.dispatch is None and sim.known(tk) and sim.preds_done(tk):
                    return rid
        return None

    def select(self, sim, v):
        if v == SEA:
            return self.sea.select(sim)
        tid = self.land.select(sim)
        return tid if tid is not None else self.pre_rehandle(sim)

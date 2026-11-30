"""Simulator of one twin-ARMG block: 1 s ticks, with jumps over quiet periods.

Crane cycle for one task: dispatch -> move to l1 -> pick (lam1) -> move loaded to l2 -> drop (lam2) -> idle.
  * A pick starts only at l1, after the task's release and after all its predecessors have ended.
  * An LD drop at the sea exchange waits for the AGV.
Safety: the gap between the crane centres never falls below ``delta``. Each tick the higher-priority crane
moves first (seaside task > truck task > rehandle > background work > idle; ties: earlier dispatch). If the other crane is in
the way it is pushed back, unless it is picking or dropping, in which case the mover stops at the
safety distance. The lower-priority crane then moves without coming closer than ``delta``.

Anti-starvation: a crane that has been kept from its target by the other crane for ``age_s`` seconds
gets right of way (ahead of seaside work) until it reaches that target. Without this rule a loaded
landside crane can wait for hours to reach the bays next to the sea exchange while the seaside crane
works without a break.

The policy decides what an idle crane does next (``select``) and where an idle crane waits (``park``).
"""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass, field

from ..geometry import Params, SEA, LAND
from .model import build, SIGMA

IDLE, TO_PICK, PICKING, TO_DROP, DROPPING = "idle", "to_pick", "picking", "to_drop", "dropping"
HANDLING = (PICKING, DROPPING)
ACC_KEYS = ("idle", "reposition", "empty_move", "loaded_move", "wait", "handling")
EPS = 1e-9


@dataclass
class Crane:
    v: int
    pos: float
    task: str | None = None
    phase: str = IDLE
    left: float = 0.0
    park: float | None = None
    blocked_since: float | None = None    # first tick the other crane kept it from its target (this episode)
    aged: bool = False                    # right of way granted (anti-starvation)
    acc: dict = field(default_factory=lambda: {k: 0.0 for k in ACC_KEYS})   # seconds in the statistics window
    bays: dict = field(default_factory=lambda: {"empty": 0.0, "loaded": 0.0})  # bays travelled in the window


class Policy:
    """Interface. Subclasses implement ``select``; the other hooks are optional."""
    name = "base"
    case = 1            # 1: truck information at block arrival, 2: at gate-in

    def reset(self, sim):
        pass

    def on_tick(self, sim):
        """Called at the start of every tick (rolling-horizon triggers)."""

    def select(self, sim, v):
        """Task id for idle crane v to start now, or None."""
        raise NotImplementedError

    def park(self, sim, v):
        """Position an idle crane v should move to (None: stay)."""
        return None

    def wakeup(self, sim):
        """Next time > sim.t at which the policy wants to be asked again even if nothing else happens."""
        return None

    def on_complete(self, sim, task):
        pass


class Simulator:
    def __init__(self, scenario, policy: Policy, params: Params | None = None, sigma: float = SIGMA,
                 sea_plan="mpetd", dt: float = 1.0, tail_cap_h: float = 12.0, log_every: float | None = None,
                 age_s: float = 180.0, qc_feedback: bool = True):
        self.sc = scenario
        self.p = params or Params()
        self.policy = policy
        self.dt = dt
        self.age_s = age_s
        self.n_aged = 0                   # anti-starvation episodes
        self.step = dt / self.p.t_hat
        self.tasks, self.trucks, self.sea_order = build(scenario, self.p, sigma, sea_plan)
        self.cranes = {SEA: Crane(SEA, float(scenario.crane_start["1"])),
                       LAND: Crane(LAND, float(scenario.crane_start["2"]))}
        measure = scenario.measure_s or (scenario.horizon_s - scenario.warmup_s)
        self.window = (scenario.warmup_s, scenario.warmup_s + measure)
        self.cap = scenario.horizon_s + tail_cap_h * 3600
        self.t = 0.0
        self.n_done = 0
        self.min_gap = math.inf
        self.trucks_by_arrival = sorted(self.trucks.values(), key=lambda tr: tr.arrival)
        self.trucks_by_gate = sorted(self.trucks.values(), key=lambda tr: tr.known_at)   # gate-in or booking (v4)
        self.bg = {v: sorted((t for t in self.tasks.values() if t.kind == "BG" and t.cranes == (v,)),
                             key=lambda t: t.release) for v in (SEA, LAND)}
        ev = set()
        for tk in self.tasks.values():
            ev.add(tk.release)
            ev.update(tk.info.values())
            if tk.agv_arrival is not None:
                ev.add(tk.agv_arrival)
            if tk.kind == "BG":
                ev.add(tk.b)                      # background work becomes overdue
        self.events = sorted(ev)
        # QC feedback: a late yard stops the quay crane, and the crane's later lifts (and their AGVs) come later
        link = getattr(scenario, "qc_link", None) or {}
        self.qc_feedback = bool(qc_feedback and link)
        self.travel_ld = float(link.get("travel_ld_s", 0.0))
        self.ds_buffer = float(link.get("ds_buffer_s", 0.0))
        self.qc_lifts: dict[str, list] = {}
        for tk in self.tasks.values():
            if tk.qc and tk.qc_time is not None:
                self.qc_lifts.setdefault(tk.qc, []).append(tk)
        for lst in self.qc_lifts.values():
            lst.sort(key=lambda t: t.qc_time)
        self.qc_stops: list[tuple] = []           # (time, qc, seconds, task id, kind)
        self.yard = None                          # v5: tracked stacks (scenario.yard), rehandles found at run time
        if getattr(scenario, "yard", None):
            from .yard import Yard
            self.yard = Yard(self, scenario.yard, sigma)
            self.events = sorted(set(self.events) | set(self.yard.times()))
        self.log_every = log_every
        self.log: list[tuple] = []
        self._next_log = 0.0
        self.deadlock = False
        self.ticks = 0
        self.jumps = 0

    # ------------------------------------------------------------------ helpers for policies
    def other(self, v):
        return LAND if v == SEA else SEA

    def travel(self, v, l):
        return abs(self.cranes[v].pos - l) * self.p.t_hat

    def preds_done(self, tk):
        return all(self.tasks[q].end is not None for q in tk.preds)

    def known(self, tk, case=None):
        return tk.info[f"case{case or self.policy.case}"] <= self.t + EPS

    def add_event(self, x: float):
        if x > self.t + EPS:
            bisect.insort(self.events, x)

    def remaining(self, tr):
        """Task ids of truck ``tr`` not yet dispatched, in its natural order."""
        return [i for i in tr.seq if self.tasks[i].dispatch is None]

    # ------------------------------------------------------------------ core
    def _dispatch(self, c: Crane, tid: str):
        tk = self.tasks[tid]
        if tk.dispatch is not None:
            raise RuntimeError(f"task {tid} dispatched twice")
        if c.v not in tk.cranes:
            raise RuntimeError(f"crane {c.v} may not do task {tid}")
        tk.dispatch, tk.crane = self.t, c.v
        c.task, c.phase, c.park = tid, TO_PICK, None
        c.blocked_since, c.aged = None, False

    def _try_start(self, c: Crane) -> bool:
        if c.task is None:
            return False
        tk = self.tasks[c.task]
        if c.phase == TO_PICK and abs(c.pos - tk.l1) < EPS and tk.release <= self.t + EPS and self.preds_done(tk):
            if self.yard is not None:
                self.yard.on_pick(tk)
            c.pos, c.phase, c.left = tk.l1, PICKING, tk.lam1
            tk.pick_start = self.t
            if self.qc_feedback and tk.kind == "DS" and tk.qc:
                self._qc_late(tk, self.t - tk.agv_arrival - self.ds_buffer)
            return True
        if c.phase == TO_DROP and abs(c.pos - tk.l2) < EPS and (tk.kind != "LD" or tk.agv_arrival <= self.t + EPS):
            if self.yard is not None and not self.yard.on_drop(tk):
                return False                      # no stack fits in this bay: drive on to tk.l2
            c.pos, c.phase, c.left = tk.l2, DROPPING, tk.lam2
            tk.drop_start = self.t
            return True
        return False

    def _finish(self, c: Crane, te: float):
        tk = self.tasks[c.task]
        tk.end = te
        self.n_done += 1
        if self.qc_feedback and tk.kind == "LD" and tk.qc:
            self._qc_late(tk, te + self.travel_ld - tk.qc_time)
        c.task, c.phase, c.left = None, IDLE, 0.0
        if tk.truck_id is not None:
            tr = self.trucks[tk.truck_id]
            if all(self.tasks[i].end is not None for i in tr.tasks):
                tr.done = max(self.tasks[i].end for i in tr.tasks)
        self.policy.on_complete(self, tk)

    def _qc_late(self, tk, late: float):
        """The yard is ``late`` seconds behind the QC for lift ``tk``: the QC stops that long, and every later
        lift of the same QC moves by the same amount (its QC time; and its AGV, window and release if the
        AGV has not come yet). The layer-1 order stays within each QC; across QCs the seaside order is
        re-sorted by window start, so the yard serves the other cranes' boxes while this one stands."""
        if late <= 1e-9:
            return
        self.qc_stops.append((self.t, tk.qc, late, tk.id, tk.kind))
        for j in self.qc_lifts.get(tk.qc, ()):
            if j is tk or j.qc_time <= tk.qc_time:
                continue
            j.qc_time += late
            if j.agv_arrival is not None and j.agv_arrival > self.t:
                j.agv_arrival += late
                j.a += late
                j.b += late
                if j.release > self.t:
                    j.release += late
                for x in (j.agv_arrival, j.release):
                    bisect.insort(self.events, x)
        self.sea_order.sort(key=lambda i: self.tasks[i].a)

    def _target(self, c: Crane):
        if c.phase == TO_PICK:
            return self.tasks[c.task].l1
        if c.phase == TO_DROP:
            return self.tasks[c.task].l2
        if c.phase == IDLE:
            return c.park
        return None

    def _prio(self, c: Crane):
        if c.aged:
            return (-1, c.blocked_since, c.v)
        if c.task is None:
            return (9, math.inf, c.v)
        tk = self.tasks[c.task]
        return (tk.priority, tk.dispatch, c.v)

    def _limits(self, v):
        return self.p.reach(v)

    def _move(self, fixed: set) -> dict:
        """Move cranes for one tick. Returns displacement per crane."""
        d = self.p.delta
        pos = {v: c.pos for v, c in self.cranes.items()}
        start = dict(pos)
        order = sorted(self.cranes.values(), key=self._prio)
        done, pushed = set(), set()
        for c in order:
            v, o = c.v, self.other(c.v)
            done.add(v)
            if v in fixed or v in pushed:          # a pushed crane has used this tick's travel
                continue
            tgt = self._target(c)
            if tgt is None or abs(tgt - pos[v]) < EPS:
                continue
            x = pos[v]
            dx = tgt - x
            nx = tgt if abs(dx) <= self.step + EPS else x + math.copysign(self.step, dx)
            lo, hi = self._limits(v)
            nx = min(max(nx, lo), hi)
            pushable = o not in fixed and o not in done
            if v == SEA and pos[o] < nx + d - EPS:
                if pushable:
                    no = min(nx + d, self.p.rail_max)
                    nx = no - d
                    pos[o] = no
                    pushed.add(o)
                else:
                    nx = pos[o] - d
            elif v == LAND and pos[o] > nx - d + EPS:
                if pushable:
                    no = max(nx - d, self.p.rail_min)
                    nx = no + d
                    pos[o] = no
                    pushed.add(o)
                else:
                    nx = pos[o] + d
            pos[v] = nx
        for v, c in self.cranes.items():
            c.pos = pos[v]
            tgt = self._target(c) if v not in fixed else None
            if tgt is None or abs(tgt - pos[v]) < EPS:
                c.blocked_since, c.aged = None, False                     # no target or arrived
            elif abs(tgt - start[v]) - abs(tgt - pos[v]) < min(self.step, abs(tgt - start[v])) - EPS:
                if c.blocked_since is None:                               # held back by the other crane
                    c.blocked_since = self.t
                if not c.aged and c.task is not None and self.t + self.dt - c.blocked_since >= self.age_s:
                    c.aged = True
                    self.n_aged += 1
            elif not c.aged:
                c.blocked_since = None
        gap = pos[LAND] - pos[SEA]
        if gap < self.min_gap:
            self.min_gap = gap
        return {v: abs(pos[v] - start[v]) for v in pos}

    def _overlap(self, t0, t1):
        w0, w1 = self.window
        return max(0.0, min(t1, w1) - max(t0, w0))

    def _account(self, c: Crane, kind: str, t0: float, t1: float):
        o = self._overlap(t0, t1)
        if o > 0:
            c.acc[kind] += o

    def _tick(self) -> bool:
        """Advance one tick from self.t. Returns True if anything happened."""
        t, dt = self.t, self.dt
        changed = False
        if self.yard is not None:
            self.yard.advance()
        self.policy.on_tick(self)
        for v in (SEA, LAND):
            c = self.cranes[v]
            if c.phase == IDLE:
                tid = self.policy.select(self, v)
                if tid is not None:
                    self._dispatch(c, tid)
                    changed = True
                else:
                    c.park = self.policy.park(self, v)
        for c in self.cranes.values():
            changed |= self._try_start(c)
        # handling
        fixed = set()
        for c in self.cranes.values():
            if c.phase in HANDLING:
                changed = True
                fixed.add(c.v)
                self._account(c, "handling", t, t + dt)
                c.left -= dt
                if c.left <= EPS:
                    te = t + dt + c.left
                    if c.phase == PICKING:
                        c.phase, c.left = TO_DROP, 0.0
                    else:
                        self._finish(c, te)
        # movement (cranes that were handling this tick stay where they are)
        moved = self._move(fixed)
        for v, c in self.cranes.items():
            if v in fixed:
                continue
            m = moved[v]
            tk = self.tasks[c.task] if c.task is not None else None
            if m > EPS:
                changed = True
                loaded = c.phase == TO_DROP
                kind = "loaded_move" if loaded else ("reposition" if tk is None else "empty_move")
                self._account(c, kind, t, t + dt)
                if self._overlap(t, t + dt) > 0:
                    c.bays["loaded" if loaded else "empty"] += m
                if tk is not None:
                    if loaded:
                        tk.t_loaded += dt
                    else:
                        tk.t_empty += dt
            else:
                self._account(c, "idle" if tk is None else "wait", t, t + dt)
                if tk is not None:
                    tk.t_wait += dt
        if self.log_every and t >= self._next_log:
            self._log()
            self._next_log = t + self.log_every
        self.t = t + dt
        self.ticks += 1
        return changed

    def _log(self):
        c1, c2 = self.cranes[SEA], self.cranes[LAND]
        self.log.append((self.t, c1.pos, c2.pos, c1.phase, c2.phase, c1.task, c2.task))

    def _jump(self, t_prev: float) -> bool:
        """Nothing happened in the last tick: skip to the next time anything can change."""
        if any(c.phase in HANDLING for c in self.cranes.values()):
            return True
        i = bisect.bisect_right(self.events, t_prev + EPS)
        nxt = self.events[i] if i < len(self.events) else math.inf
        w = self.policy.wakeup(self)
        if w is not None and w > t_prev + EPS:
            nxt = min(nxt, w)
        for c in self.cranes.values():               # a blocked crane gains right of way after age_s
            if c.blocked_since is not None and not c.aged and c.task is not None:
                nxt = min(nxt, max(self.t, c.blocked_since + self.age_s - self.dt))
        if nxt == math.inf:
            return False
        if nxt > self.t:
            for c in self.cranes.values():
                self._account(c, "idle" if c.task is None else "wait", self.t, nxt)
                if c.task is not None:
                    self.tasks[c.task].t_wait += nxt - self.t
            self.t = nxt
            self.jumps += 1
        return True

    def run(self):
        self.policy.reset(self)
        while (self.n_done < len(self.tasks) or (self.yard is not None and self.yard.pending())) \
                and self.t < self.cap:
            t_prev = self.t
            if not self._tick():
                if not self._jump(t_prev):
                    self.deadlock = True
                    break
        return self


def simulate(scenario, policy: Policy, **kw) -> Simulator:
    return Simulator(scenario, policy, **kw).run()

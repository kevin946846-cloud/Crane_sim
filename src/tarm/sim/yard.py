"""v5 (2026-12-01): the block's stacks, tracked while the simulation runs.

Rehandles are no longer drawn per box. The block holds stacks (bay x row, ``tiers`` high); boxes come in
(discharge, gate-in), go out (loading, gate-out) and are moved by rehandles, and the rehandles of an
outbound box are the boxes on top of it at the time.

When rehandles become known ("snapshot"):
  * export box (GO): when the terminal learns of the truck (gate-in), the same time for every policy;
  * loading box (LD): ``ld_know_h`` hours before its window opens (the QC plan).
At the snapshot the boxes on top become rehandle tasks (top first, each after the one above it) and the
outbound box waits for the last of them. From then on the stack is "frozen": no box is put on it until the
outbound box is gone, so the rehandles of a known box can only get fewer. The policies still learn of the
tasks at their own information time (P1/P2 at block arrival, P3/P4 at gate-in), so a policy decides when and
by which crane they are done, as before; how many there are now also depends on what happened before.

Boxes on top that are outbound themselves:
  * known and due no later than this box (expected truck arrival / window start): this box waits for that
    job instead (the crane takes the upper box out first);
  * otherwise moved like any other box; its own job then picks it at its new place.
A rehandle already planned for a box on top (by an outbound box higher up) is shared, not repeated.

Where a box goes (same rule in every policy, terminal information only):
  * rehandle: within ``reach`` bays of its bay, a stack that is not full, not frozen and not its own, chosen
    by (loading boxes below that leave before it, distance in bays to the aim, height): "fewest new
    rehandles". The aim (``dest="data"``, default) is a bay drawn from the data's shift distribution, fixed
    per rehandle, so moves keep the data's distances (and with them the calibrated rehandle time); with
    ``dest="nearest"`` the aim is the box's own bay (then nearly every move stays in its bay). The bay is
    chosen when the box is picked; the stack when the crane is there.
  * discharge / gate-in: its bay (from the data), the stack with the fewest loading boxes, then the lowest.
    Import boxes are not avoided: the terminal does not know when their truck will come.
  * no stack fits in the bay: the nearest bay with one (the crane drives on).
v6 (2026-12-02), ``b2b=True``: bay-to-bay pre-move ("B to B") of outbound boxes towards their exchange.
  * When: at the box's snapshot (GO: gate-in; LD: QC plan), if it can be brought at least ``b2b_min_gain``
    bays closer to its exchange (GO: landside, LD: seaside). Not if the box is to be moved anyway (it already
    has a rehandle for a box below it).
  * Task: a move of the box itself (kind "R", ``b2b=True``) after the rehandles on top of it and before its
    own job, to the bay nearest the exchange with a fitting stack (the same "fewest new rehandles" stack rule).
    Its own job then picks it at the new bay. Either crane may do it (the policies narrow, as for rehandles).
  * Optional: a pre-move nobody has started is dropped ("skipped": the box stays, the job picks it where it
    is) once it is too late, i.e. when the truck reaches the block (GO) or the loading box's release (LD), or
    when a policy finds it would not end before then. A pre-move that another box below now waits for (it
    clears that box too) is no longer optional.
  * Same rule for every policy. Who does it and when follows each policy's own rule (see the policies).
Background moves stay abstract (they do not change the tracked stacks). Handling times do not depend on the
row or tier (the calibrated means of tarm.geometry.Params are used, as in v4).
"""
from __future__ import annotations

import math
import zlib
from dataclasses import dataclass

import numpy as np

from ..geometry import SEA, LAND, make_task
from .model import SimTask, _noise

EPS = 1e-9
SLOTS = 40


@dataclass
class Box:
    id: str
    kind: str                     # LD, GO (leaves during the run), FILL (stays), IN (came in during the run)
    job: str | None               # task that takes it out (LD or GO); None for boxes that stay
    stack: tuple | None = None    # (bay, row); None while a crane holds it
    known: bool = False           # snapshot taken: its stack is frozen until it is gone
    rtask: str | None = None      # rehandle task that will move it (not yet picked)
    n_moves: int = 0
    pending_snap: bool = False    # snapshot due while a crane held it: taken at the drop
    b2b: str | None = None        # v6: its pre-move task (B to B), not yet picked


class Yard:
    def __init__(self, sim, cfg: dict, sigma: float):
        self.sim, self.sigma = sim, sigma
        self.rows, self.tiers = int(cfg["rows"]), int(cfg["tiers"])
        self.reach = int(cfg.get("reach", 10))
        # where a rehandled box goes: "data" = near a bay drawn from the data's shift distribution (the stack
        # by the rule), "nearest" = the rule alone (nearly always the same bay)
        self.dest = cfg.get("dest", "data")
        self.shift = {k: ([int(x) for x in d], np.array([float(v) for v in d.values()]))
                      for k, d in (cfg.get("shift") or {}).items()}
        self.ld_know = float(cfg.get("ld_know_h", 4.0)) * 3600
        self.b2b = bool(cfg.get("b2b", False))                   # v6: bay-to-bay pre-moves
        self.b2b_gain = int(cfg.get("b2b_min_gain", 5))
        self.b2b_open: list[str] = []                            # pre-moves not yet dispatched or skipped
        self.b2b_ids: list[str] = []                             # every pre-move created
        self.box: dict[str, Box] = {}
        self.stacks: dict[tuple, list] = {(b, r): [] for b in range(1, SLOTS + 1) for r in range(self.rows)}
        for key, lst in cfg["stacks"].items():
            b, r = (int(x) for x in key.split(","))
            for bid, kind, job in lst:
                self.box[bid] = Box(bid, kind, job, (b, r))
                self.stacks[(b, r)].append(bid)
        self.frozen = {st: 0 for st in self.stacks}
        T = sim.tasks
        snaps = []
        for bid, bx in self.box.items():
            if bx.job is None or bx.job not in T:
                continue
            tk = T[bx.job]
            tk.box = bid
            if tk.kind == "LD":
                snaps.append((max(0.0, tk.a - self.ld_know), bx.job))
            else:
                snaps.append((sim.trucks[tk.truck_id].known_at, bx.job))
        snaps.sort()
        self.snaps, self.k = snaps, 0
        self.found: dict[str, int] = {}      # outbound box -> rehandles found at its snapshot (own + shared)
        self.n_wait = 0                      # outbound boxes that waited for an outbound box above instead
        self.n_relocated_out = 0             # outbound boxes moved as a rehandle of another box
        self.n_redirect = 0                  # drops that had to go to another bay

    # ------------------------------------------------------------------ schedule
    def times(self):
        return [t for t, _ in self.snaps]

    def pending(self) -> bool:
        return self.k < len(self.snaps)

    def advance(self):
        t = self.sim.t
        while self.k < len(self.snaps) and self.snaps[self.k][0] <= t + EPS:
            self._snapshot(self.snaps[self.k][1])
            self.k += 1
        if self.b2b_open:
            self._b2b_expire()

    # ------------------------------------------------------------------ information
    def _leave(self, bx: Box) -> float:
        """When the terminal expects the box to leave (inf: not known)."""
        if bx.job is None:
            return math.inf
        tk = self.sim.tasks[bx.job]
        if tk.pick_start is not None:
            return math.inf
        if tk.kind == "LD":
            return float(tk.a)
        if bx.known:
            return float(self.sim.trucks[tk.truck_id].expected_arrival)
        return math.inf

    def _bad(self, st: tuple, leave: float) -> int:
        """Boxes in stack st the terminal knows will leave before ``leave`` (new rehandles if put on top)."""
        n = 0
        for bid in self.stacks[st]:
            y = self.box[bid]
            if y.kind == "LD" and self._leave(y) < leave:
                n += 1
        return n

    def _ok(self, st: tuple, exclude=None) -> bool:
        return st != exclude and len(self.stacks[st]) < self.tiers and self.frozen[st] == 0

    def _best_in_bay(self, bay: int, leave: float, exclude=None):
        best = None
        for r in range(self.rows):
            st = (bay, r)
            if not self._ok(st, exclude):
                continue
            key = (self._bad(st, leave), len(self.stacks[st]), r)
            if best is None or key < best[0]:
                best = (key, st)
        return best

    def _target_bay(self, rid: str, src_bay: int, kind: str) -> int:
        """v5 'data' destination: the bay the data's shift distribution gives (fixed per rehandle id)."""
        if self.dest != "data" or kind not in self.shift:
            return src_bay
        keys, w = self.shift[kind]
        r = np.random.default_rng([self.sim.sc.seed, zlib.crc32(rid.encode()), 11])
        s = keys[int(r.choice(len(keys), p=w / w.sum()))]
        return int(min(SLOTS, max(1, src_bay + s)))

    def _dest_bay(self, bx: Box, src: tuple, target: int | None = None) -> int:
        """Rehandle target bay: fewest new rehandles, then nearest to ``target`` (default: its own bay), then
        lowest stack."""
        leave = self._leave(bx)
        b0 = src[0]
        tb = b0 if target is None else target
        best = None
        for reach in (self.reach, SLOTS):
            for b in range(max(1, b0 - reach), min(SLOTS, b0 + reach) + 1):
                got = self._best_in_bay(b, leave, exclude=src)
                if got is None:
                    continue
                (bad, h, _r), _st = got
                key = (bad, abs(b - tb), h, b)
                if best is None or key < best[0]:
                    best = (key, b)
            if best is not None:
                return best[1]
        raise RuntimeError("block full: no stack for a rehandle")

    def _near_bay(self, bay: float, leave: float) -> int:
        b0 = int(round(bay))
        for d in range(0, SLOTS):
            for b in (b0 - d, b0 + d):
                if 1 <= b <= SLOTS and self._best_in_bay(b, leave) is not None:
                    return b
        raise RuntimeError("block full")

    # ------------------------------------------------------------------ snapshots
    def _owner(self, tk):
        sim = self.sim
        if tk.kind == "GO":
            tr = sim.trucks[tk.truck_id]
            return {"case1": tr.arrival, "case2": tr.known_at}, tr.known_at, tr.id, None
        t = sim.t
        return {"case1": t, "case2": t}, t, None, tk.id

    def _wait(self, upper: Box, lower: Box) -> bool:
        return self._leave(upper) <= self._leave(lower) + EPS

    def _snapshot(self, jid: str):
        sim = self.sim
        tk = sim.tasks[jid]
        bx = self.box[tk.box]
        if tk.dispatch is not None or bx.known:
            return
        if bx.stack is None:                  # a crane is moving it right now: take the snapshot at the drop
            bx.pending_snap = True
            return
        bx.known = True
        self.frozen[bx.stack] += 1
        self._chain(bx, tk)

    def _chain(self, bx: Box, tk):
        sim, T = self.sim, self.sim.tasks
        st = self.stacks[bx.stack]
        above = st[st.index(bx.id) + 1:]
        info, rel, truck_id, sea_id = self._owner(tk)
        last, mine = None, []
        for xid in reversed(above):                       # top first
            x = self.box[xid]
            if x.rtask is not None and T[x.rtask].pick_start is None:
                r = x.rtask                               # already planned by an outbound box higher up
                if getattr(T[r], "b2b", False):           # v6: its pre-move clears this box too: now required
                    T[r].b2b_locked = True
                self._share(r, info, rel)
                last = r
                mine.append(r)
                continue
            if x.known and x.job is not None and T[x.job].pick_start is None and \
                    (T[x.job].dispatch is not None or self._wait(x, bx)):
                last = x.job                              # take the upper outbound box out first
                self.n_wait += 1
                continue
            r = self._new_rehandle(x, [last] if last else [], info, rel, truck_id, sea_id)
            if x.job is not None and T[x.job].pick_start is None:
                T[x.job].preds.append(r)                  # that outbound box is picked at its new place
                self.n_relocated_out += 1
                if x.known:                               # its own job's crane may do the move too
                    self._share(r, *self._owner(T[x.job])[:2])
                    self._register(T[x.job], [r])
            last = r
            mine.append(r)
        if last is not None:
            tk.preds.append(last)
        self.found[tk.id] = len(mine)
        own = bx.rtask                                    # its own box is to be moved first (for a box below)
        if own is not None and T[own].pick_start is None:
            self._share(own, info, rel)
            mine = mine + [own]
        elif self.b2b and tk.kind in ("GO", "LD"):
            m = self._new_b2b(bx, tk, [last] if last else [], info, rel, truck_id, sea_id)
            if m is not None:
                tk.preds.append(m)
                mine = mine + [m]
        if tk.kind == "LD":
            tk.rehandles = []
        self._register(tk, mine)

    def _share(self, r: str, info: dict, rel: float):
        """A rehandle needed by one more box: known and releasable from the earliest of their times."""
        sim = self.sim
        rt = sim.tasks[r]
        for c, v in info.items():
            if v < rt.info[c]:
                rt.info[c] = v
                sim.add_event(v)
        if rel < rt.release:
            rt.release = rel
            sim.add_event(rel)

    def _register(self, tk, rids):
        """Put rehandles (in order) before the outbound box in its truck's sequence / its loading list."""
        if tk.kind == "GO":
            tr = self.sim.trucks[tk.truck_id]
            idx = tr.seq.index(tk.id)
            for r in rids:
                if r not in tr.seq:
                    tr.seq.insert(idx, r)
                    idx += 1
                else:
                    idx = max(idx, tr.seq.index(r) + 1)
                if r not in tr.rehandles:
                    tr.rehandles.append(r)
        else:
            for r in rids:
                if r not in tk.rehandles:
                    tk.rehandles.append(r)

    def _new_rehandle(self, x: Box, preds, info, rel, truck_id, sea_id) -> str:
        sim, p = self.sim, self.sim.p
        x.n_moves += 1
        rid = f"R{x.id}.{x.n_moves}"
        src = x.stack
        target = self._target_bay(rid, src[0], "ld" if sea_id is not None else "go")
        dst = self._dest_bay(x, src, target)
        base = make_task(rid, "R", src[0], p, to_bay=dst)
        f1, f2 = _noise(sim.sc.seed, rid, self.sigma)
        t = SimTask(rid, "R", base.l1, base.l2, base.lam1 * f1, base.lam2 * f2, base.lam1, base.lam2,
                    release=rel, info=dict(info), preds=list(preds), cranes=(SEA, LAND),
                    truck_id=truck_id, sea_id=sea_id)
        t.box = x.id
        t.rtarget = target
        sim.tasks[rid] = t
        x.rtask = rid
        sim.add_event(rel)
        for v in info.values():
            sim.add_event(v)
        return rid

    # ------------------------------------------------------------------ v6: bay-to-bay pre-moves
    def _io_bay(self, bx: Box, src: tuple, io: float) -> int | None:
        """Bay nearest the exchange ``io`` with a stack that fits (fewest new rehandles first), or None."""
        leave = self._leave(bx)
        best = None
        for b in range(1, SLOTS + 1):
            got = self._best_in_bay(b, leave, exclude=src)
            if got is None:
                continue
            (bad, h, _r), _st = got
            key = (bad, abs(b - io), h, b)
            if best is None or key < best[0]:
                best = (key, b)
        return None if best is None else best[1]

    def _new_b2b(self, bx: Box, tk, preds, info, rel, truck_id, sea_id) -> str | None:
        sim, p = self.sim, self.sim.p
        src = bx.stack
        io = tk.l2                                       # GO: landside exchange, LD: seaside exchange
        dst = self._io_bay(bx, src, io)
        if dst is None or abs(src[0] - io) - abs(dst - io) < self.b2b_gain:
            return None
        rid = f"B{bx.id}"
        base = make_task(rid, "R", src[0], p, to_bay=dst)
        f1, f2 = _noise(sim.sc.seed, rid, self.sigma)
        m = SimTask(rid, "R", base.l1, base.l2, base.lam1 * f1, base.lam2 * f2, base.lam1, base.lam2,
                    release=rel, info=dict(info), preds=list(preds), cranes=(SEA, LAND),
                    truck_id=truck_id, sea_id=sea_id)
        m.box, m.b2b, m.b2b_locked, m.b2b_owner, m.b2b_skipped = bx.id, True, False, tk.id, False
        m.b2b_from = src[0]
        sim.tasks[rid] = m
        bx.rtask = rid
        bx.b2b = rid
        self.b2b_open.append(rid)
        self.b2b_ids.append(rid)
        sim.add_event(rel)
        for v in info.values():
            sim.add_event(v)
        return rid

    def b2b_deadline(self, m) -> float:
        """Latest end of a pre-move: the truck's (expected) block arrival, or the loading box's release."""
        T = self.sim.tasks
        own = T[m.b2b_owner]
        if own.kind == "GO":
            tr = self.sim.trucks[own.truck_id]
            return tr.arrival if tr.arrival <= self.sim.t + EPS else tr.expected_arrival
        return own.release

    def b2b_ok(self, m, v) -> bool:
        """Crane v may start task m now: not a pre-move, or one that is still worth it (else it is skipped)."""
        if not getattr(m, "b2b", False) or m.b2b_locked:
            return True
        sim = self.sim
        if sim.t + sim.travel(v, m.l1) + m.h_plan(sim.p) <= self.b2b_deadline(m) + EPS:
            return True
        self.skip(m.id)
        return False

    def skip(self, rid: str):
        """Drop a pre-move nobody has started: the box stays, its job picks it where it is."""
        sim = self.sim
        m = sim.tasks[rid]
        if m.dispatch is not None or m.b2b_locked:
            return
        m.dispatch = m.end = sim.t
        m.b2b_skipped = True
        bx = self.box[m.box]
        if bx.rtask == rid:
            bx.rtask = None
        bx.b2b = None
        sim.n_done += 1
        if rid in self.b2b_open:
            self.b2b_open.remove(rid)

    def _b2b_expire(self):
        T, t = self.sim.tasks, self.sim.t
        for rid in list(self.b2b_open):
            m = T[rid]
            if m.dispatch is not None:
                self.b2b_open.remove(rid)
                continue
            if m.b2b_locked:
                continue
            own = T[m.b2b_owner]
            late = (self.sim.trucks[own.truck_id].arrival if own.kind == "GO" else own.release)
            if t + EPS >= late:
                self.skip(rid)

    # ------------------------------------------------------------------ crane hooks
    def on_pick(self, tk):
        """A crane starts to pick: the box leaves its stack (it must be on top)."""
        if tk.kind in ("DS", "GI"):
            if self._best_in_bay(int(round(tk.l2)), math.inf) is None:
                tk.l2 = float(self._near_bay(tk.l2, math.inf))
                self.n_redirect += 1
            return
        bid = getattr(tk, "box", None)
        if bid is None:
            return
        bx = self.box[bid]
        st = bx.stack
        lst = self.stacks[st]
        if not lst or lst[-1] != bid:
            raise RuntimeError(f"{tk.id}: box {bid} is not on top of {st} ({lst})")
        lst.pop()
        if bx.known:
            self.frozen[st] -= 1
        bx.stack = None
        if tk.kind == "R":
            bx.rtask = None
            if getattr(tk, "b2b", False):                 # v6: towards its exchange
                bx.b2b = None
                d = self._io_bay(bx, st, self.sim.tasks[tk.b2b_owner].l2)
                tk.l2 = float(d if d is not None else self._dest_bay(bx, st))
            else:
                tk.l2 = float(self._dest_bay(bx, st, getattr(tk, "rtarget", None)))

    def on_drop(self, tk) -> bool:
        """The crane is at tk.l2 and about to drop. False: no stack fits here, tk.l2 now names another bay."""
        if tk.kind in ("DS", "GI"):
            bx = Box(f"I{tk.id}", "IN", None)
            self.box[bx.id] = bx
        elif tk.kind == "R":
            bx = self.box[tk.box]
        else:
            return True
        leave = self._leave(bx)
        got = self._best_in_bay(int(round(tk.l2)), leave)
        if got is None:
            if tk.kind != "R":
                del self.box[bx.id]
            tk.l2 = float(self._near_bay(tk.l2, leave))
            self.n_redirect += 1
            return False
        st = got[1]
        self.stacks[st].append(bx.id)
        bx.stack = st
        if bx.known:
            self.frozen[st] += 1
        if bx.job is not None:
            self.sim.tasks[bx.job].l1 = float(st[0])      # its own job picks it here
        if bx.pending_snap:
            bx.pending_snap = False
            tk2 = self.sim.tasks[bx.job]
            if tk2.dispatch is None:
                bx.known = True
                self.frozen[st] += 1
                self._chain(bx, tk2)
        return True

    # ------------------------------------------------------------------ statistics
    def stats(self) -> dict:
        T = self.sim.tasks
        go = [n for j, n in self.found.items() if T[j].kind == "GO"]
        ld = [n for j, n in self.found.items() if T[j].kind == "LD"]
        heights = [len(v) for v in self.stacks.values()]

        def share(xs):
            return {str(k): sum(x == k for x in xs) / len(xs) for k in range(0, self.tiers)} if xs else {}
        return {"go_n": len(go), "go_mean": sum(go) / len(go) if go else 0.0, "go_share": share(go),
                "ld_n": len(ld), "ld_mean": sum(ld) / len(ld) if ld else 0.0, "ld_share": share(ld),
                "n_wait": self.n_wait, "n_relocated_out": self.n_relocated_out, "n_redirect": self.n_redirect,
                "fill_end": sum(heights) / (len(heights) * self.tiers), **self.b2b_stats()}

    def b2b_stats(self) -> dict:
        """v6: pre-moves created / done / skipped (all in the run), by crane, bays gained by the done ones."""
        T = self.sim.tasks
        ms = [T[i] for i in self.b2b_ids]
        done = [m for m in ms if not m.b2b_skipped and m.end is not None]
        out = {"b2b_n": len(ms), "b2b_done": len(done), "b2b_skipped": sum(m.b2b_skipped for m in ms),
               "b2b_locked": sum(m.b2b_locked for m in ms)}
        for kind in ("GO", "LD"):
            d = [m for m in done if T[m.b2b_owner].kind == kind]
            out[f"b2b_{kind.lower()}_n"] = sum(T[m.b2b_owner].kind == kind for m in ms)
            out[f"b2b_{kind.lower()}_done"] = len(d)
            out[f"b2b_{kind.lower()}_by_sea"] = sum(m.crane == SEA for m in d)
            out[f"b2b_{kind.lower()}_gain"] = (sum(abs(m.l1 - T[m.b2b_owner].l2) - abs(m.l2 - T[m.b2b_owner].l2)
                                                   for m in d) / len(d)) if d else 0.0
        return out

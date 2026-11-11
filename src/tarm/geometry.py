"""Block geometry, task durations and the non-interference model (ETD) for a twin ARMG block.

Layout (European configuration, Shin & Kim, Fig. 1d): positions along the rail are 40 ft bay numbers.
Storage bays 1..40, seaside exchange (AGV) at position 0, landside exchange (truck) at position 41.
Crane 1 is the seaside YC (always on the sea side), crane 2 the landside YC. They share one rail and
cannot pass each other; their centres must stay at least ``delta`` bays apart.

``delta`` follows the paper: delta = (gamma + 1) * |v - v'|. "Two empty bays between the cranes" means
gamma = 2, so delta = 3 for the two neighbouring cranes.

The ETD (extended temporal distance) is the minimum time between the completion of task tau on crane v
and the start of task tau' on crane v' that guarantees no interference (paper, Definitions 2-3,
Lemma 3, Theorem 1). Our tasks have different pick and drop times at each end (block, AGV, truck), so
``etd`` evaluates Definition 2 exactly with per-end handling times; with equal handling times it
reproduces the paper's closed form (``etd_closed_form``), which the tests check.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

SEA_IO = 0          # seaside exchange position
LAND_IO = 41        # landside exchange position
SEA, LAND = 1, 2    # crane indices: crane 1 sits on the sea side of crane 2


@dataclass(frozen=True)
class Params:
    """Physical parameters. Values are virtual (rounded and perturbed), not measured terminal values."""
    t_hat: float = 6.0          # seconds per 40 ft bay of gantry travel (average incl. acceleration)
    delta: int = 3              # minimum centre distance between the two cranes (2 empty bays)
    rail_min: int = -3          # crane 1 can park beyond the seaside exchange
    rail_max: int = 44          # crane 2 can park beyond the landside exchange
    # expected handling time (seconds) by end type: (pick, drop). Calibrated (tools/calibrate_handling.py)
    # so that, under the baseline rule P1 at load 1.0, the mean crane time per task type
    # (empty trip + pick + loaded travel + drop) matches the terminal mean for DS, LD, GI, GO and GO
    # rehandles, then rounded to 5 s. Covers trolley moves, hoisting over rows/tiers, locking, sensing
    # and remote intervention, which the bay-only travel model omits.
    handling: dict = field(default_factory=lambda: {
        "block": (75.0, 60.0),
        "agv": (50.0, 30.0),
        "truck": (95.0, 115.0),
        "bg": (75.0, 60.0),           # background work (housekeeping, relocation, ...), same calibration
    })

    def reach(self, v: int) -> tuple[float, float]:
        """Positions crane v can occupy given the other crane and the rail ends."""
        if v == SEA:
            return (self.rail_min, self.rail_max - self.delta)
        return (self.rail_min + self.delta, self.rail_max)


@dataclass(frozen=True)
class Task:
    """One crane task = one container moved from l1 to l2 (main job or rehandle)."""
    id: str
    kind: str            # DS, LD, GI, GO, R
    l1: float            # source position (bay; 0 = sea exchange, 41 = land exchange)
    l2: float            # target position
    lam1: float          # pick time at l1 (seconds)
    lam2: float          # drop time at l2 (seconds)

    @property
    def lmin(self) -> float:
        return min(self.l1, self.l2)

    @property
    def lmax(self) -> float:
        return max(self.l1, self.l2)

    def h(self, p: Params) -> float:
        """Duration: pick + loaded travel + drop."""
        return self.lam1 + abs(self.l2 - self.l1) * p.t_hat + self.lam2


END_TYPES = {
    # kind: (end type at l1, end type at l2)
    "DS": ("agv", "block"),
    "LD": ("block", "agv"),
    "GI": ("truck", "block"),
    "GO": ("block", "truck"),
    "R": ("block", "block"),
    "BG": ("bg", "bg"),             # background move inside the block, done by its own crane
}


def make_task(task_id: str, kind: str, bay: float, p: Params, to_bay: float | None = None) -> Task:
    """Build a task from its kind and storage bay (and the target bay for a rehandle)."""
    e1, e2 = END_TYPES[kind]
    lam1, lam2 = p.handling[e1][0], p.handling[e2][1]
    if kind == "DS":
        l1, l2 = SEA_IO, bay
    elif kind == "LD":
        l1, l2 = bay, SEA_IO
    elif kind == "GI":
        l1, l2 = LAND_IO, bay
    elif kind == "GO":
        l1, l2 = bay, LAND_IO
    elif kind in ("R", "BG"):
        if to_bay is None:
            raise ValueError("a rehandle or background move needs a target bay")
        l1, l2 = bay, to_bay
    else:
        raise ValueError(f"unknown task kind {kind}")
    return Task(task_id, kind, float(l1), float(l2), lam1, lam2)


# ---------------------------------------------------------------- non-interference -----------------------------
def potential_interference(t: Task, v: int, t2: Task, v2: int, p: Params) -> bool:
    """Definition 1: can assignments (t, v) and (t2, v2) interfere at all?"""
    if v == v2:
        return False
    d = p.delta * abs(v - v2)
    if v < v2:
        return t.lmax + d > t2.lmin
    return t.lmin - d < t2.lmax


def _earliest_at(t2: Task, l: float, p: Params) -> float:
    """Earliest time (relative to its start) at which the crane executing t2 is at position l."""
    if l == t2.l1:
        return 0.0
    return t2.lam1 + abs(l - t2.l1) * p.t_hat


def _candidates(lo: float, hi: float, extra: Iterable[float]) -> list[float]:
    pts = {lo, hi}
    for x in extra:
        if lo <= x <= hi:
            pts.add(x)
    return sorted(pts)


def etd(t: Task, v: int, t2: Task, v2: int, p: Params) -> float | None:
    """Extended temporal distance: minimum gap between completion of t on v and start of t2 on v2.

    Returns None when the two assignments cannot interfere (no constraint needed). Evaluated from
    Definition 2 with per-end handling times: the binding positions are the ends of the linear pieces,
    so it is enough to check l in {l'min, l'max, l1', l2'} and the region boundaries.
    """
    if not potential_interference(t, v, t2, v2, p):
        return None
    d = p.delta * abs(v - v2)
    h = t.h(p)
    eps = 1e-9

    if v < v2:
        # crane v must be below position l - d by the time crane v2 is at l
        def need(l: float) -> float | None:
            # time after completion of t needed before v2 may stand at l (None = no requirement)
            if t.l1 <= t.l2:                                   # Case 1
                return (t.l2 + d - l) * p.t_hat if l < t.l2 + d else None
            if l < t.l2 + d:                                   # Case 2, first branch
                return (t.l2 + d - l) * p.t_hat
            if l < t.l1 + d:                                   # Case 2, second branch (crane v still picking at l1)
                return (t.lam1 - h) + (t.l1 + d - l) * p.t_hat
            return None
        bounds = [t.l2 + d - eps, t.l2 + d, t.l1 + d - eps]
    else:
        def need(l: float) -> float | None:
            if t.l1 >= t.l2:                                   # Case 4
                return (l - t.l2 + d) * p.t_hat if l > t.l2 - d else None
            if l > t.l2 - d:                                   # Case 3, first branch
                return (l - t.l2 + d) * p.t_hat
            if l > t.l1 - d:                                   # Case 3, second branch
                return (t.lam1 - h) + (l - t.l1 + d) * p.t_hat
            return None
        bounds = [t.l2 - d + eps, t.l2 - d, t.l1 - d + eps]

    best = float("-inf")
    for l in _candidates(t2.lmin, t2.lmax, [t2.l1, t2.l2] + bounds):
        req = need(l)
        if req is None:
            continue
        best = max(best, req - _earliest_at(t2, l, p))
    return best if best > float("-inf") else None


def etd_closed_form(t: Task, v: int, t2: Task, v2: int, p: Params) -> float | None:
    """Paper Definition 3 (equal handling time lambda at both ends of both tasks)."""
    if not potential_interference(t, v, t2, v2, p):
        return None
    lam = t.lam1
    assert t.lam2 == lam and t2.lam1 == lam and t2.lam2 == lam, "closed form assumes one lambda"
    d = p.delta * abs(v - v2)
    if v < v2:
        base = (t.l2 + d - t2.l1) * p.t_hat
        if t.l2 + d > t2.l1:
            return base
        if t.l1 + d > t2.l1 or t.l2 + d > t2.l2:
            return base - lam
        return base - 2 * lam
    base = (t2.l1 - t.l2 + d) * p.t_hat
    if t.l2 - d < t2.l1:
        return base
    if t.l1 - d < t2.l1 or t.l2 - d < t2.l2:
        return base - lam
    return base - 2 * lam


def position(t: Task, start: float, time: float, p: Params) -> float | None:
    """Position of the crane executing t (started at ``start``) at ``time``; None outside the task."""
    rel = time - start
    if rel < 0 or rel > t.h(p) + 1e-9:
        return None
    if rel <= t.lam1:
        return t.l1
    travel = abs(t.l2 - t.l1) * p.t_hat
    if rel <= t.lam1 + travel:
        step = (rel - t.lam1) / p.t_hat
        return t.l1 + step if t.l2 >= t.l1 else t.l1 - step
    return t.l2

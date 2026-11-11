"""Small sampling helpers shared by the generators."""
from __future__ import annotations

import numpy as np

_X = np.linspace(0.01, 0.99, 99)


def draw_q(rng: np.random.Generator, q: list[float], n: int | None = None):
    """Inverse-CDF draw from a p1..p99 quantile array (outer 0.5 % extrapolated linearly)."""
    qa = np.asarray(q, float)
    u = rng.uniform(0.005, 0.995, n)
    v = np.interp(u, _X, qa)
    lo, hi = u < 0.01, u > 0.99
    v = np.where(lo, qa[0] - (0.01 - u) / 0.01 * (qa[1] - qa[0]), v)
    v = np.where(hi, qa[-1] + (u - 0.99) / 0.01 * (qa[-1] - qa[-2]), v)
    return v


def median_q(q: list[float]) -> float:
    return float(q[49])


def pick(rng: np.random.Generator, share: dict, n: int | None = None, cast=int):
    keys = list(share)
    p = np.array([share[k] for k in keys], float)
    idx = rng.choice(len(keys), size=n, p=p / p.sum())
    if n is None:
        return cast(keys[idx])
    return [cast(keys[i]) for i in idx]

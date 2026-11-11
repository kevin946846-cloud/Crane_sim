"""Small sampling helpers shared by the generators."""
from __future__ import annotations

import numpy as np

_X = np.linspace(0.01, 0.99, 99)


def q_at(q: list[float], u):
    """Inverse CDF of a p1..p99 quantile array at probability u in [0.005, 0.995] (outer 0.5 % linear)."""
    qa = np.asarray(q, float)
    u = np.clip(np.asarray(u, float), 0.005, 0.995)
    v = np.interp(u, _X, qa)
    lo, hi = u < 0.01, u > 0.99
    v = np.where(lo, qa[0] - (0.01 - u) / 0.01 * (qa[1] - qa[0]), v)
    v = np.where(hi, qa[-1] + (u - 0.99) / 0.01 * (qa[-1] - qa[-2]), v)
    return v


def draw_q(rng: np.random.Generator, q: list[float], n: int | None = None):
    """Inverse-CDF draw from a p1..p99 quantile array (outer 0.5 % extrapolated linearly)."""
    return q_at(q, rng.uniform(0.005, 0.995, n))


def draw_copula(rng: np.random.Generator, qs: list, spearman) -> list[float]:
    """One joint draw of several quantile-array marginals linked by a Gaussian copula.

    spearman: rank correlation matrix; converted to the normal copula correlation 2 sin(pi r / 6).
    """
    from math import erf, sqrt
    r = np.asarray(spearman, float)
    c = 2 * np.sin(np.pi * r / 6)
    np.fill_diagonal(c, 1.0)
    z = rng.multivariate_normal(np.zeros(len(qs)), c)
    u = [0.005 + 0.99 * 0.5 * (1 + erf(x / sqrt(2))) for x in z]
    return [float(q_at(q, ui)) for q, ui in zip(qs, u)]


def median_q(q: list[float]) -> float:
    return float(q[49])


def pick(rng: np.random.Generator, share: dict, n: int | None = None, cast=int):
    keys = list(share)
    p = np.array([share[k] for k in keys], float)
    idx = rng.choice(len(keys), size=n, p=p / p.sum())
    if n is None:
        return cast(keys[idx])
    return [cast(keys[i]) for i in idx]

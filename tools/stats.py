"""Paired comparison and Holm correction shared by the analysis scripts."""
import numpy as np
from scipy import stats


def paired(df, a, b, m, load, seeds=None):
    x = df[(df.policy == a) & (df.load == load)].set_index("seed")[m]
    y = df[(df.policy == b) & (df.load == load)].set_index("seed")[m]
    idx = x.index.intersection(y.index)
    if seeds is not None:
        idx = idx.intersection(seeds)
    d = (x[idx] - y[idx]).values
    n = len(d)
    if n < 2:
        return dict(n=n, mean=np.nan, sd=np.nan, hw=np.nan, p=np.nan, wins=0)
    sd = d.std(ddof=1)
    hw = stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)
    p = stats.ttest_1samp(d, 0).pvalue if sd > 0 else 0.0
    return dict(n=n, mean=d.mean(), sd=sd, hw=hw, p=p, wins=int((d < 0).sum()))


def holm(p):
    p = np.asarray(p, float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    m = len(p)
    run = 0.0
    for k, i in enumerate(order):
        run = max(run, (m - k) * p[i])
        adj[i] = min(1.0, run)
    return adj

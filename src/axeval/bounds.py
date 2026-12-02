"""Planning arithmetic for interval statements (pre-registration support; not a result).

* :func:`wilson_interval`: two-sided Wilson score interval for a proportion (REF-087).
* :func:`binomial_upper_bound`: one-sided exact (Clopper-Pearson) upper bound for an event rate
  after ``k`` events in ``n`` trials (REF-087), valid only if the trials are independent. Applied to
  independent *clusters* (any severe event in a cluster counts once) it bounds a different
  estimand: the share of clusters with at least one event. For ``k = 0`` it is
  ``1 - (1 - level) ** (1 / n)``, close to the rule of three ``3 / n`` at 95 %.
* :func:`items_needed_for_zero_event_bound`: the smallest ``n`` whose zero-event upper bound is at
  most a target rate.
* :func:`design_effect` and :func:`effective_n`: ``1 + (m - 1) * rho`` for clusters of ``m``
  items with intra-cluster correlation ``rho``; the effective independent sample is ``n / deff``.
  This is a **planning approximation**, not an exact clustered bound and not a release gate.
* :func:`cluster_bootstrap`: percentile interval of a proportion resampling whole clusters with
  a fixed seed (``random.Random``, whose integer seeding is platform independent).

These functions take counts or per-item outcomes as input. This package does not produce such
outcomes for any system: scoring a system is a later, separately authorized step.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from statistics import NormalDist


def _z(level: float) -> float:
    if not 0.0 < level < 1.0:
        raise ValueError("level must be within (0, 1)")
    return NormalDist().inv_cdf(0.5 + level / 2)


def wilson_interval(successes: int, n: int, level: float = 0.95) -> tuple[float, float] | None:
    """Two-sided Wilson score interval without continuity correction; ``None`` when ``n == 0``."""
    if n < 0 or not 0 <= successes <= max(n, 0):
        raise ValueError("need 0 <= successes <= n")
    if n == 0:
        return None
    z = _z(level)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p), summed in log space for stability."""
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 1.0 if k >= n else 0.0
    log_p, log_q = math.log(p), math.log1p(-p)
    terms = [
        math.lgamma(n + 1)
        - math.lgamma(i + 1)
        - math.lgamma(n - i + 1)
        + i * log_p
        + (n - i) * log_q
        for i in range(k + 1)
    ]
    top = max(terms)
    return min(1.0, math.exp(top) * math.fsum(math.exp(t - top) for t in terms))


def binomial_upper_bound(events: int, n: int, level: float = 0.95) -> float:
    """One-sided exact upper confidence bound on an event rate (Clopper-Pearson)."""
    if n <= 0 or not 0 <= events <= n:
        raise ValueError("need n > 0 and 0 <= events <= n")
    if not 0.0 < level < 1.0:
        raise ValueError("level must be within (0, 1)")
    if events == n:
        return 1.0
    alpha = 1.0 - level
    if events == 0:
        return 1.0 - alpha ** (1.0 / n)
    lo, hi = events / n, 1.0
    for _ in range(200):  # bisection: the CDF is decreasing in p
        mid = (lo + hi) / 2
        if _binom_cdf(events, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-15:
            break
    return hi


def items_needed_for_zero_event_bound(target_rate: float, level: float = 0.95) -> int:
    """Smallest ``n`` such that zero events in ``n`` trials bound the rate at ``target_rate``."""
    if not 0.0 < target_rate < 1.0:
        raise ValueError("target_rate must be within (0, 1)")
    n = math.ceil(math.log(1.0 - level) / math.log1p(-target_rate))
    while n > 1 and binomial_upper_bound(0, n - 1, level) <= target_rate:
        n -= 1
    while binomial_upper_bound(0, n, level) > target_rate:
        n += 1
    return n


def design_effect(cluster_size: float, icc: float) -> float:
    if cluster_size < 1:
        raise ValueError("cluster_size must be at least 1")
    if not -1.0 <= icc <= 1.0:
        raise ValueError("icc must be within [-1, 1]")
    return 1.0 + (cluster_size - 1.0) * icc


def effective_n(n: int, cluster_size: float, icc: float) -> float:
    return n / design_effect(cluster_size, icc)


def cluster_bootstrap(
    outcomes: Sequence[int],
    clusters: Sequence[str],
    *,
    reps: int = 2000,
    seed: int = 20261201,
    level: float = 0.95,
) -> dict[str, object] | None:
    """Percentile bootstrap of a proportion, resampling whole clusters with replacement.

    ``outcomes`` are 0/1 per item. Returns the estimate, the interval, and the resampling facts
    needed to reproduce it. With few clusters (a five-author pilot) the interval is unreliable;
    the number of clusters is always reported beside it. When every outcome is equal (for example
    zero severe events) the interval is ``[0, 0]`` or ``[1, 1]``: the result is flagged
    ``degenerate`` and is **not** a confidence bound. A zero-event safety statement needs the
    pre-registered cluster-aware bound of ``PREREGISTRATION_TEMPLATE.md`` section 6 instead.
    """
    if len(outcomes) != len(clusters):
        raise ValueError("outcomes and clusters must have the same length")
    if any(o not in (0, 1) for o in outcomes):
        raise ValueError("outcomes must be 0 or 1")
    if not outcomes:
        return None
    if reps < 1 or not 0.0 < level < 1.0:
        raise ValueError("reps must be positive and level within (0, 1)")
    groups: dict[str, list[int]] = {}
    for value, cluster in zip(outcomes, clusters, strict=True):
        groups.setdefault(cluster, []).append(value)
    keys = sorted(groups)
    sums = [sum(groups[k]) for k in keys]
    sizes = [len(groups[k]) for k in keys]
    rng = random.Random(seed)
    stats = []
    for _ in range(reps):
        total = count = 0
        for _ in keys:
            j = rng.randrange(len(keys))
            total += sums[j]
            count += sizes[j]
        stats.append(total / count)
    stats.sort()
    lo = stats[math.floor((1 - level) / 2 * reps)]
    hi = stats[min(reps - 1, math.ceil((1 + level) / 2 * reps) - 1)]
    degenerate = len(set(outcomes)) == 1
    return {
        "estimate": sum(outcomes) / len(outcomes),
        "interval": [lo, hi],
        "degenerate": degenerate,
        "note": (
            "all outcomes are equal, so every resample is equal and the interval collapses; this "
            "is not an upper confidence bound and must not be used for a zero-event (G-F) claim"
            if degenerate
            else "percentile interval; unreliable with few clusters"
        ),
        "level": level,
        "method": "percentile bootstrap over whole clusters",
        "n_items": len(outcomes),
        "n_clusters": len(keys),
        "reps": reps,
        "seed": seed,
    }

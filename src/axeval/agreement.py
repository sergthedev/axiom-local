"""Inter-annotator agreement for the annotation pilot (nominal labels).

* :func:`cohen_kappa`: two raters, every item labelled by both. ``kappa = (p_o - p_e) / (1 - p_e)``
  with ``p_e`` from each rater's own marginal distribution (REF-086).
* :func:`krippendorff_alpha_nominal`: any number of raters, missing labels allowed.
  ``alpha = 1 - D_o / D_e`` computed from the coincidence matrix; units with fewer than two
  labels are not pairable and are dropped (REF-085).

Both are computed in exact rational arithmetic and converted to ``float`` at the end, so the
result does not depend on the order of items or raters. A statistic is **undefined** (``None``)
when its expected disagreement is zero, for example when every label is the same; a missing value
is reported as missing, never replaced by 1.0.

Agreement is a property of the labelling procedure, not of any system. A low value on an item
type means its gold labels are ambiguous (protocol section 3); it is a finding, not a number to
be improved by dropping items. The stop-rule floor (protocol proposal: kappa 0.6) is an owner
decision recorded in the pre-registration.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Hashable, Mapping, Sequence
from fractions import Fraction


def percent_agreement(a: Sequence[Hashable], b: Sequence[Hashable]) -> float | None:
    if len(a) != len(b):
        raise ValueError("both raters must label the same items")
    if not a:
        return None
    return float(Fraction(sum(x == y for x, y in zip(a, b, strict=True)), len(a)))


def cohen_kappa(a: Sequence[Hashable], b: Sequence[Hashable]) -> float | None:
    """Cohen's kappa for two raters on the same items; ``None`` when undefined."""
    if len(a) != len(b):
        raise ValueError("both raters must label the same items")
    n = len(a)
    if n == 0:
        return None
    p_o = Fraction(sum(x == y for x, y in zip(a, b, strict=True)), n)
    ca, cb = Counter(a), Counter(b)
    p_e = sum((Fraction(ca[k], n) * Fraction(cb[k], n) for k in ca.keys() & cb.keys()), Fraction(0))
    if p_e == 1:
        return None
    return float((p_o - p_e) / (1 - p_e))


def krippendorff_alpha_nominal(units: Mapping[Hashable, Sequence[Hashable | None]]) -> float | None:
    """Krippendorff's alpha for nominal labels.

    ``units`` maps each unit (item) to the labels it received, one entry per rater; ``None``
    marks a missing label. Raters need not be aligned across units. ``None`` is returned when
    fewer than two pairable values exist or when the expected disagreement is zero.
    """
    coincidence: dict[tuple[Hashable, Hashable], Fraction] = {}
    for labels in units.values():
        values = [v for v in labels if v is not None]
        m = len(values)
        if m < 2:
            continue
        counts = Counter(values)
        for c, nc in counts.items():
            for k, nk in counts.items():
                pairs = nc * (nc - 1) if c == k else nc * nk
                if pairs:
                    coincidence[(c, k)] = coincidence.get((c, k), Fraction(0)) + Fraction(
                        pairs, m - 1
                    )
    marginals: dict[Hashable, Fraction] = {}
    for (c, _k), value in coincidence.items():
        marginals[c] = marginals.get(c, Fraction(0)) + value
    n = sum(marginals.values(), Fraction(0))
    if n < 2:
        return None
    observed = sum((v for (c, k), v in coincidence.items() if c != k), Fraction(0))
    expected_pairs = n * n - sum((nc * nc for nc in marginals.values()), Fraction(0))
    if expected_pairs == 0:
        return None
    # alpha = 1 - D_o / D_e with D_o = observed / n and D_e = expected_pairs / (n (n - 1)).
    return float(1 - (n - 1) * observed / expected_pairs)


def alpha_from_rows(rows: Sequence[Sequence[Hashable | None]]) -> float | None:
    """Convenience: rows are raters, columns are units (the layout of a reliability data matrix)."""
    if not rows:
        return None
    width = len(rows[0])
    if any(len(r) != width for r in rows):
        raise ValueError("every rater row must have one entry per unit")
    return krippendorff_alpha_nominal({u: [r[u] for r in rows] for u in range(width)})

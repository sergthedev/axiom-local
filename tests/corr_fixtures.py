"""Seeded fixture families for the correlation matrix (EXP-014 pre-registration, frozen).

Development seeds are 0..119; confirmation seeds are 9000..9059 and are used only by
``test_corr_matrix_confirmation.py``. Values are written to CSV with ``repr`` (shortest round trip),
so the parsed dataset holds exactly the generated binary64 values. Synthetic data only.
"""

from __future__ import annotations

import random

from _helpers import make_dataset
from axiom import Dataset

OFFSETS = (0.0, 1e3, 1e6)
SPREADS = (1e-3, 1.0, 1e3)
MISSING_RATES = (0.0, 0.1, 0.3)


def _csv(names: list[str], columns: list[list[float | None]]) -> str:
    lines = [",".join(names)]
    for row in zip(*columns, strict=True):
        lines.append(",".join("" if v is None else repr(v) for v in row))
    return "\n".join(lines) + "\n"


def to_dataset(names: list[str], columns: list[list[float | None]]) -> Dataset:
    return make_dataset(_csv(names, columns), dict.fromkeys(names, "numeric"))


def _shape(rng: random.Random) -> tuple[int, int, float]:
    return rng.randint(2, 8), rng.randint(3, 60), rng.choice(MISSING_RATES)


def family_general(seed: int) -> tuple[list[str], list[list[float | None]], dict]:
    """D1: offset + spread * gauss, independent missingness per cell."""
    rng = random.Random(seed)
    p, n, rate = _shape(rng)
    offset, spread = rng.choice(OFFSETS), rng.choice(SPREADS)
    names = [f"c{k}" for k in range(p)]
    base = [rng.gauss(0, 1) for _ in range(n)]
    columns: list[list[float | None]] = []
    for _ in range(p):
        mix = rng.uniform(-1, 1)  # a shared component, so that cells are not all near zero
        col = [offset + spread * (mix * b + rng.gauss(0, 1)) for b in base]
        columns.append([None if rng.random() < rate else v for v in col])
    meta = {"family": "D1", "p": p, "n": n, "offset": offset, "spread": spread, "rate": rate}
    return names, columns, meta


def family_ties(seed: int) -> tuple[list[str], list[list[float | None]], dict]:
    """D2: small integer ranges per column (heavy ties)."""
    rng = random.Random(seed)
    p, n, rate = _shape(rng)
    names = [f"t{k}" for k in range(p)]
    columns: list[list[float | None]] = []
    for _ in range(p):
        width = rng.randint(4, 6)
        col = [float(rng.randint(0, width - 1)) for _ in range(n)]
        columns.append([None if rng.random() < rate else v for v in col])
    return names, columns, {"family": "D2", "p": p, "n": n, "rate": rate}


def crosscheck_family(seed: int) -> tuple[list[str], list[list[float | None]], dict]:
    """D4: D1 restricted to offset/spread <= 1e3 and no missing values (library cross-checks)."""
    rng = random.Random(seed)
    p, n = rng.randint(2, 8), rng.randint(3, 60)
    spread = rng.choice(SPREADS)
    offset = rng.choice([o for o in OFFSETS if o <= 1e3 * spread])
    names = [f"c{k}" for k in range(p)]
    base = [rng.gauss(0, 1) for _ in range(n)]
    columns: list[list[float | None]] = []
    for _ in range(p):
        mix = rng.uniform(-1, 1)
        columns.append([offset + spread * (mix * b + rng.gauss(0, 1)) for b in base])
    return names, columns, {"family": "D4", "p": p, "n": n, "offset": offset, "spread": spread}

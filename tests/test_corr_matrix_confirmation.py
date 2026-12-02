"""EXP-014 confirmation (Issue #34): the frozen criteria on separately generated fixtures.

Seeds 9000..9059 of the D1 and D2 generators, disjoint from the development seeds 0..119. Written
and first run only after the pre-registration, the implementation and the development tests were
committed and passing; that first recorded run is in the EXP-014 manifest and its output is
preserved unchanged. This file is collected by ordinary ``pytest`` and by CI, so it runs again,
with the same seeds and the same frozen criterion, in every full-suite run: later runs are
regressions, not new confirmations, and the file is not tuned. The test prints one JSON summary
line (worst absolute error, cell counts) so a run can be recorded verbatim.
"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from corr_fixtures import family_general, family_ties
from test_corr_matrix import ORACLE_ABS, check_against_oracle, matrix, to_dataset

CONFIRMATION_SEEDS = range(9000, 9060)
FAMILIES = {"D1": family_general, "D2": family_ties}


@pytest.mark.parametrize("method", ["pearson", "spearman"])
@pytest.mark.parametrize("missing", ["pairwise", "listwise"])
@pytest.mark.parametrize("family", list(FAMILIES))
def test_confirmation_c1_to_c6(family: str, missing: str, method: str) -> None:
    worst = Decimal(0)
    cells = defined = 0
    for seed in CONFIRMATION_SEEDS:
        names, columns, _ = FAMILIES[family](seed)
        worst = max(worst, check_against_oracle(names, columns, method, missing))
        coef = matrix(to_dataset(names, columns), names, method, missing)["result"]["coefficients"]
        p = len(names)
        cells += p * (p - 1) // 2
        defined += sum(coef[i][j] is not None for i in range(p) for j in range(i + 1, p))
    summary = {
        "family": family,
        "missing": missing,
        "method": method,
        "seeds": [CONFIRMATION_SEEDS.start, CONFIRMATION_SEEDS.stop - 1],
        "off_diagonal_cells": cells,
        "defined_cells": defined,
        "worst_abs_error": float(worst),
    }
    print("EXP014_CONFIRMATION " + json.dumps(summary, sort_keys=True))
    assert worst <= ORACLE_ABS

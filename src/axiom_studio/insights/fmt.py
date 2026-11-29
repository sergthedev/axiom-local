"""Display rounding (documented, consistent, never applied to the stored result).

* counts and sizes: integers with a thousands separator (EN ``1,234``; TR ``1.234``);
* coefficients: fixed 3 decimals; shares: percent with 1 decimal;
* every other statistic (mean, median, quartiles, standard deviation, range, differences): 5 significant digits,
  grouped, decimal mark by language; scientific notation only below 1e-4 or from 1e9 on.

The exact Core value is always available next to the text in the evidence list.
"""

from __future__ import annotations

import math
from decimal import ROUND_HALF_EVEN, Decimal

STAT_SIG = 5


def _swap(text: str, language: str) -> str:
    if language == "tr":
        return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return text


def integer(value: int | float, language: str) -> str:
    return _swap(f"{int(value):,}", language)


def fixed(value: float, decimals: int, language: str) -> str:
    quant = Decimal(1).scaleb(-decimals)
    d = Decimal(repr(float(value))).quantize(quant, rounding=ROUND_HALF_EVEN)
    if d == 0:
        d = abs(d)  # no "-0.000"
    return _swap(f"{d:,.{decimals}f}", language)


def percent(share: float, language: str) -> str:
    body = fixed(share * 100.0, 1, language)
    return f"%{body}" if language == "tr" else f"{body}%"


def stat(value: float, language: str, sig: int = STAT_SIG) -> str:
    v = float(value)
    if v == 0 or not math.isfinite(v):
        return _swap("0" if v == 0 else str(v), language)
    if abs(v) < 1e-4 or abs(v) >= 1e9:
        return _swap(f"{v:.{sig - 1}e}", language)
    d = Decimal(repr(v))
    exponent = d.adjusted() - (sig - 1)
    q = d.quantize(Decimal(1).scaleb(exponent), rounding=ROUND_HALF_EVEN)
    decimals = max(0, -exponent)
    text = f"{q:,.{decimals}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return _swap(text, language)

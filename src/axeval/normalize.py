"""Text and header normalisation for leakage checks (independent of the router's normaliser).

Two levels, both deterministic and locale-independent:

* :func:`norm_case`: Unicode NFC, Turkish-aware lowercasing (``I`` -> ``ı``, ``İ`` -> ``i`` before
  the general lowercase), whitespace collapsed. Two texts equal at this level differ only in case
  and spacing.
* :func:`norm_fold`: additionally strips combining marks after NFKD, maps dotless ``ı`` to ``i``,
  and replaces every character that is not a letter or a digit by a space. This makes an
  ASCII-fied Turkish request (``sutun``) equal to its original (``sütun``), and removes
  punctuation. It is the level used for exact-duplicate and near-duplicate checks.

The Turkish mapping is applied to every language. That is intended: both sides of every
comparison receive the same mapping, and the folded level maps ``ı`` back to ``i``, so English
text compares consistently.
"""

from __future__ import annotations

import hashlib
import math
import unicodedata

_TR_UPPER = str.maketrans({"I": "ı", "İ": "i"})


def norm_case(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(_TR_UPPER).lower()
    return " ".join(text.split())


def norm_fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", norm_case(text))
    chars = []
    for ch in decomposed:
        if unicodedata.combining(ch):
            continue
        if ch == "ı":
            ch = "i"
        chars.append(ch if unicodedata.category(ch)[0] in "LN" else " ")
    return " ".join("".join(chars).split())


def header_set(headers: tuple[str, ...] | list[str]) -> frozenset[str]:
    """Folded header names as a set (column order and case do not matter)."""
    return frozenset(norm_fold(h) for h in headers if norm_fold(h))


def schema_fingerprint(headers: tuple[str, ...] | list[str]) -> str:
    """SHA-256 over the sorted folded header set: equal for layouts with the same columns."""
    payload = "\n".join(sorted(header_set(headers))).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def char_ngrams(text: str, n: int = 3) -> frozenset[str]:
    """Character n-grams of the folded text with one space of padding on each side."""
    padded = f" {norm_fold(text)} "
    if len(padded) < n:
        return frozenset({padded})
    return frozenset(padded[i : i + n] for i in range(len(padded) - n + 1))


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def edit_ratio_at_most(a: str, b: str, limit: float) -> float | None:
    """Levenshtein distance divided by ``max(len(a), len(b))`` if it is ``<= limit``, else ``None``.

    Exact (not approximate): the length filter and the diagonal band only skip cells whose
    distance already exceeds the limit. Inputs are compared as given; callers pass folded text.
    """
    longest = max(len(a), len(b))
    if longest == 0:
        return 0.0
    # The small epsilon keeps products such as 0.29 * 100 = 28.999... from losing a whole edit.
    budget = math.floor(limit * longest + 1e-9)
    if abs(len(a) - len(b)) > budget:
        return None
    if len(a) > len(b):
        a, b = b, a
    big = budget + 1
    previous = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        current = [big] * (len(b) + 1)
        if i <= budget:
            current[0] = i
        lo = max(1, i - budget)
        hi = min(len(b), i + budget)
        row_best = current[0]
        for j in range(lo, hi + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            value = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
            current[j] = min(value, big)
            row_best = min(row_best, current[j])
        if row_best > budget:
            return None
        previous = current
    distance = previous[len(b)]
    if distance > budget:
        return None
    return distance / longest

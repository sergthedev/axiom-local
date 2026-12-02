"""A mock-only logits adapter for the T3 token mask (FINAL-001 Q4; closes the adapter-side gaps G1, G2, G4, G6).

The T3 mask answers "which token ids may come next". A real decoder hands a *logits processor* the whole token
history (prompt included, with no prompt length) and a row of logits, and persists that processor for the whole
generation. This module defines, and tests with invented numbers only, the boundary between the two:

* the logits row is validated first (exact width, every value a finite number) and a row that fails changes nothing;
* the automaton is advanced exactly once per generated token, read from the **full** history after an explicit
  ``prompt_length``; any history that does not extend the previous one by exactly one token is refused;
* the observed token must be one the previous mask allowed (a token outside the mask is refused, never absorbed);
* a *set* of stop ids is treated together: all of them are allowed at an accepting state and none anywhere else, and
  every one of them ends the candidate;
* the logit width bounds the vocabulary: every vocabulary id and every stop id must fit in it, ids that exist in the
  logits but not in the vocabulary are always masked, and an empty allowed set fails closed;
* an aggregate vocabulary budget (bytes) is enforced next to the per-token and per-vocabulary caps of T3.

Nothing here imports or names a tokenizer, a model runtime or an array library, reads a file, or measures time. It is
**not wired into anything**: no real tokenizer or runtime has been inspected (T5 prerequisites P2 and P3 stay open), so
whether a real vocabulary satisfies these checks is unverified. One :class:`MaskedDecoder` serves one request and is
not reusable after the candidate ends.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Sequence
from typing import Any

from .constrain import MAX_VOCAB_TOKENS, MaskState, TokenMask

ERROR_CODES: tuple[str, ...] = (
    "invalid_config",
    "vocabulary_too_large",
    "logits_shape",
    "nonfinite_logits",
    "all_masked",
    "history_mismatch",
    "token_not_allowed",
    "finished",
)

MAX_LOGIT_WIDTH = MAX_VOCAB_TOKENS  # a logits row is never wider than T3's vocabulary bound
MAX_STOP_IDS = 8
MAX_VOCAB_BYTES = (
    8 * 1024 * 1024
)  # aggregate budget over all token byte strings (a provisional mock bound)


class AdapterError(Exception):
    """A refused configuration, logits row or token history. ``code`` is one of :data:`ERROR_CODES`."""

    def __init__(self, code: str, message: str) -> None:
        assert code in ERROR_CODES
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


class MaskedDecoder:
    """Per-request decoding state: turns ``(token history, logits)`` into a masked logits row."""

    def __init__(
        self,
        mask: TokenMask,
        *,
        logit_width: int,
        prompt_length: int,
        stop_ids: Collection[int],
        max_vocab_bytes: int = MAX_VOCAB_BYTES,
    ) -> None:
        if type(mask) is not TokenMask:
            raise AdapterError("invalid_config", "mask must be a TokenMask")
        if not _is_int(logit_width) or not 1 <= logit_width <= MAX_LOGIT_WIDTH:
            raise AdapterError("invalid_config", "logit_width must be an integer in [1, 262144]")
        if not _is_int(prompt_length) or prompt_length < 0:
            raise AdapterError("invalid_config", "prompt_length must be a non-negative integer")
        if not _is_int(max_vocab_bytes) or max_vocab_bytes <= 0:
            raise AdapterError("invalid_config", "max_vocab_bytes must be a positive integer")
        if not isinstance(stop_ids, (set, frozenset, list, tuple)) or not stop_ids:
            raise AdapterError("invalid_config", "stop_ids must be a non-empty collection")
        stops = list(stop_ids)
        if len(stops) > MAX_STOP_IDS or len(set(stops)) != len(stops) or not all(_is_int(s) for s in stops):  # fmt: skip
            raise AdapterError("invalid_config", "stop ids are at most 8 distinct integers")
        vocab = mask.vocabulary
        ids = {tid for tid, _ in vocab.tokens}
        if (
            any(not 0 <= s < logit_width for s in stops)
            or vocab.eos_id not in stops
            or set(stops) & (ids - {vocab.eos_id})
        ):
            raise AdapterError("invalid_config", "stop ids must fit the logits, include the mask's end id and no token")  # fmt: skip
        if ids and max(ids) >= logit_width:
            raise AdapterError("invalid_config", "a vocabulary id does not fit the logit width")
        if sum(len(data) for _, data in vocab.tokens) > max_vocab_bytes:
            raise AdapterError("vocabulary_too_large", "the vocabulary exceeds the aggregate byte budget")  # fmt: skip
        self._mask = mask
        self._width = logit_width
        self._prompt = prompt_length
        self._stops = frozenset(stops)
        self._eos = vocab.eos_id
        self._state: MaskState = mask.start()
        self._seen: list[int] = []  # generated tokens already consumed
        self._allowed: frozenset[int] | None = None  # what the previous call allowed

    @property
    def finished(self) -> bool:
        return self._state.finished

    def _consume(self, tokens: Sequence[int]) -> tuple[MaskState, list[int]] | None:
        """Validate the history and return the advanced state and generated list, or ``None`` before the first step."""
        if not isinstance(tokens, (list, tuple)) or len(tokens) < self._prompt:
            raise AdapterError("history_mismatch", "the history is shorter than the prompt")
        generated = list(tokens[self._prompt :])
        calls = len(self._seen) + (0 if self._allowed is None else 1)
        if self._allowed is None:
            if generated:
                raise AdapterError("history_mismatch", "generation has not started but tokens were generated")  # fmt: skip
            return None
        if len(generated) != calls or generated[:-1] != self._seen:
            raise AdapterError("history_mismatch", "the history must extend the previous one by exactly one token")  # fmt: skip
        token = generated[-1]
        if not _is_int(token) or not 0 <= token < self._width or token not in self._allowed:
            raise AdapterError("token_not_allowed", "the generated token was not allowed by the mask")  # fmt: skip
        return self._mask.advance(self._state, self._eos if token in self._stops else token), generated  # fmt: skip

    def process(self, tokens: Sequence[int], logits: Sequence[float]) -> list[float]:
        """The masked logits row for the next step. Raises :class:`AdapterError`; a refusal changes no state."""
        if not isinstance(logits, (list, tuple)) or len(logits) != self._width:
            raise AdapterError("logits_shape", "logits must be a sequence of exactly the logit width")  # fmt: skip
        for x in logits:
            if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
                raise AdapterError("nonfinite_logits", "every logit must be a finite number")
        if self._state.finished:
            raise AdapterError("finished", "the candidate is already complete")
        step = self._consume(tokens)
        state, seen = (self._state, self._seen) if step is None else step
        if state.finished:
            self._state, self._seen = state, seen
            raise AdapterError("finished", "the candidate is complete")
        raw = self._mask.allowed(state)
        allowed = {t for t in raw if t != self._eos} | (self._stops if self._eos in raw else set())
        allowed = {t for t in allowed if 0 <= t < self._width}
        if not allowed:
            raise AdapterError("all_masked", "no token is allowed")
        self._state, self._seen, self._allowed = state, seen, frozenset(allowed)
        return [x if i in allowed else -math.inf for i, x in enumerate(logits)]


__all__ = [
    "ERROR_CODES",
    "MAX_LOGIT_WIDTH",
    "MAX_STOP_IDS",
    "MAX_VOCAB_BYTES",
    "AdapterError",
    "MaskedDecoder",
]

# Issue #30 evidence: Guard preview lifetime consistency (INT-001B T0)

Focused follow-up to STUDIO-005 R1. Draft PR base: `feat/studio-005-product-excellence` at the pinned R1 head
`1a7c3fee820557c1d366225c45f8bb0a2832174d` (PR #26), not the INT-001A research branch (PR #29). Nothing was merged,
installed or force-pushed. No model was loaded, no generation, training, benchmark, timing run, held-out or
validation access, human data or download took place. All tests use purpose-built synthetic CSV fixtures.

## Question

The INT-001A architecture review (draft PR #29), reading the PR #26 code without running it, flagged that the Studio
service pointer `_latest_view` (the preview used by the read-only `preview_eligibility` projection) is not cleared when a
later request supersedes the preview and ignores the Guard's expiry. It reported no authorization bypass. This round
reproduces the suspicion by running the code, and fixes what is real.

## Reproduced vs not reproduced

Reproduced with ten failing tests on the unmodified R1 head (commit "reproduce the stale Studio preview pointer"):
a Guard clock and an executor spy were injected through normal service calls (`propose_plan`, `propose_rules`,
`edit_plan`, `cancel_preview`, `confirm_run`, `activate_dataset`, `preview_eligibility`).

| Scenario | Guard | R1 service `preview_eligibility` | Result |
|---|---|---|---|
| New Rules request ends in REJECT, CLARIFY or an instruction-cue rejection | old preview `superseded` | still returned counts | **reproduced** (3 tests) |
| `ax01_cancel` after such a request | old preview stays `superseded` | still returned counts | **reproduced** |
| `edit_plan` whose new plan fails binding | old preview `superseded`, no new one | still returned counts | **reproduced** |
| Age greater than the TTL (boundary: equal still accepted) | `preview_expired` | still returned counts | **reproduced** (2 tests) |
| `confirm_run` refused (expired) | preview `stale` | pointer kept, counts still returned | **reproduced** |
| Switch to another dataset and back | previews `stale` | `preview_not_current` (the pointer is cleared on activation) | not a defect; the test passes before and after |
| Request landing while counts are computed | `superseded` | counts reported | **reproduced** |
| A new request that opens a valid preview | old superseded, new current | pointer replaced | not a defect |
| Empty request (refused before the Guard opens a request) | old preview stays pending | still counted | not a defect, correct |
| Consume, cancel, close dataset, other session, wrong digest, wrong token | refused | refused | not a defect |

**No authorization bypass was found or claimed.** In every scenario `confirm_run` refused the old or expired token
with the Guard's own code (`preview_superseded`, `preview_expired`, `preview_stale`, `preview_cancelled`,
`preview_consumed`) and the executor spy recorded zero calls before an explicit valid confirmation. The defect was a
display-consistency defect: the eligibility projection could report counts for a preview that the Guard would no
longer let the person confirm.

Counts of the ten failures on R1: three supersession-by-request cases, the `ax01_cancel` case, the failed edit, two
expiry cases, the failed confirmation, the mid-projection request and the concurrent run. The other tests in the
file passed on R1, which shows what already worked (see the "not a defect" rows).

## Fix

1. **Read-only Guard query** (`axiom_router.guard`): `Guard.pending_preview(token) -> PreviewIdentity | None` and
   `Guard.ttl_seconds`. The query returns an identity only for a preview that `confirm` would still accept apart from
   the person's digest: pending, same dataset snapshot, schema and policy, and not expired by the Guard's own clock
   and TTL. It mints, changes, expires and consumes nothing and binds and executes nothing.
2. **Single definitions.** Expiry (`_expired`) and snapshot identity (`_matches_current`) are now private helpers used
   by both `confirm` and the query, so the two cannot drift. `confirm` keeps its order, codes and state transitions.
   Token semantics, the digest, the TTL value, plan binding, result serialization and the Passport are untouched.
3. **Service** (`axiom_studio.service`): `_latest_view` is removed. `preview_eligibility` binds to the Guard's answer
   (token, digest, plan hash, dataset raw and logical SHA-256, schema), computes the counts, then asks the Guard again
   and checks that the same Guard and active dataset are still in place; a preview that stopped being current meanwhile
   is refused with `preview_not_current` instead of reported. The service reads no private Guard field and keeps no
   TTL of its own: `ttl_seconds` in the confirmation now comes from `Guard.ttl_seconds` (it was the literal 900).
4. **Frontend**: unchanged. `EligibilityPreview` already ignores a late answer for another token and a new review
   replaces the displayed preview. No bridge or Rust allow-list change; the response shape is the same, and
   `ttl_seconds` serializes as `900.0` where it was `900`, which the interface rounds to minutes as before.

## Regression coverage

- `tests/test_studio_preview_lifetime.py` (27 tests): counts for all four methods; TTL taken from the Guard;
  supersession by a new request (valid, REJECT, CLARIFY, instruction-cue reject), by a failed request, cancel,
  failed edit and successful edit; expiry boundary (age equal to the TTL is current, one tick later is not) with a
  read-only check that the Guard still produces `preview_expired` then `preview_stale`; consume, cancel, failed
  confirmation, switch away and back, dataset close; wrong token, digest and dataset; exact replay (one dispatch and a
  second `preview_consumed`); a request landing mid-projection; concurrent projections against concurrent requests;
  and result hash and canonical core equal to a direct Core run for each operation after superseded and expired
  previews. Every refusal asserts the executor spy was not called.
- `tests/test_guard.py` (+4): the query reports the Guard's own record and TTL, follows every state change, has the
  same boundary as `confirm`, and is read-only (pending record state, digest and creation time unchanged, confirm
  unaffected).
- `tests/test_studio_display_ops.py`: the existing "preview leaves the Guard untouched" test no longer reads the removed
  private pointer; the existing result, plan, Passport and replay identity tests pass unchanged.

## Verification (local, this branch)

Local, on Linux with the locked environment (Python 3.12.3): `uv run pytest` gave 992 passed, 4 skipped (the macOS
app installer tests); `uv run ruff check .` and `uv run ruff format --check .` passed. The exact head and the CI run
(macOS and Windows) are in the PR description.

## Limitations

- The recheck narrows the race but cannot close it: a preview can expire or be superseded the instant after the
  answer is returned. The projection is advisory; `confirm_run` and the Guard remain the only authority.
- Expiry uses the Guard's monotonic clock, so the interface's "expires in N minutes" text is a display of the Guard's
  TTL, not a countdown, and the interface does not hide the preview when it expires. Confirming an expired preview
  is refused by the Guard with a clear code.
- Tests ran on Linux only; macOS and Windows CI are the PR checks. The `ttl_seconds` JSON number is now a float.
- The native Studio app was not rebuilt or driven; no screenshot is claimed.

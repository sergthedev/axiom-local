# FINAL-001 Q2: integration preparation plan (documentation only)

Issue #47 (master queue), task Q2. Branch: one new branch from the exact T1 head
`3379e322fbe9935b6481c5d0b7b53c4eb3f3238b` (PR #37 branch). **This is a plan and a read-only inventory. It is not a
composition, not a product build, and not an acceptance record.** No accepted branch, no pull request, no `main` and no
installed Studio was modified. No model, tokenizer, adapter, dataset or network resource was touched.

Q3 (the actual composition) stays gated: T1 exact-head Studio gate (or a Technical Lead-approved equivalent), final
Technical Lead acceptance of T6 and T7, and verification of every exact head below. None of those is claimed here.

## 1. Pinned inventory and ancestry (read from the remote on 2026-12-01)

| PR | Role | Exact head | Base (parent branch head) | Commits above base | Files changed vs base |
|---|---|---|---|---|---|
| #26 | Studio R1 | `1a7c3fee8205` | `main` (`92f11e9`), 45 commits ahead, 0 behind | n/a | n/a |
| #29 | research baseline | `15d31fcb2be4` | R1 | 1 | 24 |
| #36 | T0 Guard fix | `7cc1fcf10e17` | R1 | 2 | 11 |
| #37 | T1 | `3379e322fbe9` | #29 | 3 | 30 |
| #38 | T2 | `e606b44be4f8` | T1 | 3 | 16 |
| #39 | T3 | `0ac6fe03eb3d` | T2 | 2 | 15 (vs T2) |
| #41 | T4 | `749c0501646b` | T1 | 4 | 59 |
| #43 | T5 | `9e5ea7fede9e` | T1 | 2 | 5 |
| #44 | T6 | `7093e07e7c35` | T1 | 2 | 38 |
| #46 | T7 | `78dd70937a6a` (advanced from `137aeb96` by the review revision; read and recorded, not overwritten) | T1 | 3 + revision | 9 |

Ancestry: `main` <- R1 <- {#29 <- T1 <- {T2 <- T3, T4, T5, T6, T7}, T0}. T0 branches from R1, **not** from T1, so it is the
only branch that must be brought across the #29/T1 line. Every PR is an open draft; nothing is merged.

## 2. Read-only conflict inspection (what was actually done)

A scratch clone (outside the repository, discarded) merged the branches one at a time into a local, never-pushed branch
started at T1. This mutates nothing on the remote. Results:

| Merge onto T1 (+ previous clean merges) | Result | Files in conflict |
|---|---|---|
| T0 | **conflict** | `src/axiom_studio/service.py` (code), and the three append-only evidence files |
| T2 | clean | none |
| T3 (onto T2) | clean | none |
| T4 | conflict, evidence files only | `AI_CONTRIBUTIONS.md`, `CLAIMS.md`, `DEVELOPMENT_LOG.md` |
| T5 | conflict, evidence files only | `AI_CONTRIBUTIONS.md`, `DEVELOPMENT_LOG.md`, `INDEX.md` |
| T6 | conflict, evidence files only | the four evidence files |
| T7 | conflict, evidence files only | `CLAIMS.md`, `DEVELOPMENT_LOG.md`, `INDEX.md` |

(each tried individually on T1+T2+T3; a single failed merge was aborted before the next, so these conflicts are against
the shared base, not against each other).

Pairwise overlap of changed files across the independent tickets (computed by `git diff --name-only` per branch):

* **Code, real semantic overlap:**
  * T0 x T1 (and T0 x T4): `src/axiom_studio/service.py`; T0 x T4 also `src/axiom_router/guard.py`.
    T0 changes `Service._review` to take the `guard` as its first argument; T1 changes the same method to
    `_review(review, extra, *, route, pack, route_version)` and adds diagnostics at four call sites. The resolution is
    **not** textual: the merged signature must carry both (`guard` and the keyword-only route fields) and every call site
    must be updated. T4 additionally threads an `executor`/cancel flag through `Guard(...)` construction and adds
    `cancel_run`; T0 rewrites the preview lifetime in `guard.py`. These need a human-written resolution and re-running of
    both tickets' tests.
  * T4 x T6: `pyproject.toml` (T4 adds `scipy==1.18.1`; T6 adds `src/axeval` to the wheel package list) and `uv.lock`
    (T4 only). Independent lines; combine both. **No dependency is added by this plan**; T4's pin is already in its own
    reviewed branch and ADR 0019.
* **T4 changes the Insights producers that T7 guards.** T4 adds `corr_matrix` facts (`facts.py`, `texts.py`),
  bumps `TEMPLATE_VERSION` from `axiom.insight.templates/1` to `/2` ("existing wording unchanged"), widens the
  `l.undefined` condition in `compose.py`, and marks `corr_matrix` as deterministic-only in `insights_service.py`.
  Consequences for T7 (Q4 work, not done here): the verifier pins the template version and keys its analysis levels by
  four operations, so a `corr_matrix` result is currently an unsupported operation for it; the eight golden
  `insight_sha256` values it pins change if the version string is part of the hashed document (it is) and must be
  recorded as new goldens beside the old ones, never over them. The T4 "wording unchanged" claim should be checked by a
  test that old-operation sentences are byte-identical under `/2`.
* **Evidence and register files, append-only:** `docs/evidence/{AI_CONTRIBUTIONS,CLAIMS,DEVELOPMENT_LOG,INDEX}.md`
  conflict whenever two branches append at the end. Resolution is to keep both sets of rows in ticket order. Row text must
  not be edited; claim prefixes already avoid collisions (`C-INT`, `C-CP1`, `C-EVAL`, `C-VERIFY`).
* `README.md`, `REFERENCES.md`, `docs/architecture.md`, `docs/decisions/README.md` are touched by both T4 and T6;
  `REFERENCES.md` also by T5. No identifier collides: REF-079 (T4), REF-080 to REF-084 (T5), REF-085 to REF-087 (T6);
  ADR 0023 (T4), ADR 0024 (T6); ADR 0021 and 0022 stay reserved by T1 for the original TR ADRs. T7 uses no ADR and no REF.
  T2, T3 and T7 do not touch `src/axiom/` or the Studio frontend.

Dependency lock and engine identity: only T4 changes `pyproject.toml`/`uv.lock` (scipy) and `src/axiom/` (engine,
registry, passport schema). The Core's recorded identity field is `code.package_files_sha256`; it **will** change when T4
is composed. Old results and Passports keep their old identity and must remain readable and classified as produced by the
older engine (whether T4's tests already cover this was not examined in Q2; Q3 must establish it on the composed tree).

## 3. Composition order (each change applied exactly once, original commits and attribution preserved)

Gated by section 6. When Q3 is authorized, in a **fresh** branch from T1 `3379e322`:

1. T2, then T3 (clean, already a stack).
2. T4 (code-independent of T2/T3; resolve the evidence files).
3. T0 (the one code conflict; resolve `_review` and the Guard construction jointly with T4's `executor`/cancel changes).
   Doing T0 after T4 puts the hardest conflict where both sides' tests already run.
4. T5 (documentation only), T6 (draft tooling; wheel package list), T7 (verifier; then the Q4 scope below).

Rules: use merge commits of the exact reviewed heads (no cherry-pick that loses attribution, no rebase of source
branches, no force-push); record the composition manifest (source head, resulting commit, conflict files, resolution
rationale) in `docs/evidence/final-001/`; never edit a source branch or an acceptance record.

## 4. Test matrix for the composed candidate (Q3 and Q5)

| Layer | Command or check | Why |
|---|---|---|
| Core and router, whole Python suite | `uv run pytest` (locked env) | each ticket's baseline: T1 1046, T7 revision 1445 on its own branch; the composed count is whatever is measured, not summed |
| Lint and format | `uv run ruff check .`, `uv run ruff format --check .` | |
| Old/new legacy operation bytes | the eight T7 golden `insight_sha256` values (old template version) and a new set under `/2`; plus canonical result bytes of the four legacy operations unchanged | T4 changes the engine and template version |
| Passport and results compatibility | classification of old versus new engine identity, tamper and replay tests (to be written or located in Q3) | previous results stay readable |
| Guard | T0 preview lifetime and one-shot consent; T4 cancel (including the final cell); confirm, cancel, expiry, new request | the two tickets touch the same file |
| Understanding and verifier | T2 verdict (fail closed on blocked/insufficient/contradictory, no default method or k, no automatic execution); T3 mask tests (mock only); T7 (399 tests) | all offline, no model |
| Studio | `npm` lint, `tsc`, vitest, build; Rust tests | CI on macOS and Windows, and the Studio job that is currently starved of macOS runners |
| Exact-head CI | macOS Core, Windows Core, Studio for the composed head | recorded with run and job ids |

## 5. Rollback and staged native build plan

* **Rollback.** Source branches are never modified, so the candidate is disposable: close the integration draft PR and
  delete nothing. Installed Studio, user data, the intro asset (SHA-256 `3396a837640a223e2fd24eec88763aeb22aaaafa391ffbb8cb389742b8c29cf1`),
  the TR04 pack, adapter and runtime, and frozen PRs #11/#13/#15/#16 are not touched at any step. A staged build is
  produced to a separate directory with an isolated temporary profile; it never replaces the installed application.
* **Staged build (Q5, only if the existing tooling runs without installing anything).** Build with the repository's own
  scripts, record the exact commit, checksums of the artifacts, the toolchain versions and the machine (a cloud
  container is not the target Mac and is recorded as such), and run the app against synthetic CSVs only. If the native
  toolchain is unavailable here, Q5 records the blocker; no build is faked.

## 6. Gates, risks and missing prerequisites

| Gate or risk | State at this commit |
|---|---|
| T1 exact-head Studio CI | not green: the Studio job was cancelled with no runner assigned (see the CI note in Issue #47); T1 is "conditional" |
| T6 exact-head macOS Core | the earlier run was cancelled with no runner; one rerun requested; T6 is on HOLD |
| T7 Technical Lead acceptance | revised head pushed, review requested, **not accepted** |
| T0 x T1/T4 `service.py`, `guard.py` | genuine conflict, needs a written resolution and both ticket test suites |
| T7 verifier x T4 `corr_matrix`, template `/2` | verifier does not yet know the operation or the new version; Q4 |
| Three recorded template gaps (tied compare extremes, relate small-n caution, inclusive 0.8 wording) plus tied/truncated cluster extremes | still open; need a template version bump with old and new goldens and a Technical Lead decision on the descriptive caution policy ("ten" is provisional) |
| Real-runtime prerequisites (T5 gaps G1 to G7 and prerequisites P1 to P8) | all open: tokenizer reading, adapter between a T3 mask and the runtime processor, aggregate vocabulary and memory budget, per-family LoRA targets, quantized artifact provenance, environment scope; each needs an explicit authorization |
| Evidence and register conflicts | mechanical, append-only |

## 7. Bounded adapter and verification design (draft, not wired)

* **Verification point.** The Insights service would call `verify_document` on the composed deterministic document, with
  the service-held Context passed as `confirmed_context`, **in shadow mode first**: the report is recorded in the
  diagnostic counts (a closed code, no text) and never changes what the person sees. The report's `scope` is surfaced
  as "checked parts only"; a failing check selects the existing deterministic fallback, never a repaired sentence.
* **Model path (later, separately authorized).** A model proposal is a typed claim batch (closed predicates). T2's verdict
  gates whether a request is understood; T3 constrains the output to the closed vocabulary; the T7 verifier checks each
  claim against the Core result; unverified claims are dropped from display and the deterministic text is shown. No model
  output is ever executed or trusted as a number.
* **Missing runtime prerequisites** are exactly the T5 list in section 6; none is addressed by this plan.

## 8. What this document does not claim

No composition was performed on any shared branch, no CI was produced for a composed head, no reviewer has accepted any
item in section 6, and no regression was found or ruled out beyond the textual and structural checks above. The scratch
merges show where text conflicts, not whether the merged program is correct.

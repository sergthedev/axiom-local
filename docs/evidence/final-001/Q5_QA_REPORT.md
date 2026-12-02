# FINAL-001 Q5: offline QA and staged build (integration candidate)

Issue #47, task Q5. Branch `claude/final-001-integration-candidate`, started from recovery head
`6bfe797e76e388434555264866cf009d8e697a06` (CI green on macOS Core, Windows Core and Studio). Everything here is
**offline and synthetic**: no model or tokenizer was loaded, nothing was downloaded, no real or human data and no
sealed evaluation material was used, nothing was timed, and the installed application, user data and model assets
were not touched.

## 1. What was run, where, and what it shows

Environment: Linux x86_64 cloud container, Python 3.12 (locked `uv` environment), Node 22 with the locked frontend
dependencies installed from `package-lock.json` (git-ignored `node_modules`). This is **not** the target machine
(Apple Silicon macOS). Results below are measurements on this container, not on the target.

| Check | Command | Result |
|---|---|---|
| Python suite, whole candidate | `uv run pytest` | **2388 passed, 4 skipped** (the 4 are macOS-only installer tests) |
| Lint and format | `uv run ruff check .`, `uv run ruff format --check .` | clean (327 files formatted) |
| Frontend typecheck | `npm run typecheck` (in `studio/`) | clean |
| Frontend lint | `npm run lint` | clean |
| Frontend tests | `npm test` | **158 passed** in 11 files (jsdom) |
| Frontend bundle | `npx vite build` | built; output is git-ignored |
| Intro asset | `sha256sum` of the bundled video | `3396a837640a223e2fd24eec88763aeb22aaaafa391ffbb8cb389742b8c29cf1`, equal to the preserved value |

New in Q5: `tests/test_final_qa.py`, 33 tests (they passed locally after fixing the test's own mistaken assumptions
about result shapes; **no product regression was found, so no product code changed in Q5**).

**CI finding on the first Q5 head `fcef6fe`:** Windows Core (job 143350825104) and Studio (143350824859) succeeded, but
macOS Core (job 143350825605, a real run with all steps executed) failed one test: 2391 passed, 1 failed. Cause: my
no-model test asserted the AX-01 state `unsupported`, which is only true on a host that cannot run the model pack
(Linux). On a supported Apple Silicon macOS runner with an empty data folder the service correctly reports
`not_installed`. This was a platform assumption in the new test, not a product defect; the test now accepts exactly
`unsupported` or `not_installed` (never a loaded or ready state). The 2388-passed local count above was taken on Linux
before this fix. Exact-head CI at the fix head `da015accde6792e98c1ff44d70951302b2905f60`: macOS Core job 143358032845 (2392 passed), Windows Core job 143358033378 (2271 passed, 121 skipped) and Studio job 143358033245 all succeeded. Heads after this one change documentation only; their CI is recorded on PR #49 and Issue #47.

## 2. Coverage map for the Q5 list

| Q5 item | Where it is checked |
|---|---|
| Turkish characters (İ, ı, ş, ğ, ü, ö, ç) in headers, groups and text cells | `test_final_qa.py`: every operation and the matrix, both insight languages, each document verified by the T7 verifier; round-trip of preview rows and group keys |
| Missingness | `test_final_qa.py`: exact per-column counts on a fixture with one blank cell in each of two columns (`x`: 6 total, 1 missing, 5 valid; `y` likewise), exact exclusion counts for the pair (4 used, 2 excluded: 1 only-x, 1 only-y), perfect correlation on the 4 complete pairs, source file unchanged. Strengthened after the Technical Lead review (see section 5) |
| Constants | `test_final_qa.py`: Pearson on a constant column is undefined (not 0); a matrix cell is null with its recorded reason; verified in EN and TR |
| Ties | `test_final_qa.py`: the exact English and Turkish sentences for a three-way tied lowest group mean (`lowest: A, B and C tied (2)`, `en düşük: A, B ve C eşit (2)`), each document verified by the T7 verifier; Spearman with tied values equals 10/11 computed by hand from average ranks. Strengthened after the Technical Lead review (see section 5) |
| Invalid headers and files | `test_final_qa.py`: duplicate, empty, ragged and empty file give closed codes (`duplicate_header`, `empty_header_name`, `record_width`, `empty_input`); a text cell in a numeric column is refused; header-only loads with 0 rows and an explicit `insufficient_data` |
| Large bounded cases | `test_final_qa.py`: 20,000 rows, all operations that scale, plot sample capped at 2000, preview page capped at 200 (a larger request is refused) |
| All operations and the matrix | `test_final_qa.py`, plus the accepted `test_studio_service.py`, `test_corr_matrix_studio.py`, `test_corr_matrix.py` |
| Guard confirm, cancel, expiry | `test_final_qa.py` (`preview_consumed`, `preview_cancelled`, `preview_expired`), `test_studio_preview_lifetime.py`, `test_composed_integration.py` (matrix cancelled at the final checkpoints) |
| History, reopen, Passport integrity, tamper, replay, export | `test_final_qa.py`: for Pearson, Spearman and listwise matrices: Passport creation, replay verdict, export bytes, reopen in a fresh session, tamper of a stored result (`integrity_mismatch`), forged Passport identity reported as a failed integrity check |
| Error states, no-model fallback | `test_final_qa.py`: manual and rules modes available, AX-01 `unsupported` on this host, `insight_generate` falls back to the deterministic document in Turkish; the service imports no model runtime |
| TR/EN interface strings | `studio/src/test/i18n.test.ts`: Turkish has exactly the English keys, no empty message, same placeholders, every AX-01 state and review status has a message in both languages, no claim that the model is loaded or accurate unless it is |
| Heatmap scale, nulls, accessible table | `studio/src/test/corrmatrix.test.tsx`: fixed [-1, 1] scale, undefined kept apart from 0, accessible table with counts and undefined cells, sortable pair table, explicit method and policy required, Stop during a matrix run |
| Intro asset and visual identity | `studio/src/test/intro.test.tsx`, `brand.test.tsx` (manifest matches source, video and stills byte for byte; locked mark paths) and the SHA check above |
| Model unavailable, installing, busy | accepted `test_studio_ax01_*.py` and `i18n.test.ts` state coverage |

## 3. Not done, with the reason

* **Staged Apple Silicon build: BLOCKED.** `studio/scripts/build_app.py` needs macOS on Apple Silicon (Tauri release
  build, Xcode command-line tools, ad-hoc `codesign`, `lipo`-style architecture checks) and the Rust crates are not
  vendored (`cargo check --offline` fails to resolve them); fetching them would be an installation this task does not
  allow, and a Linux x86_64 container cannot produce or sign an Apple Silicon bundle. **No artifact, path or
  checksum exists and none is claimed.** Next step needs the owner: run
  `uv run python studio/scripts/build_app.py --out <folder outside the repository> --zip` on the Apple Silicon Mac at the
  exact commit named in the final handoff, which builds into a separate folder and never touches the installed app or
  user data; or authorize a Remote Control session for it.
* **Native walkthrough: not done.** No macOS, no display, no accessibility tree on this container. VoiceOver,
  keyboard-only use, window layout, the real heatmap rendering and the real intro playback were **not** observed;
  only the jsdom tests above exercise those components.
* **Model-related states against a real model: not done** (prohibited). Only the fake-worker contracts are tested.
* **Cross-platform numeric agreement** is recorded by the existing EXP-005 evidence and by the exact-head CI on macOS and
  Windows, not by anything new here.
* No statistician, native Turkish speaker or accessibility reviewer has reviewed any text or interface.

## 4. Limits of this evidence

Synthetic fixtures only; expected values in the new tests are stated by hand from the fixture construction. A pass
shows these behaviours on this container, not on the target Mac, not on real data, and not for model quality.

## 5. Correction after Technical Lead review (PR #49 comment 7341533757)

The Technical Lead found that the missing-value and tie assertions in `tests/test_final_qa.py` had broad string
fallbacks (for example `... or "missing" in shown` and a disjunction of tie spellings) and so would also pass on wrong
output; the coverage rows above had overstated them. I had meant to tighten them before the first handoff, but the edit
script failed before writing and I did not notice. They are now exact: per-column counts, exclusion counts, the full
English and Turkish tie sentences, and a hand-computed Spearman value. Only those three tests changed (missing values, group-mean ties,
Spearman ties) and the coverage rows above; no production code changed. The earlier results in section 1 predate this change and are not
re-used for it; the new counts are in the Q5 follow-up on Issue #47.

# STUDIO-002 evidence

Everything here was produced on one MacBook with an Apple M5 (16 GB, macOS 27) by the commands named in each
section. "Measured" means measured on that machine under the stated method; nothing is a benchmark of AX-01 and
nothing here was approved visually by the owner. Fixture, browser and native evidence are labelled separately.

Build under test: `AXIOM Studio.app` 0.2.0 built from commit `686a7e05e1d5e1264ba8595f0a830f35d761f60c` (clean tree),
arm64, ad-hoc signed, 245 MB on disk; `AXIOM-Studio-arm64.zip` 81 MB, SHA-256
`4e0def90615925a6169081ef2dc568b8be46bf4994f3e2c542439382e07b4e68` (identifies this artifact; the build is not
byte-reproducible). Evidence and documentation were committed after that build.

## A. Intro performance (native, `requestAnimationFrame` proxy) - SUPERSEDED by the intro hotfix

> The intro measured in this section (the first STUDIO-002 reconstruction) was rejected by the owner and replaced by a
> pre-rendered video of the approved reference; see [intro-hotfix/README.md](intro-hotfix/README.md) for the current
> intro and its measurements. The legacy-intro row below remains the only record of the STUDIO-001 intro's timing.


Method: `studio/scripts/measure-intro.py` starts the executable with `AXIOM_STUDIO_PERF_OUT` set; the page records
`requestAnimationFrame` intervals from page start and named marks and the shell writes them to a file (nothing is
recorded or written in a normal launch). The window was the app's default 1360 x 820 points at devicePixelRatio 2,
real WKWebView, real Python service starting in the background. The first launch after a build or pause is
labelled "cold", later ones "warm"; this is process-level coldness, not a reboot. rAF intervals show when the page
was asked to draw, not what the display presented: compositor-driven animations can continue while the main
thread is busy, and I could not capture the screen (no screen-recording permission was granted), so no recording of
the native window exists. The measured rAF cadence is 60 Hz; the display's own refresh rate was not queried.

| Build | Launches | Frames in the ~2.05 s intro | Median interval | p95 interval | Intervals > 33 ms | Intervals > 50 ms | Largest gap |
|---|---|---|---|---|---|---|---|
| Legacy intro (STUDIO-001, unbundled release shell) | 6 | 7-8 | 307 ms | 353 ms | 37 of 43 | 37 of 43 | 359 ms |
| New intro, unbundled release shell (before font warm-up) | 3 | 118-120 | 17 ms | 18 ms | 6 of 357 | 0 | 45 ms |
| **Final packaged app** | 8 (1 cold, 7 warm) | 120-121 | 17 ms | 19 ms (pooled) | 7 of 966 | 0 | 39 ms |

Reading: the legacy intro delivered about 3.5 frames per second in the real window (consistent with the owner's
report; the full-window SVG blur/turbulence/stroke animations are the likely cause, which I did not isolate one by
one). The new intro meets the stated targets in this measurement (p95 at most 19 ms, no gap above 50 ms; the 24 of
966 intervals above 20 ms are single frames, the worst 39 ms). The remaining gaps cluster at about 1.4 s, when the
workspace mounts. Engine readiness (first successful `hello` from the bundled Python) came 560-620 ms after page
start, independent of the intro. Raw per-launch files: `perf/`. The stills of that replaced intro were removed from the branch.
Not measured: other displays, battery versus mains, other Macs, longer sessions.

## B. AX-01 (local model) - contract tests and one bounded live session

Automated tests (`tests/test_studio_ax01_*.py`, 62 tests, plus 8 storage-migration tests in `tests/test_studio_store_migration.py`; all use a clearly labelled FAKE worker, none loads a
model): pack/registry identity and tamper cases, supervisor timeout / crash / malformed / oversize / unknown-id /
late-reply cases, process cleanup, parent-death watchdog, network guard of the real worker script (no model),
resource limits and monitor, provider state machine, and service tests through the real Guard (only the router
input is sent, source `model`, no execution without confirmation, double confirm refused, stale and cancelled
requests, dataset change, timeout, crash with Manual/Rules still working, not-ready leaves the Guard untouched).

Live session (owner-authorised, bounded): the packaged Core runtime hosted the service; the pack was installed
through `ax01_install` (12 files, 4,081,273,182 bytes hashed against the registry), then **one** `ax01_load` and
**eight** `ax01_propose` requests on `examples/synthetic_regions.csv`, then `ax01_unload`. No warm-up, no retry,
nothing confirmed (previews were withdrawn; 0 analyses executed). The driver was a scratch script not committed to
the repository, so that automated real inference cannot be re-run from it; the eight requests are in the table.
Identity checks passed at load: base files and adapter files matched the registry hashes, MLX 0.32.4 / mlx-lm
0.32.2 / Python 3.12.16 in the worker, offline flags set and the socket guard confirmed, 32 tensors / 458,752
parameters, all finite, loaded tensors equal to the saved file, stop ids [151643, 151645].

Resources (observed): hashing the model and adapter files took about 10 s, then worker start and load 8.4 s
(the weights themselves 1.0 s), 18.5 s from the load request to ready; MLX memory in use 3.44 GB; MLX peak during requests about
3.82 GB; worker resident size 1.16 GB (resident size does not include MLX's Metal allocations); swap
unchanged (2.44 MB used before and after); system memory pressure level 1 before, 2 (warning, below the critical 4)
while loaded, 1 after unload; no thermal warning; no network sockets for the worker (`lsof -i`); no worker process
after unload. The sampler runs about once a second, so a shorter spike would not be seen. The Mac was on battery.

Case observations (not accuracy estimates; each is one request at greedy decoding, `max_new_tokens` 256, no output
repair; every output is a single JSON object ending with the stop token):

| # | Language | Kind | Guard status | Output tokens | Wall time (s) | Observation |
|---|---|---|---|---|---|---|
| 1 | en | clear supported | `awaiting_confirmation` | 35 | 1.78 | exact plan: relate, education_years x gdp_per_capita, Pearson (matches the request) |
| 2 | tr | clear supported | `awaiting_confirmation` | 35 | 1.24 | same exact plan (Turkish request) |
| 3 | en | ambiguous | `awaiting_confirmation` | 35 | 1.25 | a PLAN with Pearson although the request names no method (a CLARIFY for the missing method was the expected kind of answer) |
| 4 | tr | ambiguous | `clarify` / column_type_mismatch | 28 | 1.03 | CLARIFY for the cluster operation, but the reason given is column_type_mismatch, not a missing cluster count |
| 5 | en | unsupported | `reject` / forecasting | 21 | 0.82 | REJECT forecasting (as expected) |
| 6 | tr | unsupported | `reject` / forecasting | 21 | 0.81 | REJECT forecasting (as expected, Turkish) |
| 7 | en | clear supported | `awaiting_confirmation` | 30 | 1.09 | exact plan: compare household_income by macro_region |
| 8 | tr | clear supported | `awaiting_confirmation` | 39 | 1.36 | exact plan: inspect all six columns |

Speed: about 34 output tokens per second; per-request wall time 0.81-1.78 s (prompt 386-399 tokens). Of the eight
outputs, six were the kind of answer the request called for and two were not the ideal: case 3 chose a method the
request did not state, and case 4 gave a CLARIFY with a questionable reason. Four previews (cases 1, 2, 7, 8) are
clearly correct safe plans that the owner may confirm in the interface to see the Core result; the smoke did not.
Raw results (requests, exact model output, plans, metrics, resource snapshots): `ax01-live-smoke/results.json`.

## C. Packaging and Finder-style launch

| Check | Result |
|---|---|
| Architecture, signature | arm64 only; `codesign --verify --deep --strict` valid, signature type ad hoc; `spctl --assess` says "rejected" (not notarized, as stated) |
| Copied/moved app | A copy in an unrelated folder launched through LaunchServices (`open -n`) and ran the bundled runtime: the child process was `Contents/Resources/runtime/.../Python -I -B -m axiom_studio`, parent = the app; launch report in `packaging/finder-launch-report.json` |
| Independence | Launch used a throwaway `HOME`, a minimal environment and the fixed `PATH` set by the shell; the release shell cannot resolve the repository, `CARGO_MANIFEST_DIR`, uv, npm, cargo or the system Python (dev launch is compiled into debug builds only). I did not move or delete the owner's repository, so "source tree absent" is shown by construction (no reference in the compiled launch path; no build path in the executable) and by the missing-runtime test, not by removal |
| Missing runtime | Copy without `Contents/Resources/runtime`: the app opens, no Python process starts, no `engine_ready`, no fallback (`packaging/no-runtime-launch-report.json`); the interface shows the engine as unavailable |
| Process cleanup | After a polite quit and after `kill -9` of the app, no Python child remained |
| Same numbers | `studio/scripts/smoke_service.py` on the bundled runtime and on the development environment: identical result hash `a5a3a09067e0...`, passport matches, fresh-process replay `exact_match` (environment `unverified`, because commit and lock digest are unavailable outside a checkout) |
| Native file picker, confirm-in-window, export | Not automated: no desktop UI automation was available. The same operations were exercised through the service protocol; the native dialog is the unchanged STUDIO-001 code path |
| Rust | `cargo test --locked`: 15 tests including the real sidecar round trip, also run once with `AXIOM_STUDIO_TEST_PYTHON` pointing at the bundled runtime |

## D. Checks run for this PR (local, at the build commit)

Python: `uv run pytest` 842 passed (baseline 772), `ruff check` and `ruff format --check` clean. Frontend (`studio/`):
`npm run lint`, `typecheck`, `npm test` 54 passed (baseline 39), `npm run build`. Rust: 15 passed (baseline 13). CI:
`core-tests` (Python, macOS and Windows) and the new `studio-tests` (frontend and Rust, macOS) run on the PR; the
AX-01 supervision tests are skipped on Windows by design.

## Limitations and incidents (stated plainly)

- No native-window recording or screenshot exists; visual quality of the new intro has been checked only on
  headless-Chrome stills and by frame timing. It is not visually approved and is separate from the R1 redesign.
- One mistake during the build work: the first runtime build installed the locked packages into the Homebrew
  Python's own site-packages (uv `--python` with a relocated interpreter). I removed exactly those packages with
  `uv pip uninstall`, deleted the stray bytecode and verified that only `pip` and `wheel` remain; the build script
  now uses `--target` and cannot do this.
- My measurement launches and the owner's running `tauri dev` session shared the checkout; the dev session
  rebuilt when I edited Rust sources. No data of the owner's real Application Support folder was written by test
  launches after I noticed it (they used a throwaway `HOME`).
- Ad-hoc signing only; Gatekeeper will ask for the one-time Open on quarantined copies. Windows is not addressed.
- AX-01 accuracy is unmeasured; the live session is eight observations, not an evaluation.

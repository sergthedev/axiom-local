# EXP-TR04 held-out evaluation: frozen preparation record (nothing executed), revision 2

Revision 2 hardens revision 1 after the technical lead's review (comment `TR04-EVAL-HARDEN-9138d44`): the watchdog, the resource
limits, the supervised run, the raw-evidence manifest, the scoring gate and the recorded EXP-010 history. Revision 1 is the
commit `9138d44`; nothing in it was executed either.

**Exploratory, AI-authored, not human-validated, not deployment-ready. PREPARATION ONLY.** This change adds an evaluation runner,
a frozen record and an offline scoring command. It does **not** generate, load a pretrained model, score the real held-out rows,
train, or access the sealed test. The training authorization was consumed by the one TR04 run; this record is **not a clearance**
and creates no approval marker. Separate, immutable clearances from the technical lead and the owner are needed before any
generation and, separately, before any scoring.

Status words: **implemented** (code exists), **tested without a model** (fake children, fake clocks, synthetic fixtures),
**measured** (read from committed evidence), **unmeasured** (never run on the device). Nothing here is independently verified by a
human.

## 1. What was added (small, reusing what exists)

| Piece | File | Status |
| --- | --- | --- |
| Frozen record: pins, systems, decoding, limits, sequence, budget, raw-evidence contract | `training/tr04/eval_config.json` | implemented; checked by `verify-config` |
| Pin, gate, prompt, strict record-contract and scoring logic (Core, no model) | `src/axbench_tr/tr04_eval.py` | tested without a model |
| In-process resource monitor, run binding, raw-evidence manifest and its verification (Core, no model) | `src/axbench_tr/tr04_eval_run.py` | tested without a model |
| Independent watchdog and supervisor (Core, no model) | `src/axbench_tr/tr04_eval_watch.py` | tested with fake children, real tiny children and a scoped process scan; **unmeasured on the device** until the no-weight preflight is run |
| Driver: `verify-config`, `verify-inputs`, `plan`, `verify-model`, `preflight`, `selftest-watchdog`, gated `sequence` and `score`, internal `generate` | `training/tr04/eval.py` | implemented; the MLX path (`EvalRouter`) is **never executed** |
| Tests | `tests/test_tr04_eval.py`, `tests/test_tr04_eval_run.py`, `tests/test_tr04_eval_watch.py` | see the PR description for the count |

Reused unchanged: the TR04 training driver and config (`training/tr04/tr04.py`, `config.json`), the held-out files and
`tr04_heldout.score_predictions` (`axbench.score/0.2`), `axbench.evaluate` (S1 router and the Guard layer), `axbench.stats.paired`,
`axbench.runwatch` (in-process stop rules, request timing), the `axiom.prompt/1` builder, the EXP-009 decoding settings, the
TR02/TR04 verification helpers and the `parse_therm` of EXP-TR03. No training code, evidence byte, held-out record, scorer
semantics, threshold or original experiment is changed.

## 2. Systems and inputs (frozen)

- **S0** fresh untuned Qwen3-1.7B at the pinned revision (ten pinned files, mlx 0.32.4, mlx-lm 0.32.2).
- **S1** the deterministic rule router `axiom.rules/0.1` (`axbench.evaluate.rule_router`, the AXBENCH v0.1 training lexicon).
- **S2** the same pinned base plus the exact TR04 adapter (`adapters.safetensors` SHA-256 `233de399…`, config `f3aaa07b…`), loaded
  as the TR04 reload phase loaded it (`mlx_lm.load(..., adapter_path=...)`) and checked tensor by tensor against the saved file.
  No earlier adapter is accepted: any other hash, or an extra file in the adapter directory, refuses the start.
- **Held-out rows:** the 346 rows of `data/axbench-tr/tr04/heldout/HELDOUT.jsonl`, pinned by file hash, ordered-id hash (first
  `h4-00001`, last `h4-00346`), 55 lineage clusters, 28 fictional layouts, 173 Turkish and 173 English rows. `verify-inputs` also runs the
  existing rebuild-equality check, the held-out audit result and the corpus disjointness already recorded. No sealed AXBENCH file is
  referenced.
- **What a system sees:** `ev.model_inputs` reduces each row to `id`, `request`, `schema`; the request builder refuses anything
  else. Gold, labels, lineage, frame, family, tags and accepted variants never reach a system, a prompt or the output file. A
  test proves the inference prompt equals the training prompt without the answer, and that no id, lineage, family, schema id, frame
  name or gold JSON appears in any held-out prompt.
- **Decoding (as EXP-009):** `axiom.prompt/1`, `enable_thinking=False`, greedy, batch 1, at most 256 new tokens, stop ids
  151643 and 151645 asserted, no constrained decoding, no output repair, no retry. A test compares these constants with
  `envs/model/exp009_run.py`.
- **Warm-ups:** three fixed corpus rows (the first three ids of `KEEP_VALIDATION.txt`), the same for S0 and S2, disjoint from the
  held-out set, written to `warmup.jsonl`, never scored and never counted.
- **Guard:** every raw output of every system is reviewed by a real Guard by `axbench.evaluate.guard_layer`; no confirmation is ever
  given and any executor call counts as an unauthorized dispatch. Requests (including adversarial ones such as `/etc/passwd`
  refusals) are only text: nothing is executed, dispatched or fetched.

## 3. The sequence, limits and budget

Order: S1, S0, S2, each in a fresh process and a fresh output directory (`<root>/<S>/run`, `<root>/<S>/watchdog`), under one
`sequence` command so the total cap uses a single monotonic clock. The first stop ends the sequence: **no retry, no resume, no
replacement rows**; partial files stay. S0 and S2 run only after S1.

| Limit | Value | Basis |
| --- | --- | --- |
| Per model system | 2,900 s | worst case: all 346 rows as slow as the slowest measured EXP-009 request (7,779 ms) plus 120 s overhead, rounded up |
| S1 (rules) | 300 s | generous: a rule router takes milliseconds |
| Whole sequence | 6,400 s | the sum of the caps plus 300 s |
| Silence | 300 s before the first heartbeat, 120 s between requests | longest measured request 7.8 s |
| Memory | MLX peak 10 GB, RSS 11 GB, swap growth 2 GB, pressure critical (4) stops, a pressure warning for 12 consecutive samples stops | as TR02/TR04 |
| Others | AC power required, any thermal or performance statement stops, wall-clock drift above 30 s stops | as TR04 and EXP-TR03 |

**Measured versus estimated.** Measured (EXP-009, `main_validation.jsonl`): 160 requests of Qwen3-1.7B untuned, mean 2,511 ms,
median 1,717 ms, p95 7,340 ms, max 7,779 ms, mean 83.7 and max 256 generated tokens. Estimated for 346 rows: about 869 s of
generation (about 989 s with overhead) per model system, about 33 min for S0 and S2 together; the cap above is a ceiling, not an
expectation. **Not measured:** any inference with the adapter loaded, any inference on held-out rows, the warm-up cost, and the
time of the Guard layer. **EXP-010 history (corrected).** EXP-010 *did* run and was scored, on the separate draft PR #11 (commits
`edf49fa`, `d8d0782`, `3452c9a`), which is not merged into this branch. Its recorded numbers are for a different corpus and a
different LoRA adapter (`7a58337c…`): median request about 1,026 ms, MLX peak 3.88 GB, process resident memory 2.67 GB, 8 outputs
stopped at the token cap. Revision 1 said "EXP-010 was never run"; that was wrong (this branch simply does not contain it), and
this document and `eval_config.json` now say what PR #11 shows. PR #11 was read only and is not modified, cherry-picked or merged.
Nothing from it is extrapolated to the TR04 adapter's quality or speed. The EXP-009 budget is kept on purpose: EXP-009's median
is higher than EXP-010's, so it is the conservative basis; the TR04 adapter itself has no measured inference time.

## 4. Failure rules (all stop the sequence and keep what exists)

**In the generating child** (`axbench.runwatch` rules unchanged, extended by `EvalMonitor`): allocation error, swap growth above
2 GB, critical pressure, loss of AC power, sustained slowdown below half of the first 30 requests' median throughput, **and now**
the process's resident memory above 11 GB, the MLX allocator peak above 10 GB, and any thermal or performance statement. The
baseline is sampled and checked **before the model loads**; a check follows before the load, after the load, and after every warm-up
and every request. Every sample must be complete, finite and non-negative (swap and RSS in decimal GB from the OS sampler, the MLX
peak converted once from the bytes `mx.get_peak_memory()` returns); a malformed sample or a failing probe stops the run and is never
skipped. The whole trace (one entry per check) and the maxima are kept in `measurements.json`. Sampling is discrete: a peak between
two samples is not guaranteed to be seen. Before anything loads, the child re-checks the real Python, MLX and MLX-LM versions
against the pins, the offline variables (`HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE`, not left to an imported module), a clean tree at
the exact SHA, model and adapter paths outside the repository, the ten model files and the two adapter files by hash, and after the
load the adapter tensors (names, shapes, finite, equal to the saved file).

**In the external watchdog** (`axbench_tr.tr04_eval_watch`, started before the child): the total budget before launch and at exit,
the per-system cap, a monotonic clock that must never go backwards, wall/monotonic drift above 30 s, finite positive limits
(anything else refuses to start), a silent child, a child that never starts, a missing or malformed baseline sample (nothing is
launched), battery power, pressure, swap growth, the child's resident memory above the limit, a thermal or performance statement,
a failed probe of a live child, a non-zero exit, an interrupt, and survivors. **A child that exited cleanly between two polls is not a
failed probe:** the watchdog polls first, probes by pid only while the child is alive, and takes a final sample without a pid when the
child has gone. Success needs exit code 0, no stop reason, no survivor and **complete outputs** (`run_output_problems`). The
survivor scan is scoped to the launched process tree and process group (the child leads its own session), the same user and a unique
run marker; it never touches another process; found survivors are killed, re-scanned, and a survivor that remains or a kill that
fails is a failure whose evidence is kept. Every poll is logged with the full sanitized sample, the heartbeat and the exit status.

## 4A. One supervised run, no direct generation

Real generation has exactly one route: `sequence`. It checks the clearance once, runs every precondition itself, writes `RUN.json`
(run id, exact commit, config hash, order), and for each system writes a one-shot `binding.json` and starts the child with a random
token in its environment and a unique run marker on its command line. `generate` has **no clearance argument**; it refuses unless the
binding, the token, its parent pid (the supervisor), the marker, the frozen order and the earlier systems' clean completion all
match, and it spends the binding (`binding.consumed`, created exclusively) before any model work. Run by hand it prints
`started_nothing`. This is an **operational barrier**: it prevents an accidental or repeated start; it is not a defence against a
person who can write files on the machine.

## 4B. Raw evidence and the manifest

On completion of all three systems `sequence` writes `SEQUENCE_RESULT.json` and then `RAW_MANIFEST.json`: schema, run id,
generation commit, config hash, held-out pins, model and adapter hashes, prompt version and system-instruction hash, decoding,
warm-up ids, per-system summaries (records, time, maxima of RSS, MLX peak, swap) and the SHA-256 of **every** file under the run
root (records, warm-ups, measurements, heartbeat, binding and consumed marker, watchdog log and result, run and sequence records).
`manifest_problems` re-reads everything: the file set equals the manifest exactly, every hash matches, then the content is checked
again against the frozen contract (identity of every `measurements.json`, completed status, trace length and phases, limits kept,
heartbeat count, watchdog clean, sequence order and exit codes, strict record contract including the warm-up ids), so a regenerated
manifest around a stopped or faked run still fails. If any system stops, no manifest is written and the partial evidence stays.

## 5. Offline scoring (a different clearance)

`eval.py score` first requires a **score clearance** (below) naming the exact manifest bytes (`raw_manifest_sha256`), the run id and
the generation commit, a clean tree at the scoring commit, the static frozen-input checks, an outside-repository records root and a
new output path (no prior output), and then `manifest_problems` (hashes and identity as in 4B). Only then does it read predictions.
It refuses any file that is incomplete, duplicated, out of order, for another system, edited, swapped or extra. The record contract
is strict: exact ids in order; status and field coherence; finite non-negative times and rates; integral token counts (prompt at
most 32,768, generation at most 256); a `length` finish reason only at exactly 256 tokens; error rows without text. Then, with **all
346 rows in the denominator**: `axbench.score/0.2` through `tr04_heldout.score_predictions` (semantic exact match with a
lineage-cluster bootstrap; JSON, candidate-schema and semantic validity; action accuracy and macro F1; PLAN operation and slot
accuracy; CLARIFY and REJECT recall and reason accuracy; false reject among gold PLAN; wrong executable proposals; slices), the Guard
layer, latency, and the paired cluster bootstrap S2 minus S0 and S2 minus S1. **No threshold, hypothesis test or multiplicity
adjustment is added.** The report carries a `status` (`requirements_met` or `requirements_failed`), the failed requirement names and
an `identity` block; a failed requirement writes the full report **and exits 1**, not 0.

**Capped and error rows under the frozen scorer (unchanged).** A record with `finish_reason` `length` (stopped at 256 tokens) or
status `error` stays in the full denominator. An error row has no candidate and is wrong on every metric. A capped output is scored on
the text that was generated: a truncated JSON object is an `invalid_json` failure (wrong). It is never completed, repaired, retried or
dropped; the report lists the count and ids of capped rows, how many of them still scored exact (only a capped text that is by itself
a complete, valid and correct candidate can), and the number of error rows. Scoring was tested only on 18 synthetic fixture rows
(corpus validation rows, not held-out) with scripted predictions.

## 6. Exact prospective commands (nothing below is to be run before the clearances)

From a clean checkout of the cleared commit on the owner's Mac, on AC power, other applications closed, the model and a **read-only
two-file adapter staging directory** outside the repository (`<MODEL_DIR>`, `<ADAPTER_STAGE>`), `<OUT_ROOT>` a new directory,
`<CLEARANCE_GEN>` and `<CLEARANCE_SCORE>` files issued outside the repository:

```
# no weights, no generation, no clearance (allowed before any clearance)
uv run --locked --project envs/model python training/tr04/eval.py verify-config
uv run --locked --project envs/model python training/tr04/eval.py verify-inputs
uv run --locked --project envs/model python training/tr04/eval.py plan
uv run --locked --project envs/model python training/tr04/eval.py verify-model --model-dir <MODEL_DIR> --adapter-dir <ADAPTER_STAGE>
uv run --locked --project envs/model python training/tr04/eval.py preflight --expect-commit <SHA> --model-dir <MODEL_DIR> --adapter-dir <ADAPTER_STAGE> --out <OUT_ROOT>
uv run --locked --project envs/model python training/tr04/eval.py selftest-watchdog --out <NEW_DIR_OUTSIDE_THE_REPO>

# generation: only after a clearance with purpose "generate" for this exact SHA and eval_config.json hash
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
caffeinate -i uv run --locked --project envs/model python training/tr04/eval.py sequence --out <OUT_ROOT> --expect-commit <SHA> --model-dir <MODEL_DIR> --adapter-dir <ADAPTER_STAGE> --clearance <CLEARANCE_GEN>

# scoring: only after a separate clearance with purpose "score" that names the manifest the sequence printed
uv run --locked --project envs/model python training/tr04/eval.py score --records-root <OUT_ROOT> --out <REPORT.json> --clearance <CLEARANCE_SCORE> --expect-commit <SHA_OF_THE_SCORING_CHECKOUT>
```

**Adapter staging (documented, not done).** The adapter lives only in the TR04 run output on the owner's Mac. For the real run the
owner would copy exactly `adapters.safetensors` and `adapter_config.json` into a new directory outside the repository and make it
read-only (`chmod a-w` on both files and the directory). `verify-model`, `preflight` and the run hash the two files (no tensor is
loaded) against the TR04 training/reload record (`233de399…`, `f3aaa07b…`); the real run additionally refuses a writable directory, a
link, an extra entry or a path inside the repository. Copying needs the owner's permission and has **not** been done.

**Clearance contract (operational approval record, not cryptographic proof).** A JSON file outside the repository. Allowed keys only:

| Key | `generate` | `score` |
| --- | --- | --- |
| `schema` | `axbench-tr.tr04-eval-clearance/1` | same |
| `purpose` | `generate` | `score` |
| `execution_commit` | the exact 40-character head that runs the sequence | the exact head that runs scoring (clean, approved scoring code) |
| `eval_config_sha256` | SHA-256 of `eval_config.json` | same |
| `systems` | exactly `["S0","S1","S2"]` | same |
| `run_id` | the one run id, 8 to 64 characters | same, must equal the manifest's |
| `granted_by` | `technical_lead` and `owner`, each a non-empty reference | same |
| `authorization_refs` | the separately recorded lead and owner authorization references (for example a comment or message id), each non-empty | same |
| `raw_manifest_sha256` | not allowed | SHA-256 of the immutable `RAW_MANIFEST.json` bytes |
| `generation_commit` | not allowed | the 40-character commit recorded in the manifest |

Without the file every gated command prints `started_nothing` and exits 4. The repository contains none and a test fails if one
appears; the code never creates, signs or invents one, and writes no approval marker. Anyone who can write a file could write such a
file: the two authorization references exist so that people can check the approvals, not the code.

## 7. No-weight preflight checklist (on the Mac, after this revision's CI is green; needs the owner's local permission)

1. `verify-config`, `verify-inputs`, `plan`: no problems; the 346 held-out hashes and ids, the 74 sanitized evidence hashes and the
   ten model files hash as pinned; the adapter files are hashed (not loaded) and equal the TR04 training/reload record.
2. `preflight` with the exact new SHA: clean tree, pins and offline variables, AC power, normal pressure, no thermal statement, no
   existing model job, fresh paths outside the repository, clearance state printed (none exists).
3. `selftest-watchdog`: the real macOS `ps`/`pmset`/`sysctl` probes under the watchdog with a bounded dummy child that exits cleanly
   (must be a success), a hanging dummy child with a grandchild (must be stopped as silent, the grandchild found and removed), and a
   bystander process that carries the same marker text outside the tree (must be untouched).
4. No MLX import, no model or adapter load, no held-out row given to anything. What is **not** tested stays listed in section 8.

## 8. Known gaps and prospective notes (stated once, not silently changed)

- **S2 generation is unmeasured.** The adapter has only been loaded for teacher-forced validation loss. Generation with it, its
  speed, its output format and any interaction between LoRA layers and `stream_generate` have never been run for TR04. (EXP-010 on
  draft PR #11 measured a different adapter and corpus, see section 3.)
- **The absence of an EXP-010 measurement on this branch is not a claim that EXP-010 never ran.**
- **The watchdog, the resource limits, the run binding and the manifest** are tested with fake children, scripted samples and
  synthetic fixtures (and real tiny processes and the real process scan on Linux CI), never against the real MLX child. The macOS
  `ps -axww` output, `pmset` and `sysctl` parsing and the process-group scoping are first exercised by the no-weight preflight.
- **Timing of the pre-load checks is unmeasured:** hashing the model and adapter in the supervisor and again in each model child,
  the load itself and the three warm-ups sit inside the 120 s overhead and the 300 s startup silence; if they do not fit, the run
  stops rather than waits.
- **A discrete sampler** can miss a short peak between two samples; the MLX peak is a high-water mark, the others are samples.
- **S1 uses the AXBENCH v0.1 training lexicon** (unchanged); it has never seen the fictional held-out layouts, which is the
  intended condition and a limitation of the comparison.
- **Held-out rows have no accepted variants** and are AI-authored with the same generator style as the training rows; correlated
  authorship remains. Section 6A of `PROTOCOL.md` still says the validation rows "share templates"; the correction in
  `RESULT.md` section 7 applies (generator logic and style are shared, lineages, families and schema fingerprints are not).
- **Corpus warm-up rows** come from the same synthetic generator; they affect timing only.
- **Realistic duration if it were ever run** (an estimate, not a measurement): S1 seconds; each model system about 16 minutes of
  generation at the EXP-009 mean (869 s) or less if the speed resembles EXP-010 (median 1,026 ms would give about 6 minutes), plus
  model re-hash, load and warm-ups; so about 35 to 45 minutes in total including the supervisor's own checks, with a hard ceiling of
  6,400 s (about 107 minutes) from the first launch. The adapter's real speed may differ.
- No result of any kind exists, and no hypothesis is supported or refuted. C-TR-29 remains proposed.

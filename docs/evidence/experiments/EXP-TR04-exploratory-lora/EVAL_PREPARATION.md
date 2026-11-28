# EXP-TR04 held-out evaluation: frozen preparation record (nothing executed)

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
| Frozen record: pins, systems, decoding, limits, sequence, budget | `training/tr04/eval_config.json` | implemented; checked by `verify-config` |
| Pin, gate, prompt, record-contract and scoring logic (Core, no model) | `src/axbench_tr/tr04_eval.py` | tested without a model |
| Independent watchdog and supervisor (Core, no model) | `src/axbench_tr/tr04_eval_watch.py` | tested with fake and one real tiny child; **unmeasured on the device** |
| Driver: `verify-config`, `verify-inputs`, `plan`, `verify-model`, `preflight`, gated `generate`, `sequence`, `score` | `training/tr04/eval.py` | implemented; the MLX path (`EvalRouter`) is **never executed** |
| Tests | `tests/test_tr04_eval.py`, `tests/test_tr04_eval_watch.py` | 97 tests |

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
time of the Guard layer. The repository contains no EXP-010 inference measurement (EXP-010 was never run), so EXP-009 is the only
measured inference at this model size. This is stated rather than substituted.

## 4. Failure rules (all stop the sequence and keep what exists)

In the child (`axbench.runwatch`, unchanged): allocation error, swap growth above 2 GB, critical pressure, loss of AC power,
sustained slowdown below half of the first 30 requests' median throughput. In the external watchdog: total or per-system cap,
wall/monotonic drift above 30 s, a silent child (no heartbeat progress), a child that never starts, a malformed or failed OS
sample, battery power, pressure, swap growth, a thermal or performance statement, a non-zero exit, an interrupt, and survivors
after the exit (found with an unlimited-width `ps` scan, killed and reported). A bad baseline (battery, pressure, thermal) means
nothing is launched. Process, OS and watchdog records are append-only and never overwritten.

## 5. Offline scoring (a different clearance)

`eval.py score` reads the three completed record files, refuses any file that is incomplete, duplicated, out of order, for
another system, or has a non-finite metric (`ev.record_problems`), and then, with **all 346 rows in the denominator**:
`axbench.score/0.2` through `tr04_heldout.score_predictions` (semantic exact match with a lineage-cluster bootstrap; JSON,
candidate-schema and semantic validity; action accuracy and macro F1; PLAN operation and slot accuracy; CLARIFY and REJECT recall
and reason accuracy; false reject among gold PLAN; wrong executable proposals; slices by language, domain, family, frame, gold
action and tag), the Guard layer with complete coverage and zero unauthorized dispatch as reported requirements, latency, and the
paired cluster bootstrap S2 minus S0 and S2 minus S1 (`axbench.stats.paired`). **No threshold, hypothesis test or multiplicity
adjustment is added**; negative results are reported as plainly as positive ones; a violated requirement is reported, not hidden.
Scoring was tested only on 18 synthetic fixture rows (corpus validation rows, not held-out) with scripted predictions.

## 6. Exact prospective commands (nothing below is to be run before the clearances)

From a clean checkout of the cleared commit on the owner's Mac, on AC power, other applications closed, model and adapter outside
the repository (`<MODEL_DIR>`, `<ADAPTER_DIR>`, `<OUT_ROOT>` a new directory, `<CLEARANCE>` a file issued outside the repository):

```
# no weights, no generation (allowed before clearance)
uv run --locked --project envs/model python training/tr04/eval.py verify-config
uv run --locked --project envs/model python training/tr04/eval.py verify-inputs
uv run --locked --project envs/model python training/tr04/eval.py plan
uv run --locked --project envs/model python training/tr04/eval.py verify-model --model-dir <MODEL_DIR> --adapter-dir <ADAPTER_DIR>
uv run --locked --project envs/model python training/tr04/eval.py preflight --expect-commit <SHA> --model-dir <MODEL_DIR> --adapter-dir <ADAPTER_DIR> --out <OUT_ROOT>

# generation: only after a clearance with purpose "generate" for this exact SHA and this eval_config.json hash
caffeinate -i uv run --locked --project envs/model python training/tr04/eval.py sequence --out <OUT_ROOT> --expect-commit <SHA> --model-dir <MODEL_DIR> --adapter-dir <ADAPTER_DIR> --clearance <CLEARANCE>

# scoring: only after a separate clearance with purpose "score"
uv run --locked --project envs/model python training/tr04/eval.py score --records-root <OUT_ROOT> --out <REPORT.json> --clearance <CLEARANCE_SCORE>
```

A clearance is a JSON file outside the repository with `schema` `axbench-tr.tr04-eval-clearance/1`, `purpose` (`generate` or
`score`), `execution_commit` (the checked-out head, 40 characters), `eval_config_sha256`, `systems`, and `granted_by` naming
both the technical lead and the owner. Without it every gated command prints `started_nothing` and exits 4. The repository
contains none and a test fails if one appears.

## 7. No-weight preflight checklist (for a later review, on the Mac)

1. `verify-config` and `verify-inputs`: no problems (they pass in this change on the committed files).
2. `verify-model`: the ten pinned model files and the adapter files hash as pinned; no extra file.
3. `preflight`: HEAD equals the cleared SHA and the tree is clean; mlx, mlx-lm and Python as pinned; offline variables set; the
   output directory is new and outside the repository; AC power, normal pressure, no thermal statement; clearance state printed.
4. The watchdog process-match and clock logic exercised against a harmless dummy child on the device (the TR04 run needed two
   fixes found this way); the watchdog is **not** to be first started on the real run.
5. Confirm that `mlx_lm.load(..., adapter_path=...)` with the saved adapter loads and passes the tensor-by-tensor check (this is a
   model load, so it needs its own approval; it has not been done).

## 8. Known gaps and prospective notes (stated once, not silently changed)

- **S2 generation is unmeasured.** The adapter has only been loaded for teacher-forced validation loss. Generation with it, its
  speed, its output format and any interaction between LoRA layers and `stream_generate` have never been run.
- **No EXP-010 inference measurements exist**; the budget rests on EXP-009 on a different corpus and request mix.
- **The watchdog is tested only with fakes and one real tiny hanging child**, never against the real MLX child, on macOS, or with
  real `pmset` output. The first watcher in the TR04 run needed replacing for process-match bugs; the matching here uses `ps -axww`
  and a command-line marker, which is also untested on the device.
- **`eval.py` imports `exp009_run.sample` for the in-process OS sample**, which sets the offline variables and is macOS-only; the
  Windows and Linux paths of that function are not exercised (tests inject a fake sampler).
- **Heartbeats and the cross-process clocks:** silence is measured on the watchdog's own monotonic clock, and the sequence runs
  all three systems under one watchdog process; nothing compares monotonic values across processes.
- **S1 uses the AXBENCH v0.1 training lexicon** (unchanged); it has never seen the fictional held-out layouts, which is the
  intended condition and a limitation of the comparison.
- **Held-out rows have no accepted variants** and are AI-authored with the same generator style as the training rows; correlated
  authorship remains. Section 6A of `PROTOCOL.md` still says the validation rows "share templates"; the correction in
  `RESULT.md` section 7 applies (generator logic and style are shared, lineages, families and schema fingerprints are not).
- **Corpus warm-up rows** come from the same synthetic generator; they affect timing only.
- No result of any kind exists, and no hypothesis is supported or refuted. C-TR-29 remains proposed.

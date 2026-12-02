# INT-001B T5: read-only runtime compatibility audit (static inspection)

Issue #42 (parent #27; research #28, draft PR #29; roadmap ticket T5 / INT-001B-3 in
`docs/research/intelligence-001/TICKETS_AND_DEPENDENCIES.md`). Authorization: Issue #42, Owner authorization for T5 only,
2026-12-01. Audit date: 2026-12-01.

**Revision 2 (this head):** one focused documentation revision after the Technical Lead review (PR #43 comment
7319096469). It separates the absent `qwen3_5_text` module from the present `gemma4_text` module (section 3, M10, M31),
qualifies what the observed environment is and is not (sections 1, 2, 8, 11), states exactly what the `RECORD` comparison
covered, makes all-masked logits a fail-closed prerequisite (section 4, P3, M32), aligns status words, and registers the
consulted sources as REF-080 to REF-084 in `REFERENCES.md` (section 9). No new source was read and nothing was re-fetched.
The first head `c132c6a` remains the historical record of the original report.

**Status of everything below: observed by reading text and hashing files of an already installed environment, plus public
configuration metadata read as text. Nothing was imported, loaded, executed, installed, downloaded as a model asset,
trained or benchmarked.** This is a compatibility *inspection*, not a runtime test. **Module presence and a matching
signature do not establish that a model loads or generates.** No performance, accuracy, memory-fit or model-selection
claim is made or implied.

Package-relative paths below (`mlx_lm/...`) are relative to the installed `site-packages` directory of the inspected
environment. Line numbers refer to the installed 0.32.2 files (verified by hash, section 2).

## 1. Baseline, scope and method

| Item | Value |
|---|---|
| Evidence branch parent (exact T1 head, PR #37, branch `claude/project-thread-zvzbiz`) | `3379e322fbe9935b6481c5d0b7b53c4eb3f3238b` (verified equal to the PR #37 head and to the fetched branch tip before work started; clean checkout) |
| T3 consulted read-only (PR #39, accepted revision) | `0ac6fe03eb3d270f711fba887b7d06622d8efdfa`: `src/axiom_router/constrain.py` and `docs/evidence/int-001b/T3_CONSTRAINT.md` read through `git show`; not checked out, not integrated |
| Change in this PR | documentation only: this file plus the evidence index, development log and AI contribution entries |
| Inspected environment | one already-installed model environment: the `.venv` of the separate `envs/model` uv project (ADR 0012), created on 2026-11-28 per file timestamps, reached through the **folder granted to the session**. It is a local Apple Silicon environment by its wheel tags (`cp312`, `macosx_26_0_arm64`); it is **not confirmed to be the identity of the target Mac or of the installed Studio runtime** (see the device-identifier note below and section 11) |
| Not inspected | any other virtual environment or worktree on the machine, the installed Studio application and its model pack, the TR04 adapter, any model weights or tokenizer file |
| How the files were read | the Mac's `.venv` directory was made readable to the session (read-only use) and its files were read as text with `ls`, `cat`, `sed`, `grep`; `RECORD` hash checks were computed with the standard-library `hashlib` of a separate Linux shell over file bytes only. **No package module was imported and the environment's own interpreter was never started.** |
| Platform facts | operating system and architecture come from the device-info record of one session tool (`darwin`, `arm64`); the macOS version number and the hardware model were **not read**. A second session tool listed a **different device identifier** for the Product Owner's machine; this discrepancy is retained, not resolved. Exact-device provenance stays unresolved until a later, explicitly authorized check |
| Public metadata | `config.json` and `generation_config.json` of four model repositories at pinned revisions, plus the model cards already recorded in REF-032, REF-033, REF-042, REF-044; see section 9 |

The Issue forbids a substitute environment. None was used: every "observed" statement about packages comes from the
environment in the granted folder, none from the cloud container. Which physical machine and which installed application
that folder belongs to is exactly what is **not** confirmed (above).

## 2. Observed environment against the pinned configuration

| Check | Pinned in the repository | Observed in the inspected environment | Result |
|---|---|---|---|
| Interpreter version | `requires-python = ">=3.12,<3.13"` (`envs/model/pyproject.toml`); registry runtime `"python": "3.12"` (`src/axiom_studio/ax01/registry.json`) | `pyvenv.cfg`: `version_info = 3.12.16`, `implementation = CPython`, created by `uv 0.13.10`, `include-system-site-packages = false` | **OBSERVED, matches** (value read from the venv configuration; the interpreter binary was not run) |
| `mlx` | `mlx==0.32.4` | `mlx-0.32.4.dist-info`, wheel tag `cp312-cp312-macosx_26_0_arm64` | **OBSERVED, matches** |
| `mlx-metal` | same version as `mlx` (`Requires-Dist` on Darwin) | `mlx_metal-0.32.4.dist-info`, wheel tag `py3-none-macosx_26_0_arm64` | **OBSERVED, matches** |
| `mlx-lm` | `mlx-lm==0.32.2` | `mlx_lm-0.32.2.dist-info`, `mlx_lm/_version.py` reports `0.32.2`, wheel tag `py3-none-any` | **OBSERVED, matches** |
| Whole dependency set | `envs/model/uv.lock`: 46 packages, 45 plus the project root | 45 installed distributions; every installed version equals the lock version; none extra, none missing (compared by name and version) | **OBSERVED, matches** |
| File integrity (three packages only) | n/a | hash-bearing `RECORD` entries inside `site-packages` compared with the files on disk: `mlx_lm` 216, `mlx` 49, `mlx_metal` 416, all matching. **Not compared:** each `RECORD` file itself (no hash recorded: 1 per package) and the console-script entries outside `site-packages` (`mlx_lm` 18, `mlx` 2, `mlx_metal` 0). No file under `mlx_lm/` exists outside `RECORD` (excluding `__pycache__`) | **OBSERVED** for the entries stated (the compared files equal the wheel's recorded contents; this does not verify the wheels against PyPI or their origin). The other 42 distributions were compared by name and version only and were **not file-hashed** |
| Relevant companions | not pinned in `pyproject.toml` | `transformers` 5.22.2, `tokenizers` 0.23.3, `sentencepiece` 0.2.3, `safetensors` 0.8.0, `huggingface_hub` 2.4.0 | **OBSERVED** (versions only) |

Verdict: **for the environment in the granted folder, the recorded versions match the pinned mlx-lm 0.32.2 / mlx 0.32.4
configuration** (versions from the dist-info metadata and the lock comparison). What this does not show: that Metal is
available (`mx.default_device()` was not called), the macOS version, the memory size, the identity of the target Mac, the
origin of the wheels, or that the same holds for any other environment on the machine or for the installed Studio runtime.

## 3. Model-family identifiers and module presence

Hub identifiers are from `config.json` at the pinned revision (read as text on 2026-12-01). mlx-lm chooses the module from
the **top-level** `model_type` (`mlx_lm/utils.py:209-227`: `importlib.import_module("mlx_lm.models.<model_type>")` after
the two remapping tables at `utils.py:48-65`; an unknown type raises "Model type ... not supported", `utils.py:223-225`).

| Candidate | Hub `architectures` / top-level `model_type` / text-level `model_type` | Module in the installed package | Matching dispatch | Runnable? |
|---|---|---|---|---|
| Qwen3-1.7B + TR04 (incumbent, rev `70d244cc`) | `Qwen3ForCausalLM` / `qwen3` / n/a | `mlx_lm/models/qwen3.py` present | `qwen3` imports `models.qwen3` | an earlier phase recorded an import-only check of this module (DR-003) and the repository worker was used with it in earlier recorded work; **neither is re-verified here** |
| Qwen3.5-2B (rev `15852e8c`) | `Qwen3_5ForConditionalGeneration` / `qwen3_5` / `qwen3_5_text`; carries `vision_config` | `mlx_lm/models/qwen3_5.py` present (imports `qwen3_next.py`, `gated_delta.py`, `cache.py`) | top-level `qwen3_5` imports `models.qwen3_5`; `ModelArgs.from_dict` accepts `text_config` (`qwen3_5.py:397-405`); `sanitize` drops `vision_tower*` and `model.visual*` weights (`qwen3_5.py:429-441`) | **UNVERIFIED** |
| Qwen3.5-4B (rev `851bf6e8`, proposed 4-bit) | same identifiers as the 2B | same module | same | **UNVERIFIED**; no model directory or pack was inspected, so **no 4-bit artifact was inspected** (section 6) |
| Gemma 4 E2B-it (rev `4adf1574`) | `Gemma4ForConditionalGeneration` / `gemma4` / `gemma4_text`; carries `vision_config` and `audio_config` | `mlx_lm/models/gemma4.py` and `gemma4_text.py` present | top-level `gemma4` imports `models.gemma4`, which wraps `gemma4_text.Model` (`gemma4.py:31-47`); `sanitize` drops `vision_tower`, `audio_tower`, `multi_modal_projector`, `embed_audio`, `embed_vision` (`gemma4.py:54-80`) | **UNVERIFIED** |

Additional static observations:

- **`qwen3_5_text`: no module and no remapping.** There is no `models/qwen3_5_text.py` and neither remapping table has a
  `qwen3_5_text` entry (`utils.py:48-65`), so by static dispatch (`utils.py:209-227`) a configuration whose **top-level**
  `model_type` were `qwen3_5_text` would reach "Model type ... not supported" (`utils.py:223-225`). The pinned hub
  checkpoints use the top-level `qwen3_5`, so this concerns only a hypothetical text-only re-export, whose actual `config.json`
  was not seen.
- **`gemma4_text`: the module exists** (`models/gemma4_text.py`, with `Model` and `ModelArgs`, `gemma4_text.py:17` and `:580`),
  so a top-level `model_type: gemma4_text` is statically **reachable** through `importlib.import_module`. This audit makes no
  claim that such a configuration loads or does not load: top-level text-only configuration and load compatibility for
  Gemma 4 are **UNVERIFIED** (the pinned hub checkpoint uses the top-level `gemma4`).
- `Qwen3.5-2B` and `4B` hub configs record `tie_word_embeddings: true`; the `Qwen3_5` module drops `lm_head.weight` when tied
  (`qwen3_5.py:356-357`).
- Gemma 4 applies `final_logit_softcapping` (hub value `30.0`) **inside the model** (`gemma4_text.py:608-609`), so a logits
  processor sees already-soft-capped logits.
- Reference only (not on the shortlist, mapping **not verified**): the package also contains modules named `qwen3_5_moe`,
  `qwen3_next`, `qwen3`, `smollm3`, `phi3`, `granite`, `granitemoehybrid` and 100+ others (137 files under `mlx_lm/models/`
  including helpers). Qwen3.5-0.8B shares the family identifiers recorded in `SOURCE_SNAPSHOT.json`; Qwen3-4B-Instruct-2507,
  Gemma 4 E4B-it, SmolLM3-3B, Phi-4-mini and Granite-4.0-micro hub `model_type` values were **not read**, so no mapping is
  asserted for them.

## 4. Generation interface (`stream_generate`, `generate_step`, `logits_processors`)

All statements are from reading the installed source; no call was made.

| Fact | Source |
|---|---|
| `generate_step(prompt, model, stream=..., *, max_tokens=256, sampler=None, logits_processors=None, max_kv_size=None, prompt_cache=None, prefill_step_size=2048, kv_bits=None, kv_group_size=64, quantized_kv_start=..., prompt_progress_callback=None, input_embeddings=None)` | `mlx_lm/generate.py:313-330` |
| `stream_generate(model, tokenizer, prompt, max_tokens=256, draft_model=None, stream=..., **kwargs)` forwards `**kwargs` (including `logits_processors`) to `generate_step` when no draft model is used | `generate.py:667-675`, `:719` |
| A processor type is `Callable[[mx.array, mx.array], mx.array]` | `mlx_lm/sample_utils.py:10` |
| Processors run in list order on `logits` of shape `(1, V)` (`logits[:, -1, :]`), **before** `logprobs = logits - logsumexp(logits)` and the sampler | `generate.py:414-428` |
| The first argument is a one-dimensional array of **all tokens seen so far, prompt included**: prefill chunks are appended (`:452-455`) and each step appends the new input token (`:417-421`); the processor receives no separate prompt length | `generate.py:416-423`, `:451-455` |
| Processors are called only when the list is non-empty and the step's input is non-empty | `generate.py:416`, `:451` |
| The default sampler is greedy `argmax` over log-probabilities computed as `logits - logsumexp(logits)`. If **every** entry of a row were masked to `-inf`, that arithmetic is non-finite; what `argmax` returns on such a row is **not defined by the source read and is UNVERIFIED**. All-masked or non-finite logits must never be assumed safe: a processor must fail closed (P3) | `sample_utils.py:133-134`, `generate.py:393`, `:427-428` |
| The loop computes step `n+1` before yielding step `n` (`mx.async_eval`), feeding the **lazy** token array back as the next input | `generate.py:471-478` |
| End of sequence: the loop stops as soon as the sampled token is a member of `tokenizer.eos_token_ids` (before it is added to the detokenizer); `finish_reason` is `"stop"` iff the last token is in that set | `generate.py:739`, `:770` |
| `eos_token_ids` is a **set**: `eos_token_ids` argument plus `tokenizer.eos_token_id`; the argument comes from `config["eos_token_id"]`, which `generation_config.json` overrides when it has a truthy `eos_token_id` | `tokenizer_utils.py:359-361`, `utils.py:363-377`, `:700` |
| Thinking default: `TokenizerWrapper.apply_chat_template` sets `enable_thinking` to `has_thinking` unless the caller passes it; `has_thinking` is true when the vocabulary contains a known think marker pair (`<think>`/`</think>` and others, including the two-part Gemma 4 style `<\|channel>`/`<channel\|>`) | `tokenizer_utils.py:265-301`, `:391-395`, `:450-451` |
| The repository worker already passes `enable_thinking=False` explicitly and calls `stream_generate` **without** `logits_processors` | `src/axiom_studio/ax01/worker.py:256-261` |
| Two other call paths exist with different shapes (batch: per-sequence list of processors called as `processor(context, logits)` with a context object; speculative: `_process_and_sample(tokens, logits)`). AXIOM's worker uses neither | `generate.py:1401-1410`, `:553-562` |
| No grammar, JSON-schema or other constrained-decoding option exists in the package: a search outside `models/` and `tool_parsers/` found only a tool-schema helper. `TokenizerWrapper.response_format` carries response-segment transitions used by `server.py`, not a decoding constraint | search of the installed tree; `tokenizer_utils.py:354`, `:509-515` |

Static conclusion: the **pinned `stream_generate` accepts `logits_processors` and the call contract is the one in the table
above: OBSERVED statically, UNVERIFIED by execution.**

## 5. Relation to the accepted T3 mock-mask interface

T3 (PR #39, `0ac6fe0`) provides `TokenVocabulary`/`token_vocabulary(tokens, eos_id)`, `TokenMask` with
`allowed(state) -> tuple[int, ...]` (sorted ids), `advance(state, token_id)` and an opaque `MaskState`. It is explicitly
**not** a `logits_processors` callable and not wired anywhere (T3 limitation 6). Gaps found by reading both sides:

| # | T3 side | Runtime side (section 4) | Gap (unresolved; nothing implemented here) |
|---|---|---|---|
| G1 | `allowed()` returns a tuple of ids | a processor must return an `mx.array` of shape `(1, V)` | an adapter from id tuple to a masked logits array is needed; its dtype, construction cost per step and handling of logit width are unspecified |
| G2 | state advanced one token at a time by `advance(state, token_id)`; wrong state types raise `ConstraintError("invalid_state")` | the processor receives **all** tokens including the prompt and **no prompt length**; the same processor objects persist for the whole generation | an adapter must know the prompt length, advance the state exactly once per generated token, and be created per request (a reused processor would carry a stale state); validation that the observed token is one the mask allowed is not defined |
| G3 | the next token is fed back lazily (`mx.async_eval`) | advancing a Python automaton needs the concrete value of the previous token | the adapter has to read the token value inside the processor, which forces evaluation of the previous step; this is a **static inference** about pipelining, not a measurement, and its latency cost is **unmeasured** |
| G4 | a single `eos_id` allowed only at an accepting state | `eos_token_ids` is a set and decoding stops at any member | the effective stop set must be allowed together at accepting states and masked together elsewhere; see section 7 for the candidates' recorded ids |
| G5 | `TokenMask.__init__` requires **every character of the grammar alphabet as a one-byte token** (`vocabulary_incomplete` otherwise) | real tokenizers were not read (Issue boundary) | whether each candidate's vocabulary provides that coverage is **UNVERIFIED**; special tokens, byte-fallback and pre-tokenizer spacing are untested (T3 limitation 6) |
| G6 | `MAX_VOCAB_TOKENS = 262_144`, `MAX_TOKEN_BYTES = 256`; no aggregate vocabulary or peak-memory budget (T3 section 10.4) | logit width in hub configs: `vocab_size` 151,936 (incumbent), 248,320 (Qwen3.5 text config), 262,144 (Gemma 4) | the T3 cap equals the Gemma 4 configured width exactly (no headroom if a later model were larger). Whether a tokenizer's entry count equals the logit width, and how entries map to logit indices, is **UNVERIFIED** (tokenizers unread). A budget and a validated vocabulary boundary remain required before runtime wiring (T3 10.4); none is proposed here |
| G7 | trie walk per step in Python (T3 reports state and edge counts only) | the processor runs inside the generation step | per-step cost on a production-size vocabulary is **UNMEASURED** (timing is prohibited here) |

## 6. LoRA and quantization conventions (static)

| Fact | Source |
|---|---|
| LoRA targets are chosen by module **path** inside each block of `model.layers`; with no `keys` set, every `nn.Linear`, `QuantizedLinear`, switch-linear and embedding in the selected blocks is converted; with `keys` set, only paths in `keys`; the last `num_layers` blocks are converted | `mlx_lm/tuner/utils.py:95-120` |
| A key that matches no module in a block is **skipped silently** (`if lora_layers:`); no error, no warning | `tuner/utils.py:113-116` |
| Every candidate exposes a `layers` property (`qwen3.py:233`, `qwen3_5.py:344` and `:572`, `gemma4.py:84`, `gemma4_text.py:666`); `lora.py` raises if `num_layers` exceeds `len(model.layers)` | `tuner/utils.py`, `lora.py:234-238` |
| Adapters load with a **name and shape check** against the model's adapter parameters and raise `ValueError` on any mismatch | `tuner/utils.py:123-173` |
| Fine-tune types: `lora` (default), `dora`, `full`; DoRA is refused for switch-linear layers | `lora.py:48`, `tuner/utils.py:77-79` |
| Quantized base layers are supported by the LoRA wrapper (`LoRALinear.from_base` handles `nn.QuantizedLinear`; the guide states a quantized `--model` makes training QLoRA) | `tuner/lora.py:22-23`, `mlx_lm/LORA.md:77-78` |
| The guide's list of model families **does not name** Qwen3, Qwen3.5 or Gemma 4 (it lists "Gemma"). This describes the guide text only, not code support | `mlx_lm/LORA.md:5-14` |
| `convert` offers `q_bits`, `q_group_size`, `q_mode` in `affine`, `mxfp4`, `nvfp4`, `mxfp8`, and mixed recipes `mixed_2_6`, `mixed_3_4`, `mixed_3_6`, `mixed_4_6` | `mlx_lm/convert.py:80`, `:85-96`, `:218-224` |
| Model-specific quantization hooks: Qwen3.5 returns a predicate only for MoE (not the dense 2B/4B); Gemma 4 keeps `router.proj` at 8 bits; Qwen3.5 keeps `A_log` out of dtype casting | `qwen3_5.py:375-394`, `gemma4_text.py:657-664` |

Incumbent adapter convention (repository record, `registry.json`; the adapter bytes were **not** read): rank 8, 8 layers,
keys `self_attn.q_proj` and `self_attn.v_proj`, scale 20.0. Applying that **same convention** to the candidates, by static
reading of module names and the pinned hub configs:

| Candidate | Where `self_attn.q_proj` / `self_attn.v_proj` exist | Effect of "last 8 layers, q and v" | Status |
|---|---|---|---|
| Qwen3 (incumbent) | every block (`qwen3.py:55-58`) | all 8 blocks adapted | OBSERVED (static) |
| Qwen3.5-2B (24 layers) | only in full-attention blocks, where `(layer_idx + 1) % full_attention_interval == 0` with interval 4 (`qwen3_5.py:209-217`; attention class from `qwen3_next.py`); the other blocks are `linear_attn` with `in_proj_qkv`, `in_proj_z`, `in_proj_b`, `in_proj_a`, `out_proj` (`qwen3_5.py:116-130`) | blocks 16 to 23 contain full attention only at indices 19 and 23, so **2 of 8** blocks match; the rest are skipped silently | OBSERVED (static); consequence for quality **not assessed** |
| Qwen3.5-4B (32 layers) | same rule | blocks 24 to 31: full attention at 27 and 31, so **2 of 8** | OBSERVED (static) |
| Gemma 4 E2B-it (35 layers, 20 KV-shared) | `q_proj` in every block; `k_proj`/`v_proj` only when `layer_idx < 35 - 20 = 15` (`gemma4_text.py:185`, `:209-213`); the sanitizer drops K/V projections of shared layers (`:612-640`) | blocks 27 to 34 all have shared KV, so only `q_proj` matches; `v_proj` is **absent** in all 8 | OBSERVED (static) |

Incumbent adapter on a different base: **NOT SUPPORTED.** An adapter holds low-rank deltas for one base model's named
tensors and shapes; `load_adapters` rejects mismatches (`tuner/utils.py:159-171`), and even a coincidentally matching tensor
would not carry meaning for different base weights. Cross-family reuse of the TR04 adapter is not a supported path; a new
adapter would need its own separately authorized experiment (no training here).

Static support is not verified execution: **LoRA/QLoRA on any candidate, loading a quantized candidate, and a 4-bit
Qwen3.5-4B artifact are UNVERIFIED.** The proposed 4-bit variant is a conversion option in `convert`; no quantized artifact
was inspected and no source of one was checked.

## 7. Tokenizer, chat-template and stop-token metadata (documented sources only)

No tokenizer file, chat template file or vocabulary was read. Sources: earlier recorded research (REFERENCES.md REF-032,
REF-033, REF-042, REF-044) and the configuration JSON viewed on 2026-12-01 (section 9).

| Item | Qwen3-1.7B (incumbent) | Qwen3.5-2B | Qwen3.5-4B | Gemma 4 E2B-it |
|---|---|---|---|---|
| Chat template with explicit thinking switch | yes: `enable_thinking=False` branch inserts an empty think block (REF-032/033); worker passes `False` (`worker.py:256-261`) | **UNKNOWN** (template file not read) | **UNKNOWN**; card statement recorded in REF-042: thinks by default, `enable_thinking: False` passed through `chat_template_kwargs` | **UNKNOWN**; card statement recorded in REF-044: native system role and configurable thinking through a token in the system prompt (spelling as recorded there; not re-verified) |
| Thinking default (documented) | thinking template default; AXIOM overrides to non-thinking | non-thinking by default, card warns of thinking loops (REF-042) | thinks by default (REF-042) | configurable (REF-044) |
| mlx-lm behaviour if the caller omits `enable_thinking` | `has_thinking` of the vocabulary decides (section 4) | depends on whether the vocabulary has a think marker pair: **UNKNOWN** | same: **UNKNOWN** | `<\|channel>`/`<channel\|>` logic exists in the package (`tokenizer_utils.py:283-292`); whether the tokenizer defines them is **UNKNOWN** |
| `config.json` EOS ids | top-level `eos_token_id` 151645, `bos_token_id` 151643 | `text_config.eos_token_id` 248044; **no top-level** `eos_token_id` | same as 2B | top-level `eos_token_id` `[1, 106]`; `text_config.eos_token_id` 1 |
| `generation_config.json` EOS ids | `[151645, 151643]` | **absent at the pinned revision** (HTTP 404) | absent (HTTP 404) | `[1, 106, 50]` |
| Effective stop set seen by mlx-lm (`generation_config` overrides `config`, then plus the tokenizer's own `eos_token_id`) | `{151645, 151643}` plus tokenizer value; registry pins `[151643, 151645]` and the worker refuses a mismatch (`worker.py:173-176`) | derived from the tokenizer only (no top-level id): **UNKNOWN** | **UNKNOWN** | `{1, 106, 50}` plus tokenizer value: **UNKNOWN** until the tokenizer is read |
| Sampling defaults in `generation_config.json` | temperature 0.6, top-k 20, top-p 0.95 | not available | not available | do_sample true, temperature 1.0, top-k 64, top-p 0.95 |

`generation_config.json` is read by mlx-lm **only** for `eos_token_id` (`utils.py:367-377`); its sampling defaults are not
applied. The default sampler is greedy, which matches AXIOM's greedy-decoding contract (ADR 0014).
Special-token names, whether every ASCII alphabet character is a single-byte token, byte-fallback entries, added tokens,
normalization and the actual token coverage are **UNKNOWN** for all four candidates and are not inferred.

## 8. Compatibility matrix

Statuses: **OBSERVED** (seen in installed files, repository records or public metadata, as stated), **NOT SUPPORTED**
(the package or design states or enforces that it does not work), **UNVERIFIED** (not checked or only statically
indicated), **BLOCKED** (needs a prerequisite that is missing). Module references are package-relative to `mlx_lm/`.

| ID | Check | Status | Evidence | Limitation |
|---|---|---|---|---|
| M01 | The granted environment is an Apple Silicon macOS environment | OBSERVED | device info `darwin` / `arm64` (one session tool); wheel tags `cp312-cp312-macosx_26_0_arm64` | not confirmed as the target Mac (a second tool reported a different device identifier) or as the installed Studio runtime; macOS version, hardware model, memory not read; Metal availability not called |
| M02 | Python 3.12 matches the pin | OBSERVED | `pyvenv.cfg` `version_info = 3.12.16` | interpreter binary not executed |
| M03 | `mlx` 0.32.4 / `mlx-metal` 0.32.4 / `mlx-lm` 0.32.2 installed as pinned | OBSERVED | dist-info `METADATA`, `_version.py` | one environment only |
| M04 | Installed dependency set equals `envs/model/uv.lock` | OBSERVED | 45 of 45 name and version matches | versions only; not a wheel-hash comparison against the lock |
| M05 | Installed package files unmodified against `RECORD` | OBSERVED | 216 / 49 / 416 files hash-match | does not prove the wheels match PyPI |
| M06 | `qwen3` module present (incumbent) | OBSERVED | `models/qwen3.py` | loading/generation not re-run |
| M07 | `qwen3_5` module present; hub top-level `model_type` is `qwen3_5` | OBSERVED | `models/qwen3_5.py`; `config.json` of 2B and 4B | module presence is not runnable compatibility |
| M08 | `gemma4` / `gemma4_text` modules present; hub top-level `model_type` is `gemma4` | OBSERVED | `models/gemma4.py`, `gemma4_text.py`; `config.json` of E2B | same |
| M09 | Qwen3.5-2B / 4B / Gemma 4 E2B load and generate under 0.32.2 | UNVERIFIED | no load or import was done | needs a separately authorized runtime test (section 10) |
| M10 | Static dispatch of a hypothetical top-level `model_type: qwen3_5_text` | NOT SUPPORTED (static) | no `models/qwen3_5_text.py`, no remapping entry (`utils.py:48-65`, `:209-227`) | hypothetical text-only re-export only; the pinned hub checkpoints use `qwen3_5`; no such `config.json` was seen |
| M11 | `stream_generate` forwards `logits_processors` to `generate_step` | OBSERVED (static) | `generate.py:667-719`, `:313-330` | not executed |
| M12 | Processor contract: `(tokens, logits(1, V)) -> logits`, tokens include the prompt | OBSERVED (static) | `generate.py:414-428`, `:451-455`; `sample_utils.py:10` | not executed |
| M13 | Stop handling is a set of ids | OBSERVED (static) | `generate.py:739`, `:770`; `tokenizer_utils.py:359-361` | T3 mask has one `eos_id` (G4) |
| M14 | T3 mask is usable as a processor without an adapter | NOT SUPPORTED | T3 limitation 6; gaps G1 to G3 | no adapter exists; none written |
| M15 | Built-in constrained decoding (grammar or schema) in 0.32.2 | NOT SUPPORTED | search of the installed tree (section 4) | search is by keyword over the tree |
| M16 | Every grammar alphabet character is a single-byte token in each candidate vocabulary | UNVERIFIED | tokenizers not read | prerequisite P2 |
| M17 | T3 vocabulary cap against real logit widths | OBSERVED | cap 262,144; widths 151,936 / 248,320 / 262,144 from hub configs (numbers only) | entry-to-logit mapping and padding **UNVERIFIED**; no budget defined |
| M18 | Stop-token set of Qwen3.5 and Gemma 4 as mlx-lm will see it | UNVERIFIED | Qwen3.5: no top-level EOS and no `generation_config.json`; Gemma 4: `[1, 106, 50]` plus tokenizer | needs tokenizer reading (P2) |
| M19 | Chat-template switch and special tokens for Qwen3.5 / Gemma 4 | UNVERIFIED | only card statements (REF-042, REF-044) | template file unread |
| M20 | LoRA key selection is by module path, silent on non-matching keys | OBSERVED (static) | `tuner/utils.py:95-120` | not executed |
| M21 | Incumbent keys (`q_proj`, `v_proj`, last 8) on Qwen3.5 | OBSERVED (static) | 2 of 8 blocks match (section 6) | quality effect not assessed |
| M22 | Incumbent keys on Gemma 4 E2B-it | OBSERVED (static) | `v_proj` absent in all of the last 8 blocks (section 6) | quality effect not assessed |
| M23 | Incumbent adapter reused on another family | NOT SUPPORTED | `tuner/utils.py:159-171`; adapters are base-specific | adapter bytes not read |
| M24 | QLoRA / quantized-layer wrapper present | OBSERVED (static) | `tuner/lora.py:22-23`, `LORA.md:77-78` | execution UNVERIFIED for every candidate |
| M25 | LoRA guide family list covers the candidates | NOT SUPPORTED (documentation) | `LORA.md:5-14` names neither Qwen3, Qwen3.5 nor Gemma 4 | guide text only; code may still work |
| M26 | 4-bit Qwen3.5-4B artifact | UNVERIFIED | `convert` options exist (`convert.py:85-96`) | no model directory or pack was inspected, so no artifact was inspected; no provenance checked |
| M27 | Custom remote code required by the checkpoints | OBSERVED (none) | no `auto_map` or `model_file` in the three candidate `config.json`; `load` defaults `trust_remote_code=False`; a `model_file` would be refused without it (`utils.py:459-465`) | tokenizer-side custom code **UNVERIFIED** (tokenizers unread) |
| M28 | Download path in `load` | OBSERVED (static) | `_download` calls `snapshot_download` when the given path does not exist (`utils.py:268-289`) | offline safety of a real load is **UNVERIFIED**; a runtime test must pass an existing local directory; see P1 |
| M29 | Other environments and the installed Studio runtime | UNVERIFIED | not inspected | out of scope |
| M30 | Memory fit, latency, accuracy, model ranking | UNVERIFIED (not assessed) | none | no claim made |
| M31 | Static dispatch of a top-level `model_type: gemma4_text` | OBSERVED (module reachable); load UNVERIFIED | `models/gemma4_text.py` present with `Model` and `ModelArgs` (`gemma4_text.py:17`, `:580`) | whether a text-only Gemma 4 configuration loads is not established |
| M32 | Behavior of the sampler on an all-masked or non-finite logits row | UNVERIFIED | `generate.py:427-428`, `sample_utils.py:133-134`: `logits - logsumexp(logits)` and `argmax` | must not be assumed safe; fail-closed handling is a P3 prerequisite |

No check is **BLOCKED**: the inspected environment and all its packages were accessible. Items that need tokenizer reading
or a run are listed as prerequisites below and are UNVERIFIED rather than blocked by missing access.

## 9. Sources and provenance of this audit

Local package files (version 0.32.2 of `mlx-lm`; 0.32.4 of `mlx` and `mlx-metal`) were read on 2026-12-01 from the
inspected environment; paths and line numbers are given inline. Repository files: `envs/model/pyproject.toml`,
`envs/model/uv.lock`, `src/axiom_studio/ax01/registry.json`, `src/axiom_studio/ax01/worker.py`,
`docs/evidence/intelligence-001/SOURCE_SNAPSHOT.json`, `docs/research/intelligence-001/ARCHITECTURE_OPTIONS.md`.
T3 files at `0ac6fe03` (read-only): `src/axiom_router/constrain.py` (symbols `TokenVocabulary`, `TokenMask`,
`MAX_VOCAB_TOKENS`, `MAX_TOKEN_BYTES`), `docs/evidence/int-001b/T3_CONSTRAINT.md` (limitation 6, section 10.4).

Public hub metadata, read as text over plain HTTPS on 2026-12-01 (JSON of a few kilobytes each, kept only in session
scratch, not committed, no tokenizer, template, vocabulary, weight or adapter file requested). URL pattern
`https://huggingface.co/<repo>/raw/<revision>/<file>`:

| Repository | Revision | Files read | Result |
|---|---|---|---|
| `Qwen/Qwen3-1.7B` | `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e` | `config.json`, `generation_config.json` | both served |
| `Qwen/Qwen3.5-2B` | `15852e8c16360a2fea060d615a32b45270f8a8fc` | `config.json`, `generation_config.json` | config served; generation config HTTP 404 |
| `Qwen/Qwen3.5-4B` | `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` | `config.json`, `generation_config.json` | config served; generation config HTTP 404 |
| `google/gemma-4-E2B-it` | `4adf15748de9e1a0097b6274cee9c15836c41c37` | `config.json`, `generation_config.json` | both served |

The revisions are the ones already recorded in REF-033, REF-042 and REF-044. **Registered in `REFERENCES.md` (Technical
Lead decision, PR #43 comment 7319096469, a narrow exception to the `docs/evidence/` path limit):**

| Source | Register entry | Note |
|---|---|---|
| Installed `mlx-lm` 0.32.2 files and metadata | REF-080 | local-install provenance; in-package `RECORD` entries hash-matched; not a PyPI verification |
| Installed `mlx` / `mlx-metal` 0.32.4 metadata, `pyvenv.cfg`, other dist-info names | REF-081 | versions compared with the lock; not file-hashed except the two packages named |
| Qwen3-1.7B `config.json`, `generation_config.json` | REF-082 | both served |
| Qwen3.5-2B / 4B `config.json`, `generation_config.json` | REF-083 | `generation_config.json` **HTTP 404** at both revisions |
| Gemma 4 E2B-it `config.json`, `generation_config.json` | REF-084 | both served |

Existing rows, historical access dates and other branches were left unchanged; REF-079 belongs to T4. The tooling that
viewed the hub files wrote them to session scratch; they are not committed.

Not read: model cards beyond what REF-032, REF-033, REF-042 and REF-044 already record; the Hub API; tokenizer files; any
model snapshot.

## 10. Prerequisites for a later, separately authorized runtime test (prioritized)

None of these is authorized by this ticket; each needs its own owner or Technical Lead decision.

1. **P1, scope and offline discipline.** An explicit owner authorization naming the models, the steps (load only, one-token
   generation, or more), the checkpoint provenance and the location. Checkpoints must be local directories (so
   `snapshot_download` is never reached, M28), loading must use `HF_HUB_OFFLINE=1` and `trust_remote_code=False`, and a
   download needs its own approval under `envs/model/README.md`.
2. **P2, tokenizer reading.** Authorization to read, as text, the tokenizer configuration and vocabulary of each candidate
   (T3 boundary: tokenizer files only with owner approval). This resolves M16, M18, M19 and the stop-set, special-token and
   chat-template unknowns.
3. **P3, interface decisions (separate implementation ticket).** Define the adapter that turns a T3 mask into a processor:
   per-request instance, prompt-length tracking, one state advance per generated token, a set of stop ids instead of a
   single `eos_id`, vocabulary-to-logit-index mapping and the validated state and vocabulary boundary (G1 to G6). The
   adapter must also **fail closed** when no token is allowed or the logits are non-finite: it must stop with a closed error
   code and never pass an all-masked row to the sampler (M32).
4. **P4, aggregate resource budget.** T3 leaves the aggregate vocabulary and peak-memory budget open; define it before any
   wiring, then measure under a separate timing authorization (G6, G7; processor synchronization cost from G3).
5. **P5, LoRA target policy per family.** Pre-register explicit `keys` and `num_layers` for each family before any training
   (section 6 shows the incumbent convention is partial or absent on the candidates); reusing the TR04 adapter across
   families stays unsupported; training needs its own experiment.
6. **P6, quantized artifact provenance.** State how a 4-bit Qwen3.5-4B would be produced or obtained, with licence,
   revision and verification (M26).
7. **P7, environment scope.** If a candidate must run inside the installed Studio runtime, audit that exact environment
   (M29); this audit covers one `envs/model` environment only.
8. **P8, unchanged gates.** The T1 exact-head Studio CI debt and the other deferrals recorded for T0 to T4 are separate and
   remain mandatory before any integration.

## 11. Limitations

- Static reading cannot show that a model loads, generates correct text, fits in memory or meets any latency target.
- Line references describe the 0.32.2 files that were hashed against `RECORD`; later releases may differ.
- The inspected environment is a single venv; the installed Studio runtime, other worktrees and the model packs were not
  examined (M29).
- Hub metadata is a snapshot of the revisions named; the repositories may change.
- Tokenizer, template and vocabulary facts were deliberately not read; every coverage statement about tokens is UNKNOWN,
  not inferred.
- Two device identifiers reported by two session tools for the Product Owner's machine differed. The hash and version
  evidence above describes the environment in the granted folder and its recorded ARM64 wheel metadata; it does not
  confirm the identity of the target Mac or of the installed Studio runtime. This is unresolved until a later, explicitly
  authorized check.
- The package-metadata, 45-of-45 and `RECORD` results are the implementer's observations, not reviewer-reproduced
  verification of the owner's actual hardware, interpreter or wheel origin.
- Windows is out of scope (the model environment never runs on Windows, ADR 0012).
- No CI applies to this documentation-only change beyond the repository's existing workflows; see the pull request for the
  actual status of the checks at the recorded head.

## 12. Read-only method (reproducible by a reviewer)

For each package-relative file named above: `grep -n` for the cited symbol, `sed -n` for the cited range, and for the
integrity row a per-entry SHA-256 comparison of each `RECORD` line against the file on disk. Version rows come from
`*.dist-info/METADATA`, `WHEEL` and `pyvenv.cfg`; the lock comparison pairs each `*.dist-info` name and version with the
`name` and `version` of `envs/model/uv.lock`. No step starts the environment's interpreter or imports a package.

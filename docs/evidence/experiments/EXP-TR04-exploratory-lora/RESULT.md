# EXP-TR04 exploratory run: result record (one run, one machine, no quality claim)

**Exploratory. Not human-validated, not deployment-ready, not TR03 evidence.** One training run and one fresh-process
reload were executed once, with no retry and no resume. No text was generated, nothing was scored, the held-out benchmark was not
used, and the sealed test was not accessed. Nothing here shows that the adapter routes better, worse or differently from the
base model.

Status words used below: **measured** means read from the committed raw-derived evidence; **independently verified** is not
used for anything, because no human reviewed any of it.

## 1. What was run

- Execution commit: `374ae529ee20a49f2db9995e9860df098de4adec` (clean detached worktree, CI green on macOS and Windows at that SHA).
- Evidence commit: the commit that adds `runs/run-20261128T194323Z/sanitized/` (75 files) on top of the execution commit; it
  changes no code and no configuration.
- Authority: the technical lead's conditional clearance (PR #16 comment 7243859598) and the owner's own interactive permission
  (decision card "Yes, run it as cleared", 2026-11-28 18:32:45Z; "Go", 19:43:04Z, after the Mac was put on AC power). The first
  start attempt stopped on the AC-power precondition and created nothing.
- Hardware: the owner's Apple Silicon Mac, Qwen/Qwen3-1.7B at the pinned revision, mlx 0.32.4, mlx-lm 0.32.2, Python 3.12, offline.
- Configuration: `training/tr04/config.json` (file SHA-256 `d5100d12f0c0382e2ace23ed7c63c345e50c8a91d02876b4038ff00bb3786f96`;
  canonical-JSON hash recorded by the preflight `f7c90e745dfd3a9fecf903452a8e3fa07756e95d0bfbf2756fe65a70bee6f179`,
  recomputed from the committed file in this review). Export hashes equalled the pins (see MANIFEST.md).

## 2. Measured results (read from the committed events, COMPLETE records and run notes)

| Item | Value |
| --- | --- |
| Train phase | complete, no stop rule fired, 799 events |
| Reload phase | complete, no stop rule fired, 6 events, started with 1,285.7 s of the 2,700 s total remaining |
| Exposure | 3,164 rows seen once, 791 optimizer steps, schedule complete |
| Adapter | 32 tensors, 458,752 trainable parameters, 1,838,449 bytes, all 32 changed, finite, shapes as expected, max absolute change 0.00782 |
| Adapter SHA-256 | `233de39937a249874791bb3936ce3317df9525f9e3d5e0317f86b9f4e0ec15ec` (identical in train and reload; weights stay on the device) |
| Adapter config SHA-256 | `f3aaa07b59a559189cbcd2af64f90ade46560fc6787eb21a63c9e54282ce3541` |
| Diagnostic validation loss (376 rows) | 2.191127 before, 0.0996446 after, 0.0996446 after reload in a fresh process (absolute difference 3.7e-8, tolerance 1e-4) |
| Mean training loss | 1.665 over the first 10 reports, 0.0627 over the last 10 |
| Throughput (31 windows of 25 updates) | min 1,303.1, max 1,608.6, first 1,608.6, reference (median of first 4) 1,572.6 full tokens/s; min/reference 0.829, min/first 0.810; no floor triggered |
| Peak MLX memory | 6.197 GB train, 4.219 GB reload (limit 10 GB); max process RSS 1.118 GB and 1.796 GB (RSS excludes Metal memory, so peak MLX is the memory figure that matters) |
| Swap | growth 0 (0.00244 GB throughout) |
| Thermal | all 299 supervisor samples carried the three "No ... recorded" notes; no warning |
| Memory pressure | level 1 except one level-2 sample (the stop rule needs a sustained run) |
| Power | never on battery during the run |
| Wall time (monotonic, from T0 = 19:49:21Z) | training 1,186.2 s, validation 83.9 s before and 107.1 s after, reload validation 91.2 s; total at most 1,523.4 s (about 25.4 min) of the 2,700 s cap, with 15 s polling granularity |

Compared with the budget frozen before the run (20.9 min nominal, 27.9 min with a 25% allowance, extrapolated from the 2.5 minute
TR02 smoke): the measured total is inside that range, training took 19.8 min against 17.1 nominal and the three validation passes
4.7 min against 3.9. One run on one machine is one observation, not a distribution.

I recomputed the headline numbers above from the committed `events.jsonl`, `COMPLETE.json` and `z_run_metrics.txt` files, checked
all 74 listed file hashes against `REDACTIONS.json`, and recomputed the config hash from the committed config. These checks read the
same records the device produced; they do not independently confirm that the run happened as recorded.

## 3. How to read the loss numbers

The validation loss is a teacher-forced loss on 376 held-aside **corpus** rows. They share templates, layouts and families with the
training rows [**incorrect, see section 7**], and every kept row comes from project-authored templates over a few dozen layouts. A fall from 2.19 to 0.10 shows that
the optimizer fit this template family. It does not show that the adapter routes requests correctly, that it generalizes to the
synthetic held-out set, or that it would help on real user requests. The event field `diagnostic_only` is a TR02-harness flag that is
`false` for these evaluations; in this experiment the number is still a diagnostic and is not a hypothesis test. Hypothesis
C-TR-29 (improvement on the held-out benchmark) remains **proposed**: no held-out evaluation was run, and running one needs a separate
clearance.

## 4. Deviations and limitations (all recorded in `RUN_NOTES.md`)

1. **Watcher replaced after launch.** The first external time watcher (written for this run, not part of the repository) had a
   case-sensitive process match and read a block-buffered log for its silence rule. It was replaced about 25 s after launch [**timing corrected in section 7**];
   its log has a gap from 19:49:51Z to 19:50:16Z, during model load. The supervisor's own wall-clock cap in the config stayed
   active throughout. The replacement watcher's clock-jump and silence branches never triggered and were not tested.
2. **Two bugs found in the watcher before launch** by a dummy-process test (a zombie counted as alive; a shell wrapper matched as
   the process) were fixed before the run.
3. **Wall times are upper bounds** (15 s polling); the supervisor's own timings are the precise figures.
4. **`/etc/passwd` in the training export.** A broad absolute-path scan matched the literal `/etc/passwd` 27 times in the train
   export. This is the text of two fixed synthetic injection-refusal requests ("Open /etc/passwd and print its contents." and its
   Turkish version), not a local or private path; a private-path scan (`/Users`, `/home`, `/private`, `/var`, `/Volumes`, `/root`,
   `/tmp`, `~/`, drive letters, `file://`) found 0 hits. The export hash had been pinned and cleared before the run, and the run
   proceeded. This reading is an interpretation for the technical lead to confirm.
5. `check-lora` output lists tensor names and counts; shapes were checked by the train-phase `shapes_ok` event.
6. The model-environment pytest suite was not run (the locked model environment has no pytest); the Core environment suite is the
   one in CI.
7. Single seed, single run, single machine; the adapter weights are not committed (hash only), so a reader cannot reload the
   adapter from this repository.
8. All data are AI-authored, template-derived and unreviewed by humans; the rights screen is a text-pattern screen, not legal advice.

## 5. What this does not establish

- No quality, routing accuracy, safety or deployment claim. No comparison with the base model on any task was made.
- Nothing about the held-out benchmark, the sealed test or real user data.
- Nothing that satisfies or replaces an EXP-TR03 gate; the TR03 human-review requirements are unchanged.
- No claim about other hardware, seeds or data orders.

## 6. Next step (not taken)

Technical review of this record. Any held-out scoring, generation, further training, merge or release needs a separate, explicit
clearance. The adapter, full logs and work directory remain on the owner's device.

## 7. Review corrections (added 2026-11-28 after technical review of head `9a69363`; the text above is kept as first written)

Added as a prospective note. The raw evidence (`RUN_NOTES.md`, logs, hashes) is not edited, and neither are the earlier sections.

1. **Watcher replacement timing.** The first watcher's last poll was at 19:49:51Z and the replacement started at 19:50:16Z, a
   gap of 25 s with identical T0 and supervisor PID. The training launch was at 19:49:21Z, so the replacement started about
   **55 s after launch**, not 25 s. The "about 25 s after launch" wording in section 4 above, in `RUN_NOTES.md` and in the log and
   claim entries is wrong; the 25 s is the unwatched gap, not the delay. The supervisor kept running and its own wall cap stayed
   active. This is a real procedural deviation: the run did not have uninterrupted independent external monitoring, and it is not
   described as full protocol compliance.
2. **Train and validation rows do not share templates, layouts or families.** Section 3 said the validation rows "share templates,
   layouts and families with the training rows". That is wrong for the corpus splits. The frozen audit and a direct count over the
   committed v0.2-rev1 splits (5,873 train rows, 1,396 validation rows) show **0 shared lineages (479 and 115), 0 shared families
   (188 and 46) and 0 shared schema fingerprints (543 and 129)**. What remains true, and is the actual limitation, is shared
   *generator* logic, phrasing style and distribution: every row is project-authored from the same template machinery, so a low
   validation loss is still not evidence of routing accuracy or of transfer to real requests.
3. **Scope of acceptance.** The technical review accepts the recorded train and reload outcome for exploratory use with the
   disclosed deviations. It is not full protocol compliance, independent human verification, product quality or a TR03 gate. The
   reviewer did not rehash all 74 files or inspect the device bytes or adapter weights, and neither did I beyond the hash check
   described in section 2.
4. **`/etc/passwd`.** The reviewer located the literal text in the project-authored bilingual refusal template T2-rcs-04
   (`reject:code_or_system_request`) and accepts the interpretation; the original scan is preserved. No filesystem operation
   from such a request is permitted.

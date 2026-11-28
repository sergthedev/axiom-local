# Training

**Model weights and adapters are never committed.** The one authorized exploratory TR04 run is recorded under
[docs/evidence/experiments/EXP-TR04-exploratory-lora/](../docs/evidence/experiments/EXP-TR04-exploratory-lora/RESULT.md); the other
training drivers here (TR02, TR03) were not run by this branch.

- Protocols: EXP-009 untuned baselines and model selection, EXP-010 LoRA smoke and pilot (EXP-010 is *not run on this branch*;
  it ran and was scored on the separate draft PR #11), in
  [docs/evidence/experiments/](../docs/evidence/experiments/README.md); decision record
  [ADR 0012](../docs/decisions/0012-optional-model-environment.md).
- Environment: the optional Apple Silicon project in [envs/model/](../envs/model/README.md).
- Data: `python -m axbench export-mlx --out <directory outside the repository>` writes chat-format `train.jsonl`
  and `valid.jsonl` from the AXBENCH development splits. It never writes the test split.
- Training, validation and held-out test data stay separate. Model weights, adapters and caches are never committed.
- EXP-TR03 (proposed, draft, nothing run): research protocol and plan tooling in [tr03/](tr03/README.md) and
  [docs/evidence/experiments/EXP-TR03-research-protocol/](../docs/evidence/experiments/EXP-TR03-research-protocol/PROTOCOL.md);
  blocked by human, rights and clearance gates.
- EXP-TR04 (proposed, exploratory, nothing run): a separate automated one-epoch LoRA driver on machine-audited rows in
  [tr04/](tr04/README.md) and
  [docs/evidence/experiments/EXP-TR04-exploratory-lora/](../docs/evidence/experiments/EXP-TR04-exploratory-lora/PROTOCOL.md); not
  human-validated, not deployment-ready, needs technical clearance; EXP-TR03's human-review gates are unchanged. One run was
  executed once under a clearance (see its `RESULT.md`); a held-out evaluation is prepared in `tr04/eval.py` but not cleared and
  not run.

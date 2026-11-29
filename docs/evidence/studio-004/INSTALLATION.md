# STUDIO-004 installation record (owner-approved, installation and verification only)

Authorisation: the owner's clearance comment on PR #24 (`#issuecomment-7260352301`) and the owner's message asking to
update the canonical app. Scope: install the reviewed candidate; no new features, training, benchmark, merge,
rebase, force push or duplicate clean-up.

## Identity checked before the change

| Item | Value |
| --- | --- |
| PR #24 head at install time | `0eac5fe83af4197297881324512d7ae8f6258316` |
| Staged build source commit | `f35867441d8986caef49b0082e25d5bc6f0b7bb5`, `source_dirty: false` |
| Commits after the build | documentation and evidence only (`git diff f358674..0eac5fe` touches only `docs/`) |
| Staged archive SHA-256 | `b0ca0cd44e132755cdce6167e97916fcc7e6404c31e01521beb2d2aa685268d8` (matches the report) |
| Staged app | arm64, ad-hoc signature valid, bundle id `dev.axiom-local.studio`, no build paths embedded |
| Intro video SHA-256 | `3396a837640a223e2fd24eec88763aeb22aaaafa391ffbb8cb389742b8c29cf1` in both the previous and the new build record |
| Previously installed | 0.2.0, commit `d1a3d6764479`, built 2026-11-29T16:48:12Z |
| Model pack in the real store | `ax01-tr04-qwen3-1.7b` 0.1.0, base revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`, adapter SHA-256 `233de39937a249874791bb3936ce3317df9525f9e3d5e0317f86b9f4e0ec15ec`, adapter config `f3aaa07b59a559189cbcd2af64f90ade46560fc6787eb21a63c9e54282ce3541`; manifest SHA-256 `4b77ea69…d757aff` before and after |
| Running state | The app was not running when the install began (no process, no worker); nothing had to be quit and no process was killed |

## What the installer did

`install_app.py --plan` and then `--yes` (the documented procedure): checked the bundle, archived the installed app and
the data folder (without the model pack, which stays in place), staged outside `/Applications`, swapped, verified and
registered. Result: `/Applications/AXIOM Studio.app` is 0.2.0, commit `f35867441d89`, built 2026-11-29T17:29:24Z, signature
valid, intro hash unchanged, same bundle id and same storage folder. No alternate installed copy exists.

Rollback archives (outside the repository, in `~/axiom-studio-build/rollback/`), both pass `unzip -t`:

| Archive | SHA-256 |
| --- | --- |
| `AXIOM-Studio-app-0.2.0-d1a3d6764479-20261129T182000Z.zip` (previous app) | `2e3fa2c231d5be2e6d719db1e6b3588ef49a477d89244cbe2ad162ed2016d88b` |
| `AXIOM-Studio-data-20261129T182000Z.zip` (data folder, no model pack) | `76d139cb0ae82750cd78bf5bc17d105f6824c606ced9cb19c78e85475fac7af5` |

To go back: `uv run python studio/scripts/install_app.py --restore ~/axiom-studio-build/rollback/<app archive>.zip --yes`
(it archives the newer app first; the data archive is only needed if data were damaged and must not overwrite newer data).

## Preservation

The eight files of the real store outside the model pack (settings, recent list, two saved results, one Passport, the
storage marker, the model-pack record and a migration backup of the first settings) were hashed before the install and compared after the install and after the
launches below: **identical**. The model pack was not touched (manifest hash unchanged). Nothing was downloaded, deleted
or retrained. Settings kept their values (for example Turkish language, automatic AX-01 load on).

## Verification

| Check | How | Result |
| --- | --- | --- |
| Launch from the canonical bundle through LaunchServices on the **real** store (navigation self-test mode: opens screens, writes nothing) | native, [report](native/installed-real-store-navigation.json) | passed; engine ready; every screen rendered (Turkish UI from the saved settings); no render errors |
| Automatic AX-01 load and readiness evidence | native, same run | ready 5.8 s after start; 12 files / 4.08 GB hashed; adapter 32 tensors, finite and equal to the saved file; offline and socket guard confirmed; MLX 0.32.4 / mlx-lm 0.32.2; worker protocol 1; 0 tokens generated during load; **0 model requests** |
| One worker, clean exit | process list | exactly one app and one worker while open; none after a graceful quit (the app was quit through its own quit command) |
| Full flow on an **isolated throwaway store** with the installed bundle | native self-test, [report](native/installed-isolated-full.json) | passed (17 steps): Guard preview and confirmation of a manual plan, Core result, Passport and fresh-process replay (`exact_match`), Settings changes persisting, and the Insights step (English and Turkish headline from the real packaged Core; no model request) |
| Installed runtime, Rules + Guard + Insights + Passport on an isolated store | the installed bundle's Python driving the service protocol directly | Rules proposal reached Guard preview (source `rules`), nothing computed before confirmation, one confirmation ran, a second was refused; `insight_get` returned the deterministic English and Turkish insight (economic hypothesis only with the given context); `insight_generate` without a model returned the deterministic fallback `model_unavailable`; the result hash was unchanged after the insight calls; a Passport was created |

What was and was not checked natively: the self-test drives the real packaged window with scripted clicks and reads
the interface state (DOM), because UI-automation permission is not available; no screenshots or visual judgement are
claimed. The installed runtime check is a protocol-level check, not a window. The model-assisted Refine path was **not**
exercised (no model text generation, as instructed); AX-01's interpretation help remains unmeasured. The Rules mode in the
window and Cmd+, / command palette were not clicked natively.

## State left behind

The canonical app is installed and **closed**; no worker is running. The Dock was not touched. Old duplicate apps were not
touched (clean-up still needs the owner's separate approval). Installation approval does not imply scientific validation
or a public release.

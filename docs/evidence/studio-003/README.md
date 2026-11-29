# STUDIO-003 evidence: Settings repair, automatic AX-01 readiness, one canonical app

Machine: the owner's MacBook (Apple M5, macOS 27). Baseline: PR #20 head `49a3492`; branch `feat/studio-003-canonical-app`.
Installed build: `/Applications/AXIOM Studio.app`, commit `d1a3d6764479074acb10923fd037368cbd4edec9` (clean tree), arm64,
ad-hoc signed, **not notarized**; the build record (`Contents/Resources/BUILD.json`) is also shown in Settings, About. Raw
reports: `native/`. No model text was generated anywhere in this work (`requests_made` is 0 in every report) and nothing was
confirmed through a model proposal.

## 1. Settings: reproduction, root cause, fix

**How it was reproduced.** UI scripting is not permitted for the build tooling (`osascript` is refused assistive access), so
a diagnostic *self-test* mode was added: when the app is started with `AXIOM_STUDIO_SELFTEST_OUT=<file>`, the real packaged
app (real WKWebView, real Rust bridge, real bundled Python) clicks its own sidebar entries (DOM `click()` on the real elements,
so the real handlers run; the events are synthetic), watches for render errors and writes a report. Run against the unfixed
packaged build with a copy of the owner's settings (Turkish) in a throwaway `HOME`:
`native/repro-before-fix-navigation.json`.

**Result before the fix:** opening Settings failed. The interface unmounted (`tree_alive: false`) and the page reported
`TypeError: o.code.commit.slice is not a function`.

**Root cause.** The Settings screen fetches the engine status and printed `engine.code.commit.slice(0, 12)`. In a source
checkout the Core returns the commit as a string; in the packaged app (no git checkout) it returns an explicit marker
object `{"status": "unavailable", "reason": ...}` for `commit`, `dirty` and the lock digest. `.slice` on an object throws
during render, and with no error boundary React unmounted the whole window, which looks like "Settings did not open". The
browser/dev-bridge screenshots of STUDIO-002 could not show it because the dev engine runs from a checkout. The Passports
screen had the same `.slice` on the same field (it would have failed on the first passport made in the packaged app).

**Fix (smallest, with defence).** `textOrNull`/`boolOrNull` read these fields without throwing; Settings and Passports use
them and show "unavailable" in the person's language; optional fields (`packages`, `code`, AX-01 pack sub-fields, limits)
are read defensively; a `ScreenBoundary` keeps the shell alive if any screen ever throws again (shows the error name and
message, a way back, resets on navigation). 19 regression tests: the packaged engine's real payload shape, a real commit,
missing optional fields, Passports environment block, every AX-01 state, unknown state, no dataset / with dataset, English
and Turkish, collapsed sidebar, sidebar click, theme and language persistence calls, the boundary.

**Native result after the fix** (`native/after-fix-navigation.json`, `after-fix-settings.json`, and the installed-app runs):
all six screens open by sidebar click without errors; Settings shows the engine status; theme and language changes persist
(read back from the service) and the screen stays alive; Settings opens with the sidebar collapsed; the Passports screen renders
the packaged runtime's environment after a real analysis. Not covered natively: the Cmd+, shortcut and the command palette
(they only act on trusted keyboard events, which the self-test cannot produce); they are unit-tested as before. If Cmd+, still
fails on your Mac please tell me; the render path they lead to is the one verified here.

## 2. AX-01: installed model, automatic load, real readiness

* **Recognized / installed.** The real store had no pack (the "disconnected" you saw was the honest `not_installed`). The existing
  verified pack (`~/axiom-studio-build/ax01-pack`) was installed through the app's own service operation using the new app's
  bundled Python (`studio/scripts/install_model_pack.py`): an APFS clone (disk use unchanged), 12 files / 4,081,273,182 bytes hashed
  against the registry: base revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`, adapter
  `233de39937a249874791bb3936ce3317df9525f9e3d5e0317f86b9f4e0ec15ec`, adapter config
  `f3aaa07b59a559189cbcd2af64f90ade46560fc6787eb21a63c9e54282ce3541`, MLX 0.32.4 / mlx-lm 0.32.2. The source pack and every other file were
  untouched; the data folder was backed up first.
* **Automatic load.** One decision per launch, taken when (a) the intro has handed over, (b) the Core answered its handshake and the
  settings are known, (c) the model status is known; it loads only an installed, verified, not-yet-loaded pack, only if the
  persisted setting (default on) allows, asynchronously on the service's model lane (it never blocks the interface, the Core, Manual
  or Rules, or the intro), without retry; a manual unload is never undone; quitting ends the worker. 14 frontend tests cover the gating,
  idempotency, repeated signals, failed load without retry, unload, concurrent manual load, the toggle, and a worker that disappears.
* **Readiness is evidence, not a flag.** *Ready* requires the full load path: hash of all 12 files, worker started from the pack's
  own runtime, versioned handshake, offline flags and socket guard confirmed, adapter loaded finite and equal to the saved file
  (32 tensors, 458,752 parameters), stop ids, within the existing 10 GB MLX / 11 GB process / 2 GB swap limits and the thermal and
  pressure guards. The service reports this as `verification` and Settings lists it; a worker that dies or is stopped while "ready" is
  shown as an error (`worker_exited` / `resource_violation`) after the next light status poll (5 s).

**Installed app, real store** (`native/installed-real-store-*`; Finder-style `open`, no other instance running, read-only
navigation mode, no setting changed): two fresh launches in sequence, each quit before the next: the model went
installed, verifying (~1.0 s after the intro), loading, **ready**: first launch (cold file cache) 18.4 s after the intro, second
5.4 s, final build 5.6 s; one worker process at a time; MLX memory 3.44 GB (limit 10), worker resident 1.0 to 1.6 GB (limit 11),
swap unchanged; after quit no process remained (0.6 s). Sampling is once a second, so a shorter peak would not show. `settings.json` of the real
store was not modified (no `ax01_autoload` key: the default applies).

**Installed app, isolated store** (throwaway `HOME`, `native/installed-isolated-*`): auto-load ready in 7 to 14 s; turning the
setting off persists, after quit and reopen the setting is still off and the model stayed *installed* for 25 s after the intro,
turning it on persists; a deliberately damaged pack (one model file removed from the isolated clone) gives
`error: pack_verification_failed` at launch while the full Core flow still passes natively: synthetic example import, schema review,
Manual Guard preview, confirmed Core result, passport, fresh-process replay `exact_match`, Passports screen
(`installed-isolated-e-corrupt-pack-full-summary.json`; its `passed: false` is only the harness expecting the model to settle
as ready).

Not done and not claimed: no model request was made (nothing was generated; accuracy is unmeasured and "ready" says nothing about it);
no Guard preview from the model was confirmed. If you want to see it work end to end: open the Analysis screen, choose AX-01, type a
request, review the Guard preview and press "Run analysis" yourself.

## 3. One canonical app

* Installed with `studio/scripts/install_app.py` (checks, archive of the previous app and of your data folder, staging outside
  `/Applications`, rename swap, verification, Launch Services registration). Exercised: first install, replacement (archive made, old
  bundle removed), restore from an archive, refusal while the target runs, and refusal of a wrong bundle (tests). Details and rollback:
  [`docs/studio/INSTALL.md`](../../studio/INSTALL.md). Backups: `~/axiom-studio-build/rollback/` (zips, outside application searches).
* Defect in my first installer version, fixed: it staged inside `/Applications`, which left stale Launch Services entries for
  transient paths; I unregistered those (metadata only) and the script now stages elsewhere.
* The intro is untouched: the shipped build record names the approved video hash
  `3396a837640a223e2fd24eec88763aeb22aaaafa391ffbb8cb389742b8c29cf1` (checked against `studio/intro-source/MANIFEST.json` at build time, which
  refuses to build otherwise); in the installed app 3 launches: 204 frames decoded, 0 dropped, 0 corrupted, hand-off at 3.88 s
  (`native/installed-intro-launch-*.json`). I did not watch it or capture it: no screen-recording permission.
* Inventory and the reversible clean-up **plan** (not executed): [CLEANUP_PLAN.md](CLEANUP_PLAN.md).

## Checks (local, at the code commit)

`uv run pytest` 850 passed (was 842); `ruff check` / `format --check` clean; frontend lint, typecheck, `npm test` 87 passed (was 54),
`npm run build`; `cargo test --locked` 15 passed; CI on the PR.

## Limitations

Ad-hoc signed only, not notarized. Native checks use synthetic DOM clicks, not OS-level input; Cmd+, and the command palette are
not covered natively. Real-store runs were read-only apart from the automatic load; the full import/analysis flow was run only
against throwaway stores so your history is untouched. Memory figures are from a one-second sampler. The first cold load after a
reboot may take longer than the 18 s observed. Windows is not addressed.

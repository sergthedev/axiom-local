# Installing and updating AXIOM Studio (one canonical app)

**Canonical app: `/Applications/AXIOM Studio.app`** (bundle id `dev.axiom-local.studio`), a local arm64 build, ad-hoc
signed, **not notarized**, no public distribution. Everything the app keeps is under
`~/Library/Application Support/dev.axiom-local.studio/` (settings, saved results and passports, the installed model
pack record and the pack itself) and `~/Library/Logs/dev.axiom-local.studio/` (service diagnostics). Updating the app
never replaces that data.

## Open it

Open it from Finder, Launchpad or the Dock (drag it to the Dock once; this tooling does not touch the Dock). Do not run
two copies at the same time: they share the same data folder. If macOS shows an "unidentified developer" message
(a quarantine flag, for example after a download), right-click, Open, once.

What you see: the approved intro (pre-rendered, 3.4 s), then the workspace. When the intro has finished and the analysis
engine has answered, **AX-01 loads automatically** once, in the background (Settings, AX-01, "Load AX-01
automatically"; default on). The status bar and Settings show the real state: Not installed, Installed (not loaded),
Verifying, Loading, Ready, or Stopped with an error and why. *Ready* means: every model and adapter file hashed against
its pinned SHA-256, a worker process answered the versioned handshake with the pinned MLX versions, offline flags and
the socket guard were confirmed, the adapter's 32 tensors loaded finite and equal to the saved file, and the stop ids
match. It does **not** mean the model is accurate (the adapter is exploratory) and no text is generated while loading.
If the model fails, Manual and Rules modes and the whole Core work unchanged; nothing retries automatically; use
Settings, "Load AX-01". Unloading it keeps it unloaded for the rest of the session. Quitting the app ends the worker.

## Insights on Results (STUDIO-004)

Every result has an **Insights** section: what the computed numbers say, hypotheses to test (clearly labelled as
not findings), what the result cannot tell you, and next analyses that fill the Analysis form (nothing runs by
itself). It is deterministic and works without AX-01, in English or Turkish. "Refine with AX-01" asks the loaded
model to select and order the items (it never writes text or numbers; unmeasured accuracy; only when you press
it, unless you switch on Settings, Insights, "Ask AX-01 automatically", default off). Turn the section off in
Settings. Details: [ADR 0015](../decisions/0015-ax01-insights.md).

## Update to a newer build (one flow)

```bash
cd <your checkout of the repository>
git switch <the commit you want> && uv sync --locked
uv run python studio/scripts/build_app.py --out ~/axiom-studio-build/<name> --skip-npm-ci   # versioned folder, never the installed app
uv run python studio/scripts/install_app.py --app ~/axiom-studio-build/<name>/"AXIOM Studio.app" --plan   # look first
uv run python studio/scripts/install_app.py --app ~/axiom-studio-build/<name>/"AXIOM Studio.app" --yes
```

`install_app.py` checks the new bundle (signature, arm64, bundle id, build record, clean source tree, runtime, intro
hash) and refuses on any problem; refuses if the installed app is running (`--quit-running` asks it to quit politely, by
path, and waits; it never kills); archives the installed app and your data folder (without the model pack) into
`~/axiom-studio-build/rollback/` (zip files, not app bundles, so no application search finds them); stages the new
bundle outside `/Applications`, swaps it in with renames, verifies it, registers it with Launch Services and removes
the replaced bundle. It needs no sudo as long as `/Applications` is writable by you (it is for administrators); it
stops with a clear message otherwise. Every action is appended to `rollback/install-log.jsonl`.

## Roll back

```bash
ls ~/axiom-studio-build/rollback/AXIOM-Studio-app-*.zip
uv run python studio/scripts/install_app.py --restore ~/axiom-studio-build/rollback/<archive>.zip --yes
```

This archives the current app first, then puts the older one back by the same safe swap. To restore your data folder
(only if something wrote bad data), quit the app and unzip `AXIOM-Studio-data-<time>.zip` over
`~/Library/Application Support/`; the model pack is not in those archives and is left alone.

## The AX-01 model pack

The pack (about 4.4 GB: Qwen3-1.7B files, the TR04 adapter, a relocatable MLX runtime) lives outside the app, installed
as a copy-on-write clone in the data folder (`ax01/packs/`), so it costs almost no extra disk. To install or recognize
it (reads the source pack, never deletes it; no network; does not load or run the model):

```bash
uv run python studio/scripts/install_model_pack.py \
  --runtime "/Applications/AXIOM Studio.app/Contents/Resources/runtime/bin/python3.12" \
  --pack ~/axiom-studio-build/ax01-pack --yes
```

If a valid pack is already installed it is recognized and nothing is copied. The same can be done from the app:
Settings, AX-01, "Install model pack…". Replacing the model is described in [BUILD_AND_UPDATE.md](BUILD_AND_UPDATE.md).

## Find out what is installed, and clean up

```bash
uv run python studio/scripts/install_app.py --status            # canonical app: version, commit, signature; running copies
uv run python studio/scripts/inventory_apps.py                  # every AXIOM Studio bundle on the Mac (read-only)
```

Outdated copies are listed with a reversible clean-up plan in
[docs/evidence/studio-003/CLEANUP_PLAN.md](../evidence/studio-003/CLEANUP_PLAN.md); nothing is removed without your
approval.

## Native self-test (diagnostic)

`AXIOM_STUDIO_SELFTEST_OUT=<file> AXIOM_STUDIO_SELFTEST_MODE=navigation|settings|full open -n --env … "<app>"` makes the
real packaged app open every screen, report render errors and write a JSON report, because UI-automation permission is
not available on the build machine (modes in `studio/src/selftest/runner.ts`; `settings` and `full` change settings or
write results, so use a throwaway `HOME` with `--env HOME=<folder>`). It is inactive in a normal launch.

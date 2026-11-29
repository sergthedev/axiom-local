# Build, install and update AXIOM Studio (local owner build)

> Installing, updating, rolling back and the canonical path `/Applications/AXIOM Studio.app`: see [INSTALL.md](INSTALL.md).

Status: implemented and exercised on one Apple Silicon Mac (macOS 27). Local build only: no public distribution,
no Developer ID, **no notarization**. Windows packaging and Windows MLX are not provided. Rationale: [ADR 0014](../decisions/0014-studio-packaging-ax01-integration-and-update-contract.md).

## What you get

| Artifact | Where it is built | What it contains |
|---|---|---|
| `AXIOM Studio.app` (arm64) | `<build folder>/AXIOM Studio.app` | Tauri shell, web interface, a relocatable Python 3.12 with the locked Core packages and `axiom`, `axiom_router`, `axiom_studio`, the synthetic example CSV, `BUILD.json`, legal files |
| `ax01-pack/` (optional, about 4.4 GB) | `<build folder>/ax01-pack` | `manifest.json`, `model/` (10 Qwen3-1.7B files), `adapter/` (2 TR04 adapter files), `runtime/` (relocatable Python with MLX 0.32.4 and mlx-lm 0.32.2) |

The app does **not** contain the model, the adapter or MLX. Without a pack, Manual and Rules modes and the whole
Core work; AX-01 says "Not installed".

## Build (needs the repository and build tools; the finished app needs none of them)

Prerequisites: Apple Silicon Mac, Xcode command-line tools, Homebrew `python@3.12`, `uv`, Node 22+, Rust
(`brew install rustup && rustup default stable`).

```bash
uv sync --locked
uv run python studio/scripts/build_app.py --out ~/axiom-studio-build --zip
```

The script: builds the shell and web assets (`tauri build --bundles app`), builds the relocatable runtime
(`studio/scripts/runtime_tools.py core`), verifies it (no absolute non-system library reference, imports of every
locked package), copies it into `Contents/Resources/runtime`, writes `BUILD.json` (commit, dirty flag, UTC time),
signs ad hoc, verifies the signature and prints size, architecture and the zip's SHA-256. The zip is not
byte-reproducible (timestamps, signatures); the SHA-256 identifies one artifact, not a reproducible build.
The build folder must be outside the repository. It never touches an installed copy or user data.

## Open it

Double-click `AXIOM Studio.app` in the build folder, or drag a copy to `~/Applications` yourself and open it
from Finder, Launchpad or the Dock. If macOS shows an "unidentified developer" message (this happens when the copy
carries a quarantine flag, for example after a download or AirDrop), use right-click, Open, once. Do not disable
Gatekeeper. The app shows the intro once, then the workspace; the Core starts in the background (about 0.6 s).

Where it keeps things (never inside the app):

| What | Where |
|---|---|
| Settings, saved results, passports, recent list, model pack | `~/Library/Application Support/dev.axiom-local.studio/` (`storage.json` marks the schema; `backups/` holds the copy made when STUDIO-001 data was upgraded; `ax01/` holds the installed pack) |
| Service diagnostics (codes and types only, 256 KiB cap) | `~/Library/Logs/dev.axiom-local.studio/service.log` |

Upgrading from STUDIO-001 keeps the same bundle identifier, so existing settings and results are found and
upgraded in place (backup first, marker last). A data folder written by a newer schema is not touched; persistence
is switched off and the interface says "Nothing is saved".

## AX-01 model pack

Build the pack once from assets you already have (nothing is downloaded or trained; inputs are only read and must
match the registry hashes exactly):

```bash
uv run python studio/scripts/runtime_tools.py model --dest /tmp/ax01-runtime   # relocatable MLX runtime (about 660 MB)
uv run python studio/scripts/make_model_pack.py \
  --model-dir <folder with the Qwen3-1.7B files> --adapter-dir <folder with adapters.safetensors and adapter_config.json> \
  --runtime-dir /tmp/ax01-runtime --out ~/axiom-studio-build/ax01-pack
```

In the app: Settings, AX-01, "Install model pack…", choose the `ax01-pack` folder. The app verifies every file
(about 10 s), copies it into its data folder (an APFS clone when possible, so it costs almost no extra disk),
verifies the copy and records it. Then "Load AX-01" (verification, worker start, load: about 20 s). AX-01 is never
loaded at start-up. "Unload" frees the memory and ends the worker; quitting the app ends it too.

Replace the model: ship a new `registry.json` entry (new pack id/version with its pinned hashes) and a matching
pack; install it from the same dialog. The interface, the Guard and saved data do not change. An unregistered or
altered pack is refused with a specific reason.

## Update or rebuild

1. `git switch` to the commit you want, `uv sync --locked`, run the build command again into a fresh folder name.
2. Quit the running app, replace the app yourself (this tooling never overwrites an installed app).
3. Your data and pack stay in Application Support. A protocol or storage mismatch is reported, not guessed.

UI-only changes (`studio/src`, tokens, intro, brand assets) need a rebuild of the web assets only
(`npm run tauri -- build --bundles app` or the script); they cannot change Core numerical code, which lives in
`src/axiom` and is hashed into every passport. The intro is a pre-rendered video: edit the animation source `docs/studio/intro-reference.html`, run
`python3 studio/intro-source/build_intro.py` (see `studio/intro-source/README.md`), commit the three assets and
`MANIFEST.json`; the player is `studio/src/intro/Intro.tsx`. Measure with `studio/scripts/measure-intro.py`, preview
frames with `studio/scripts/capture-intro.mjs`.

## Verify a build yourself

```bash
codesign --verify --deep --strict "<app>"                       # ad-hoc signature is intact
python3 studio/scripts/measure-intro.py "<app>/Contents/MacOS/axiom-studio" /tmp/perf --launches 6
uv run python studio/scripts/smoke_service.py "<app>/Contents/Resources/runtime/bin/python3.12" examples/synthetic_regions.csv /tmp/smoke-data
```

`smoke_service.py` loads the example CSV, runs one confirmed Pearson analysis, creates a passport and replays it in
a fresh process, with no model involved. Use a throwaway `HOME` for launches you do not want to touch your real
Application Support folder.

# ADR 0014: Standalone Studio app, optional AX-01 worker and update contract

- Status: Proposed (awaiting technical review and owner approval)
- Date: 2026-11-29
- Issue / PR: Issue #19 (STUDIO-002); draft PR targeting `feat/studio-001-foundation` (PR #18), cut from its head `973967536defbe185b4ef3e6f9779dde670cb5ce`
- Extends ADR 0013 (item 11, "AX-01 interface and state contract only", is superseded by this record; the rest of ADR 0013 stands)

## Context

STUDIO-001 ran only from a source checkout (`resolve_launch` read the repository `.venv`), its intro measured
about three frames per second in the real window (see the evidence), and AX-01 was a placeholder. The owner
authorised a smooth intro, a terminal-free macOS app, the existing TR04 adapter connected locally, and a bounded
live smoke, with no training, no held-out data and no new research phase.

## Decision

1. **Intro.** Everything that moves is an HTML box animated with `transform` and `opacity` only: soft gradient
   "dabs" placed once along the real Bezier curve (light trail), one head moved by script-built transform
   keyframes, and one static SVG layer per mark piece. No blur filter, live turbulence, stroke-dash,
   `mix-blend-mode`, backdrop filter or layout property is animated (a test enforces the keyframe rule). The
   workspace mounts when the mark has landed (`startTransition`), fonts are warmed at start-up. Mark geometry is
   still read from `brand/axiom-mark.svg`. A frame probe records `requestAnimationFrame` intervals only in a
   measurement run (`AXIOM_STUDIO_PERF_OUT`).
2. **Packaged Core runtime.** A relocatable copy of the same Homebrew CPython 3.12.16 the Core is validated on
   (interpreter launcher, `Python` library, standard library without tests/GUI/installers), with third-party
   libraries it links to (OpenSSL, xz, sqlite, mpdecimal) copied beside it and every install name rewritten to be
   relative, the Homebrew `sitecustomize` removed so the host site-packages is never consulted, the locked packages
   (`uv export --frozen`, hash-checked, `--target`) and a wheel containing exactly `axiom`, `axiom_router` and
   `axiom_studio`. Everything is ad-hoc signed. A freezer was rejected because Core's fresh-process replay starts
   `sys.executable`; python-build-standalone was rejected to avoid a second Python build whose patch version could
   differ from the locked one. Limits: Homebrew builds are not designed for relocation (the script verifies there
   is no absolute non-system reference and imports every locked package); Windows is not addressed.
3. **Launch.** The shell resolves `Contents/Resources/runtime/bin/python3.12` from its own resource folder and
   starts `python -I -B -m axiom_studio` with a cleared environment and a fixed `PATH`. The development path (an
   environment variable or the repository `.venv`) exists only in debug builds. A missing runtime is a visible
   engine failure; nothing falls back to another interpreter.
4. **AX-01 is optional and out of process.** `src/axiom_studio/ax01` never imports MLX. A model *pack* (base
   model files, adapter files, a relocatable MLX runtime and `manifest.json`) is installed separately into the
   app data folder from a folder the person picks natively (opaque grant). The shipped `registry.json` pins every
   identity (revision, ten model file hashes, two adapter file hashes, 32 tensors / 458,752 parameters, MLX 0.32.4,
   mlx-lm 0.32.2, prompt contract hash, greedy decoding, 256 tokens, stop ids 151643/151645); a pack is accepted
   only if its manifest repeats those identities and every file hashes to them (exactly those files, no links).
5. **Worker protocol `axiom.ax01-worker/1`.** One supervised child (`python -I worker.py`), cleared environment,
   JSON lines, ids, bounded payloads, allow-listed operations (`hello`, `load`, `generate`, `cancel`, `unload`,
   `shutdown`). Sockets are disabled and offline flags set before any import. The worker verifies runtime
   versions, the adapter shape, finiteness and equality with the saved file, and the stop ids; the supervisor
   verifies the offline confirmation. Timeouts, crashes, oversize or malformed replies, resource violations end in
   stable error codes and a dead worker (process group killed, no orphan, parent watchdog). There is no automatic
   load, retry or fallback.
6. **Resource policy.** The frozen conservative limits (MLX 10 GB, process 11 GB, swap growth 2 GB, critical
   memory pressure, thermal throttling) are sampled before load, during work (about 1 s) and after; an unreadable
   probe stops the run. Sampling is coarse and cannot see sub-second spikes; MLX peak is checked after each request.
7. **Guard integration.** `ax01_propose` opens a Guard request context (`begin_request`) on the active dataset,
   sends only `chat_messages(router_input)` to the worker, and reviews the raw answer with
   `review_candidate_text(context, text, source="model")`. Cancel, timeout, crash, dataset change and a late or
   duplicate answer end in `cancel_request` / `router_failure` / `stale_response`. Nothing is repaired, no
   confidence is invented, and a valid PLAN is only a preview that the person confirms. Model operations run on
   their own lane, so the Core and cancel/status stay responsive.
8. **Storage and handshake.** `storage.json` carries `axiom.studio-store/1`; the unversioned STUDIO-001 layout
   is migrated with a backup copy and an atomic marker; a newer or unreadable marker turns persistence off (nothing
   is read as authoritative or written). `hello` returns versioned `capabilities` (operations, worker protocol,
   storage, component versions); the interface refuses a service that lacks an operation it needs.
9. **Maintainability.** UI, brand/intro assets, bridge, service, Core/Guard, model provider and registry, and
   storage remain separate; replacing the model is a registry entry plus a pack, with no frontend or saved-data
   change. No auto-update, no cloud, no plugin system.

## Consequences and limitations

- The app is ad-hoc signed for local use, not notarized; Gatekeeper assessment rejects it (`spctl`), so a copy that
  received a quarantine flag needs the usual one-time "Open" confirmation. No Developer ID is claimed.
- A passport made in the packaged app records `package is not running from a source checkout` for commit, dirty
  flag and `uv.lock` digest; the engine file digest and package versions are the same. Replaying a source-checkout
  passport in the app therefore classifies the environment as differing in those fields (existing Core semantics).
- The AX-01 adapter is exploratory: its task accuracy is unmeasured. Eight synthetic case observations are not an
  estimate.
- Not done: Windows packaging or MLX, notarization, signed updates, a desktop-window UI automation, any benchmark.

## Revision 1 (2026-11-29, intro hotfix)

Item 1 is superseded. The owner rejected the reconstructed intro and approved the Obsidian V2 / Material Study 02
reference (Issue #19 comment 7255880024). Studio now plays a **pre-rendered video** of that reference: the source is
`docs/studio/intro-reference.html` (unchanged), frames are rendered offline by seeking its CSS animations
(`studio/intro-source/render_frames.mjs`), encoded to 2880 x 1440 / 60 fps H.264 with the system encoder
(`encode.swift`) and verified frame by frame; the asset, its poster and its final still are in
`studio/src/intro/assets/` with `MANIFEST.json`. The page animates nothing while it plays. The file is read into
memory at page start and played from a `blob:` URL (CSP `media-src 'self' blob:`), because loading it through the
`tauri://` scheme stalled the first frame natively. The choreography is the approved 3.05 s plus a 0.35 s hold, then
a 350 ms cross-fade; skip, reduced motion (the final still) and a still-based failure fallback are kept. Consequences:
an 8.8 MB binary in Git, an encoder (macOS-only) in the asset build, and an intro that is no longer resolution
independent (it is 2880 px wide; a 3024 px-wide display shows a slight upscale). The measured evidence and its
limits are in `docs/evidence/studio-002/intro-hotfix/README.md`.

## Revision 2 (2026-11-29, STUDIO-003)

Adds: (1) every screen renders inside an error boundary and the Core's `{status: "unavailable"}` markers are read with
non-throwing helpers (the Settings screen had unmounted the whole window on them in the packaged app); (2) a persisted
`ax01_autoload` setting (default on in the owner build) and **one** automatic load decision per launch, taken after the
intro has handed over, the Core handshake has answered and the model status is known, never retried, never undoing a manual
unload; (3) readiness evidence (`verification`) and worker liveness in the provider status, polled every 5 s while ready;
(4) the canonical install path `/Applications/AXIOM Studio.app` with `install_app.py` (check, archive, stage outside the
application folder, rename swap, verify, restore) and `install_model_pack.py`; (5) an env-gated native self-test (diagnostic
only) because UI scripting is unavailable. Unchanged: the Guard, the intro asset, the worker protocol, the registry, the limits.

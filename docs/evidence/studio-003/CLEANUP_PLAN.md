# Duplicate AXIOM Studio apps: inventory and a reversible clean-up PLAN

**Status: a plan only. Nothing listed here was removed, moved or unregistered except the transient staging paths the
installer itself created (see the end).** Inventory source: `studio/scripts/inventory_apps.py` (Spotlight, a bounded folder
walk and Launch Services, read-only), raw output in `inventory/inventory-2026-11-29.json`. Copies are identified by bundle
id, `BUILD.json` commit, build time and signature, never by file name alone. No AXIOM entry exists in the Dock.

**Canonical, keep:** `/Applications/AXIOM Studio.app`, commit `d1a3d6764479` (the build tested in `native/`).

| # | Path | What it is | Verdict | Why |
|---|---|---|---|---|
| 1 | `~/axiom-studio-build/AXIOM Studio.app` | first STUDIO-002 build, commit `686a7e05e1d5` | outdated | Settings crash, no auto-load, rejected intro |
| 2 | `~/axiom-studio-build/intro-hotfix/AXIOM Studio.app` | intro hotfix build, commit `1a150ceaea04` (the build you were running) | outdated | Settings crash; no auto-load |
| 3 | `~/axiom-studio-build/stage-test/Hotfix Copy`, `.../Moved Elsewhere`, `.../NoRuntime` | my launch-test copies of builds 1 and 2 (one has its runtime removed on purpose) | outdated, mine | test artifacts |
| 4 | `~/axiom-studio-build/studio-003/repro` | build that still has the Settings crash plus the test harness, commit `1fe65a015d79` | outdated, mine | reproduction evidence only (the report is in `native/`) |
| 5 | `~/axiom-studio-build/studio-003/build`, `final`, `final2`, `final3` | intermediate STUDIO-003 candidate builds | outdated, mine | superseded by the installed build |
| 6 | `~/axiom-studio-build/studio-003/final4/AXIOM Studio.app` | the build that was installed (commit `d1a3d6764479`) | redundant copy | identical to the installed app; keep the zip next to it instead |
| 7 | `~/Desktop/AXIOM/axiom-local/studio/src-tauri/target/release/bundle/macos/AXIOM Studio.app` | Tauri's intermediate bundle (12.6 MB, **no runtime inside**) | keep the file, unregister it | it is a build output; opening it gives an app with no engine, and Launch Services lists it as "AXIOM Studio" |
| 8 | `~/Documents/ChatGPT/AXIOM-Studio-Prototype/AXIOM Studio.app` | the Nov 25 prototype, bundle id `local.axiom.studio.prototype` | outdated, different product | also named "AXIOM Studio", so Spotlight shows two; yours to decide, I would archive it |
| 9 | `/private/tmp/claude-501/...` | my scratch installer tests | temporary | removed with the scratch folder |

Not apps, keep: `~/axiom-studio-build/rollback/*.zip` (rollback and data backups), `~/axiom-studio-build/ax01-pack` (the model
pack source; the installed clone lives in the app's data folder), every `AXIOM-Studio-arm64.zip`, all data, CSVs, training
assets, the repository and the evidence.

## Proposed steps, all reversible, each needing your approval

1. For each bundle in rows 1-5 and 8: `ditto -c -k --keepParent "<app>" ~/axiom-studio-build/archive/<name>-<commit>.zip`,
   verify the zip (`unzip -tq`), then move the `.app` to the Trash (not `rm`), then
   `lsregister -u "<old path>"`. Restoring is the reverse (`ditto -x -k`, then `lsregister -f`).
2. Row 7: only `lsregister -u` (the file stays; a later `tauri build` re-registers it, which is harmless).
3. Rows 3 and 4 may simply be Trashed after step 1; they are reproducible from the repository.
4. Space reclaimed: about 2.0 GB (eight bundles of 245-254 MB). Archives cost about 85 MB each, or one shared zip per build.
5. Optional: drag `/Applications/AXIOM Studio.app` to the Dock yourself (I did not change the Dock).

What I did change in Launch Services: the installer's own transient staging paths in `/Applications/.AXIOM-Studio-staging-*`
(left registered by my first installer version) and one temp test copy were **unregistered** (metadata only, the files were
already gone). The installer now stages outside `/Applications` and unregisters transient paths itself.

# FINAL-002: distribution preparation record (research preview)

Prepared 2026-12-02 on one Apple M5 MacBook (16 GB, macOS 27.0.1) by the implementation engineer, from the owner's
FINAL-002 instruction. **Nothing was published, uploaded, tagged or merged by this work.** "Verified" below means a
command was run and its output read; nothing is independently reviewed.

## 1. Source and artifact identities

| Item | Value | How verified |
|---|---|---|
| Source commit of the application | `09d440fdf8726d740273702f30cca85665df82a2` (PR #49 head, unchanged at audit time) | `gh pr view`; `BUILD.json` in the app: `source_commit` the same, `source_dirty` false |
| Application | AXIOM Studio 0.2.0, arm64, ad-hoc signed, not notarized | FINAL-001 build record; re-checked: ZIP SHA-256 below, `codesign --verify --deep --strict` valid after a fresh extraction |
| `AXIOM-Studio-arm64.zip` | 90,969,111 bytes, SHA-256 `e309cbdba786119f7e88aec3eb038875bed0cc7aaf5da0b8d7e63f7ef989f4a6` | `shasum -a 256` re-run |
| Base model | `Qwen/Qwen3-1.7B` revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`, 10 files | registry + pack manifest + REFERENCES REF-033; file hashes checked by the Studio pack verifier |
| Adapter | `adapters.safetensors` SHA-256 `233de39937a249874791bb3936ce3317df9525f9e3d5e0317f86b9f4e0ec15ec`, 1,838,449 bytes; `adapter_config.json` `f3aaa07b...3541` | equal to the EXP-TR04 record (`RESULT.md` on the frozen TR04 branch), the Studio registry, the pack manifest and the files hashed here |
| Model pack source | the pack built for STUDIO-002 (12 files, 4,081,273,182 bytes hashed by the verifier; runtime tree hash in its manifest) | `studio/scripts` verifier (`tools/verify_pack.py`): verified |
| `AX-01-model-pack-0.1.0.zip` | 3,440,715,342 bytes, SHA-256 `49b973e4d48f38442d8def2b8e092b87b6ae226ecd02e4ef8b82c5173625e802` | `unzip -t` clean; extracted again and verified; its `ax01-pack` folder is byte-identical (`diff -r`) to the folder used in the smoke test |

## 2. Findings that changed what is distributed

1. **The model pack built in STUDIO-002 contained local build residue.** 31 console-script launchers in
   `runtime/lib/python3.12/site-packages/bin/` had the owner's absolute checkout path in their shebang line, and the
   7,134 precompiled `.pyc` files recorded a scratch build path that contains the owner's account name. Neither is needed
   by the AX-01 worker (`python -I worker.py`). The distribution copy was made with `tools/clean_pack.py`: launchers
   removed, bytecode recompiled with build paths stripped, the manifest's runtime tree hash recomputed, the pack
   re-verified with the application's own verifier. Model and adapter files are untouched; the registry does not pin the
   runtime tree hash. A scan of the cleaned pack for the account name and the local path found none (one false positive:
   a case-insensitive fragment of the word "UserCancelled" in a Rust binary matched the account-name search).
2. **The packaged app has no personal paths.** The same scan over `AXIOM Studio.app` found no account name; it contains
   upstream CI paths (`/Users/runner/...`, compiler build directories) inside third-party wheels and two temporary build
   paths without personal data in console scripts.
3. **A browser-downloaded model pack cannot start.** A copy of the pack runtime with the `com.apple.quarantine`
   attribute (what Archive Utility sets on extraction) is killed (exit 137) when `bin/python3.12` is run; without the
   attribute it runs. The bundled app's own Python in a quarantined app copy ran. The application does not clear the
   attribute when installing a pack. The installation guide therefore tells users to run
   `xattr -dr com.apple.quarantine` on the extracted pack folder (scoped to that folder), or download without a browser.
   Not tested: the full Gatekeeper dialog flow for the app itself on a second Mac.
4. **AX-01 needs macOS 26 or later.** `mlx` and `mlx-metal` wheels in the runtime are tagged `macosx_26_0_arm64`. The
   application's own minimum is macOS 13. Only macOS 27.0.1 was tested.
5. **A third-party licence item is open:** `THIRD_PARTY_NOTICES.md` already states that licensing of the intro video
   (system UI font rendered into pixels) for public distribution has not been reviewed. This is unresolved.
6. **Licence consistency:** the repository records the adapter under the project (MIT) licence; the pack and Hugging
   Face notices were written to match. The Qwen3 base files remain Apache-2.0 with their `LICENSE`.

## 3. Native smoke test of the distributed artifacts

Setup: both ZIPs extracted fresh into a throwaway folder; the app launched with a throwaway `HOME`; the model pack
installed through the app's own *Settings → AX-01 → Install model pack…* dialog; synthetic data only; no network
sockets (`lsof -i` on the app, the Core service and the AX-01 worker found none); the worker ran from the installed
copy of the cleaned pack in the throwaway profile (checked with `lsof`).

Observed: clean profile showed "AX-01 Not installed"; installation verified the pack ("Installed, not loaded");
the automatic load at application start reached Ready about 18 s after launch, and again about 10 s after the
restart. The manual **Load AX-01** button was clicked once, in the sandboxed first attempt that the sandbox stopped (see
below); a successful manual click was not recorded. Ten AX-01 requests: see [smoke/REQUESTS.md](smoke/REQUESTS.md): **6 correct plans, 4
clarification answers where a plan was expected (all three K-means requests and one request with Turkish column
names)**. Confirmed AX-01 plans (Pearson, Spearman, Compare) computed through AX Core; manual K-means and manual
correlation matrix (Pearson, pairwise; result SHA-256 `f363e48c6e91...cb4e9`, the value of FINAL-001's library check)
ran; Passport creation and **fresh-process replay returned "Exact match"** for the K-means, a model-proposed Relate and
the matrix results (environment and native-thread checks "Not run", as designed); quit left no process; after restart the
history of results was kept. The Turkish-character CSV imported with correct diacritics. Screenshots:
[screenshots/](screenshots/).

Not covered: Turkish user interface rendering, the Stop control, keyboard and VoiceOver, other Macs, other macOS
versions, less than 16 GB, quarantine flow of the app itself, any accuracy claim. This is a smoke test of 10 requests.

### Isolation: what held and what did not

- The app's profile, logs, caches and WebKit data landed in the throwaway `HOME` (Issue #51 is correct that
  `AXIOM_STUDIO_DATA_DIR` alone does not isolate; `HOME` did for those folders).
- **`HOME` does not isolate macOS preferences.** The file-open dialog stored its state (dialog size, last folder, go-to
  sheet frame) in `~/Library/Preferences/dev.axiom-local.studio.plist` of the real account, so the real plist changed
  (its previous content was not recorded, so it cannot be restored byte-for-byte). It holds only those dialog keys.
- `sandbox-exec` could not be used while a model was loaded: a sandboxed process cannot start `/bin/ps`, so the AX-01
  resource guard failed closed (`resource_violation`). It was used for the pre-model phase with deny rules for the real
  profile, the installed app, the model folders and outbound network; the later phases used `HOME` only.
- **Incident:** while testing the quarantine behaviour I ran the app executable with `--version` from a scratch copy.
  That starts the application with the real `HOME`: for a few seconds (about 22:57-22:58 local) the real profile was
  used and AX-01 auto-loaded from the real installed pack; no request was sent. The process was stopped with SIGTERM.
  A modification-time search of the real profile, the installed app, the model folders and the staged artifacts found
  changes only in WebKit website-data files, one `service.log` line and the preferences plist above.
- Before/after inventory of 54,384 entries (path, mode, size, modification time) of the real profile, logs, caches, WebKit
  data, preferences, installed app, model folders and staged artifacts: same entry count; the hash differed
  because of the changes listed above.

Recommendation for Issue #51: an explicit isolated profile mode must also redirect preference domains, and the
native test procedure must forbid executing the application binary outside a launcher that sets the isolation variables.

## 4. Redistribution rights (documented basis, not legal advice)

| Component | Licence | Basis |
|---|---|---|
| Qwen3-1.7B weights, tokenizer, configs | Apache-2.0 | upstream model card and `LICENSE` (REFERENCES REF-033); unmodified; licence text shipped in the pack |
| AX-01 adapter | MIT (project licence) | repository `LICENSE`, `THIRD_PARTY_NOTICES.md`; trained on project-authored template text |
| Training-data layouts | İzmir Büyükşehir Belediyesi Open Data (CC BY 4.0 unless stated; 123 packages under the portal's own licence, 2 CC BY) | EXP-TR04 rights screen (automated text screen, not a legal opinion); attribution added to the pack notice and model card |
| Runtime packages (45) | MIT, BSD, Apache-2.0, PSF, ISC, MPL-2.0 AND MIT (tqdm), CNRI-Python (regex) | each package's metadata; table in the pack `NOTICE.md` |
| Intro video in the app | **not reviewed** | `THIRD_PARTY_NOTICES.md`; open item |

## 5. Gate status (R7)

Verified: source and artifact identities; archive checksums; platform restrictions stated; installation steps exercised
on this Mac; no personal path found in the artifacts after cleaning; honest-claims wording. CI on the exact source
commit: macOS Core, Windows Core and Studio succeeded (the Studio job was first cancelled by the runner and passed on
one rerun). **Open:** Technical Lead release acceptance; confirmation of the licence statements above and of the intro
video; Hugging Face account and upload (none done); the quarantine and Gatekeeper flow on a second Mac; independent
evaluation. Publication must not happen until these are resolved by the people who own them.

## 6. Tools used (provenance)

`tools/` holds the scripts used for this record, saved with a `.txt` suffix so they are not linted or run as part of the
project: `clean_pack.py.txt` (distribution copy of a pack), `verify_pack.py.txt` (the application's verifier on a
folder), `audit_runtime_licences.py.txt` and `gen_runtime_notices.py.txt` (licence tables from package metadata),
`profile_inventory.py.txt` (before/after inventory), `ask.sh` and `facts.sh` (accessibility-API driver for the native
smoke test, which relies on a local Swift accessibility helper that is not committed). They are evidence of method,
not supported tooling.

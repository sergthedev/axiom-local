# Intro source and render pipeline

The signature intro is a pre-rendered video of the **owner-approved Obsidian V2 / Material Study 02** animation.

| File | Role |
|---|---|
| `../../docs/studio/intro-reference.html` | The animation source: the approved preview's HTML/CSS/SVG/JS, unchanged. Edit this to change the intro. |
| `render_frames.mjs` | Opens the reference in headless Chrome, pauses every CSS animation, seeks them to `i / 60` s and screenshots each frame (2880 x 1440 from an 800 x 400 CSS stage at device scale 3.6). Nothing is recorded in real time. |
| `encode.swift` | H.264 encode (system VideoToolbox), frame-by-frame verification against the PNGs (PSNR), frame extraction and stream info. |
| `build_intro.py` | Runs both, writes `../src/intro/assets/` (MP4, first frame = poster, final frame = still) and `MANIFEST.json`. |
| `MANIFEST.json` | Reference SHA-256, render parameters, per-frame SHA-256, encode settings, asset size/hash and the decoded-versus-rendered error. A test checks it against the files. |

```bash
python3 studio/intro-source/build_intro.py            # uses a temporary work folder
python3 studio/intro-source/build_intro.py --work /tmp/intro-work --quality-pct 95
```

Needs Node (with `studio/node_modules`), Google Chrome and the Xcode command-line tools; nothing is downloaded.
Timeline: 0 to 3.05 s is the approved choreography; 3.05 to 3.40 s holds the final composition (204 frames at 60 fps).

Choices that matter when editing:

- **Stage width 800 CSS px.** The reference sizes its text with `clamp(15px, 4cqw, 32px)`; 800 px is where the wordmark is
  exactly its designed 32 px, so the master is a vector re-render of the preview at that size, not an upscale.
- **Colour.** The page is sRGB; the stream carries the BT.709 matrix with the sRGB transfer tag. Tagging it BT.709
  transfer instead lifted the blacks by about 4 levels (measured), because players convert that curve.
- **Quality.** `--quality-pct 95` (about 20 Mbit/s, 8.8 MB). 90 gives 3.6 MB with almost the same PSNR; 100 gives 12 MB.
- **Determinism.** Frames depend on the Chrome build and the macOS font renderer (the reference uses the system font);
  the MP4 bytes depend on the macOS encoder. The manifest records both so a rebuild can be compared pixel by pixel.
- **Reduced motion and fallback** use `intro-final.png`, the last frame of the same render.
- Do not add a new design here: the approved source is the only art source.

# Intro-only hotfix: pre-rendered approved reference

The owner rejected the first STUDIO-002 intro (a reconstruction with a different light technique, no slogan and a
2.05 s timeline). This hotfix ships the owner-approved **Obsidian V2 / Material Study 02** animation itself: its
HTML/CSS/SVG/JS (Issue #19 comment 7255880024) is saved unchanged as `docs/studio/intro-reference.html`, rendered
frame by frame offline, encoded to a local 60 fps video and played by Studio. Nothing else changed: no AX-01, Core,
Guard, other UI, storage or feature code, and no model was loaded or run. Pipeline and rationale:
[`studio/intro-source/README.md`](../../../../studio/intro-source/README.md). The earlier intro stills and the
dab-based component are removed from the branch (history keeps them); the R1 evidence is untouched.

Build under test: `AXIOM Studio.app` 0.2.0 from commit `1a150ceaea04499df353fbe0e19f5536ea445c6b` (clean tree),
arm64, ad-hoc signed (not notarized), 249 MB; zip 91 MB, SHA-256
`36a82bd2b23e685bc3256b6613861aa5c276c6c5f16a1d9822df9ef9b6ac1d44`. This evidence was committed afterwards.

## The asset

| Property | Value |
|---|---|
| File | `studio/src/intro/assets/intro-2880x1440-60fps.mp4` (plus `intro-first.png` poster and `intro-final.png` still) |
| Size / checksum | 8,778,510 bytes (8.4 MiB), SHA-256 `3396a837640a223e2fd24eec88763aeb22aaaafa391ffbb8cb389742b8c29cf1` |
| Format | H.264 High, yuv420p, 2880 x 1440 (2:1), 60 fps, 204 frames, 3.400 s, about 20.7 Mbit/s, no B-frames, moov first, silent |
| Colour | BT.709 matrix, sRGB transfer tag (see the pipeline README: the 709 tag lifted blacks by ~4 levels) |
| Timeline | 0-3.05 s the approved choreography, 3.05-3.40 s hold of the final composition |
| Source of truth | reference SHA-256 and every frame's SHA-256 in `studio/intro-source/MANIFEST.json` |
| Preview file | `~/axiom-studio-build/intro-hotfix/intro-preview.mp4` (same bytes); open it with QuickTime |

Not in the video: the preview's replay button and study caption. The preview's rounded stage corners were removed at
render time (page CSS only; no animation, colour, geometry or text of the reference was changed).

## Fidelity to the approved reference (decoded video versus the rendered frames)

All 204 decoded frames compared with the PNG frames rendered from the reference: PSNR mean 50.18 dB, minimum 49.96 dB,
largest channel difference 10 of 255 (`MANIFEST.json`). At the instants the spec names (frame-aligned; the reference
is rendered at that exact animation time, the video frame is decoded from the MP4; side-by-sides in `side-by-side/`,
numbers in `side-by-side/compare_metrics.json`):

| Time | Frame | PSNR | Max channel difference |
|---|---|---|---|
| 0 s | 0 | 50.68 dB | 4 |
| 0.75 s | 45 | 50.21 dB | 6 |
| 1.50 s | 90 | 50.09 dB | 6 |
| 1.88 s | 113 | 49.97 dB | 7 |
| 2.52 s | 151 | 50.04 dB | 8 |
| 3.05 s | 183 | 50.03 dB | 9 |
| final hold | 203 | 50.03 dB | 9 |

In the dark smooth regions at most 6 % of pixels differ by 2 or more levels, none by more than 8: no banding or
compression halo was visible at 2880 x 1440. Curve, brightness fall-off, brushed metal, wordmark and slogan are the
reference's own pixels. What this does not prove: that the reference's own appearance is what the owner remembers
(the owner approved this reconstruction); Chrome rendered the reference, WKWebView plays the video.

## Native playback on this MacBook (Apple M5, packaged app, real WKWebView)

Method: `studio/scripts/measure-intro.py` starts the executable with `AXIOM_STUDIO_PERF_OUT`; the page records, for
the video, `getVideoPlaybackQuality()` (decoder counters), `requestVideoFrameCallback` (one callback per presented
frame, with the presentation time the page is told) and the media element's events, plus rAF intervals. Window 1360 x
820 pt at 2x. First launch "cold", the rest "warm" (process-level, not a reboot). Raw files: `native-perf/`.

| Result over 8 launches | Value |
|---|---|
| Decoder counters | total frames 204 in every launch, **dropped 0, corrupted 0** |
| Start | playback began 52-55 ms after the page started (the file is preloaded) |
| Duration | page start to hand-off complete 3.82-3.83 s (3.40 s video + 0.35 s cross-fade) |
| rAF during playback | 1,812 intervals: median 17 ms, p95 18 ms, p99 21 ms, largest 38 ms, 5 above 33 ms, none above 50 ms |
| Presentation callbacks | 167-200 of 204 frames; between consecutive callbacks no pair of adjacent frames was presented 30 ms or more apart (no repeated-frame judder in what was reported), but 12 to 20 % of frames got no callback |
| Moved copy through LaunchServices (`open -n`) | same: 204 decoded, 0 dropped, 0 corrupt, playing at 75 ms |

Limits, stated plainly: these are browser-reported proxies, not a capture of the display. A missing presentation
callback means the page was not told about that frame, which can be coalescing or a frame skipped by the compositor;
the decoder reports no drop, and the mean presentation pace was 16.73 ms per frame (exactly 60 fps). I had **no
screen-recording permission**, so there is no native recording and no pixel check of the window; I cannot say there is
"no visible stutter", only that every decoder and timing proxy I could read is clean. The display's refresh rate was
not queried. The frame preview video is a file to open in QuickTime, not a recording of the app window.

One real defect found and fixed during this work: loading the MP4 through the app's `tauri://` scheme made the media
stack wait about 0.9 s for data and then stall 0.5 s at the first frame (playing at ~950 ms, first motion at ~1.5 s,
`intro_done` 5.2 s). Reading the bundled file into memory at page start and playing it from a `blob:` URL removed it
(playing at ~55 ms, `intro_done` 3.83 s). The CSP gained `media-src 'self' blob:`; nothing else about it changed.

## Behaviours (what was tested, where)

| Behaviour | Result | Evidence |
|---|---|---|
| Plays once, muted, inline, no controls, no loop, no fake status | yes | 13 unit tests (jsdom, mocked media element), real playback in the native runs |
| Skip by key or click | pauses and hands over in 180 ms, once | unit test; not exercised by hand in the native window |
| Reduced motion | no video; the exact final still for 550 ms, then hand-off | unit test; not tested with the macOS setting turned on |
| Corrupt video (random bytes, native) | `error` event, final still, workspace mounted, hand-off at 0.67 s | native run with a rebuilt executable (asset restored afterwards; hash re-checked) |
| Truncated video (first 200 kB, native) | plays the 8 frames that exist, the rest is held, bounded: hand-off at 3.86 s | same |
| Missing or unreadable file, rejected `play()`, never starts, never ends | final still, then the app, bounded by watchdogs (2.5 s to start, nominal length + 2 s to end) | unit tests |
| Window shapes | video box keeps 2:1, centred, letterboxed or pillarboxed on the master's own near-black; a 4 % / 3 % edge mask blends the bars | `browser-frames/` (Chrome playing the real component and MP4 at 1360x820, 900x600, 1920x800, 1280x1024); not the native window |
| Hand-off | the overlay fades over the already-mounted workspace (350 ms); the workspace mounts at 3.05 s media time, during the hold | marks in `native-perf/`, unit test |

Not done: no native resize test (no UI automation), no test with the macOS reduced-motion setting, no test under
low-power mode or on battery, no other Mac or display. The one visible deviation from the reference by design is the
edge fade at non-2:1 window shapes (about 4 % of the video box at its top and bottom edges).

## Licensing note

The wordmark and slogan pixels were rendered from the macOS system UI font that the approved reference selects
(`-apple-system`). They are baked into the video as images. Review whether shipping that rendering is acceptable
before any public distribution; this local build is not distributed.

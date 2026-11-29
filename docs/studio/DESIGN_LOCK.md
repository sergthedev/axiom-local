# AXIOM Studio design lock (STUDIO-001-R1)

Status: **visual correction pass, pending the owner's visual review.** The owner rejected the first Studio visuals
(logo, intro, UI) on PR #18 (specification comment 7255191640). Nothing here is visually approved yet.

> **Intro superseded (2026-11-29):** the intro described below was replaced by the owner-approved Obsidian V2 / Material Study 02 animation, pre-rendered to video; its source is [intro-reference.html](intro-reference.html) and the pipeline is `studio/intro-source`. The mark geometry lock below is unchanged.

## 1. Locked: the recovered original mark geometry

Recovered from the 25 November AXIOM Obsidian V2 / Material Study 02 prototype discussion and supplied by the owner's
lead. The **path data is the lock**; the viewBox is a proposed tight canvas inferred from the path bounds.

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 112 88">
  <path d="M3 88L30 88L53 48L39 26Z" fill="currentColor"/>
  <path d="M44 21L57 0L109 88L82 88Z" fill="currentColor"/>
</svg>
```

Rules: only uniform scale and translation (optical centering, margins). No stretching, point changes, rounding, crossbar,
third piece, symmetric triangles or font-built "A". This is the original geometry, not a newly designed mark.

- One canonical source: [`studio/src/brand/axiom-mark.svg`](../../studio/src/brand/axiom-mark.svg). `src/brand/geometry.ts`
  reads that file; the sidebar, the intro, Settings (About) and the icon generator all go through it.
  No other file holds path data.
- Derived by `studio/scripts/make-brand-assets.py` from the master: flat `axiom-mark-white.svg` / `axiom-mark-dark.svg`
  (legible at 16-24 px), brushed-titanium `axiom-mark-titanium.svg` (same paths), and the app icons
  (`src-tauri/icons/*.png`, `icon.icns`, `icon.ico`).
- Enforced by tests: `studio/src/test/brand.test.tsx` and `tests/test_studio_brand.py` (exact path strings, every SVG, no
  copies in sources, the rejected first-pass polygons `512,170 ...` are gone).
- Sub-brands (AX-01, Guard, Core, Bench) are typographic words with small distinct line icons (`SubBrand`); they have no
  logos of their own.

## 2. Proposed, not recovered: presentation

The original complete artwork, wordmark file, font, gradients and timing were **not available**. The following is proposed
art direction implemented for review:

- Wordmark: Inter Medium, uppercase, tracking about 0.42 em (intro) / 0.3 em (sidebar). Font file of the original not recovered.
- Brushed titanium finish: broad diagonal silver highlight, darker lower edge, directional fine grain (`feTurbulence`
  stretched horizontally) clipped to each path; no bevel or extrusion.
- Material: canvas `#090b0e`, main surface `#14171b`, graphite glass `rgba(25,29,36,0.66-0.88)`, hairlines
  `rgba(225,233,248,0.07-0.10)`, ice accent `#9fb9df` for selection and primary actions only; opaque fallback under
  `prefers-reduced-transparency`.

## 3. Intro storyboard (one shot per launch, about 2.05 s)

| ms | What happens |
|----|--------------|
| 0-180 | near-black `#090b0e`, stationary film grain fades in; no UI, no text |
| 180-850 | a thin curved light sweep rises from below-left to above-right behind the logo plane (luminous head, diffused trail); it settles as a subdued motionless arc |
| 620-1350 | the two locked pieces arrive separately (lower piece from lower-left, upper piece from upper-right, +-5 degrees, precision easing, no overshoot) and land on their exact coordinates, leaving the original gap; one soft highlight |
| 1350-1700 | `AXIOM` wordmark fades in below the mark (no subtitle, no status text) |
| 1700-2050 | fade to the workspace; backend readiness is shown separately in the status bar |

Skippable by key or click; reduced motion shows the final composition briefly; timers and listeners are removed on
unmount; the component never loops. Evidence: [`intro/`](../evidence/studio-001/screenshots/r1-after/intro/) (frames at
0, 400, 800, 1150, 1400, 1700 and 1880 ms, held with `?introAt=<ms>`) and a real-time recording of one launch.

## 4. Layout contract (measured, not screenshot-specific)

Outer margin 12 px, panel gap 10 px; navigation 224 px (200-300, or the 56 px rail below 960 px width), contextual
inspector 312 px (280-360), drawer below 1180 px width; macOS traffic-light clearance 84 px in the overlay title bar;
radii 18 (panels), 14 (cards), 10 (controls); 4/8/12/16/24/32 spacing. Sizes checked: 1440x900, 1280x800, 1100x760, 900x700.

## 5. Not claimed

No claim that the reference screenshot was available, that the final brand is approved, or that the Tauri window was
captured (macOS capture permission remains ungranted; evidence is headless Chrome through the development bridge).

import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import { MARK } from "../brand/geometry";
import { TitaniumDefs } from "../components/Mark";
import { mark } from "../perf/frameProbe";
import { headKeyframes, layoutDabs, STAGE, SWEEP } from "./path";
import "../styles/intro.css";

/**
 * The AXIOM signature intro: one shot per launch, about 2 s.
 *
 * Timeline (ms): 0-150 near-black with a faint static grain; 150-850 a soft curved light sweep rises
 * from below-left to above-right and leaves a subdued motionless arc; 620-1320 the two locked mark
 * pieces arrive separately (lower-left, upper-right) and land on their exact original coordinates;
 * 1350-1700 the wordmark appears after assembly; 1700-2050 hand-off to the workspace. No progress bar,
 * status text, loop or flash. Any key or click skips it; reduced motion shows the final composition
 * briefly. Timers and listeners are removed on unmount.
 *
 * Performance design (STUDIO-002): everything that moves is a small HTML box animated with transform and
 * opacity only (the compositor), the light is built from pre-computed soft gradient dabs placed along the
 * real curve, and each mark piece is its own static SVG layer that is moved, never repainted. There is no
 * blur filter, no live turbulence, no stroke-dash animation and no layout-affecting animation. The
 * choreography and finish remain proposed art direction; the mark geometry is locked (brand/axiom-mark.svg).
 */
export const INTRO_LEAVE_MS = 1700;
export const INTRO_DONE_MS = 2050;
/** The workspace may mount once the mark has landed: the remaining animation is compositor-only. */
export const INTRO_SETTLED_MS = 1350;
const REDUCED_LEAVE_MS = 550;
const REDUCED_DONE_MS = 750;

export function Intro({
  onDone,
  onSettled,
  freezeAtMs,
}: {
  onDone: () => void;
  onSettled?: () => void;
  freezeAtMs?: number;
}) {
  const id = useId().replace(/:/g, "");
  const [leaving, setLeaving] = useState(false);
  const finished = useRef(false);
  const doneRef = useRef(onDone);
  const settledRef = useRef(onSettled);
  const stage = useRef<HTMLDivElement>(null);
  const head = useRef<HTMLDivElement>(null);
  const dabs = useMemo(() => layoutDabs(), []);
  useEffect(() => {
    doneRef.current = onDone;
    settledRef.current = onSettled;
  }, [onDone, onSettled]);

  // The 1600 x 900 design stage is scaled once to cover the window (and again if it is resized).
  useLayoutEffect(() => {
    const fit = () => {
      stage.current?.style.setProperty("--s", String(Math.max(window.innerWidth / STAGE.width, window.innerHeight / STAGE.height)));
    };
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []);

  // The travelling light head: one element moved along the real curve (transform and opacity only).
  useEffect(() => {
    const el = head.current;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!el || reduced || typeof el.animate !== "function") return;
    const animation = el.animate(headKeyframes(), {
      duration: SWEEP.durationMs,
      delay: SWEEP.startMs,
      easing: "linear",
      fill: "both",
    });
    return () => animation.cancel();
  }, []);

  // Evidence aid (`?introAt=<ms>`): hold the real intro at one instant of its timeline.
  useEffect(() => {
    if (freezeAtMs === undefined) return;
    const rootEl = document.querySelector(".intro");
    const frame = window.requestAnimationFrame(() => {
      for (const a of document.getAnimations()) {
        const target = (a.effect as KeyframeEffect | null)?.target;
        if (target && rootEl?.contains(target)) {
          a.pause();
          a.currentTime = freezeAtMs;
        }
      }
      if (freezeAtMs >= INTRO_LEAVE_MS) rootEl?.classList.add("leaving");
    });
    return () => window.cancelAnimationFrame(frame);
  }, [freezeAtMs]);

  useEffect(() => {
    mark("intro_start");
  }, []);

  useEffect(() => {
    if (freezeAtMs !== undefined) {
      settledRef.current?.();
      return;
    }
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const finish = () => {
      if (!finished.current) {
        finished.current = true;
        mark("intro_done");
        doneRef.current();
      }
    };
    const timers = [
      window.setTimeout(() => settledRef.current?.(), reduced ? 0 : INTRO_SETTLED_MS),
      window.setTimeout(() => {
        mark("intro_leaving");
        setLeaving(true);
      }, reduced ? REDUCED_LEAVE_MS : INTRO_LEAVE_MS),
      window.setTimeout(finish, reduced ? REDUCED_DONE_MS : INTRO_DONE_MS),
    ];
    const skip = () => {
      settledRef.current?.();
      setLeaving(true);
      timers.push(window.setTimeout(finish, 180));
    };
    window.addEventListener("keydown", skip, { once: true });
    window.addEventListener("pointerdown", skip, { once: true });
    return () => {
      timers.forEach((t) => window.clearTimeout(t));
      window.removeEventListener("keydown", skip);
      window.removeEventListener("pointerdown", skip);
    };
  }, [freezeAtMs]);

  const [lower, upper] = MARK.pieces;
  return (
    <div className={`intro ${leaving ? "leaving" : ""}`} aria-hidden="true" data-testid="intro">
      <div className="intro-grain" />
      <div className="intro-stage" ref={stage}>
        {dabs.map((d, i) => (
          <i
            key={i}
            className={`dab dab-${d.kind}`}
            style={{
              width: d.width,
              height: d.height,
              transform: `translate3d(${(d.x - d.width / 2).toFixed(1)}px, ${(d.y - d.height / 2).toFixed(1)}px, 0) rotate(${d.angle.toFixed(2)}deg)`,
              animationDelay: `${d.delayMs}ms`,
              ["--pk" as string]: d.peak,
              ["--rs" as string]: d.rest,
            }}
          />
        ))}
        <div className="head" ref={head}>
          <i className="head-streak" />
          <i className="head-core" />
        </div>
      </div>
      <div className="intro-lockup">
        <div className="intro-mark">
          <i className="mark-glow" />
          {[lower, upper].map((d, i) => (
            <svg key={i} className={`piece ${i === 0 ? "piece-lower" : "piece-upper"}`} viewBox={MARK.viewBox} focusable="false">
              <TitaniumDefs id={`${id}${i}`} />
              <path d={d} fill={`url(#ti${id}${i})`} />
              <path d={d} fill={`url(#sh${id}${i})`} />
              <path d={d} fill="#fff" filter={`url(#gr${id}${i})`} opacity="0.35" />
            </svg>
          ))}
        </div>
        <div className="intro-word">AXIOM</div>
      </div>
    </div>
  );
}

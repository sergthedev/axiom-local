import { useEffect, useId, useRef, useState } from "react";
import { MARK } from "../brand/geometry";
import { TitaniumDefs } from "../components/Mark";
import "../styles/intro.css";

/**
 * The AXIOM signature intro: one shot per launch, about 2 s, pure SVG and CSS.
 *
 * Timeline (ms): 0-180 near-black with stationary grain; 180-850 a soft curved light sweep rises
 * from below-left to above-right behind the logo plane and leaves a subdued motionless arc;
 * 620-1350 the two locked mark pieces arrive separately (lower-left, upper-right) and land on their
 * exact original coordinates; 1350-1700 the wordmark appears after assembly; 1700-2050 hand-off to
 * the workspace. No progress bar, status text, loop or flash. Any key or click skips it; reduced
 * motion shows the final composition briefly. Timers and listeners are removed on unmount.
 * Choreography and finish are proposed art direction pending owner review; the geometry is locked.
 */
export const INTRO_LEAVE_MS = 1700;
export const INTRO_DONE_MS = 2050;
const REDUCED_LEAVE_MS = 550;
const REDUCED_DONE_MS = 750;

export function Intro({ onDone, freezeAtMs }: { onDone: () => void; freezeAtMs?: number }) {
  const id = useId().replace(/:/g, "");
  const [leaving, setLeaving] = useState(false);
  const finished = useRef(false);
  const doneRef = useRef(onDone);
  useEffect(() => {
    doneRef.current = onDone;
  }, [onDone]);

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
    if (freezeAtMs !== undefined) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const finish = () => {
      if (!finished.current) {
        finished.current = true;
        doneRef.current();
      }
    };
    const timers = [
      window.setTimeout(() => setLeaving(true), reduced ? REDUCED_LEAVE_MS : INTRO_LEAVE_MS),
      window.setTimeout(finish, reduced ? REDUCED_DONE_MS : INTRO_DONE_MS),
    ];
    const skip = () => {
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
  const arc = "M -160 760 C 420 700 980 380 1760 40";
  return (
    <div className={`intro ${leaving ? "leaving" : ""}`} aria-hidden="true" data-testid="intro">
      <div className="intro-grain" />
      <svg className="intro-beam" viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice" focusable="false">
        <defs>
          <linearGradient id={`g${id}`} gradientUnits="userSpaceOnUse" x1="0" y1="760" x2="1600" y2="40">
            <stop offset="0" stopColor="#9fb9df" stopOpacity="0" />
            <stop offset="0.5" stopColor="#c9d6e8" stopOpacity="0.85" />
            <stop offset="0.82" stopColor="#eef3fb" stopOpacity="1" />
            <stop offset="1" stopColor="#9fb9df" stopOpacity="0" />
          </linearGradient>
          <filter id={`w${id}`} x="-10%" y="-30%" width="120%" height="160%"><feGaussianBlur stdDeviation="22" /></filter>
          <filter id={`m${id}`} x="-10%" y="-30%" width="120%" height="160%"><feGaussianBlur stdDeviation="7" /></filter>
          <filter id={`s${id}`} x="-10%" y="-30%" width="120%" height="160%"><feGaussianBlur stdDeviation="1.6" /></filter>
        </defs>
        <path className="arc arc-haze" pathLength="1" d={arc} stroke="#7f9cc4" filter={`url(#w${id})`} />
        <path className="arc arc-glow" pathLength="1" d={arc} stroke={`url(#g${id})`} filter={`url(#m${id})`} />
        <path className="arc arc-trail" pathLength="1" d={arc} stroke={`url(#g${id})`} filter={`url(#s${id})`} />
        <path className="arc arc-head" pathLength="1" d={arc} stroke="#f4f8ff" filter={`url(#s${id})`} />
      </svg>
      <div className="intro-lockup">
        <svg className="intro-mark" viewBox={MARK.viewBox} focusable="false">
          <TitaniumDefs id={id} />
          <g className="piece piece-lower">
            <path d={lower} fill={`url(#ti${id})`} />
            <path d={lower} fill={`url(#sh${id})`} />
            <path d={lower} fill="#fff" filter={`url(#gr${id})`} opacity="0.35" />
          </g>
          <g className="piece piece-upper">
            <path d={upper} fill={`url(#ti${id})`} />
            <path d={upper} fill={`url(#sh${id})`} />
            <path d={upper} fill="#fff" filter={`url(#gr${id})`} opacity="0.35" />
          </g>
        </svg>
        <div className="intro-word">AXIOM</div>
      </div>
    </div>
  );
}

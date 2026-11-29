import { useEffect, useId, useRef, useState } from "react";
import "../styles/intro.css";

/**
 * The AXIOM signature intro (about 2 s, plays once at launch, never loops).
 * Obsidian + fine grain -> a curved light beam sweeps bottom-left to upper-right and stays as a
 * soft arc -> two brushed-titanium pieces converge into the mark -> wordmark fades in -> hand-off
 * to the workspace. Pure SVG and CSS; no video, no progress bar, no status text. Any key or click
 * skips it, so it can never trap the person; real engine readiness is shown in the workspace.
 */
export function Intro({ onDone, freezeAtMs }: { onDone: () => void; freezeAtMs?: number }) {
  const id = useId().replace(/:/g, "");
  const [leaving, setLeaving] = useState(false);
  const done = useRef(false);

  // Evidence aid (`?introAt=<ms>`): hold the real intro at one instant of its timeline, so a still
  // frame of the actual animation can be captured. Normal launches never pass this.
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
    });
    return () => window.cancelAnimationFrame(frame);
  }, [freezeAtMs]);

  useEffect(() => {
    if (freezeAtMs !== undefined) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const leave = window.setTimeout(() => setLeaving(true), reduced ? 650 : 1850);
    const finish = window.setTimeout(() => {
      if (!done.current) {
        done.current = true;
        onDone();
      }
    }, reduced ? 800 : 2250);
    const skip = () => {
      setLeaving(true);
      window.setTimeout(() => {
        if (!done.current) {
          done.current = true;
          onDone();
        }
      }, 180);
    };
    window.addEventListener("keydown", skip, { once: true });
    window.addEventListener("pointerdown", skip, { once: true });
    return () => {
      window.clearTimeout(leave);
      window.clearTimeout(finish);
      window.removeEventListener("keydown", skip);
      window.removeEventListener("pointerdown", skip);
    };
  }, [onDone, freezeAtMs]);

  return (
    <div className={`intro ${leaving ? "leaving" : ""}`} aria-hidden="true" data-testid="intro">
      <div className="intro-grain" />
      <svg className="intro-beam" viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id={`g${id}`} gradientUnits="userSpaceOnUse" x1="0" y1="900" x2="1600" y2="0">
            <stop offset="0" stopColor="#9fb9df" stopOpacity="0" />
            <stop offset="0.45" stopColor="#bcd0ee" stopOpacity="0.9" />
            <stop offset="0.75" stopColor="#eef3fb" stopOpacity="1" />
            <stop offset="1" stopColor="#9fb9df" stopOpacity="0" />
          </linearGradient>
          <filter id={`b${id}`} x="-10%" y="-10%" width="120%" height="120%">
            <feGaussianBlur stdDeviation="9" />
          </filter>
          <filter id={`s${id}`} x="-10%" y="-10%" width="120%" height="120%">
            <feGaussianBlur stdDeviation="2.2" />
          </filter>
        </defs>
        <path className="arc-glow" pathLength="1" d="M -120 1010 C 380 820 1010 330 1720 -80" stroke={`url(#g${id})`} filter={`url(#b${id})`} />
        <path className="arc-trail" pathLength="1" d="M -120 1010 C 380 820 1010 330 1720 -80" stroke={`url(#g${id})`} filter={`url(#s${id})`} />
        <path className="arc-head" pathLength="1" d="M -120 1010 C 380 820 1010 330 1720 -80" stroke="#f4f8ff" filter={`url(#s${id})`} />
      </svg>
      <div className="intro-lockup">
        <svg className="intro-mark" viewBox="0 0 1024 1024" focusable="false">
          <defs>
            <linearGradient id={`l${id}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="#dde4ee" />
              <stop offset="0.55" stopColor="#a9b4c4" />
              <stop offset="1" stopColor="#6c7686" />
            </linearGradient>
            <linearGradient id={`r${id}`} x1="1" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="#c8d0dc" />
              <stop offset="0.5" stopColor="#8e99ab" />
              <stop offset="1" stopColor="#566073" />
            </linearGradient>
            <filter id={`t${id}`} x="0" y="0" width="100%" height="100%">
              <feTurbulence type="fractalNoise" baseFrequency="0.0035 0.55" numOctaves="2" seed="7" result="n" />
              <feColorMatrix in="n" type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 0.6 -0.14" result="a" />
              <feComposite in="a" in2="SourceAlpha" operator="in" result="m" />
              <feBlend in="SourceGraphic" in2="m" mode="soft-light" />
            </filter>
          </defs>
          <g className="piece piece-left">
            <g filter={`url(#t${id})`}>
              <polygon points="512,170 228,800 470,800" fill={`url(#l${id})`} />
            </g>
          </g>
          <g className="piece piece-right">
            <g filter={`url(#t${id})`}>
              <polygon points="542,170 796,800 560,800" fill={`url(#r${id})`} />
            </g>
          </g>
        </svg>
        <div className="intro-word">AXIOM</div>
      </div>
    </div>
  );
}

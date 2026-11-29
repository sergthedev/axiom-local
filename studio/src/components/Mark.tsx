import { useId } from "react";

/**
 * The AXIOM mark: two titanium pieces that meet as a triangle.
 * PROPOSED brand asset, created for STUDIO-001; not an approved logo.
 */
export function Mark({ size = 28, brushed = false, title }: { size?: number; brushed?: boolean; title?: string }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 1024 1024"
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      focusable="false"
    >
      <defs>
        <linearGradient id={`l${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#d6dde8" />
          <stop offset="0.55" stopColor="#a9b4c4" />
          <stop offset="1" stopColor="#6c7686" />
        </linearGradient>
        <linearGradient id={`r${id}`} x1="1" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#c3ccd9" />
          <stop offset="0.5" stopColor="#8e99ab" />
          <stop offset="1" stopColor="#566073" />
        </linearGradient>
        {brushed && (
          <filter id={`b${id}`} x="0" y="0" width="100%" height="100%">
            <feTurbulence type="fractalNoise" baseFrequency="0.0035 0.55" numOctaves="2" seed="7" result="n" />
            <feColorMatrix in="n" type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 0.55 -0.12" result="a" />
            <feComposite in="a" in2="SourceAlpha" operator="in" result="m" />
            <feBlend in="SourceGraphic" in2="m" mode="soft-light" />
          </filter>
        )}
      </defs>
      <g filter={brushed ? `url(#b${id})` : undefined}>
        <polygon points="512,170 228,800 470,800" fill={`url(#l${id})`} />
      </g>
      <g filter={brushed ? `url(#b${id})` : undefined}>
        <polygon points="542,170 796,800 560,800" fill={`url(#r${id})`} />
      </g>
    </svg>
  );
}

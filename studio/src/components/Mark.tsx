import { useId } from "react";
import { MARK } from "../brand/geometry";

/**
 * The AXIOM mark. The geometry is the recovered original (src/brand/axiom-mark.svg), read through
 * `MARK`; this component never contains path data of its own. `flat` follows `currentColor`
 * (white on dark, dark on light, legible at 16 px); `titanium` is the brushed hero finish.
 * Branding status: recovered original geometry; presentation (finish, wordmark) pending owner review.
 */
export function Mark({
  size = 24,
  variant = "flat",
  title,
  className,
}: {
  size?: number;
  variant?: "flat" | "titanium";
  title?: string;
  className?: string;
}) {
  const id = useId().replace(/:/g, "");
  const [a, b] = MARK.pieces;
  const height = (size * MARK.height) / MARK.width;
  return (
    <svg
      className={className}
      width={size}
      height={height}
      viewBox={MARK.viewBox}
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      focusable="false"
    >
      {variant === "flat" ? (
        <>
          <path d={a} fill="currentColor" />
          <path d={b} fill="currentColor" />
        </>
      ) : (
        <>
          <TitaniumDefs id={id} />
          {[a, b].map((d, i) => (
            <g key={i}>
              <path d={d} fill={`url(#ti${id})`} />
              <path d={d} fill={`url(#sh${id})`} />
              <path d={d} fill="#fff" filter={`url(#gr${id})`} opacity="0.35" />
            </g>
          ))}
        </>
      )}
    </svg>
  );
}

/** Shared brushed-titanium material: broad silver highlights, darker lower edge, directional grain. */
export function TitaniumDefs({ id }: { id: string }) {
  return (
    <defs>
      <linearGradient id={`ti${id}`} gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="112" y2="88">
        <stop offset="0" stopColor="#8b95a5" />
        <stop offset="0.28" stopColor="#dfe6f0" />
        <stop offset="0.45" stopColor="#aeb8c7" />
        <stop offset="0.56" stopColor="#eef2f8" />
        <stop offset="0.8" stopColor="#7f8999" />
        <stop offset="1" stopColor="#4d5563" />
      </linearGradient>
      <linearGradient id={`sh${id}`} gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="88">
        <stop offset="0.55" stopColor="#000" stopOpacity="0" />
        <stop offset="1" stopColor="#000" stopOpacity="0.38" />
      </linearGradient>
      <filter id={`gr${id}`} x="0" y="0" width="100%" height="100%">
        <feTurbulence type="fractalNoise" baseFrequency="0.03 1.3" numOctaves="2" seed="7" result="n" />
        <feColorMatrix in="n" type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 0.7 -0.2" result="a" />
        <feComposite in="a" in2="SourceAlpha" operator="in" />
      </filter>
    </defs>
  );
}

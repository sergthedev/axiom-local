import { useEffect, useState } from "react";

/** Live viewport width (logical px). Layout decisions use the measured window, never a screenshot size. */
export function useWidth(): number {
  const [width, setWidth] = useState(() => (typeof window === "undefined" ? 1440 : window.innerWidth));
  useEffect(() => {
    const onResize = () => setWidth(window.innerWidth);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
  return width;
}

export const NARROW_INSPECTOR = 1180; // below this the inspector becomes a drawer
export const NARROW_NAV = 960; // below this the navigation collapses to its 56 px rail

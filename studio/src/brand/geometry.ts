/**
 * Canonical AXIOM mark geometry: the ONE source for every rendering of the mark.
 *
 * The path data lives in `axiom-mark.svg` (recovered from the original AXIOM Obsidian V2 / Material
 * Study 02 prototype; see docs/studio/DESIGN_LOCK.md). This module only reads that file, so no
 * component, the intro or the icon generator can drift: they all import `MARK` from here or read
 * the same SVG. The paths are locked; only uniform scale and translation are allowed.
 */
import master from "./axiom-mark.svg?raw";

export interface MarkGeometry {
  viewBox: string;
  width: number;
  height: number;
  /** Lower-left piece, then upper-right piece, exactly as recovered. */
  pieces: [string, string];
}

export function parseMark(svg: string): MarkGeometry {
  const viewBox = /viewBox="([^"]+)"/.exec(svg)?.[1];
  const paths = [...svg.matchAll(/<path\s+d="([^"]+)"/g)].map((m) => m[1]!);
  if (!viewBox || paths.length !== 2) throw new Error("axiom-mark.svg must hold a viewBox and exactly two paths");
  const [, , width, height] = viewBox.split(/\s+/).map(Number) as [number, number, number, number];
  return { viewBox, width, height, pieces: [paths[0]!, paths[1]!] };
}

export const MARK: MarkGeometry = parseMark(master);

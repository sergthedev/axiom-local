import { mark } from "../perf/frameProbe";
import introVideo from "./assets/intro-2880x1440-60fps.mp4";

/**
 * Reads the bundled intro video into memory once, at page start, and hands the media element a `blob:` URL.
 * Loading a multi-megabyte file through the app's custom `tauri://` scheme made the system media stack wait about
 * a second for its first data and then stall once more at the first frame (measured natively); a local blob is
 * available at once. Nothing here touches the network: the URL is the bundled asset. Resolves to the blob URL;
 * rejects if the file cannot be read (the intro then shows its final still and the app continues).
 */
let pending: Promise<string> | null = null;

export function preloadIntroVideo(): Promise<string> {
  if (!pending) {
    mark("intro_fetch_start");
    pending = fetch(introVideo)
      .then((response) => {
        if (!response.ok) throw new Error(`intro video not readable (${response.status})`);
        return response.blob();
      })
      .then((blob) => {
        mark("intro_fetch_done");
        return URL.createObjectURL(new Blob([blob], { type: "video/mp4" }));
      });
  }
  return pending;
}

/** Release the in-memory copy (end of the intro, or a test): the blob URL is revoked and forgotten. */
export function releaseIntroVideo(): void {
  const current = pending;
  pending = null;
  void current?.then((url) => URL.revokeObjectURL(url), () => undefined);
}

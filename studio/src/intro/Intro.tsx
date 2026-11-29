import { useEffect, useRef, useState } from "react";
import { attachVideoProbe, mark, snapshotVideo } from "../perf/frameProbe";
import finalStill from "./assets/intro-final.png";
import firstStill from "./assets/intro-first.png";
import { preloadIntroVideo, releaseIntroVideo } from "./preload";
import "../styles/intro.css";

/**
 * The AXIOM signature intro: the owner-approved Obsidian V2 / Material Study 02 animation, pre-rendered.
 *
 * The animation source is docs/studio/intro-reference.html (the approved preview, unchanged). It is rendered
 * frame by frame offline and encoded to a local 2880 x 1440, 60 fps H.264 file that the system decodes in
 * hardware (studio/intro-source rebuilds it). Nothing is drawn, blurred or animated in the page while it plays.
 *
 * Timeline (s): 0-3.05 the approved choreography (curved horizon light, two mark pieces, AXIOM, slogan), 3.05-3.40
 * a hold of the final composition baked into the video, then a 350 ms cross-fade to the workspace. The workspace
 * mounts at 3.05 s (during the hold). It plays once; any key or click skips it; reduced motion shows the exact
 * final composition (a still of the last frame) briefly; if the video cannot start or end, the same still is
 * shown and the app continues, never the old intro. Listeners, timers and the media element are released on unmount.
 */
export const INTRO_SETTLED_S = 3.05;
export const INTRO_VIDEO_S = 3.4;
export const INTRO_FADE_MS = 350;
export const INTRO_SETTLED_MS = INTRO_SETTLED_S * 1000;
export const INTRO_LEAVE_MS = INTRO_VIDEO_S * 1000;
export const INTRO_DONE_MS = INTRO_LEAVE_MS + INTRO_FADE_MS;
/** Bounded watchdogs: the video must start within START_WATCHDOG_MS and end within the nominal length + slack. */
export const START_WATCHDOG_MS = 2500;
export const END_SLACK_MS = 2000;
const REDUCED_LEAVE_MS = 550;
const REDUCED_DONE_MS = 750;
const SKIP_DONE_MS = 180;

export function Intro({
  onDone,
  onSettled,
  freezeAtMs,
}: {
  onDone: () => void;
  onSettled?: () => void;
  freezeAtMs?: number;
}) {
  // Reduced motion is read once: the final composition is the first (and only) thing shown.
  const [reduced] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [leaving, setLeaving] = useState(false);
  const [still, setStill] = useState(reduced);
  const video = useRef<HTMLVideoElement>(null);
  const finished = useRef(false);
  const settled = useRef(false);
  const doneRef = useRef(onDone);
  const settledRef = useRef(onSettled);
  useEffect(() => {
    doneRef.current = onDone;
    settledRef.current = onSettled;
  }, [onDone, onSettled]);

  useEffect(() => {
    mark("intro_start");
  }, []);

  useEffect(() => {
    const el = video.current;
    const timers: number[] = [];
    const later = (fn: () => void, ms: number) => {
      timers.push(window.setTimeout(fn, ms));
    };
    const settle = () => {
      if (!settled.current) {
        settled.current = true;
        settledRef.current?.();
      }
    };
    const finish = () => {
      if (!finished.current) {
        finished.current = true;
        mark("intro_done");
        doneRef.current();
      }
    };
    const leave = (doneAfterMs: number) => {
      settle();
      mark("intro_leaving");
      setLeaving(true);
      later(finish, doneAfterMs);
    };

    // Evidence aid (`?introAt=<ms>`): hold the real video at one instant of its timeline.
    if (freezeAtMs !== undefined) {
      settle();
      if (el) {
        const seek = () => {
          el.pause();
          el.currentTime = freezeAtMs / 1000;
        };
        el.addEventListener("loadedmetadata", seek, { once: true });
        preloadIntroVideo().then((url) => {
          el.src = url;
        }, () => undefined);
        if (freezeAtMs >= INTRO_LEAVE_MS) later(() => setLeaving(true), 0);
      }
      return () => timers.forEach((t) => window.clearTimeout(t));
    }

    // Reduced motion: no video at all, the exact final composition for a moment.
    if (reduced || !el) {
      settle();
      later(() => leave(REDUCED_DONE_MS - REDUCED_LEAVE_MS), REDUCED_LEAVE_MS);
      return () => timers.forEach((t) => window.clearTimeout(t));
    }

    let started = false;
    const fallback = (why: string) => {
      if (finished.current) return;
      mark(`intro_fallback_${why}`);
      el.pause();
      setStill(true); // the matching final composition, then the app: never another animation
      leave(INTRO_FADE_MS + 250);
    };
    const onPlaying = () => {
      if (!started) {
        started = true;
        mark("intro_video_playing");
      }
    };
    const onTime = () => {
      if (el.currentTime >= INTRO_SETTLED_S) settle();
    };
    const onEnded = () => {
      snapshotVideo();
      leave(INTRO_FADE_MS);
    };
    const onError = () => fallback("error");
    el.addEventListener("playing", onPlaying);
    el.addEventListener("timeupdate", onTime);
    el.addEventListener("ended", onEnded);
    el.addEventListener("error", onError);
    attachVideoProbe(el);
    later(() => {
      if (!started) fallback("no_start");
    }, START_WATCHDOG_MS);
    later(() => {
      if (!finished.current && !el.ended) fallback("no_end");
    }, START_WATCHDOG_MS + INTRO_LEAVE_MS + END_SLACK_MS);

    // The bundled file is read into memory once (started at page load) and played from a blob URL.
    let cancelled = false;
    preloadIntroVideo().then(
      (url) => {
        if (cancelled || finished.current) return;
        el.src = url;
        const play = el.play();
        if (play) play.catch(() => fallback("play_rejected"));
      },
      () => {
        if (!cancelled) fallback("load_failed");
      },
    );

    const skip = () => {
      el.pause();
      leave(SKIP_DONE_MS);
    };
    window.addEventListener("keydown", skip, { once: true });
    window.addEventListener("pointerdown", skip, { once: true });
    return () => {
      cancelled = true;
      timers.forEach((t) => window.clearTimeout(t));
      window.removeEventListener("keydown", skip);
      window.removeEventListener("pointerdown", skip);
      el.removeEventListener("playing", onPlaying);
      el.removeEventListener("timeupdate", onTime);
      el.removeEventListener("ended", onEnded);
      el.removeEventListener("error", onError);
      snapshotVideo();
      el.pause();
      el.removeAttribute("src");
      el.load(); // release the decoder
      releaseIntroVideo();
    };
  }, [freezeAtMs, reduced]);

  return (
    <div className={`intro ${leaving ? "leaving" : ""}`} aria-hidden="true" data-testid="intro">
      <video
        ref={video}
        className="intro-video"
        poster={firstStill}
        muted
        playsInline
        autoPlay
        preload="auto"
        disablePictureInPicture
        disableRemotePlayback
        tabIndex={-1}
      />
      <img className={`intro-still ${still ? "on" : ""}`} src={finalStill} alt="" draggable={false} />
    </div>
  );
}

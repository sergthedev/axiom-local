import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { createBridge } from "./bridge";
import { preloadIntroVideo } from "./intro/preload";
import { maybeStartProbe } from "./perf/native";
import { StudioProvider } from "./state/studio";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/shell.css";
import "./styles/components.css";
import "./styles/screens.css";

const query = new URLSearchParams(window.location.search);
void maybeStartProbe();
if (!query.has("nointro")) preloadIntroVideo().catch(() => undefined); // the intro reports a failure itself
// Warm the fonts the workspace will use while the intro plays, so their decoding is not paid when it mounts.
if ("fonts" in document) {
  for (const face of ['400 13px "Inter Variable"', '600 13px "Inter Variable"', '400 12px "IBM Plex Mono"', '500 12px "IBM Plex Mono"']) {
    void document.fonts.load(face).catch(() => undefined);
  }
}
const bridge = createBridge();
const skipIntro = query.has("nointro");
const introAt = query.get("introAt");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <StudioProvider bridge={bridge}>
      <App skipIntro={skipIntro} introFreezeMs={introAt === null ? undefined : Number(introAt)} />
    </StudioProvider>
  </StrictMode>,
);

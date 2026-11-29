import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { createBridge } from "./bridge";
import { maybeStartProbe } from "./perf/native";
import { StudioProvider } from "./state/studio";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/shell.css";
import "./styles/components.css";
import "./styles/screens.css";

void maybeStartProbe();
const bridge = createBridge();
const query = new URLSearchParams(window.location.search);
const skipIntro = query.has("nointro");
const introAt = query.get("introAt");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <StudioProvider bridge={bridge}>
      <App skipIntro={skipIntro} introFreezeMs={introAt === null ? undefined : Number(introAt)} />
    </StudioProvider>
  </StrictMode>,
);

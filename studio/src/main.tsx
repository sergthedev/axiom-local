import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { createBridge } from "./bridge";
import { StudioProvider } from "./state/studio";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/shell.css";
import "./styles/components.css";
import "./styles/screens.css";

const bridge = createBridge();
const skipIntro = new URLSearchParams(window.location.search).has("nointro");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <StudioProvider bridge={bridge}>
      <App skipIntro={skipIntro} />
    </StudioProvider>
  </StrictMode>,
);

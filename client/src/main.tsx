import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { HashRouter } from "react-router-dom";
import { App } from "./App";
import { Sky } from "./components/Sky";
import { AstroProvider } from "./lib/AstroContext";
import { LayoutProvider } from "./lib/LayoutContext";
import "./index.css";

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <Sky />
    <HashRouter>
      <AstroProvider>
        <LayoutProvider>
          <App />
        </LayoutProvider>
      </AstroProvider>
    </HashRouter>
  </StrictMode>,
);

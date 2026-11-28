import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "./App";
import { DocumentProvider } from "./components/documents";
import { ToastProvider } from "./components/ui";
import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-500.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "./styles.css";

// Paint once the self-hosted fonts are ready, so text never re-wraps after a fallback font. Capped at one second.
const FONTS = ['400 14px "IBM Plex Sans"', '500 14px "IBM Plex Sans"', '600 14px "IBM Plex Sans"', '400 13px "IBM Plex Mono"'];
const fontsReady = Promise.all(FONTS.map((f) => document.fonts.load(f))).catch(() => undefined);
const timeout = new Promise((resolve) => setTimeout(resolve, 1000));

Promise.race([fontsReady, timeout]).then(() => ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <DocumentProvider>
          <App />
        </DocumentProvider>
      </ToastProvider>
    </BrowserRouter>
  </React.StrictMode>,
),
);

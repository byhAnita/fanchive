import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router";
import { createAppRouter } from "./App";
import { DisplayProvider } from "./display/DisplayContext";
import { PACK } from "./pack";
import "./styles/global.css";

// Colours are not set here: theme/vitePlugin.ts writes them into index.html.
const root = document.documentElement;
document.title = PACK.display_name[root.lang === "en" ? "en" : "zh"] + " - Fanchive";

const container = document.getElementById("root");
if (container === null) {
  throw new Error("index.html has no #root");
}
createRoot(container).render(
  <StrictMode>
    <DisplayProvider>
      <RouterProvider router={createAppRouter()} />
    </DisplayProvider>
  </StrictMode>,
);

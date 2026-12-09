import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router";
import { createAppRouter } from "./App";
import { DisplayProvider } from "./display/DisplayContext";
import { PACK } from "./pack";
import { idolVariables } from "./theme/palette";
import "./styles/global.css";

// The idol colour and its derived shades, set before the first render: nothing
// idol-coloured exists on the page before this line (DESIGN 9.2 7b).
const root = document.documentElement;
for (const [name, value] of Object.entries(idolVariables(PACK.theme.color))) {
  root.style.setProperty(name, value);
}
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

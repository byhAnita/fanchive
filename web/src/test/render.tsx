import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { DisplayProvider } from "../display/DisplayContext";
import { STORAGE_KEY } from "../display/settings";
import type { Lang } from "../display/settings";

/** Render inside the app's providers, with the UI language stored as `lang`. */
export function renderApp(ui: ReactElement, lang: Lang = "zh") {
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ lang }));
  return render(
    <DisplayProvider>
      <MemoryRouter>{ui}</MemoryRouter>
    </DisplayProvider>,
  );
}

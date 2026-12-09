import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, RouterProvider, createMemoryRouter, parsePath } from "react-router";
import { vi } from "vitest";
import { ROUTES } from "../App";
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

/** Render the app's real routes at `url` (pathname, query and router state). */
export function renderRoute(url: string, lang: Lang = "zh", state?: unknown) {
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ lang }));
  const router = createMemoryRouter(ROUTES, { initialEntries: [{ ...parsePath(url), state }] });
  const view = render(
    <DisplayProvider>
      <RouterProvider router={router} />
    </DisplayProvider>,
  );
  return { ...view, router };
}

/** A fetch stub answering by URL path; `routes` maps a path prefix to [status, body]. */
export function stubApi(routes: Record<string, [number, unknown] | (() => Promise<Response>)>) {
  const calls: string[] = [];
  const fetchStub = vi.fn((input: RequestInfo | URL) => {
    const url = input instanceof Request ? input.url : String(input);
    calls.push(url);
    const path = new URL(url, "http://test").pathname;
    const match = Object.keys(routes)
      .filter((prefix) => path.startsWith(prefix))
      .sort((a, b) => b.length - a.length)[0];
    if (match === undefined) {
      return Promise.resolve(new Response("{}", { status: 599 }));
    }
    const answer = routes[match]!;
    if (typeof answer === "function") {
      return answer();
    }
    const [status, body] = answer;
    return Promise.resolve(new Response(JSON.stringify(body), { status }));
  });
  vi.stubGlobal("fetch", fetchStub);
  return calls;
}

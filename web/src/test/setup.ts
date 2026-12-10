import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => {
  // Files that run in the node environment (the base-path build test) have no DOM to reset.
  if (typeof window === "undefined") return;
  cleanup();
  window.localStorage.clear();
  document.documentElement.removeAttribute("data-scheme");
  document.documentElement.removeAttribute("data-text");
});

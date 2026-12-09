import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { translate } from "../i18n/messages";
import type { MessageKey, Params } from "../i18n/messages";
import {
  DARK_QUERY,
  applyDisplay,
  htmlAttributes,
  loadDisplay,
  prefersDark,
  saveDisplay,
} from "./settings";
import type { Display, Lang, Scheme } from "./settings";

interface DisplayState {
  display: Display;
  setDisplay: (next: Display) => void;
  /** The scheme on screen, so the theme button can offer the other one. */
  scheme: Scheme;
}

const DisplayContext = createContext<DisplayState | null>(null);

export function DisplayProvider({ children }: { children: ReactNode }) {
  const [display, setState] = useState<Display>(() => loadDisplay(window.localStorage));
  const [systemDark, setSystemDark] = useState(prefersDark);

  const setDisplay = useCallback((next: Display) => {
    saveDisplay(window.localStorage, next);
    setState(next);
  }, []);

  // Track the system scheme; it decides the page while the theme is "system".
  useEffect(() => {
    if (typeof window.matchMedia !== "function") {
      return;
    }
    const query = window.matchMedia(DARK_QUERY);
    const follow = () => setSystemDark(query.matches);
    query.addEventListener("change", follow);
    return () => query.removeEventListener("change", follow);
  }, []);

  useEffect(() => {
    applyDisplay(document.documentElement, display, systemDark);
  }, [display, systemDark]);

  const scheme = htmlAttributes(display, systemDark)["data-scheme"];
  const value = useMemo(() => ({ display, setDisplay, scheme }), [display, setDisplay, scheme]);
  return <DisplayContext value={value}>{children}</DisplayContext>;
}

export function useDisplay(): DisplayState {
  const state = useContext(DisplayContext);
  if (state === null) {
    throw new Error("useDisplay outside DisplayProvider");
  }
  return state;
}

export function useLang(): Lang {
  return useDisplay().display.lang;
}

export function useT(): (key: MessageKey, params?: Params) => string {
  const lang = useLang();
  return useCallback((key, params) => translate(lang, key, params), [lang]);
}

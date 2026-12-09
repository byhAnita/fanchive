import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { translate } from "../i18n/messages";
import type { MessageKey, Params } from "../i18n/messages";
import {
  DARK_QUERY,
  applyDisplay,
  loadDisplay,
  prefersDark,
  saveDisplay,
} from "./settings";
import type { Display, Lang } from "./settings";

interface DisplayState {
  display: Display;
  setDisplay: (next: Display) => void;
}

const DisplayContext = createContext<DisplayState | null>(null);

export function DisplayProvider({ children }: { children: ReactNode }) {
  const [display, setState] = useState<Display>(() => loadDisplay(window.localStorage));

  const setDisplay = useCallback((next: Display) => {
    saveDisplay(window.localStorage, next);
    setState(next);
  }, []);

  // Re-apply on every change, and follow the system while the theme is "system".
  useEffect(() => {
    const root = document.documentElement;
    applyDisplay(root, display, prefersDark());
    if (display.theme !== "system" || typeof window.matchMedia !== "function") {
      return;
    }
    const query = window.matchMedia(DARK_QUERY);
    const follow = () => applyDisplay(root, display, query.matches);
    query.addEventListener("change", follow);
    return () => query.removeEventListener("change", follow);
  }, [display]);

  const value = useMemo(() => ({ display, setDisplay }), [display, setDisplay]);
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

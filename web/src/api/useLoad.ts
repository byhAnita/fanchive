// One loading hook for every API call: aborts the call when the key changes or
// the page goes away, and can be retried.
import { useCallback, useEffect, useState } from "react";

export type Loaded<T> =
  | { status: "loading" }
  | { status: "ok"; data: T }
  | { status: "error"; error: unknown };

interface Keyed<T> {
  key: string;
  state: Loaded<T>;
}

/**
 * Load `load(signal)` whenever `key` changes. `load` must depend only on `key`:
 * it is read when the key changes, not on every render.
 */
export function useLoad<T>(
  load: (signal: AbortSignal) => Promise<T>,
  key: string,
): { state: Loaded<T>; retry: () => void } {
  const [attempt, setAttempt] = useState(0);
  const [current, setCurrent] = useState<Keyed<T> | null>(null);
  const tag = `${attempt}:${key}`;

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal).then(
      (data) => setCurrent({ key: tag, state: { status: "ok", data } }),
      (error: unknown) => {
        if (!controller.signal.aborted) {
          setCurrent({ key: tag, state: { status: "error", error } });
        }
      },
    );
    return () => controller.abort();
  }, [tag]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  // A result for an older key or attempt is not shown: the new one is loading.
  const state: Loaded<T> = current?.key === tag ? current.state : { status: "loading" };
  return { state, retry };
}

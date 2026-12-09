import { useEffect, useState } from "react";

/** navigator.onLine, kept current; calls `onBack` when the connection returns. */
export function useOnline(onBack?: () => void): boolean {
  const [online, setOnline] = useState(() => navigator.onLine);
  useEffect(() => {
    const up = () => {
      setOnline(true);
      onBack?.();
    };
    const down = () => setOnline(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => {
      window.removeEventListener("online", up);
      window.removeEventListener("offline", down);
    };
  }, [onBack]);
  return online;
}

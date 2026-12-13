// The visitor's key (DESIGN 10.1, 3-4 details). Kept in this module, so it
// survives moving between pages and is gone on reload. Written to localStorage
// only when the visitor ticks "remember on this device"; unticking deletes it.

const memory = new Map<string, string>();

export function storageKey(provider: string): string {
  return `fanchive.key.${provider}`;
}

function readStored(provider: string): string | null {
  try {
    return window.localStorage.getItem(storageKey(provider));
  } catch {
    return null;
  }
}

export interface StoredKey {
  key: string;
  remembered: boolean;
}

/** The key to start the form with: the remembered one, else this tab's. */
export function loadKey(provider: string): StoredKey {
  const stored = readStored(provider);
  if (stored) {
    return { key: stored, remembered: true };
  }
  return { key: memory.get(provider) ?? "", remembered: false };
}

/** Keep `key` for this tab; in localStorage too only while `remember` is on. */
export function saveKey(provider: string, key: string, remember: boolean): void {
  if (key) {
    memory.set(provider, key);
  } else {
    memory.delete(provider);
  }
  try {
    if (remember && key) {
      window.localStorage.setItem(storageKey(provider), key);
    } else {
      window.localStorage.removeItem(storageKey(provider));
    }
  } catch {
    // Storage refused (private mode): the key still works for this tab.
  }
}

export function forgetKey(provider: string): void {
  saveKey(provider, "", false);
}

/** Tests only: start each test with no key in this tab. */
export function forgetAllKeysInMemory(): void {
  memory.clear();
}

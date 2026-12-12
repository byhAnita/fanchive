// The last check of this tab, so opening a quoted post and coming back does not
// lose a result the visitor paid for. Memory only: gone on reload, never stored.
import type { VerifyResponse } from "../api/agent";

export interface LastCheck {
  claim: string;
  result: VerifyResponse;
}

let last: LastCheck | null = null;

export function lastCheck(): LastCheck | null {
  return last;
}

export function keepCheck(check: LastCheck | null): void {
  last = check;
}

import type { Corpus, Mode } from "./api";

/** A question handed to /chat from another page. Passed via sessionStorage, not the URL:
 *  clearing a query string with history.replaceState makes Next re-render /chat empty. */
export type Pending = { q?: string; corpus?: Corpus; mode?: Mode };
export const PENDING_KEY = "schemesathi-pending";

export function handOff(p: Pending) {
  try {
    sessionStorage.setItem(PENDING_KEY, JSON.stringify(p));
  } catch {}
}

/** Read without removing: React may run state initializers twice (StrictMode), and a
 *  read-and-delete there loses the question on the second run. */
export function peekPending(): Pending {
  try {
    const v = sessionStorage.getItem(PENDING_KEY);
    return v ? (JSON.parse(v) as Pending) : {};
  } catch {
    return {};
  }
}

/** Call once the question has been sent. */
export function clearPending() {
  try {
    sessionStorage.removeItem(PENDING_KEY);
  } catch {}
}

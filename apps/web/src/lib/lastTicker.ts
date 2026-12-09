/** The ticker the Research and Explain nav links open, remembered in localStorage. */
const KEY = "dost.lastTicker";
export const DEFAULT_TICKER = "HDFCBANK";

/** Last ticker the user opened in Research/Explain; the nav links follow it. */
export function lastTicker(): string {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved) return saved; // an empty string counts as unset
    return DEFAULT_TICKER;
  } catch {
    return DEFAULT_TICKER;
  }
}

export function setLastTicker(ticker: string): void {
  try {
    localStorage.setItem(KEY, ticker.toUpperCase());
  } catch {
    /* storage blocked (private mode): the nav falls back to the default ticker */
  }
}

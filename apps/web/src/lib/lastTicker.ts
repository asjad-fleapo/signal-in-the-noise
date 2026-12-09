const KEY = "dost.lastTicker";
export const DEFAULT_TICKER = "HDFCBANK";

/** Last ticker the user opened in Research/Explain; the nav links follow it. */
export function lastTicker(): string {
  try {
    return localStorage.getItem(KEY) || DEFAULT_TICKER;
  } catch {
    return DEFAULT_TICKER;
  }
}

export function setLastTicker(ticker: string): void {
  try {
    localStorage.setItem(KEY, ticker.toUpperCase());
  } catch {
    /* ignore */
  }
}

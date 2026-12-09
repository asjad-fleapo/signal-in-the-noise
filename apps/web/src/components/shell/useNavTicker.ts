import { useEffect } from "react";
import { useMatch } from "react-router";
import { lastTicker, setLastTicker } from "@/lib/lastTicker";

/**
 * The ticker the Research and Explain nav links open.
 * On /research/:ticker or /explain/:ticker it comes from the URL in the same render, so the links never trail a
 * screen behind; it is also saved, so pages without a ticker keep pointing at the last one opened.
 */
export function useNavTicker(): string {
  const research = useMatch("/research/:ticker");
  const explain = useMatch("/explain/:ticker");
  const fromUrl = (research ?? explain)?.params.ticker;

  useEffect(() => {
    if (fromUrl) setLastTicker(fromUrl);
  }, [fromUrl]);

  return fromUrl ? fromUrl.toUpperCase() : lastTicker();
}

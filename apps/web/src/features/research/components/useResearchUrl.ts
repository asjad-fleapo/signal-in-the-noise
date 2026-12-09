import { useCallback } from "react";
import { useSearchParams } from "react-router";
import { parseTab, type Tab } from "./logic";

export interface ResearchUrl {
  tab: Tab;
  /** Open receipt label from `?receipt=`, or null. */
  receipt: string | null;
  /** Switch tab: a new history entry (Back returns to the chat) and the receipt is dropped (spec 03 Logic 1). */
  setTab: (tab: Tab) => void;
  /** Open, swap or (null) close the receipt drawer in place, without a history entry (spec 05 §2). */
  setReceipt: (label: string | null) => void;
}

/** The URL is the only state of the Research screen: `?tab=team|verdict&receipt=S1`. */
export function useResearchUrl(): ResearchUrl {
  const [params, setParams] = useSearchParams();
  const setTab = useCallback(
    (tab: Tab) => {
      setParams((p) => {
        const next = new URLSearchParams(p);
        next.set("tab", tab);
        next.delete("receipt");
        return next;
      });
    },
    [setParams],
  );
  const setReceipt = useCallback(
    (label: string | null) => {
      setParams(
        (p) => {
          const next = new URLSearchParams(p);
          if (label === null) next.delete("receipt");
          else next.set("receipt", label);
          return next;
        },
        { replace: true },
      );
    },
    [setParams],
  );
  return { tab: parseTab(params.get("tab")), receipt: params.get("receipt"), setTab, setReceipt };
}

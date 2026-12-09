import { useSyncExternalStore } from "react";
import { clearConsent, hasConsent, saveConsent, subscribeConsent } from "@/lib/consent";
import type { Lang } from "@/types";

interface Consent {
  /** The user has acknowledged the guardrails on this device (or in memory this session). */
  consented: boolean;
  /** Record consent; returns false when it could not be saved to the device. */
  accept: (lang: Lang) => boolean;
  /** Forget consent so the card shows again. */
  reset: () => void;
}

const accept = (lang: Lang) => saveConsent(lang);

/** Live consent state: every component using it re-renders the moment consent is saved or cleared. */
export function useConsent(): Consent {
  const consented = useSyncExternalStore(subscribeConsent, hasConsent);
  return { consented, accept, reset: clearConsent };
}

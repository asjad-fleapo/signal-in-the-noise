import { useEffect, useRef, useState, type ReactNode } from "react";
import { Navigate, Outlet, useLocation } from "react-router";
import Sprite from "@/components/ui/Sprite";
import StateCard from "@/components/ui/StateCard";
import LockedShell from "@/features/onboarding/components/LockedShell";
import { useConsent } from "@/hooks/useConsent";
import { AppStateContext, useAppState, useAppStateContext } from "@/hooks/useAppState";
import { useLang } from "@/i18n";
import { WELCOME_PATH, safeNext, welcomeUrl } from "@/lib/consent";
import GuardrailFooter from "./GuardrailFooter";
import { ShellDataProvider, useShellData } from "./ShellData";
import Sidebar, { type NavKey } from "./Sidebar";
import TopBar from "./TopBar";

function activeFor(path: string): NavKey | "" {
  if (path === "/") return "home";
  if (path.startsWith("/research") || path.startsWith("/sources")) return "research";
  if (path.startsWith("/report-card")) return "report";
  if (path.startsWith("/news")) return "news";
  if (path.startsWith("/shock")) return "shock";
  if (path.startsWith("/portfolio")) return "portfolio";
  if (path.startsWith("/explain")) return "explain";
  if (path.startsWith("/behind")) return "behind";
  return "";
}

/** Whole seconds until `at` (epoch ms), ticking once a second; null when `at` is null. */
function useSecondsUntil(at: number | null): number | null {
  const [now, setNow] = useState(0);
  useEffect(() => {
    if (at === null) return;
    const tick = () => {
      setNow(Date.now());
    };
    const first = setTimeout(tick, 0);
    const id = setInterval(tick, 1_000);
    return () => {
      clearTimeout(first);
      clearInterval(id);
    };
  }, [at]);
  return at === null || now === 0 ? null : Math.max(0, Math.ceil((at - now) / 1_000));
}

/** Computes the app state once (spec 20, Logic 1) and refreshes the shell data when the API comes back. */
function AppStateLayer({ children }: { children: ReactNode }) {
  const { market, refreshShell } = useShellData();
  const app = useAppState(market.data);
  const wasOffline = useRef(app.offline);

  useEffect(() => {
    if (wasOffline.current && !app.offline) refreshShell();
    wasOffline.current = app.offline;
  }, [app.offline, refreshShell]);

  return <AppStateContext.Provider value={app}>{children}</AppStateContext.Provider>;
}

/** "We can't reach the research desk" strip above `<main>`; the page underneath keeps its last data. */
function OfflineBanner() {
  const { t } = useLang();
  const { offline, retryAt, retry } = useAppStateContext();
  const seconds = useSecondsUntil(offline ? retryAt : null);
  if (!offline) return null;
  return (
    <div className="px-6 pt-3">
      <StateCard
        kind="offline"
        size="banner"
        title={t("state.offlineTitle")}
        works={t("state.offlineWorks")}
        paused={t("state.offlinePaused")}
        action={{ label: t("state.offlineAction"), onClick: retry, icon: "refresh" }}
        retryInSeconds={seconds ?? undefined}
      />
    </div>
  );
}

/**
 * Consent gate (spec 01 Logic 1-3), decided before any page renders its data, so Home never flashes:
 * no consent → `/welcome?next=<path>`; consent on `/welcome` (without `reset=1`) → `next`, else `/`; on `/welcome` the
 * card sits over `LockedShell`, which is inert and fetches nothing.
 */
export default function AppShell() {
  const { pathname, search } = useLocation();
  const { consented, reset } = useConsent();
  const onWelcome = pathname === WELCOME_PATH;
  const params = new URLSearchParams(search);
  const resetting = onWelcome && params.get("reset") === "1";

  useEffect(() => {
    document.body.dataset.active = activeFor(pathname); // tokens.css highlights the nav item from this
  }, [pathname]);

  useEffect(() => {
    if (resetting) reset(); // demo reset: clears only the consent record
  }, [resetting, reset]);

  if (!consented && !onWelcome) return <Navigate to={welcomeUrl(pathname + search)} replace />;
  // Also the landing right after the button: consent re-renders the shell before the router moves on.
  if (consented && onWelcome && !resetting) return <Navigate to={safeNext(params.get("next"))} replace />;
  if (onWelcome) {
    return (
      <>
        <Sprite />
        <LockedShell />
        <div id="overlay">
          <Outlet />
        </div>
      </>
    );
  }
  return <UnlockedShell />;
}

/**
 * Grid: 232px sidebar, 56px top bar, 36px footer; main fills the rest (tokens.css .app).
 * The offline banner sits above `<main>` in the same grid cell, so the grid never changes.
 */
function UnlockedShell() {
  return (
    <ShellDataProvider>
      <AppStateLayer>
        <Sprite />
        <div className="app">
          <Sidebar />
          <TopBar />
          <div className="flex flex-col min-h-0 min-w-0">
            <OfflineBanner />
            <main id="main" className="main flex-1 min-h-0">
              <Outlet />
            </main>
          </div>
          <GuardrailFooter />
        </div>
        <div id="overlay" />
      </AppStateLayer>
    </ShellDataProvider>
  );
}

import { useEffect } from "react";
import { Outlet, useLocation } from "react-router";
import Sprite from "@/components/ui/Sprite";
import GuardrailFooter from "./GuardrailFooter";
import { ShellDataProvider } from "./ShellData";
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

/** Grid: 232px sidebar, 56px top bar, 36px footer; main fills the rest (tokens.css .app). */
export default function AppShell() {
  const { pathname } = useLocation();

  useEffect(() => {
    document.body.dataset.active = activeFor(pathname); // tokens.css highlights the nav item from this
  }, [pathname]);

  // TODO(phase 7, spec 01): redirect to /welcome when consent is missing.
  return (
    <ShellDataProvider>
      <Sprite />
      <div className="app">
        <Sidebar />
        <TopBar />
        <main id="main" className="main">
          <Outlet />
        </main>
        <GuardrailFooter />
      </div>
      <div id="overlay" />
    </ShellDataProvider>
  );
}

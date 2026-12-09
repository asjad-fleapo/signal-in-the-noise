import { lazy, Suspense, type ComponentType, type LazyExoticComponent } from "react";
import { Navigate, Route, Routes } from "react-router";
import AppShell from "@/components/shell/AppShell";
import Skeleton from "@/components/ui/Skeleton";
import { DEFAULT_TICKER } from "@/lib/lastTicker";

// One module per route, each its own lazy chunk, so every screen issue edits only its own page file.
const Onboarding = lazy(() => import("@/features/onboarding/Onboarding"));
const Home = lazy(() => import("@/features/home/Home"));
const Research = lazy(() => import("@/features/research/Research"));
const SourceViewer = lazy(() => import("@/features/sources/SourceViewer"));
const ReportCard = lazy(() => import("@/features/report/ReportCard"));
const NewsCheck = lazy(() => import("@/features/news/NewsCheck"));
const Shock = lazy(() => import("@/features/shock/Shock"));
const Portfolio = lazy(() => import("@/features/portfolio/Portfolio"));
const WhatIf = lazy(() => import("@/features/portfolio/WhatIf"));
const Explain = lazy(() => import("@/features/explain/Explain"));
const BehindScenes = lazy(() => import("@/features/behind/BehindScenes"));
const NotFound = lazy(() => import("./NotFound"));
// Dev-only sheets: `import.meta.env.DEV` is false in `vite build`, so these chunks are left out of production.
const Kit = import.meta.env.DEV ? lazy(() => import("@/features/kit/Kit")) : null;
const States = import.meta.env.DEV ? lazy(() => import("./States")) : null;

/** Shown in `<main>` while a page chunk loads; the shell and footer stay. */
function PageFallback() {
  return (
    <div className="flex flex-col gap-3 max-w-[560px]">
      <Skeleton w={220} h={28} />
      <Skeleton w="100%" h={120} decorative />
    </div>
  );
}

function page(Page: LazyExoticComponent<ComponentType>) {
  return (
    <Suspense fallback={<PageFallback />}>
      <Page />
    </Suspense>
  );
}

/**
 * Every route in the app. Routes follow the "Frames" table in design/dost/README.md.
 * Query-param states live on the same route: ?tab=team|verdict and &receipt=S1 on /research, ?add=1 on /news,
 * and ?state=empty|loading|error|stale|closed|offline on any route in dev (spec 20).
 */
export default function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="welcome" element={page(Onboarding)} />
        <Route index element={page(Home)} />
        <Route path="research" element={<Navigate to={`/research/${DEFAULT_TICKER}`} replace />} />
        <Route path="research/:ticker" element={page(Research)} />
        <Route path="sources/:sourceId" element={page(SourceViewer)} />
        <Route path="report-card" element={page(ReportCard)} />
        <Route path="news" element={page(NewsCheck)} />
        <Route path="shock" element={page(Shock)} />
        <Route path="shock/:shockId" element={page(Shock)} />
        <Route path="portfolio" element={page(Portfolio)} />
        <Route path="portfolio/what-if" element={page(WhatIf)} />
        <Route path="explain" element={<Navigate to={`/explain/${DEFAULT_TICKER}`} replace />} />
        <Route path="explain/:ticker" element={page(Explain)} />
        <Route path="behind" element={page(BehindScenes)} />
        {Kit ? <Route path="kit" element={page(Kit)} /> : null}
        {States ? <Route path="states" element={page(States)} /> : null}
        <Route path="*" element={page(NotFound)} />
      </Route>
    </Routes>
  );
}

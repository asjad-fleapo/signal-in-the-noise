import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import "./index.css";
import AppShell from "./components/shell/AppShell";
import { LangProvider } from "./i18n";
import { DEFAULT_TICKER } from "./lib/lastTicker";
import ScreenPlaceholder from "./pages/ScreenPlaceholder";

// Routes follow the "Frames" table in design/dost/README.md.
// Query-param states live on the same route: ?tab=team|verdict and &receipt=S1 on /research, ?add=1 on /news.
const root = document.getElementById("root");
if (!root) throw new Error("index.html is missing the #root element");

createRoot(root).render(
  <StrictMode>
    <LangProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route
              path="welcome"
              element={<ScreenPlaceholder title="page.welcome" frame="01-onboarding" phase={7} />}
            />
            <Route index element={<ScreenPlaceholder title="page.home" frame="02-home" phase={2} />} />
            <Route path="research" element={<Navigate to={`/research/${DEFAULT_TICKER}`} replace />} />
            <Route
              path="research/:ticker"
              element={<ScreenPlaceholder title="page.research" frame="03-research-team" phase={2} />}
            />
            <Route
              path="sources/:sourceId"
              element={<ScreenPlaceholder title="page.source" frame="06-source-viewer" phase={2} />}
            />
            <Route
              path="report-card"
              element={<ScreenPlaceholder title="page.report" frame="07-report-card" phase={4} />}
            />
            <Route path="news" element={<ScreenPlaceholder title="page.news" frame="08-news-check" phase={3} />} />
            <Route path="shock" element={<ScreenPlaceholder title="page.shock" frame="10-shock-idle" phase={3} />} />
            <Route
              path="shock/:shockId"
              element={<ScreenPlaceholder title="page.shock" frame="11-shock-checking" phase={3} />}
            />
            <Route
              path="portfolio"
              element={<ScreenPlaceholder title="page.portfolio" frame="15-portfolio" phase={5} />}
            />
            <Route
              path="portfolio/what-if"
              element={<ScreenPlaceholder title="page.whatIf" frame="16-what-if" phase={5} />}
            />
            <Route path="explain" element={<Navigate to={`/explain/${DEFAULT_TICKER}`} replace />} />
            <Route
              path="explain/:ticker"
              element={<ScreenPlaceholder title="page.explain" frame="17-explain-en" phase={6} />}
            />
            <Route
              path="behind"
              element={<ScreenPlaceholder title="page.behind" frame="19-behind-scenes" phase={7} />}
            />
            {import.meta.env.DEV && (
              <Route path="kit" element={<ScreenPlaceholder title="page.kit" frame="00-components" phase={0} />} />
            )}
            <Route path="*" element={<ScreenPlaceholder title="page.notFound" frame="20-states" phase={7} />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </LangProvider>
  </StrictMode>,
);

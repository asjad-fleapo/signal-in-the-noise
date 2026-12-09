import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import "./index.css";
import Layout from "./components/Layout";
import Desk from "./pages/Desk";
import Placeholder from "./pages/Placeholder";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Desk />} />
          <Route path="company/:ticker?" element={<Placeholder title="Company" />} />
          <Route path="feed" element={<Placeholder title="Feed" />} />
          <Route path="portfolio" element={<Placeholder title="Portfolio" />} />
          <Route path="shock" element={<Placeholder title="Market Shock" />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);

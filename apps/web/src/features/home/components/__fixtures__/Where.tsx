import { useLocation } from "react-router";

/** Shows where the router is (path, query and hash), so tests can assert navigation. */
export default function Where() {
  const loc = useLocation();
  return <output data-testid="where">{loc.pathname + loc.search + loc.hash}</output>;
}

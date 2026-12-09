import { useLocation } from "react-router";

/** Shows where the router is, so tests can assert navigation. */
export default function Where() {
  const loc = useLocation();
  return <output data-testid="where">{loc.pathname + loc.search}</output>;
}

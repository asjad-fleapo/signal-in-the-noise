import { useLocation, useNavigate } from "react-router";

/** Shows the current URL and offers a history Back button, so tests can check the URL is the state. */
export default function Where() {
  const loc = useLocation();
  const navigate = useNavigate();
  return (
    <>
      <output data-testid="where">{loc.pathname + loc.search}</output>
      <button type="button" onClick={() => void navigate(-1)}>
        history back
      </button>
    </>
  );
}

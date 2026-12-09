import ScreenPlaceholder from "./ScreenPlaceholder";

/** Any unknown path. It keeps the shell and the guardrail footer, and links back to Home. */
export default function NotFound() {
  return <ScreenPlaceholder title="page.notFound" frame="20-states" phase={7} />;
}

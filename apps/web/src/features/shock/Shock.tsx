import { useParams } from "react-router";
import ScreenPlaceholder from "@/app/ScreenPlaceholder";

/** Market Shock: ready (/shock), then the live check and its result (/shock/:shockId) (specs 10-14). Stub. */
export default function Shock() {
  const { shockId } = useParams();
  return <ScreenPlaceholder title="page.shock" frame={shockId ? "11-shock-checking" : "10-shock-idle"} phase={3} />;
}

import { useParams } from "react-router";
import { useLang } from "@/i18n";
import { SHOCK_ID_RE } from "./components/constants";
import IdleView from "./components/IdleView";
import LiveView from "./components/LiveView";
import MissingCheck from "./components/MissingCheck";

/**
 * Market Shock (specs 10–14). `/shock` is the ready state; `/shock/:shockId` is the live check and then its
 * result. A malformed id is refused here, before any request is made.
 */
export default function Shock() {
  const { shockId } = useParams();
  const { t } = useLang();
  if (shockId === undefined) return <IdleView />;
  if (!SHOCK_ID_RE.test(shockId)) return <MissingCheck eyebrow={t("page.shock")} />;
  return <LiveView key={shockId} shockId={shockId} />;
}

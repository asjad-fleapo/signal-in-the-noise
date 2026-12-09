import { useNavigate } from "react-router";
import StateCard from "@/components/ui/StateCard";
import { useLang } from "@/i18n";
import type { ApiError } from "@/lib/api";

interface Props {
  /** The ticker is not one of the 40 (malformed, or the API said `unknown_ticker`). */
  unknown: boolean;
  error: ApiError | null;
  onRetry: () => void;
}

/** Why there is no research to show: not covered, no run yet, or the request failed (spec 03 §6). */
export default function LoadProblem({ unknown, error, onRetry }: Props) {
  const { t } = useLang();
  const navigate = useNavigate();
  if (unknown) {
    const back = { label: t("research.backToAll"), onClick: () => void navigate("/") };
    return <StateCard kind="empty" title={t("research.unknownTitle")} action={back} />;
  }
  const action = { label: t("research.tryAgain"), onClick: onRetry };
  if (error?.code === "no_run_yet") {
    return <StateCard kind="empty" title={t("research.noRunTitle")} body={t("research.noRunBody")} action={action} />;
  }
  return <StateCard kind="error" title={t("research.loadFailedTitle")} code={error?.code} action={action} />;
}

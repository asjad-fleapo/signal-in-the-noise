import { useNavigate } from "react-router";
import StateCard from "@/components/ui/StateCard";
import { useLang } from "@/i18n";
import ShockHeader from "./ShockHeader";

/** "We can't find that check." for a malformed id or a 404, with the way back to `/shock`. */
export default function MissingCheck({ eyebrow }: { eyebrow: string }) {
  const { t } = useLang();
  const navigate = useNavigate();
  return (
    <div className="h-full flex flex-col">
      <ShockHeader
        eyebrow={eyebrow}
        lead={t("shock.titleIdleLead")}
        tail={t("shock.titleIdleTail")}
        pill={{ tone: "warn", text: t("shock.notFound") }}
      />
      <div className="mt-4 max-w-[560px]">
        <StateCard
          kind="error"
          title={t("shock.notFound")}
          action={{ label: t("shock.newCheck"), onClick: () => void navigate("/shock"), icon: "chev" }}
        />
      </div>
    </div>
  );
}

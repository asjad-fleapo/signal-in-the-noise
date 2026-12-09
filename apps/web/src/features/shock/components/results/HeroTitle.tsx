import type { Ref } from "react";
import TrustBadge from "@/components/ui/TrustBadge";
import { useLang } from "@/i18n";
import type { Trust } from "@/types";

interface Props {
  title: string;
  trust: Trust;
  /** Focus lands here on arrival (specs 12–14 §9). */
  headingRef: Ref<HTMLHeadingElement>;
  /** Title size in px: 30 (real), 31 (fake), 27 (trick). */
  size: number;
}

/** Column 3 title block: eyebrow, the hero h2 (focusable by script only) and the trust badge. */
export default function HeroTitle({ title, trust, headingRef, size }: Props) {
  const { t } = useLang();
  return (
    <div className="flex items-start justify-between gap-3 flex-none">
      <div className="min-w-0">
        <p className="eyebrow">{t("shockResult.col3")}</p>
        <h2
          id="shock-hero"
          ref={headingRef}
          tabIndex={-1}
          className="mt-0.5 font-extrabold tracking-tight leading-tight focus:outline-none focus-visible:ring-2 focus-visible:ring-dost rounded"
          style={{ fontSize: size }}
        >
          {title}
        </h2>
      </div>
      <div className="flex-none pt-1">
        <TrustBadge trust={trust} />
      </div>
    </div>
  );
}

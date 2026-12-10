import { useId, type ReactNode } from "react";
import Skeleton from "@/components/ui/Skeleton";

interface Props {
  label: string;
  /** The measured figure, or null while loading (a skeleton block). */
  value: ReactNode | null;
  sub?: string;
  tone?: "plain" | "accent";
  testId?: string;
}

/** One of the six cost tiles (spec 19 §3): a labelled group, so a screen reader hears "Model calls, 412". */
export default function StatTile({ label, value, sub, tone = "plain", testId }: Props) {
  const id = useId();
  const accent = tone === "accent";
  return (
    <section
      aria-labelledby={id}
      className={`card px-4 py-3 overflow-hidden ${accent ? "!bg-dost-soft !border-[#DAD6F6]" : ""}`}
    >
      <h3
        id={id}
        className={`text-[11.5px] font-extrabold tracking-[.08em] uppercase truncate ${accent ? "text-dost-deep" : "text-muted"}`}
      >
        {label}
      </h3>
      {value === null ? (
        <Skeleton w="70%" h={30} className="my-[3px]" />
      ) : (
        <p className="text-[30px] font-extrabold num leading-[1.15] truncate" data-testid={testId}>
          {value}
        </p>
      )}
      {sub && value !== null ? (
        <p className={`text-[13px] font-semibold num truncate ${accent ? "text-dost-deep" : "text-muted"}`}>{sub}</p>
      ) : null}
    </section>
  );
}

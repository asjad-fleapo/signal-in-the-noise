import { Icon } from "@/components/ui/Sprite";
import { useLang } from "@/i18n";
import type { Health } from "@/types";
import { istHm } from "./format";
import { sourceCells } from "./model";

/** `/health` as the API serves it: the cheap-tier model is reported next to the strong one. */
export type DeclaredHealth = Health & { llm: Health["llm"] & { model_cheap?: string } };

export type ApiReach = "up" | "down" | "checking";

interface Props {
  /** The last good `/health` answer, or null if none yet. */
  health: DeclaredHealth | null;
  api: ApiReach;
}

const REACH = {
  up: { key: "behind.apiUp", cls: "text-bull-deep", dot: "bg-bull" },
  down: { key: "behind.apiDown", cls: "text-bear-deep", dot: "bg-bear" },
  checking: { key: "behind.apiChecking", cls: "text-muted", dot: "bg-wait" },
} as const;

/**
 * "The model and the data we declare" (spec 19 §5 rules 11-12). Every value is read from `/health`, never from a
 * constant in the web app, so changing `LLM_MODEL` and restarting the API changes this card. Only the
 * `api_key_set` boolean is shown, never the key.
 */
export default function DeclaredStack({ health, api }: Props) {
  const { t } = useLang();
  const reach = REACH[api];
  const llm = health?.llm ?? null;
  const cheap = llm?.model_cheap && llm.model_cheap !== llm.model ? llm.model_cheap : null;

  return (
    <>
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-[17px] font-extrabold truncate">{t("behind.stackTitle")}</h2>
        <span
          className={`text-[12.5px] font-bold flex items-center gap-1.5 flex-none ${reach.cls}`}
          role="status"
          data-testid="api-reach"
        >
          {api === "down" ? (
            <Icon id="i-x" className="w-3.5 h-3.5" />
          ) : (
            <span className={`w-2 h-2 rounded-full ${reach.dot}`} aria-hidden="true" />
          )}
          {t(reach.key)}
        </span>
      </div>
      <div className="mt-2 rounded-2xl bg-cream border border-line px-3.5 py-2 flex items-center gap-3">
        <span className="w-9 h-9 rounded-xl bg-dost-soft text-dost grid place-items-center flex-none">
          <Icon id="i-sparkle" className="w-5 h-5" />
        </span>
        <div className="min-w-0">
          <p className="text-[14px] font-extrabold font-mono truncate" data-testid="model-line">
            {llm ? `${llm.provider} · ${llm.model}` : t("behind.na")}
            {llm && cheap ? (
              <span className="font-sans font-semibold text-muted text-[12.5px]"> · {t("behind.tierStrong")}</span>
            ) : null}
          </p>
          {llm && cheap ? (
            <p className="text-[14px] font-extrabold font-mono truncate" data-testid="model-cheap">
              {`${llm.provider} · ${cheap}`}
              <span className="font-sans font-semibold text-muted text-[12.5px]"> · {t("behind.tierCheap")}</span>
            </p>
          ) : null}
          <p className="text-[12.5px] font-medium text-muted leading-snug">
            {t("behind.stackFrom")}
            {llm ? (
              <>
                {" · "}
                <span className="font-semibold text-ink">
                  {llm.api_key_set ? t("behind.keySet") : t("behind.keyMissing")}
                </span>
              </>
            ) : null}
            {health?.paper_only ? ` · ${t("behind.paperOnly")}` : null}
          </p>
        </div>
      </div>
      <ul className="mt-2 grid grid-cols-2 gap-2">
        {sourceCells(health?.data_sources).map((c) => (
          <li key={c.key} className="rounded-xl border border-line px-3 py-1.5" data-testid={`src-${c.key}`}>
            <p className="text-[14px] font-bold flex items-center justify-between gap-2">
              <span className="truncate">{t(c.name)}</span>
              <span className={`cs ${c.status.cls}`}>
                <Icon id={c.status.icon} className="w-3 h-3" />
                {t(c.status.key)}
              </span>
            </p>
            <p className="text-[13px] text-muted font-medium num truncate" title={c.note ?? undefined}>
              {c.at ? t("behind.srcAt", { time: `${istHm(c.at)} IST` }) : t("behind.srcNever")}
            </p>
          </li>
        ))}
      </ul>
    </>
  );
}

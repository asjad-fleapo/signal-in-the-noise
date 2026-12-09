import type { CSSProperties } from "react";
import { useLang } from "@/i18n";

interface Props {
  /** Width: a number is px, a string is any CSS length ("100%"). */
  w?: number | string;
  /** Height: a number is px, a string is any CSS length. */
  h?: number | string;
  className?: string;
  /** Hide from screen readers when a parent region already says it is loading (rows inside a list). */
  decorative?: boolean;
}

/**
 * A grey shimmer block in the size of what is coming (`.sk`, spec 00 / 20).
 * The shimmer stops under `prefers-reduced-motion`; screen readers hear "Loading" once per block unless `decorative`.
 */
export default function Skeleton({ w, h, className = "", decorative = false }: Props) {
  const { t } = useLang();
  const style: CSSProperties = { width: w, height: h };
  const cls = `sk block motion-reduce:animate-none ${className}`.trim();
  if (decorative) return <span className={cls} style={style} aria-hidden="true" />;
  return (
    <span className={cls} style={style} role="status" aria-busy="true">
      <span className="sr-only">{t("state.loading")}</span>
    </span>
  );
}

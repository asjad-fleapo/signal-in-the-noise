import type { ReactNode } from "react";
import { useLang } from "@/i18n";
import { CHECK_STATES, type CheckState } from "@/i18n/labels";
import { Icon } from "./Sprite";

interface Props {
  state: CheckState;
  children: ReactNode;
  /** Short result after the label ("found"); defaults to the state word. */
  detail?: string;
}

/** One line of a check list: ok / fail / warn / pending, each with its own icon shape and a word. */
export default function CheckLine({ state, children, detail }: Props) {
  const { lang } = useLang();
  const { icon, label } = CHECK_STATES[state];
  const word = label[lang];
  return (
    <div className={`chk ${state}`}>
      <span className="cb">{icon && <Icon id={icon} />}</span>
      <span>
        {detail !== undefined && <span className="sr-only">{word}: </span>}
        {children} <em>· {detail ?? word}</em>
      </span>
    </div>
  );
}

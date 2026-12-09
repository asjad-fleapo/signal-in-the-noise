import { useLang } from "@/i18n";
import type { FeedItem } from "@/types";
import FeedRow from "./FeedRow";

interface Props {
  items: readonly FeedItem[];
  now?: Date;
}

/**
 * The rows, in a box that scrolls on its own so the page never does (spec 08 §6). Keyboard users reach it
 * through each row's links (Tab scrolls them into view), and current browsers make a scroll box with no
 * focusable child focusable by itself.
 */
export default function FeedList({ items, now }: Props) {
  const { t } = useLang();
  return (
    <section aria-label={t("news.listAria")} className="h-full overflow-y-auto pr-1 rounded-[20px]">
      <ul className="flex flex-col gap-2">
        {items.map((item) => (
          <li key={item.id}>
            <FeedRow item={item} now={now} />
          </li>
        ))}
      </ul>
    </section>
  );
}

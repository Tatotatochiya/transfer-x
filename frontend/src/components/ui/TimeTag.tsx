import type { ReactNode } from "react";
import { useNow } from "../../hooks/useNow";
import { expiryWhen, timeLabel, timeTone, type TimeTone } from "../../lib/timeLeft";

export type TagTone = TimeTone | "act";

const TONE: Record<TagTone, string> = {
  urgent: "bg-tag-urgent-bg text-tag-urgent-text",
  soon: "bg-tag-soon-bg text-tag-soon-text",
  act: "bg-tag-act-bg text-tag-act-text",
  plain: "bg-tag-plain-bg text-tag-plain-text",
};

/**
 * A label with a pointed left end, taken from the logo's arrow (app-refresh
 * 3.1). Never focusable: the shape would clip a focus ring.
 */
export function Tag({ tone, title, children }: { tone: TagTone; title?: string; children: ReactNode }) {
  return (
    <span title={title}
      className={`tag-shape inline-flex h-[22px] shrink-0 items-center whitespace-nowrap pl-[17px] pr-[9px] text-caption font-semibold tabular-nums ${TONE[tone]}`}>
      {children}
    </span>
  );
}

/**
 * How long is left. Coloured only when it's waiting on this viewer; for
 * anything waiting on someone else, the same words in plain muted text.
 * The exact time is its title.
 */
export default function TimeTag({ at, yours = true, first = false }: {
  at: string;
  yours?: boolean;
  /** A row that groups several offers: "First ends in 23h". */
  first?: boolean;
}) {
  const now = useNow();
  const text = timeLabel(at, { first, now });
  if (!yours) return <span title={expiryWhen(at)} className="whitespace-nowrap text-small tabular-nums text-text-muted">{text}</span>;
  return <Tag tone={timeTone(at, now)} title={expiryWhen(at)}>{text}</Tag>;
}

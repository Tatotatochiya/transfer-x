import { Fragment } from "react";

import TimeTag from "../ui/TimeTag";
import { cardDeadline } from "./boardList";
import type { BoardCard } from "./types";

/**
 * From 1280px, the your-move cards in one line above the lanes
 * (README_TRANSFERS §5): each opens the card's pop-up, as the card does.
 */
export default function WaitingStrip({ rows, onOpen }: { rows: BoardCard[]; onOpen: (c: BoardCard) => void }) {
  if (rows.length === 0) return null;
  return (
    <div role="region" aria-label="Waiting on you"
      className="mb-5 flex flex-wrap items-center gap-x-3 gap-y-1.5 border border-t-[3px] border-border border-t-accent bg-surface px-4 py-2.5 text-small">
      <span className="font-semibold text-text">Waiting on you</span>
      {rows.map((c, i) => {
        const what = c.detail.replace(/\s*·\s*your move$/i, "");
        const due = cardDeadline(c);
        return (
          <Fragment key={c.key}>
            {i > 0 && <span aria-hidden className="text-border">|</span>}
            <button type="button" onClick={() => onOpen(c)} className="inline-flex flex-wrap items-center gap-x-1.5 text-left text-text-secondary hover:text-text focus-visible:outline-2 focus-visible:outline-accent">
              <span className="font-semibold text-text">{c.player_name}</span>
              {what && <> · {what}</>}
              {due.at && <> <TimeTag at={due.at} yours={due.yours} first={due.first} /></>}
            </button>
          </Fragment>
        );
      })}
    </div>
  );
}

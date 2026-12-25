import { useState } from "react";
import { Link } from "react-router-dom";

import Sheet from "../ui/Sheet";
import { Tag } from "../ui/TimeTag";
import Button from "../ui/Button";
import { BriefingCard } from "../ai/Assistant";
import { ScoutReportPanel } from "../ai/ScoutReportPanel";
import { useAIStatus } from "../../hooks/useAssistant";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import { formatCompactCurrency } from "../../lib/utils";
import type { ShortlistHit } from "../../types/api";

type AISheet = "briefing" | "scout" | null;

/**
 * The one optional extra (app-refresh 5.2): shortlisted players now listed,
 * and two text buttons that open today's briefing and the scout report, both
 * written by AI, in a sheet. Hidden when there are no hits
 * and the AI isn't available.
 */
export default function ForYouCard({ hits }: { hits: ShortlistHit[] }) {
  const { data: ai } = useAIStatus();
  const wide = useMediaQuery("(min-width: 640px)");
  const [open, setOpen] = useState<AISheet>(null);
  const available = !!ai?.available;
  if (hits.length === 0 && !available) return null;
  const limit = wide ? 2 : 1;
  const close = () => setOpen(null);

  const aiButton = "min-h-11 text-small font-semibold text-accent hover:underline lg:min-h-0";
  return (
    <section aria-labelledby="for-you-heading" className="bg-surface pb-3 ring-1 ring-border">
      <div className="flex items-baseline justify-between px-4 pb-1 pt-4 sm:px-5">
        <h2 id="for-you-heading" className="text-section font-bold text-text">For you</h2>
        <Link to="/scouting/shortlists" className="text-small font-semibold text-accent hover:underline">
          Shortlists{hits.length > limit ? ` (${hits.length - limit} more)` : ""}
        </Link>
      </div>
      {hits.length === 0 ? (
        <p className="px-4 pb-1 text-small text-text-muted sm:px-5">Nothing new from your shortlists.</p>
      ) : (
        <ul className="px-4 sm:px-5">
          {hits.slice(0, limit).map((h) => (
            <li key={`${h.player_id}-${h.sale_id}`} className="border-t border-rule first:border-t-0">
              <Link to={`/sales/${h.sale_id}`} className="group flex items-start gap-3 py-2 no-underline">
                <span className="min-w-0 flex-1">
                  <span className="flex min-w-0 items-baseline gap-1.5">
                    <span className="truncate text-body font-semibold text-text group-hover:underline">{h.player_name}</span>
                    {h.position && <span className="shrink-0 text-small text-text-muted">{h.position}</span>}
                  </span>
                  <span className="block text-small text-text-secondary">On your {h.shortlist_name} shortlist, now listed</span>
                </span>
                <span className="flex shrink-0 flex-col items-end gap-1">
                  <span className="text-body font-bold tabular-nums text-text">
                    {h.asking_price != null ? formatCompactCurrency(h.asking_price) : "Price on request"}
                  </span>
                  <Tag tone="act">For sale</Tag>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {available && (
        <div className="mx-4 mt-1 flex flex-wrap items-center gap-x-3 border-t border-rule pt-2.5 sm:mx-5">
          <span className="text-small text-text-muted">Written by AI</span>
          <button type="button" onClick={() => setOpen("briefing")} className={aiButton}>Today&rsquo;s briefing</button>
          <button type="button" onClick={() => setOpen("scout")} className={aiButton}>Scout report</button>
        </div>
      )}
      <Sheet open={open !== null} onClose={close} title={open === "scout" ? "Scout report" : "Today's briefing"}
        closeLabel="Close" footer={<Button variant="secondary" onClick={close}>Close</Button>}>
        {open === "briefing" && <BriefingCard />}
        {open === "scout" && <ScoutReportPanel />}
      </Sheet>
    </section>
  );
}

import { useState } from "react";
import { Link } from "react-router-dom";

import FallbackImage from "../ui/FallbackImage";
import Sheet from "../ui/Sheet";
import Button from "../ui/Button";
import { BriefingCard } from "../ai/Assistant";
import { ScoutReportPanel } from "../ai/ScoutReportPanel";
import { useAIStatus } from "../../hooks/useAssistant";
import { useMediaQuery } from "../../hooks/useMediaQuery";
import { formatCompactCurrency } from "../../lib/utils";
import type { ShortlistHit } from "../../types/api";

type AISheet = "briefing" | "scout" | null;

/**
 * The one optional extra (club-dashboard/simplified.md §4.4): shortlisted
 * players now listed, and one AI line whose two text buttons open today's
 * briefing and the scout report in a sheet. Hidden when there are no hits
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

  return (
    <section aria-labelledby="for-you-heading" className="overflow-hidden rounded-2xl bg-surface ring-1 ring-border">
      <div className="flex items-center justify-between px-4 pt-4 pb-2 sm:px-5">
        <h2 id="for-you-heading" className="text-section font-bold text-text">For you</h2>
        <Link to="/scouting/shortlists" className="text-small font-semibold text-accent hover:underline">Shortlists →</Link>
      </div>
      {hits.length === 0 ? (
        <p className="px-4 pb-3 text-small text-text-muted sm:px-5">Nothing new from your shortlists.</p>
      ) : (
        <ul className="divide-y divide-rule-faint">
          {hits.slice(0, limit).map((h) => (
            <li key={`${h.player_id}-${h.sale_id}`}>
              <Link to={`/sales/${h.sale_id}`} className="flex items-center gap-3 px-4 py-2.5 hover:bg-surface-inset sm:px-5">
                <FallbackImage src={null} name={h.player_name} kind="player" sizeClass="h-9 w-9 text-small"
                  colorClass="bg-surface-inset text-text-muted" />
                <span className="min-w-0 flex-1">
                  <span className="flex min-w-0 items-baseline gap-1.5">
                    <span className="truncate text-body font-semibold text-text">{h.player_name}</span>
                    {h.position && <span className="shrink-0 text-small text-text-muted">{h.position}</span>}
                  </span>
                  <span className="block truncate text-small text-text-secondary">On your {h.shortlist_name} shortlist · now listed</span>
                </span>
                <span className="shrink-0 text-body font-bold tabular-nums text-text">
                  {h.asking_price != null ? formatCompactCurrency(h.asking_price) : "Price on request"}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {hits.length > limit && (
        <Link to="/scouting/shortlists" className="block px-4 pb-2.5 text-small font-semibold text-accent hover:underline sm:px-5">
          +{hits.length - limit} more →
        </Link>
      )}
      {available && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-ai-ring bg-ai-bg px-4 py-3 sm:px-5">
          <span className="text-body font-bold text-ai-text">✦ Ask TransferEx</span>
          <span className="flex gap-4">
            <button type="button" onClick={() => setOpen("briefing")}
              className="text-small font-semibold text-ai-text underline-offset-2 hover:underline">
              Today&rsquo;s briefing
            </button>
            <button type="button" onClick={() => setOpen("scout")}
              className="text-small font-semibold text-ai-text underline-offset-2 hover:underline">
              Scout report
            </button>
          </span>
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

import { useState } from "react";

import { usePlayerClubFacts } from "../../hooks/useClubFacts";
import { useFeasibility } from "../../hooks/useFeasibility";
import { FEASIBILITY_BAND, feasibilityText } from "../../lib/feasibility";
import { getApiError } from "../../lib/utils";
import type { FeasibilityPart } from "../../types/api";
import Button from "../ui/Button";
import Spinner from "../ui/Spinner";

const SIDE = { for: "For", against: "Against", neutral: "Neutral" } as const;
const SHOWN = 3;

/**
 * "Can we sign him?": how realistic a signing is for the viewer's club, as a
 * band and the reasons. The rules decide it, not AI, and it's never a
 * percentage. Under them, up to two facts about his club that bear on him; they
 * don't change the band. Shows nothing for a player the server has no answer for.
 */
export default function FeasibilityCard({ playerId }: { playerId: string }) {
  const [open, setOpen] = useState(false);
  const { data, isLoading, error, refetch } = useFeasibility(playerId);
  const { data: club } = usePlayerClubFacts(playerId);
  if (data === null) return null;

  // What isn't known only shows with the rest, unless it's an obstacle.
  const first = data?.parts.filter((p) => p.known || p.limits).slice(0, SHOWN) ?? [];
  const parts = open ? data?.parts ?? [] : first;

  return (
    <section aria-labelledby="feasibility" className="bg-surface p-4 ring-1 ring-border sm:p-5">
      <h2 id="feasibility" className="text-section font-semibold text-text">Can we sign him?</h2>
      {isLoading && (
        <p role="status" className="mt-2 flex items-center gap-2 text-small text-text-muted">
          <Spinner size="sm" /> Checking…
        </p>
      )}
      {error && (
        <>
          <p className="mb-3 mt-1 text-body text-danger-text">{getApiError(error, "We couldn't check this just now.")}</p>
          <Button variant="secondary" className="w-full" onClick={() => refetch()}>Try again</Button>
        </>
      )}
      {data && !error && (
        <>
          <p className={`mt-1 text-headline font-bold ${feasibilityText(data.band)}`}>{FEASIBILITY_BAND[data.band]}</p>
          <ul className="mt-2.5 space-y-1 border-t border-rule pt-2.5">
            {parts.map((p) => (
              <li key={p.key} className="flex gap-2 text-small text-text-secondary">
                <span className="w-20 shrink-0 font-semibold text-text">{side(p)}</span>
                <span>{p.reason}</span>
              </li>
            ))}
          </ul>
          {data.parts.length > first.length && (
            <button
              type="button"
              aria-expanded={open}
              onClick={() => setOpen(!open)}
              className="mt-1 min-h-11 text-small font-semibold text-accent hover:underline lg:min-h-0"
            >
              {open ? "Fewer reasons" : "All reasons"}
            </button>
          )}
          {!!club?.lines.length && (
            <div className="mt-2.5 border-t border-rule pt-2.5">
              <h3 className="text-small font-semibold text-text">At {club.club_name}</h3>
              <ul className="mt-1 space-y-1">
                {club.lines.map((line) => <li key={line} className="text-small text-text-secondary">{line}</li>)}
              </ul>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function side(p: FeasibilityPart): string {
  return p.known || p.limits ? SIDE[p.helps] : "Not known";
}

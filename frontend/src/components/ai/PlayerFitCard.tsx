import { useState } from "react";

import { usePlayerFit } from "../../hooks/useAI";
import { getApiError } from "../../lib/utils";
import type { FitVerdict } from "../../types/api";
import Button from "../ui/Button";
import Spinner from "../ui/Spinner";

const VERDICT: Record<FitVerdict, string> = {
  FILLS_A_GAP: "Fills a gap",
  UPGRADE: "An upgrade, not a need",
  COVER: "Cover",
  NOT_NEEDED: "Not needed",
};

/**
 * Would this player help your club? A verdict in words, the one fact behind
 * it, and at most two points each way. The server holds it to that length.
 */
export function PlayerFitCard({ playerId }: { playerId: string }) {
  const [asked, setAsked] = useState(false);
  const { data, isFetching, error, refetch } = usePlayerFit(playerId, asked);
  const points = data ? [
    ...data.points_for.map((text) => ({ side: "For", text })),
    ...data.points_against.map((text) => ({ side: "Against", text })),
  ] : [];

  return (
    <section aria-labelledby="squad-fit" className="flex h-full flex-col bg-surface p-4 ring-1 ring-border">
      <h2 id="squad-fit" className="text-caption font-semibold text-text-secondary">
        Squad fit{data && !isFetching && <span className="font-normal text-text-muted"> · written by AI</span>}
      </h2>

      {!asked && (
        <>
          <p className="mb-3 mt-1.5 text-small text-text-secondary">Would this player help your squad?</p>
          <Button variant="secondary" size="sm" className="mt-auto self-start" onClick={() => setAsked(true)}>
            Check squad fit
          </Button>
        </>
      )}

      {isFetching && (
        <p role="status" className="mt-2 flex items-center gap-2 text-small text-text-muted">
          <Spinner size="sm" /> Checking against your squad…
        </p>
      )}

      {asked && error && !isFetching && (
        <>
          <p className="mb-3 mt-1.5 text-small text-danger-text">{getApiError(error, "We couldn't check the fit just now.")}</p>
          <Button variant="secondary" size="sm" className="mt-auto self-start" onClick={() => refetch()}>Try again</Button>
        </>
      )}

      {data && !isFetching && !error && (
        <>
          <p className={`mt-1 text-headline font-bold ${data.verdict === "FILLS_A_GAP" ? "text-success-text" : "text-text"}`}>
            {VERDICT[data.verdict]}
          </p>
          <p className="mt-0.5 text-body text-text-secondary">{data.reason}</p>
          {points.length > 0 && (
            <ul className="mt-2.5 space-y-1 border-t border-rule pt-2.5">
              {points.map((p) => (
                <li key={p.text} className="flex gap-2 text-small text-text-secondary">
                  <span className="w-14 shrink-0 font-semibold text-text">{p.side}</span>
                  <span>{p.text}</span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}

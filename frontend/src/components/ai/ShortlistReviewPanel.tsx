import { useShortlistReview } from "../../hooks/useAI";
import { positionLabel } from "../../lib/badges";
import { FIT_VERDICT, fitVerdictText } from "../../lib/fit";
import { formatCompactCurrency, getApiError } from "../../lib/utils";
import type { ShortlistPlayer } from "../../types/api";
import Button from "../ui/Button";
import PlayerLink from "../ui/PlayerLink";
import Spinner from "../ui/Spinner";
import AIText, { KeyFigures } from "./AIText";

function PlayerRow({ p }: { p: ShortlistPlayer }) {
  return (
    <li className="border-t border-rule py-3 first:border-t-0">
      <div className="flex items-baseline justify-between gap-3">
        <p className="min-w-0 truncate text-body">
          <PlayerLink id={p.player_id} name={p.name} className="font-semibold text-text" />
          <span className="text-text-muted"> {[p.position, p.age].filter(Boolean).join(", ")}</span>
        </p>
        {p.price != null && <span className="shrink-0 text-body font-bold tabular-nums text-text">{p.price ? formatCompactCurrency(p.price) : "Free"}</span>}
      </div>
      <p className="text-body text-text-secondary">
        {p.verdict && <span className={`font-semibold ${fitVerdictText(p.verdict)}`}>{FIT_VERDICT[p.verdict]}. </span>}
        {p.comparison}
      </p>
      {p.note && <p className="text-small text-text-secondary"><AIText>{p.note}</AIText></p>}
    </li>
  );
}

/** Squad fit for everyone on the shortlist, and the positions it leaves out. */
export function ShortlistReviewPanel({ shortlistId, itemCount }: { shortlistId: string; itemCount: number }) {
  const { mutate, data, isPending, error } = useShortlistReview(shortlistId);
  return (
    <section aria-labelledby="shortlist-review" className="mb-6 bg-surface p-4 ring-1 ring-border sm:p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id="shortlist-review" className="text-section font-semibold text-text">
            Shortlist review{data && <span className="text-small font-normal text-text-muted"> · written by AI</span>}
          </h2>
          {!data && (
            <p className="text-body text-text-muted">
              Compare {itemCount === 1 ? "this player" : `these ${itemCount} players`} with your squad.
            </p>
          )}
        </div>
        <Button variant="secondary" size="sm" disabled={isPending} onClick={() => mutate(!!data)}>
          {isPending ? <><Spinner size="sm" /> Reviewing…</> : data ? "Update" : error ? "Try again" : "Review"}
        </Button>
      </div>
      {error && <p className="mt-2 text-body text-danger-text">{getApiError(error, "We couldn't review the shortlist just now.")}</p>}
      {data && (
        <div className="mt-3 space-y-4">
          <KeyFigures figures={data.figures} />
          {data.summary && <p className="text-body text-text"><AIText>{data.summary}</AIText></p>}
          {data.missing_positions.length > 0 && (
            <p className="text-body font-semibold text-warning-text">
              Your squad also needs: {data.missing_positions.map((p) => `${positionLabel(p).toLowerCase()}s`).join(", ")}
            </p>
          )}
          <ul className="border-t border-rule">{data.players.map((p) => <PlayerRow key={p.player_id} p={p} />)}</ul>
        </div>
      )}
    </section>
  );
}

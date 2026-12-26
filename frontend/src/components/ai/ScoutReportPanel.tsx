import { Link } from "react-router-dom";

import { useSquadReport } from "../../hooks/useAI";
import { positionLabel } from "../../lib/badges";
import { formatDate, getApiError } from "../../lib/utils";
import type { SquadPosition } from "../../types/api";
import Button from "../ui/Button";
import Spinner from "../ui/Spinner";
import AIText, { KeyFigures } from "./AIText";

const STATUS: Record<SquadPosition["status"], string> = {
  SHORT: "Too few players",
  SHORT_SOON: "Short once contracts end",
  FEW_PLAYING: "Too few playing",
  AGEING: "Ageing",
  COVERED: "Enough players",
};
const PRIORITY = { high: "First", medium: "Next", low: "Later" };

/** "14 players, 10 playing, average age 25, 2 contracts ending". */
function PositionLine({ p }: { p: SquadPosition }) {
  const facts: [number | null, string][] = [
    [p.players, p.players === 1 ? "player" : "players"],
    [p.played_recently, "playing"],
    [p.average_age, "average age"],
    [p.contracts_ending_within_12_months || null, p.contracts_ending_within_12_months === 1 ? "contract ending" : "contracts ending"],
    [p.aged_31_or_over || null, "aged 31 or over"],
  ];
  const form = p.form_against_the_same_position_at_other_clubs;
  return (
    <li className="border-t border-rule py-2.5 first:border-t-0">
      <p className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span className="text-body font-semibold text-text">{positionLabel(p.position)}s</span>
        <span className={`text-small font-semibold ${p.status === "COVERED" ? "text-text-secondary" : "text-warning-text"}`}>{STATUS[p.status]}</span>
      </p>
      <p className="flex flex-wrap gap-x-3 text-small text-text-muted">
        {facts.filter(([n]) => n != null).map(([n, label]) => (
          <span key={label}><strong className="font-semibold tabular-nums text-text">{n}</strong> {label}</span>
        ))}
        {form && form !== "about the same" && (
          <span>form <strong className="font-semibold text-text">{form}</strong> than other clubs&rsquo;</span>
        )}
      </p>
    </li>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="mb-1 text-body font-bold text-text">{title}</h3>
      {children}
    </section>
  );
}

/** The squad by position, counted by TransferEx, and what the AI makes of it. */
export function ScoutReportPanel() {
  const { mutate, data, isPending, error } = useSquadReport();

  if (!data) {
    return (
      <div>
        <p className="mb-3 text-body text-text-muted">Your squad by position, and what it needs first.</p>
        {error && <p className="mb-3 text-body text-danger-text">{getApiError(error, "We couldn't write the report just now.")}</p>}
        <Button variant="secondary" disabled={isPending} onClick={() => mutate(false)}>
          {isPending ? <><Spinner size="sm" /> Reading your squad…</> : error ? "Try again" : "Write the report"}
        </Button>
      </div>
    );
  }
  return (
    <div className="space-y-5">
      <KeyFigures figures={data.figures} />
      {data.summary && (
        <div>
          <p className="text-body text-text"><AIText>{data.summary}</AIText></p>
          <p className="mt-0.5 text-small text-text-muted">Written by AI</p>
        </div>
      )}
      {data.needs.length > 0 && (
        <Section title="What to strengthen">
          <ul>
            {data.needs.map((n) => (
              <li key={n.position} className="flex gap-3 border-t border-rule py-2.5 text-body first:border-t-0">
                <span className="w-12 shrink-0 font-semibold text-text">{PRIORITY[n.priority]}</span>
                <span className="text-text-secondary">
                  <strong className="font-semibold text-text">{positionLabel(n.position)}</strong>
                  <span className="block"><AIText>{n.reason}</AIText></span>
                </span>
              </li>
            ))}
          </ul>
        </Section>
      )}
      <Section title="By position">
        <ul>{data.positions.map((p) => <PositionLine key={p.position} p={p} />)}</ul>
      </Section>
      {data.contracts.length > 0 && (
        <Section title="Contracts ending within a year">
          <ul>
            {data.contracts.map((c) => (
              <li key={c.player_id} className="flex items-baseline justify-between gap-3 border-t border-rule py-2 text-body first:border-t-0">
                <Link to={`/players/market/${c.player_id}`} className="min-w-0 truncate font-semibold text-text hover:underline">{c.name}</Link>
                <span className="shrink-0 tabular-nums text-text-secondary">{formatDate(c.ends)}</span>
              </li>
            ))}
          </ul>
          {data.contracts_total > data.contracts.length && (
            <p className="text-small text-text-muted">and {data.contracts_total - data.contracts.length} more</p>
          )}
        </Section>
      )}
      <Button variant="secondary" size="sm" disabled={isPending} onClick={() => mutate(true)}>
        {isPending ? <><Spinner size="sm" /> Updating…</> : "Update the report"}
      </Button>
      {error && <p className="text-body text-danger-text">{getApiError(error, "We couldn't write the report just now.")}</p>}
    </div>
  );
}

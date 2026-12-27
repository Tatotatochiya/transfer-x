/**
 * The workflow assistant's UI pieces (backend/app/ai/assist.py).
 *
 * Every panel here only advises. A suggestion is applied through the page's
 * normal, confirmed form — the advisor's "Use these terms" opens the counter
 * form pre-filled — and the server audits that it was used.
 */
import { useState } from "react";
import { Link } from "react-router-dom";

import AskClubModal from "../enquiries/AskClubModal";
import { getApiError } from "../../lib/utils";
import { formatCompactCurrency } from "../../lib/utils";
import {
  useAIStatus,
  useBriefing,
  useNegotiationSummary,
  useOfferAdvice,
  usePotentialBuyers,
} from "../../hooks/useAssistant";
import type { Offer, SuggestedTerms, TermsWarning } from "../../types/api";
import Spinner from "../ui/Spinner";
import AIText, { AIPoints, KeyFigures } from "./AIText";

// ── Shell ─────────────────────────────────────────────────────────────────────

export function AIPanel({
  title,
  written = false,
  action,
  children,
  className = "",
}: {
  title: string;
  /** What's showing was written by the AI, so the panel says so. */
  written?: boolean;
  action?: React.ReactNode;
  children?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={`rounded-xl bg-surface p-4 ring-1 ring-border ${className}`}>
      <div className="flex items-center justify-between gap-3">
        <p className="text-body font-semibold text-text">
          {title}
          {written && <span className="text-small font-normal text-text-muted"> · written by AI</span>}
        </p>
        {action}
      </div>
      {children && <div className="mt-3">{children}</div>}
    </div>
  );
}

function AskButton({ onClick, label, loading }: { onClick: () => void; label: string; loading?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={loading}
      className="shrink-0 rounded-lg bg-surface px-3 py-1.5 text-caption font-semibold text-text-secondary ring-1 ring-input-border hover:bg-surface-inset disabled:opacity-50 transition-colors"
    >
      {loading ? <Spinner size="sm" /> : label}
    </button>
  );
}

function Loading({ text }: { text: string }) {
  return (
    <p className="flex items-center gap-2 text-small text-text-muted">
      <Spinner size="sm" /> {text}
    </p>
  );
}

function ErrorText({ error }: { error: unknown }) {
  return <p className="text-small text-danger-text">{getApiError(error, "The assistant could not answer — try again.")}</p>;
}

// ── Terms warnings (rule-based, no model) ────────────────────────────────────

const SEVERITY_CLASS: Record<TermsWarning["severity"], string> = {
  high: "bg-warning-bg font-semibold text-warning-text ring-warning-ring",
  medium: "bg-warning-bg text-warning-text ring-warning-ring",
  low: "bg-surface-inset text-text-secondary ring-border",
};

export function TermsWarnings({ warnings, title = "Check these terms" }: { warnings: TermsWarning[] | undefined; title?: string }) {
  if (!warnings?.length) return null;
  return (
    <div className="space-y-1.5">
      <p className="text-caption font-semibold text-text-muted">{title}</p>
      {warnings.map((w) => (
        <p key={w.code} className={`rounded-lg px-3 py-2 text-caption leading-snug ring-1 ${SEVERITY_CLASS[w.severity]}`}>
          {w.message}
        </p>
      ))}
    </div>
  );
}

// ── Counter-offer advisor ────────────────────────────────────────────────────

const REC_LABEL: Record<string, { label: string; className: string }> = {
  accept: { label: "Accept", className: "bg-success-bg text-success-text ring-success-ring" },
  counter: { label: "Counter", className: "bg-accent-bg text-accent ring-accent-ring" },
  reject: { label: "Reject", className: "bg-surface-inset text-text ring-border" },
  wait: { label: "Wait for their move", className: "bg-surface-inset text-text-secondary ring-border" },
};

function describeTerms(t: SuggestedTerms): string {
  const parts: string[] = [];
  if (t.fee_amount != null) parts.push(`fee ${formatCompactCurrency(t.fee_amount)}`);
  if (t.loan_fee != null) parts.push(`loan fee ${formatCompactCurrency(t.loan_fee)}`);
  if (t.wage_weekly != null) parts.push(`wage ${formatCompactCurrency(t.wage_weekly)}/wk`);
  if (t.contract_years != null) parts.push(`${t.contract_years}-year contract`);
  if (t.sell_on_pct != null) parts.push(`${Math.round(t.sell_on_pct * 100)}% sell-on`);
  if (t.wage_split_pct != null) parts.push(`they pay ${Math.round(t.wage_split_pct * 100)}% of wages`);
  if (t.option_to_buy != null) parts.push(`option to buy ${formatCompactCurrency(t.option_to_buy)}`);
  return parts.join(", ");
}

export function OfferAdvisor({
  offer,
  canCounter,
  onUseTerms,
}: {
  offer: Offer;
  canCounter: boolean;
  onUseTerms: (terms: SuggestedTerms) => void;
}) {
  const { data: status } = useAIStatus();
  const [asked, setAsked] = useState(false);
  const { data, isFetching, error } = useOfferAdvice(offer.id, offer.last_action_at, asked);
  if (!status?.available) return null;

  const rec = data ? REC_LABEL[data.recommendation] ?? REC_LABEL.wait : null;
  return (
    <AIPanel
      title="Offer advisor"
      // On the other club's move there's nothing to weigh: that answer comes from rules.
      written={!!data && data.written_by_ai !== false}
      action={!data && <AskButton label="What should we do?" onClick={() => setAsked(true)} loading={isFetching} />}
    >
      {!asked && !data && (
        <p className="text-small text-text-muted">
          Weighs these terms against the fee model{offer.sale_id ? ", the guide price" : ""} and your position, and suggests a next move.
        </p>
      )}
      {isFetching && !data && <Loading text="Reading the negotiation…" />}
      {error != null && <ErrorText error={error} />}
      {data && rec && (
        <div className="space-y-3">
          <span className={`inline-block px-2.5 py-0.5 text-caption font-semibold ring-1 ${rec.className}`}>{rec.label}</span>
          <KeyFigures figures={data.figures} />
          <p className="text-body leading-snug text-text"><AIText>{data.summary}</AIText></p>
          {data.suggested_terms && (
            <div className="rounded-lg bg-accent-bg px-3 py-2.5 ring-1 ring-accent-ring">
              <p className="text-small text-text">
                <span className="font-semibold">Suggested counter:</span> {describeTerms(data.suggested_terms)}
              </p>
              {canCounter && (
                <button
                  type="button"
                  onClick={() => onUseTerms(data.suggested_terms!)}
                  className="mt-2 min-h-11 rounded-lg bg-surface px-3 py-1.5 text-caption font-semibold text-text-secondary ring-1 ring-input-border hover:bg-surface-inset transition-colors lg:min-h-0"
                >
                  Use these terms in a counter
                </button>
              )}
            </div>
          )}
          <AIPoints items={data.reasons} />
          {data.watch_outs.length > 0 && (
            <div>
              <p className="text-caption font-semibold text-text-muted">Watch out for</p>
              <AIPoints items={data.watch_outs} />
            </div>
          )}
          <TermsWarnings warnings={data.checks} title="Rule checks on the current terms" />
          <p className="text-small text-text-muted">
            Advice only — figures come from TransferEx's data; you decide and act.
          </p>
        </div>
      )}
    </AIPanel>
  );
}

// ── Negotiation summary ──────────────────────────────────────────────────────

export function NegotiationSummaryPanel({ offer }: { offer: Offer }) {
  const { data: status } = useAIStatus();
  const [asked, setAsked] = useState(false);
  const rounds = offer.events?.filter((e) => e.event_type === "COUNTERED" || e.event_type === "IMPROVED").length ?? 0;
  const { data, isFetching, error } = useNegotiationSummary(offer.id, offer.last_action_at, asked);
  if (!status?.available || rounds < 1) return null;
  return (
    <AIPanel
      title="Where this negotiation stands"
      written={!!data}
      action={!data && <AskButton label="Summarise" onClick={() => setAsked(true)} loading={isFetching} />}
    >
      {isFetching && !data && <Loading text="Summarising…" />}
      {error != null && <ErrorText error={error} />}
      {data && (
        <div className="space-y-3">
          <KeyFigures figures={data.figures} />
          <p className="text-body leading-snug text-text"><AIText>{data.summary}</AIText></p>
          <div className="grid gap-3 sm:grid-cols-2">
            {data.their_moves.length > 0 && (
              <div><p className="text-caption font-semibold text-text-muted">Their moves</p><AIPoints items={data.their_moves} /></div>
            )}
            {data.your_moves.length > 0 && (
              <div><p className="text-caption font-semibold text-text-muted">Your moves</p><AIPoints items={data.your_moves} /></div>
            )}
          </div>
        </div>
      )}
    </AIPanel>
  );
}

// ── Morning briefing ─────────────────────────────────────────────────────────

export function BriefingCard() {
  const { data: status } = useAIStatus();
  const [asked, setAsked] = useState(false);
  const { data, isFetching, error } = useBriefing(!!status?.available && asked);
  if (!status?.available) return null;
  return (
    <AIPanel
      title="Today's briefing"
      written={!!data}
      action={!data && <AskButton label="Brief me" onClick={() => setAsked(true)} loading={isFetching} />}
    >
      {!asked && <p className="text-small text-text-muted">A short summary of what needs you today and what changed overnight.</p>}
      {isFetching && !data && <Loading text="Preparing your briefing…" />}
      {error != null && <ErrorText error={error} />}
      {data && (
        <div className="space-y-3">
          <p className="text-body font-semibold leading-snug text-text"><AIText>{data.headline}</AIText></p>
          <KeyFigures figures={data.figures} />
          {data.focus && (
            <p className="rounded-lg bg-accent-bg px-3 py-2 text-body leading-snug text-text ring-1 ring-accent-ring">
              <span className="font-semibold">Do first:</span> <AIText>{data.focus}</AIText>
            </p>
          )}
          <AIPoints items={data.points} />
        </div>
      )}
    </AIPanel>
  );
}

// ── Who might want him (counted, no model) ───────────────────────────────────────────────────────

export function PotentialBuyersPanel({ player, ownClubId }: { player: { id: string; name: string }; ownClubId?: string }) {
  const [asked, setAsked] = useState(false);
  const { data, isFetching, error } = usePotentialBuyers(player.id, asked);
  // The club to write to; "search" to look for one that isn't suggested.
  const [asking, setAsking] = useState<{ id: string; name: string } | "search" | null>(null);
  const link = "inline-flex min-h-11 items-center text-small font-semibold text-accent lg:min-h-0";
  return (
    <AIPanel
      title="Who might want him?"
      action={!data && <AskButton label="Find clubs" onClick={() => setAsked(true)} loading={isFetching} />}
    >
      {!asked && <p className="text-small text-text-muted">Clubs on TransferEx whose squads look short in his position, from public squad information.</p>}
      {isFetching && !data && <Loading text="Looking at squads…" />}
      {error != null && <ErrorText error={error} />}
      {data && (
        <div className="space-y-2">
          {data.summary && <p className="text-small leading-snug text-text">{data.summary}</p>}
          <ul className="space-y-2">
            {data.clubs.map((c) => (
              <li key={c.club_id} className="text-small leading-snug">
                <span className="flex items-baseline justify-between gap-3">
                  <Link to={`/clubs/${c.club_id}`} className="font-semibold text-text hover:text-accent">{c.club}</Link>
                  <button type="button" className={link} aria-label={`Ask ${c.club} about him`} onClick={() => setAsking({ id: c.club_id, name: c.club })}>Ask them</button>
                </span>
                <span className="flex flex-wrap gap-x-3 text-text-muted">
                  {c.figures.map((f) => (
                    <span key={f.label}><strong className="font-semibold tabular-nums text-text">{String(f.value)}</strong> {f.label}</span>
                  ))}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <button type="button" className={`${link} mt-2`} onClick={() => setAsking("search")}>Ask a club of your choice</button>
      {asking && (
        <AskClubModal player={player} club={asking === "search" ? undefined : asking} ownClubId={ownClubId} onClose={() => setAsking(null)} />
      )}
    </AIPanel>
  );
}

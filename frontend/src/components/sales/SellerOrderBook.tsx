import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import api from "../../lib/api";
import type { FairValueSignal, OrderBook, OrderBookEntry } from "../../types/api";
import type { OfferStatus } from "../../types/enums";
import { useNow } from "../../hooks/useNow";
import { offerStatusLabel } from "../../lib/badges";
import { modelGap } from "../../lib/modelGap";
import { isLoan, offerHeadline } from "../../lib/offerTerms";
import { expiryWhen, timeLeftShort, timeTone } from "../../lib/timeLeft";
import { formatCompact, formatCurrency } from "../../lib/utils";
import Spinner from "../ui/Spinner";

interface Props {
  /** The listing the offers were made against; without one, every offer for the player. */
  saleId?: string;
  playerId: string;
  /** The offer being read: marked, and not a link. */
  selectedId?: string;
  /** The listing's own page: a heading, and "3 clubs · Best £30M · Reserve: Met". */
  withSummary?: boolean;
}

const TIME_COLOUR = { urgent: "font-semibold text-danger-text", soon: "font-semibold text-warning-text", plain: "" };

/** How long an offer has left; coloured only when the seller answers next. */
function TimeLeft({ entry, words = "" }: { entry: OrderBookEntry; words?: string }) {
  const now = useNow();
  if (!entry.expires_at) return <>No deadline</>;
  const left = timeLeftShort(entry.expires_at, now);
  return (
    <span title={expiryWhen(entry.expires_at)}
      className={`whitespace-nowrap tabular-nums ${entry.your_move ? TIME_COLOUR[timeTone(entry.expires_at, now)] : "text-text-secondary"}`}>
      {left ? left + words : "Time's up"}
    </span>
  );
}

/**
 * The selling club's offers for one player, best first: who, how much, against
 * the model and how long is left (app-refresh 6). A row opens its offer. Loans
 * come last, in their own words, and are never ranked against a transfer fee.
 * The columns follow the space it's given: it sits in a narrow rail on a
 * listing, and beside one on the offer page.
 */
export default function SellerOrderBook({ saleId, playerId, selectedId, withSummary = false }: Props) {
  const { data: ob, isLoading } = useQuery<OrderBook>({
    queryKey: saleId ? ["sales", saleId, "order-book"] : ["offers", "competition", playerId],
    queryFn: () => api.get<OrderBook>(saleId ? `/sales/${saleId}/order-book` : `/offers/competition/${playerId}`).then((r) => r.data),
    refetchInterval: 300_000,  // fallback; WS OFFER_UPDATED events drive real-time updates
  });
  const { data: model } = useQuery<FairValueSignal | null>({
    queryKey: ["valuation", playerId],
    queryFn: () => api.get<FairValueSignal>(`/valuation/players/${playerId}`).then((r) => r.data).catch(() => null),
    staleTime: 300_000,
  });

  if (isLoading) return <div className="flex items-center justify-center py-10"><Spinner size="md" /></div>;
  if (!ob) return null;

  const open = ob.entries.filter((e) => e.is_active);
  const closed = ob.entries.filter((e) => !e.is_active);
  const bids = open.filter((e) => !isLoan(e) && e.fee_amount != null).map((e) => Number(e.fee_amount));
  const top = bids.length > 1 ? Math.max(...bids) : null;
  const joint = bids.filter((b) => b === top).length > 1;
  const value = Number(model?.fair_value) || null;
  // Bids can sit close together: full figures when the short form would hide a difference.
  const amounts = open.flatMap((e) => [isLoan(e) ? e.loan_fee : e.fee_amount, e.asked_amount]).map((a) => Number(a ?? 0));
  const money = amounts.every((a) => a % 100_000 === 0) ? formatCompact : formatCurrency;

  const head = "py-2 pr-3 text-left align-bottom text-caption font-medium text-text-secondary";
  return (
    <div className="@container">
      {withSummary && (
        <div className="px-4 py-3">
          <h2 className="text-section font-bold text-text">All offers for him</h2>
          {open.length > 0 && ob.summary && <p className="text-small text-text-secondary">{ob.summary}</p>}
        </div>
      )}
      {open.length === 0 ? (
        <p className="px-4 pb-5 pt-1 text-body text-text-muted">No open offers.</p>
      ) : (
        <table className="w-full border-collapse">
          <thead>
            <tr>
              <th scope="col" className={`${head} pl-4`}>Club</th>
              <th scope="col" className={head}>Offer</th>
              {value && (
                <th scope="col" className={`${head} whitespace-nowrap`}>
                  Against model
                  {model?.confidence === "LOW" && <span className="block font-normal text-text-muted">low confidence</span>}
                </th>
              )}
              <th scope="col" className={`${head} hidden pr-4 @lg:table-cell`}>Time left</th>
            </tr>
          </thead>
          <tbody>
            {open.map((entry) => {
              const current = entry.id === selectedId;
              const loan = isLoan(entry);
              const fee = loan || entry.fee_amount == null ? null : Number(entry.fee_amount);
              const gap = value && fee ? modelGap(((fee - value) / value) * 100, "seller", model?.confidence) : null;
              const name = entry.club?.name ?? "Unknown club";
              return (
                <tr key={entry.id} aria-current={current || undefined}
                  className={`relative border-t border-rule text-body text-text ${current ? "bg-accent-bg" : "hover:bg-surface-inset"}`}>
                  <th scope="row" className="py-3 pl-4 pr-3 text-left align-top font-semibold">
                    <span className="flex flex-wrap items-baseline gap-x-2">
                      {/* The link covers the row. */}
                      {current ? name : <Link to={`/offers/${entry.id}`} className="after:absolute after:inset-0">{name}</Link>}
                      {fee != null && fee === top && (
                        <span className="text-small text-success-text">{joint ? "Joint best" : "Best"}</span>
                      )}
                      {current && <span className="text-small font-normal text-text-secondary">This offer</span>}
                    </span>
                    <span className="block text-small font-normal text-text-secondary @lg:hidden">
                      <TimeLeft entry={entry} words=" left" />
                    </span>
                  </th>
                  <td className="py-3 pr-3 align-top tabular-nums">
                    <span className="font-semibold">{offerHeadline(entry, money)}</span>
                    {entry.asked_amount != null && (
                      <span className="block text-small text-text-secondary">You asked {money(Number(entry.asked_amount))}</span>
                    )}
                    {loan && entry.wage_weekly != null && (
                      <span className="block text-small text-text-secondary">{formatCurrency(entry.wage_weekly)}/wk wage</span>
                    )}
                  </td>
                  {value && (
                    <td className={`whitespace-nowrap py-3 pr-3 align-top tabular-nums ${gap ? `font-semibold ${gap.colour}` : "text-text-muted"}`}>
                      {gap ? gap.short.replace(", low confidence", "").replace("the same", "Same") : loan ? "Loan" : "—"}
                    </td>
                  )}
                  <td className="hidden py-3 pr-4 align-top @lg:table-cell"><TimeLeft entry={entry} /></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {closed.length > 0 && (
        <details className="border-t border-rule">
          <summary className="flex min-h-11 cursor-pointer items-center px-4 text-small font-semibold text-accent">
            {closed.length} closed offer{closed.length === 1 ? "" : "s"}
          </summary>
          <ul className="pb-2">
            {closed.map((entry) => (
              <li key={entry.id} className="flex flex-wrap items-baseline justify-between gap-x-3 px-4 py-1.5 text-small text-text-secondary">
                <span>{entry.club?.name ?? "Unknown club"}</span>
                <span className="tabular-nums">{offerHeadline(entry, money)} · {offerStatusLabel(entry.status as OfferStatus)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
